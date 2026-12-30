#!/usr/bin/env python3
"""Canonical Bible reference alias map, normalizer, parser, and non-destructive HTML tagger.

Covers all 66 canonical Bible books with common historical abbreviations
(e.g., Isa., Is., Gen., Gn., Matt., Mt., Rom., Ro., 1 Cor., 1Cor., etc.).
Supports both colon (43:6) and period (43.6) chapter/verse separators and
optional spaces between book abbreviation and chapter number.

All canonical keys follow: "<Canonical Book> <Chapter>:<Verse>" (e.g. "Isaiah 43:6").
For chapter-only references, returns "<Canonical Book> <Chapter>" (e.g. "Exodus 3").
"""

from __future__ import annotations

from dataclasses import dataclass
from html.parser import HTMLParser
import html
import re
from typing import Iterable, Optional

# Ordered tuple of all 66 canonical Bible books:
# (canonical_name, usfm_code, (aliases...))
BIBLE_BOOKS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    # Old Testament (39)
    ("Genesis", "GEN", ("genesis", "gen", "ge", "gn")),
    ("Exodus", "EXO", ("exodus", "exod", "ex", "exo")),
    ("Leviticus", "LEV", ("leviticus", "lev", "le", "lv")),
    ("Numbers", "NUM", ("numbers", "num", "nu", "nm", "nb")),
    ("Deuteronomy", "DEU", ("deuteronomy", "deut", "deu", "dt", "de")),
    ("Joshua", "JOS", ("joshua", "josh", "jos", "jsh")),
    ("Judges", "JDG", ("judges", "judg", "jdg", "jg", "jdgs")),
    ("Ruth", "RUT", ("ruth", "rut", "rth", "ru")),
    ("1 Samuel", "1SA", ("1 samuel", "1samuel", "1 sam", "1sam", "1 sa", "1sa", "1 sm", "1sm", "i samuel", "i sam", "i sa")),
    ("2 Samuel", "2SA", ("2 samuel", "2samuel", "2 sam", "2sam", "2 sa", "2sa", "2 sm", "2sm", "ii samuel", "ii sam", "ii sa")),
    ("1 Kings", "1KI", ("1 kings", "1kings", "1 kgs", "1kgs", "1 kg", "1kg", "1 ki", "1ki", "i kings", "i kgs", "i ki")),
    ("2 Kings", "2KI", ("2 kings", "2kings", "2 kgs", "2kgs", "2 kg", "2kg", "2 ki", "2ki", "ii kings", "ii kgs", "ii ki")),
    ("1 Chronicles", "1CH", ("1 chronicles", "1chronicles", "1 chron", "1chron", "1 chr", "1chr", "1 ch", "1ch", "i chronicles", "i chron", "i chr")),
    ("2 Chronicles", "2CH", ("2 chronicles", "2chronicles", "2 chron", "2chron", "2 chr", "2chr", "2 ch", "2ch", "ii chronicles", "ii chron", "ii chr")),
    ("Ezra", "EZR", ("ezra", "ezr", "ez")),
    ("Nehemiah", "NEH", ("nehemiah", "neh", "ne")),
    ("Esther", "EST", ("esther", "esth", "est", "es")),
    ("Job", "JOB", ("job", "jb")),
    ("Psalms", "PSA", ("psalms", "psalm", "pss", "psa", "ps", "psm")),
    ("Proverbs", "PRO", ("proverbs", "proverb", "prov", "pro", "prv", "pr")),
    ("Ecclesiastes", "ECC", ("ecclesiastes", "eccles", "eccle", "eccl", "ecc", "ec", "qoh")),
    ("Song of Solomon", "SNG", ("song of solomon", "song of songs", "song", "sos", "sng", "cant", "canticles", "cant.")),
    ("Isaiah", "ISA", ("isaiah", "isa", "is")),
    ("Jeremiah", "JER", ("jeremiah", "jer", "je", "jr")),
    ("Lamentations", "LAM", ("lamentations", "lam", "la")),
    ("Ezekiel", "EZK", ("ezekiel", "ezek", "ezk", "eze")),
    ("Daniel", "DAN", ("daniel", "dan", "da", "dn")),
    ("Hosea", "HOS", ("hosea", "hos", "ho")),
    ("Joel", "JOL", ("joel", "jol", "jl")),
    ("Amos", "AMO", ("amos", "amo", "am")),
    ("Obadiah", "OBA", ("obadiah", "obad", "oba", "ob")),
    ("Jonah", "JON", ("jonah", "jon", "jnh")),
    ("Micah", "MIC", ("micah", "mic", "mc")),
    ("Nahum", "NAM", ("nahum", "nah", "na", "nam")),
    ("Habakkuk", "HAB", ("habakkuk", "habak", "hab", "hb")),
    ("Zephaniah", "ZEP", ("zephaniah", "zeph", "zep", "zp")),
    ("Haggai", "HAG", ("haggai", "hag", "hg")),
    ("Zechariah", "ZEC", ("zechariah", "zech", "zec", "zc")),
    ("Malachi", "MAL", ("malachi", "mal", "ml")),
    # New Testament (27)
    ("Matthew", "MAT", ("matthew", "matt", "mat", "mt")),
    ("Mark", "MRK", ("mark", "mrk", "mar", "mk", "mr")),
    ("Luke", "LUK", ("luke", "luk", "lk", "lu")),
    ("John", "JHN", ("john", "jhn", "jns", "jn", "jho")),
    ("Acts", "ACT", ("acts", "act", "ac")),
    ("Romans", "ROM", ("romans", "rom", "ro", "rm")),
    ("1 Corinthians", "1CO", ("1 corinthians", "1corinthians", "1 cor", "1cor", "1 co", "1co", "i corinthians", "i cor", "i co")),
    ("2 Corinthians", "2CO", ("2 corinthians", "2corinthians", "2 cor", "2cor", "2 co", "2co", "ii corinthians", "ii cor", "ii co")),
    ("Galatians", "GAL", ("galatians", "gal", "ga")),
    ("Ephesians", "EPH", ("ephesians", "eph", "ephes")),
    ("Philippians", "PHP", ("philippians", "phil", "php")),
    ("Colossians", "COL", ("colossians", "col", "co")),
    ("1 Thessalonians", "1TH", ("1 thessalonians", "1thessalonians", "1 thess", "1thess", "1 thes", "1thes", "1 th", "1th", "i thessalonians", "i thess", "i th")),
    ("2 Thessalonians", "2TH", ("2 thessalonians", "2thessalonians", "2 thess", "2thess", "2 thes", "2thes", "2 th", "2th", "ii thessalonians", "ii thess", "ii th")),
    ("1 Timothy", "1TI", ("1 timothy", "1timothy", "1 tim", "1tim", "1 ti", "1ti", "1 tm", "1tm", "i timothy", "i tim", "i ti")),
    ("2 Timothy", "2TI", ("2 timothy", "2timothy", "2 tim", "2tim", "2 ti", "2ti", "2 tm", "2tm", "ii timothy", "ii tim", "ii ti")),
    ("Titus", "TIT", ("titus", "tit", "ti")),
    ("Philemon", "PHM", ("philemon", "philem", "phlm", "phm", "pm")),
    ("Hebrews", "HEB", ("hebrews", "heb", "he")),
    ("James", "JAS", ("james", "jas", "jm")),
    ("1 Peter", "1PE", ("1 peter", "1peter", "1 pet", "1pet", "1 pe", "1pe", "1 pt", "1pt", "i peter", "i pet", "i pe")),
    ("2 Peter", "2PE", ("2 peter", "2peter", "2 pet", "2pet", "2 pe", "2pe", "2 pt", "2pt", "ii peter", "ii pet", "ii pe")),
    ("1 John", "1JN", ("1 john", "1john", "1 jhn", "1jhn", "1 jn", "1jn", "1 jo", "1jo", "i john", "i jn")),
    ("2 John", "2JN", ("2 john", "2john", "2 jhn", "2jhn", "2 jn", "2jn", "2 jo", "2jo", "ii john", "ii jn")),
    ("3 John", "3JN", ("3 john", "3john", "3 jhn", "3jhn", "3 jn", "3jn", "3 jo", "3jo", "iii john", "iii jn")),
    ("Jude", "JUD", ("jude", "jud", "jd")),
    ("Revelation", "REV", ("revelation", "revelations", "rev", "re", "rv", "apoc")),
)


def _clean_alias_key(raw: str) -> str:
    """Normalize an alias lookup string (lowercase, remove periods, collapse spaces)."""
    s = raw.strip().lower().replace(".", "")
    s = re.sub(r"\s+", " ", s)
    return s


# Reusable alias dictionary: normalized alias -> canonical book name
BOOK_ALIASES: dict[str, str] = {}
BOOK_TO_USFM: dict[str, str] = {}
USFM_TO_BOOK: dict[str, str] = {}

for _canonical, _usfm, _aliases in BIBLE_BOOKS:
    BOOK_TO_USFM[_canonical] = _usfm
    USFM_TO_BOOK[_usfm] = _canonical
    BOOK_ALIASES[_clean_alias_key(_canonical)] = _canonical
    BOOK_ALIASES[_clean_alias_key(_usfm)] = _canonical
    for _al in _aliases:
        _k = _clean_alias_key(_al)
        BOOK_ALIASES[_k] = _canonical
        # Also allow compact form for numbered books (e.g. "1cor", "1jn")
        if _k[:1] in ("1", "2", "3") and " " in _k:
            BOOK_ALIASES[_k.replace(" ", "")] = _canonical


def _build_book_regex_alternation() -> str:
    """Build a longest-first regex alternation matching all 66 books & aliases."""
    # Sort longest first so e.g. "1 Cor" matches before "Cor" and "Isa" before "Is"
    keys = sorted(BOOK_ALIASES.keys(), key=lambda k: (-len(k), k))
    parts: list[str] = []
    for k in keys:
        # Allow optional whitespace between number prefix and name, or between words
        escaped = re.escape(k)
        escaped = escaped.replace(r"\ ", r"\s+")
        if k[:1] in ("1", "2", "3") and len(k) > 1 and k[1] != " ":
            # e.g. "1cor" -> match "1\s*cor"
            escaped = re.escape(k[0]) + r"\s*" + re.escape(k[1:])
        parts.append(escaped)
    return "|".join(parts)


_BOOK_ALT = _build_book_regex_alternation()

# Ambiguous short aliases that collide with common English words (is, am, be, in, etc.)
# These require explicit chapter:verse / chapter.verse punctuation (or uppercase start + period).
_AMBIGUOUS_ALIASES = {"is", "am", "so", "no", "he", "re", "ac", "pr", "ex", "as", "da", "ho", "jo", "la", "ne", "ob", "ro", "ru", "ti", "co", "ga", "mt", "mk", "lk", "jn"}

# Matches Bible references such as:
#   Isa. 43:6, Isa.43:6, Is. 43.6, Isa.43.6, 1 Cor. 13.4, Rom 8:28,
#   1 Cor. 13:4-7, Ex.3:14,15, Ex. 3, Genesis 1:1
# Group "book": book name/abbreviation
# Group "chapter": chapter number (1-150)
# Group "verse_part": optional verse / range / list after ':' or '.'
SCRIPTURE_REF_RE = re.compile(
    rf"""
    (?<![A-Za-z0-9_])                              # left word boundary (no leading alnum)
    (?P<book>(?:{_BOOK_ALT}))                      # book name or alias
    (?P<book_dot>\.?)                              # optional period after abbreviation
    (?P<sep_bc>\s*)                                # optional space between book and chapter
    (?P<chapter>\d{{1,3}})                         # chapter number
    (?:
        (?P<cv_sep>[:\.])                          # colon or period separator
        (?P<verse>\d{{1,3}})                       # starting verse
        (?P<verse_tail>                            # optional range or comma list (e.g. -7, ,15)
            (?:\s*[-\u2013\u2014]\s*\d{{1,3}}(?!\s*[A-Za-z]))?
            (?:\s*,\s*\d{{1,3}}(?:\s*[-\u2013\u2014]\s*\d{{1,3}})?(?!\s*[A-Za-z]))*
        )
    )?
    (?![A-Za-z0-9_])                               # right word boundary
    """,
    re.VERBOSE | re.IGNORECASE,
)

# Max valid chapter count per canonical book (1-150 general guard; exact for quick sanity)
_MAX_CHAPTER: dict[str, int] = {
    "Genesis": 50, "Exodus": 40, "Leviticus": 27, "Numbers": 36, "Deuteronomy": 34,
    "Joshua": 24, "Judges": 21, "Ruth": 4, "1 Samuel": 31, "2 Samuel": 24,
    "1 Kings": 22, "2 Kings": 25, "1 Chronicles": 29, "2 Chronicles": 36, "Ezra": 10,
    "Nehemiah": 13, "Esther": 10, "Job": 42, "Psalms": 150, "Proverbs": 31,
    "Ecclesiastes": 12, "Song of Solomon": 8, "Isaiah": 66, "Jeremiah": 52, "Lamentations": 5,
    "Ezekiel": 48, "Daniel": 12, "Hosea": 14, "Joel": 3, "Amos": 9,
    "Obadiah": 1, "Jonah": 4, "Micah": 7, "Nahum": 3, "Habakkuk": 3,
    "Zephaniah": 3, "Haggai": 2, "Zechariah": 14, "Malachi": 4,
    "Matthew": 28, "Mark": 16, "Luke": 24, "John": 21, "Acts": 28,
    "Romans": 16, "1 Corinthians": 16, "2 Corinthians": 13, "Galatians": 6, "Ephesians": 6,
    "Philippians": 4, "Colossians": 4, "1 Thessalonians": 5, "2 Thessalonians": 3,
    "1 Timothy": 6, "2 Timothy": 4, "Titus": 3, "Philemon": 1, "Hebrews": 13,
    "James": 5, "1 Peter": 5, "2 Peter": 3, "1 John": 5, "2 John": 1,
    "3 John": 1, "Jude": 1, "Revelation": 22,
}


@dataclass(frozen=True)
class ScriptureMatch:
    raw: str
    book: str
    usfm: str
    chapter: int
    verse: Optional[int]
    end_verse: Optional[int]
    canonical: str
    start: int
    end: int
    keys: tuple[str, ...]  # canonical index keys (e.g. ("Isaiah 43:6", "Isaiah 43"))


def normalize_book(raw_book: str) -> Optional[str]:
    """Resolve a book name or historical abbreviation to its canonical name."""
    key = _clean_alias_key(raw_book)
    if key in BOOK_ALIASES:
        return BOOK_ALIASES[key]
    # Try compact form for numbered books
    compact = key.replace(" ", "")
    return BOOK_ALIASES.get(compact)


def _is_valid_match(m: re.Match[str], book: str, chapter: int, verse: Optional[int]) -> bool:
    """Filter out false positives (like English 'is 43', 'am 2', years, or impossible chapters)."""
    raw_book = m.group("book")
    book_dot = m.group("book_dot")
    cv_sep = m.group("cv_sep")
    norm_key = _clean_alias_key(raw_book)

    # Reject impossible chapter numbers
    max_ch = _MAX_CHAPTER.get(book, 150)
    if chapter < 1 or chapter > max_ch:
        return False

    # Reject chapter-only matches for lowercase ambiguous words like "is 43" or "am 12"
    if verse is None:
        if norm_key in _AMBIGUOUS_ALIASES and not book_dot:
            return False
        if raw_book.islower() and len(norm_key) <= 3 and not book_dot:
            return False

    # Even with verse, avoid matching plain lowercase "is 43.6" only if it's truly unlikely?
    # Wait: "Is. 43.6" has capital I and dot; "is 43:6" has colon — both are clearly refs!
    if cv_sep == "." and norm_key in ("is", "am", "he", "so", "no", "as") and raw_book.islower() and not book_dot:
        return False

    # Reject verse 0 (e.g., OCR typo "Heb.13:0" or "Gen. 1.0")
    if verse is not None and verse <= 0:
        return False

    return True


def _expand_verses(verse: int, tail: str) -> tuple[list[int], Optional[int]]:
    """Expand verse tail like '-7' or ',15' into individual verse numbers."""
    verses = [verse]
    end_verse: Optional[int] = None
    if not tail:
        return verses, None

    # First check range directly after starting verse
    m_range = re.match(r"^\s*[-\u2013\u2014]\s*(\d{1,3})", tail)
    rest = tail
    if m_range:
        ev = int(m_range.group(1))
        if ev >= verse and ev - verse <= 100:
            verses.extend(range(verse + 1, ev + 1))
            end_verse = ev
        rest = tail[m_range.end():]

    # Additional comma-separated verses/ranges
    for part in rest.split(","):
        p = part.strip()
        if not p:
            continue
        if re.search(r"[-\u2013\u2014]", p):
            pieces = re.split(r"[-\u2013\u2014]", p, maxsplit=1)
            if pieces[0].strip().isdigit() and pieces[1].strip().isdigit():
                a, b = int(pieces[0]), int(pieces[1])
                if a <= b and b - a <= 100:
                    verses.extend(range(a, b + 1))
                    end_verse = b
        elif p.isdigit():
            v = int(p)
            if v not in verses:
                verses.append(v)

    return verses, end_verse


def find_references(text: str) -> list[ScriptureMatch]:
    """Find and normalize all Bible references in plain text."""
    results: list[ScriptureMatch] = []
    for m in SCRIPTURE_REF_RE.finditer(text):
        book = normalize_book(m.group("book"))
        if not book:
            continue
        chapter = int(m.group("chapter"))
        verse_str = m.group("verse")
        verse = int(verse_str) if verse_str is not None else None
        if not _is_valid_match(m, book, chapter, verse):
            continue

        usfm = BOOK_TO_USFM[book]
        if verse is not None:
            expanded, end_verse = _expand_verses(verse, m.group("verse_tail") or "")
            canonical = f"{book} {chapter}:{verse}"
            keys_list = [f"{book} {chapter}:{v}" for v in expanded]
            keys_list.append(f"{book} {chapter}")
            keys = tuple(dict.fromkeys(keys_list))
        else:
            canonical = f"{book} {chapter}"
            end_verse = None
            keys = (canonical,)

        results.append(
            ScriptureMatch(
                raw=m.group(0),
                book=book,
                usfm=usfm,
                chapter=chapter,
                verse=verse,
                end_verse=end_verse,
                canonical=canonical,
                start=m.start(),
                end=m.end(),
                keys=keys,
            )
        )
    return results


def normalize_reference(raw: str) -> Optional[str]:
    """Normalize a single reference string to '<Book> <Chapter>:<Verse>' or '<Book> <Chapter>'.

    Examples:
        normalize_reference("Isa. 43:6")   -> "Isaiah 43:6"
        normalize_reference("Isa.43:6")    -> "Isaiah 43:6"
        normalize_reference("Is. 43.6")    -> "Isaiah 43:6"
        normalize_reference("Isa.43.6")    -> "Isaiah 43:6"
        normalize_reference("1 Cor. 13.4") -> "1 Corinthians 13:4"
        normalize_reference("Rom 8:28")    -> "Romans 8:28"
    """
    matches = find_references(raw)
    if not matches:
        return None
    return matches[0].canonical


def tag_plain_text_as_html(text: str) -> str:
    """Escape plain text for HTML and wrap detected references in <span data-ref="...">.

    Visible text inside the span is preserved identically to the original text.
    """
    matches = find_references(text)
    if not matches:
        return html.escape(text)

    out: list[str] = []
    pos = 0
    for ref in matches:
        if ref.start > pos:
            out.append(html.escape(text[pos : ref.start]))
        attr = html.escape(ref.canonical, quote=True)
        visible = html.escape(text[ref.start : ref.end])
        out.append(f'<span data-ref="{attr}">{visible}</span>')
        pos = ref.end
    if pos < len(text):
        out.append(html.escape(text[pos:]))
    return "".join(out)


class _SafeHtmlRefTagger(HTMLParser):
    """Non-destructive HTML parser that tags Scripture refs only in visible text nodes.

    Skips <head>, <script>, <style>, <title>, <meta>, and any text already inside
    <span data-ref="...">. Leaves all existing tags, attributes, and comments untouched.
    """

    _SKIP_TAGS = {"head", "script", "style", "title", "noscript", "textarea", "code", "pre"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.out: list[str] = []
        self._skip_depth = 0
        self._in_ref_span_depth = 0
        self._span_stack: list[bool] = []  # True if the open <span> carries data-ref

    def _has_data_ref(self, attrs: list[tuple[str, Optional[str]]]) -> bool:
        return any(k.lower() == "data-ref" for k, _ in attrs)

    def handle_decl(self, decl: str) -> None:
        self.out.append(f"<!{decl}>")

    def handle_pi(self, data: str) -> None:
        self.out.append(f"<?{data}>")

    def handle_comment(self, data: str) -> None:
        self.out.append(f"<!--{data}-->")

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
        if t == "span":
            is_ref = self._has_data_ref(attrs)
            self._span_stack.append(is_ref)
            if is_ref:
                self._in_ref_span_depth += 1
        self.out.append(self.get_starttag_text() or f"<{tag}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        self.out.append(self.get_starttag_text() or f"<{tag} />")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS and self._skip_depth > 0:
            self._skip_depth -= 1
        if t == "span" and self._span_stack:
            if self._span_stack.pop():
                self._in_ref_span_depth -= 1
        self.out.append(f"</{tag}>")

    def handle_entityref(self, name: str) -> None:
        self.out.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.out.append(f"&#{name};")

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0 or self._in_ref_span_depth > 0 or not data.strip():
            self.out.append(data)
            return

        matches = find_references(data)
        if not matches:
            self.out.append(data)
            return

        pos = 0
        for ref in matches:
            if ref.start > pos:
                self.out.append(data[pos : ref.start])
            attr = html.escape(ref.canonical, quote=True)
            visible = data[ref.start : ref.end]
            self.out.append(f'<span data-ref="{attr}">{visible}</span>')
            pos = ref.end
        if pos < len(data):
            self.out.append(data[pos:])

    def get_html(self) -> str:
        return "".join(self.out)


def tag_html_references(html_content: str) -> str:
    """Wrap Bible references inside HTML text nodes with <span data-ref="...">...</span>.

    Safe to call repeatedly (idempotent): references already inside a data-ref span
    are skipped, and HTML tags, attributes, scripts, and styles are never altered.
    """
    tagger = _SafeHtmlRefTagger()
    tagger.feed(html_content)
    tagger.close()
    return tagger.get_html()


def export_js_alias_map() -> dict[str, str]:
    """Export the normalized alias dictionary for embedding in client-side search JS."""
    return dict(sorted(BOOK_ALIASES.items()))


def extract_references_from_html(html_content: str) -> list[ScriptureMatch]:
    """Extract all Bible references from visible text nodes inside an HTML document."""
    class _TextExtractor(HTMLParser):
        _SKIP_TAGS = {"head", "script", "style", "title", "noscript"}

        def __init__(self) -> None:
            super().__init__(convert_charrefs=True)
            self.chunks: list[str] = []
            self._skip_depth = 0

        def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
            t = tag.lower()
            if t in self._SKIP_TAGS:
                self._skip_depth += 1
            elif t in ("p", "h1", "h2", "h3", "h4", "br", "li", "div", "tr", "td"):
                self.chunks.append("\n")

        def handle_endtag(self, tag: str) -> None:
            t = tag.lower()
            if t in self._SKIP_TAGS and self._skip_depth > 0:
                self._skip_depth -= 1
            elif t in ("p", "h1", "h2", "h3", "h4", "li", "div", "tr"):
                self.chunks.append("\n")

        def handle_data(self, data: str) -> None:
            if self._skip_depth == 0:
                self.chunks.append(data)

    parser = _TextExtractor()
    parser.feed(html_content)
    parser.close()
    visible_text = "".join(parser.chunks)
    return find_references(visible_text)


def summarize_canonical_keys(matches: Iterable[ScriptureMatch]) -> list[str]:
    """Return deduplicated canonical keys preserving first-seen order."""
    seen: dict[str, None] = {}
    for m in matches:
        for k in m.keys:
            seen[k] = None
    return list(seen.keys())
