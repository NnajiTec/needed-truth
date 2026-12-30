#!/usr/bin/env python3
"""Extract, clean, proofread, and format Needed Truth magazine PDFs into HTML & JSON."""

from __future__ import annotations

import argparse
import html
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from pypdf import PdfReader

from scripture_ref import tag_plain_text_as_html

MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

ROMAN_MAP = {
    "I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000,
}

# Greek & Cyrillic uppercase/lowercase homoglyphs -> Latin ASCII
HOMOGLYPH_MAP = str.maketrans({
    "\u0391": "A", "\u0392": "B", "\u0395": "E", "\u0396": "Z", "\u0397": "H",
    "\u0399": "I", "\u039a": "K", "\u039c": "M", "\u039d": "N", "\u039f": "O",
    "\u03a1": "P", "\u03a4": "T", "\u03a5": "Y", "\u03a7": "X",
    "\u03b1": "a", "\u03b5": "e", "\u03b9": "i", "\u03bf": "o", "\u03c1": "p",
    "\u0410": "A", "\u0412": "B", "\u0415": "E", "\u041a": "K", "\u041c": "M",
    "\u041d": "N", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0422": "T",
    "\u0425": "X", "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p",
    "\u0441": "c", "\u0445": "x",
})

# Known author normalizations (uppercase signature -> "Last, First")
KNOWN_AUTHORS = {
    "G. PRASHER": "Prasher, George",
    "GEO. PRASHER": "Prasher, George",
    "GEORGE PRASHER": "Prasher, George",
    "S. J. HILL": "Hill, S. J.",
    "S.J.H": "Hill, S. J.",
    "S. J. H": "Hill, S. J.",
    "GEO. E. STOCKWELL": "Stockwell, Geo. E.",
    "G. E. STOCKWELL": "Stockwell, Geo. E.",
    "F. MCCORMICK": "McCormick, F.",
    "J. C. RADCLIFFE": "Radcliffe, J. C.",
    "J.C. RADCLIFFE": "Radcliffe, J. C.",
    "J. C. R": "Radcliffe, J. C.",
    "J.C.R": "Radcliffe, J. C.",
    "R, J. C.": "Radcliffe, J. C.",
    "J. M.": "M., J.",
    "J.M.": "M., J.",
    "J. M": "M., J.",
    "J.M": "M., J.",
    "G.M": "M., G.",
    "G. M": "M., G.",
    "M.M.B": "B., M. M.",
    "H.D": "D., H.",
    "H.E": "E., H.",
    "W.B": "B., W.",
    "F.W.W": "W., F. W.",
    "R.N": "N., R.",
    "W.LEWIS": "Lewis, W.",
    "A. H": "H., A.",
    "A.H": "H., A.",
    "CHARLES MCKAY": "McKay, Charles",
    "DAVID MCCALL": "McCall, David",
    "JOHN MCCORMICK": "McCormick, John",
    "MR. W. J. LENNOX": "Lennox, W. J.",
    "ME. W. J. LENNOX": "Lennox, W. J.",
    "N.D.W. MILLER": "Miller, N. D. W.",
    "S.J. HILL": "Hill, S. J.",
}

KNOWN_FIRST_NAMES = {
    "CHARLES", "GEORGE", "WILLIAM", "JOHN", "JAMES", "THOMAS", "ROBERT",
    "HENRY", "SAMUEL", "JOSEPH", "DAVID", "ARTHUR", "ALBERT", "FRANK",
    "FRED", "EDWARD", "RICHARD", "WALTER", "ERNEST", "ALFRED", "HAROLD",
    "HERBERT", "PERCY", "ALEXANDER", "ANDREW", "ARCHIBALD", "BENJAMIN",
    "DANIEL", "EBENEZER", "EDWIN", "FRANCIS", "FREDERICK", "GILBERT",
    "HUGH", "ISAAC", "JACOB", "LEONARD", "MATTHEW", "NORMAN", "OLIVER",
    "PETER", "PHILIP", "RALPH", "REGINALD", "SIDNEY", "STANLEY", "STEPHEN",
    "THEODORE", "VICTOR", "WILFRED",
}

# Known compound prefixes where a line-break hyphen should be preserved
COMPOUND_HYPHEN_PREFIXES = {
    "well", "self", "to", "god", "man", "newly", "so", "much", "all", "ever",
    "half", "full", "high", "low", "new", "old", "first", "second", "third",
    "non", "anti", "co", "re", "pre", "sub", "un", "ex", "fellow", "co",
    "nursing", "burden", "brick", "life", "glory", "ship", "bond", "one",
    "short", "wide", "over", "under", "cross", "eye", "heart",
}

# Common OCR intra-word space artifacts observed in Needed Truth scans
OCR_SPACE_FIXES = [
    (r"\bw ith\b", "with"),
    (r"\blit tle\b", "little"),
    (r"\bconsider ing\b", "considering"),
    (r"\bconf ined\b", "confined"),
    (r"\bPilat e\b", "Pilate"),
    (r"\bfa ct\b", "fact"),
    (r"\bes sential\b", "essential"),
    (r"\bca n\b", "can"),
    (r"\bye t\b", "yet"),
    (r"\bb lessed\b", "blessed"),
    (r"\bn ot\b", "not"),
    (r"\binter ested\b", "interested"),
    (r"\bwher eon\b", "whereon"),
    (r"\bl ibel\b", "libel"),
    (r"\bha d\b", "had"),
    (r"\bAdmoniti on\b", "Admonition"),
    (r"\bADMONITI ON\b", "ADMONITION"),
    (r"\bTheycall\b", "They Call"),
    (r"\bTHEYCALL\b", "THEY CALL"),
    (r"\bmin d\b", "mind"),
    (r"\ban d\b", "and"),
    (r"\bw ill\b", "will"),
    (r"\bbaptis m\b", "baptism"),
    (r"\boutlin e\b", "outline"),
    (r"\bbu t\b", "but"),
    (r"\bc ometh\b", "cometh"),
    (r"\bkingdo m\b", "kingdom"),
    (r"\bou r\b", "our"),
    (r"\bGo d\b", "God"),
    (r"\bne w\b", "new"),
    (r"\bt o\b", "to"),
    (r"\bex pectantly\b", "expectantly"),
    (r"\bth e\b", "the"),
    (r"\bt he\b", "the"),
    (r"\bimager y\b", "imagery"),
    (r"\bal l\b", "all"),
    (r"\bnee d\b", "need"),
    (r"\bdefinit e\b", "definite"),
    (r"\bw rong\b", "wrong"),
    (r"\bof f\b", "off"),
    (r"\bon e\b", "one"),
    (r"\bman y\b", "many"),
    (r"\bm onarch\b", "monarch"),
    (r"\blik e\b", "like"),
    (r"\bonl y\b", "only"),
    (r"\babundantl y\b", "abundantly"),
    (r"\bcomet h\b", "cometh"),
    (r"\bprofesse d\b", "professed"),
    (r"\bh ad\b", "had"),
    (r"\bfo r\b", "for"),
    (r"\bsens e\b", "sense"),
    (r"\bforeshadowe d\b", "foreshadowed"),
    (r"\bb eing\b", "being"),
    (r"\bw ould\b", "would"),
    (r"\bw hile\b", "while"),
    (r"\bfro m\b", "from"),
    (r"\bshe w\b", "shew"),
    (r"\bsait h\b", "saith"),
    (r"\btho u\b", "thou"),
    (r"\bbuil t\b", "built"),
    (r"\bpeopl e\b", "people"),
    (r"\blowe r\b", "lower"),
    (r"\bw hich\b", "which"),
    (r"\bplainl y\b", "plainly"),
    (r"\bw ithholdeth\b", "withholdeth"),
    (r"\bt hey\b", "they"),
    (r"\bentranc e\b", "entrance"),
    (r"\blon g\b", "long"),
    (r"\bhel p\b", "help"),
    (r"\bwha t\b", "what"),
    (r"\bhol y\b", "holy"),
    (r"\bevi l\b", "evil"),
    (r"\bpowe r\b", "power"),
    (r"\bsolemnit y\b", "solemnity"),
    (r"\bcalle d\b", "called"),
    (r"\bshal l\b", "shall"),
    (r"\bp ower\b", "power"),
    (r"\bwritte n\b", "written"),
    (r"\bea r\b", "ear"),
    (r"\by et\b", "yet"),
    (r"\bsadl y\b", "sadly"),
    (r"\breveale d\b", "revealed"),
    (r"\bse e\b", "see"),
    (r"\bspeakin g\b", "speaking"),
    (r"\brevelatio n\b", "revelation"),
    (r"\binforme d\b", "informed"),
    (r"\bdail y\b", "daily"),
    (r"\bdea l\b", "deal"),
    (r"\btha t\b", "that"),
    (r"\bt hat\b", "that"),
    (r"\bwit h\b", "with"),
    (r"\bfoun d\b", "found"),
    (r"\bma n\b", "man"),
    (r"\bl ight\b", "light"),
    (r"\bthe n\b", "then"),
    (r"\btendenc y\b", "tendency"),
    (r"\bvers e\b", "verse"),
    (r"\bfac t\b", "fact"),
    (r"\bno t\b", "not"),
    (r"\bhear t\b", "heart"),
    (r"\bbetwee n\b", "between"),
    (r"\bpu t\b", "put"),
    (r"\bf aileth\b", "faileth"),
    (r"\btoda y\b", "today"),
    (r"\bma y\b", "may"),
    (r"\bbefor e\b", "before"),
    (r"\bmeetin g\b", "meeting"),
    (r"\bvoic e\b", "voice"),
    (r"\bligh t\b", "light"),
    (r"\bu nstable\b", "unstable"),
    (r"\bafte r\b", "after"),
    (r"\bever y\b", "every"),
    (r"\bgaves t\b", "gavest"),
    (r"\bseventee n\b", "seventeen"),
    (r"\bstandin g\b", "standing"),
    (r"\bprinc e\b", "prince"),
    (r"\bdestructio n\b", "destruction"),
    (r"\bassociatio n\b", "association"),
    (r"\bbesto w\b", "bestow"),
    (r"\bglorifyin g\b", "glorifying"),
    (r"\bpeerin g\b", "peering"),
    (r"\bhi m\b", "him"),
    (r"\bseparat e\b", "separate"),
    (r"\bbrough t\b", "brought"),
    (r"\bagains t\b", "against"),
    (r"\bburne d\b", "burned"),
    (r"\bpermissio n\b", "permission"),
    (r"\bsai d\b", "said"),
    (r"\bfollowin g\b", "following"),
    (r"\bmus t\b", "must"),
    (r"\bwishin g\b", "wishing"),
    (r"\bwis h\b", "wish"),
    (r"\bwil l\b", "will"),
    (r"\bproffere d\b", "proffered"),
    (r"\bwors t\b", "worst"),
    (r"\btim e\b", "time"),
]

# Known Scripture reference typesetting slips in the original print:
# (pattern, quote_context_regex, replacement_note)
SCRIPTURE_SLIP_RULES = [
    (
        re.compile(r"\bEx\.?\s*3:26\b"),
        re.compile(r"Let us make man in our image", re.IGNORECASE),
        "Gen. 1:26",
    ),
]

# Abbreviations that legitimately end with a period before a lowercase word
ABBREVIATIONS = {
    "e.g", "i.e", "etc", "viz", "cf", "no", "v", "vv", "vs", "ff", "ch", "p", "pp",
    "st", "mr", "mrs", "dr", "rev", "prof", "vol", "jan", "feb", "mar",
    "apr", "aug", "sept", "oct", "nov", "dec", "a.d", "b.c", "gr", "gk", "heb",
    "lit", "fig", "marg", "sc",
    "r.v", "a.v", "gen", "ex", "exod", "lev", "num", "deut", "josh", "judg",
    "sam", "kgs", "chron", "neh", "est", "ps", "prov", "eccl", "isa", "jer",
    "lam", "ezek", "dan", "hos", "mic", "hab", "zeph", "hag", "zech", "mal",
    "matt", "mk", "lk", "jn", "rom", "cor", "gal", "eph", "phil", "col",
    "thess", "tim", "tit", "philem", "heb", "jas", "pet", "rev",
}

FRONT_MATTER_TITLES = {
    "FORTY YEARS AGO.",
    "FORTY YEARS AGO",
    "TO MYSELF.",
    "TO MYSELF",
    "EDITORIAL.",
    "EDITORIAL",
    "LATE NEWS.",
    "LATE NEWS",
    "CALLED HOME.",
    "CALLED HOME",
    "INDEX.",
    "INDEX",
    "CONTENTS.",
    "CONTENTS",
}

EXCLUDED_TITLE_RE = re.compile(
    r"^(?:editorial\b|editorial\s+note|editor['\u2019]?s?\s+note|notes\s+by\s+the\s+editor|"
    r"from\s+the\s+editor(?:s['\u2019]?\s*desk)?\b|to\s+our\s+readers\b|poe(?:m|ms|try)\b|"
    r"errata\b|late news\b|to myself\b|called home\b|"
    r"lines written on the death of\b|if the friend who wrote us\b)",
    re.IGNORECASE,
)


def is_excluded_article(art: Article) -> Optional[str]:
    """Return exclusion reason if article is an editorial, front matter, or standalone poem."""
    t_low = art.title.lower()
    g_low = (art.group or "").lower()
    if "voices from the past" in t_low or "voices from the past" in g_low:
        return "Reprint (Voices from the Past)"
    if re.search(r"editorial|editor['\u2019]?s?\s*note|notes\s+by\s+the\s+editor|from\s+the\s+editor|to\s+our\s+readers", t_low):
        return "Editorial"
    if re.search(r"\bpoe(?:m|ms|try)\b", t_low) or t_low.strip(".") in {"a lamentation", "daydawn"}:
        return "Standalone Poetry"
    if art.raw_title.upper() in FRONT_MATTER_TITLES or EXCLUDED_TITLE_RE.search(art.title):
        return "Front Matter / Notice"
    # Standalone poetry: only verse blocks and no prose paragraphs, or hymn tune header
    first_p = str(art.paragraphs[0][1]) if art.paragraphs else ""
    if re.match(r"^\(?Tune[,\s]", first_p, re.IGNORECASE):
        return "Standalone Poetry"
    has_verse = any(k == "verse" for k, _ in art.paragraphs)
    prose_words = sum(len(str(c).split()) for k, c in art.paragraphs if k == "p")
    if not any(k in ("p", "verse") for k, _ in art.paragraphs):
        return "Empty / Stray Fragment"
    if has_verse and prose_words < 40:
        return "Standalone Poetry"
    return None

# Recurring section/article titles that always start a new article even if the previous article was unsigned
KNOWN_SECTION_HEADERS = {
    "PAGES FOR YOUNG BELIEVERS",
    "JOTTINGS",
    "EXTRACTS",
    "EXTRACT",
    "DEPARTMENT OF QUESTION AND ANSWER",
    "QUESTIONS AND ANSWERS",
    "WORDS OF COMFORT",
    "GLEANINGS NEW AND OLD",
    "APPENDIX",
    "SKETCHES OF ANCIENT HISTORY",
    "CONFERENCE NOTES",
    "THE HISTORY OF THE FELLOWSHIP",
    "COMMENT BY TORCHLIGHT",
    "CORRESPONDENCE DEPARTMENT",
}


def extract_toc_map(pages: list[PageData]) -> dict[int, str]:
    """Extract dotted Table of Contents entries like 'Three Marys: Mary of Bethany ...... 13' -> {13: ...}."""
    toc: dict[int, str] = {}
    for p in pages:
        for ln in p.lines:
            m = re.match(r'^["\']?(.{4,80}?)["\']?\s*\.{4,}\s*(\d{1,3})\s*$', ln.strip())
            if m:
                raw_t = m.group(1).strip().rstrip(".").strip()
                pg = int(m.group(2))
                if pg not in toc:
                    toc[pg] = raw_t
    return toc


def is_known_section_header(line: str) -> bool:
    s = re.sub(r"\s+", " ", line.strip().rstrip(".:")).upper()
    s_no_num = re.sub(r"^(?:I|V)[.,]\s*[—\-–]?\s*", "", s)
    if s in KNOWN_SECTION_HEADERS or s_no_num in KNOWN_SECTION_HEADERS:
        return True
    if re.match(r"^SECTION\s+(?:\d{1,2}|I)\b.*\bACTS\b", s):
        return True
    return False
# Known series titles (or prefixes) that span multiple issues/parts
KNOWN_SERIES = {
    "GOD'S WAYS WITH MEN": ("God's Ways with Men", "God's Ways with Men"),
    "PRINCIPAL FEATURES OF THE CHRISTIAN FAITH": (
        "Principal Features of the Christian Faith",
        "Principal Features of the Christian Faith",
    ),
    "TOPICS OF TO-DAY": ("Topics of To-day", "Topics of To-day"),
}


@dataclass
class PageData:
    pdf_page: int
    issue_page: Optional[int]
    month: Optional[int]
    raw_text: str
    lines: list[str]
    excluded_reason: Optional[str] = None


@dataclass
class Article:
    title: str
    raw_title: str
    author: str
    group: str
    year: int
    volume: int
    month: int
    start_page: int
    end_page: int
    part_num: Optional[int] = None
    title_source: str = "printed"  # "printed", "toc", or "inferred"
    subheadings: list[str] = field(default_factory=list)
    paragraphs: list[tuple[str, str]] = field(default_factory=list)  # ("h2"|"p"|"verse", text)
    anomalies: list[str] = field(default_factory=list)

    @property
    def display_title(self) -> str:
        if self.part_num is not None:
            return f"{self.title} - Part {self.part_num}"
        return self.title

    @property
    def slug(self) -> str:
        s = self.display_title.lower()
        s = s.replace("'", "").replace("\u2019", "")
        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
        return s

    @property
    def filename(self) -> str:
        return f"{self.year}-{self.month:02d}-{self.slug}.html"

    @property
    def article_id(self) -> str:
        return f"{self.year}-{self.month:02d}-{self.slug}"


def roman_to_int(s: str) -> Optional[int]:
    s = s.strip().upper()
    if not s or any(c not in ROMAN_MAP for c in s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        val = ROMAN_MAP[ch]
        total += -val if val < prev else val
        prev = val
    return total


def detect_volume_year(pdf_path: Path, reader: PdfReader) -> tuple[str, int]:
    """Detect volume (including '20b' or '122-123') and start year from filename or title page."""
    # Match e.g. "VOL 20b 1909", "VOL 122-123 2015-2016", "VOL 1 1888-89", "VOL 37 1930"
    m = re.search(r"VOL(?:UME)?\s+(\d+[a-z]?(?:-\d+)?)\s+(\d{4})(?:-(\d{2,4}))?", pdf_path.stem, re.IGNORECASE)
    if m:
        return m.group(1), int(m.group(2))

    # Fallback: read first 2 pages
    text = "\n".join((reader.pages[i].extract_text() or "") for i in range(min(2, len(reader.pages))))
    vol: Optional[str] = None
    year: Optional[int] = None
    vm = re.search(r"VOLUME\s+([IVXLC]+)\s*(?:\((\d+[a-z]?)\))?", text, re.IGNORECASE)
    if vm:
        if vm.group(2):
            vol = vm.group(2)
        else:
            rv = roman_to_int(vm.group(1))
            vol = str(rv) if rv is not None else None
    ym = re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", text)
    if ym:
        year = int(ym.group(1))
    if vol is None or year is None:
        raise ValueError(f"Could not detect volume and year for {pdf_path.name}")
    return vol, year


def load_metadata_overrides(override_path: Path = Path("metadata_overrides.json")) -> dict[str, dict]:
    """Load manual metadata overrides keyed by article_id or filename."""
    if not override_path.exists():
        return {}
    data = json.loads(override_path.read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_") and isinstance(v, dict)}


def normalize_author(raw_sig: str) -> str:
    """Convert uppercase signature like 'GEO. E. STOCKWELL.' or '(C. M. LUXMOORE.)' to 'Stockwell, Geo. E.'."""
    sig = raw_sig.strip().strip("()").strip().rstrip(".").strip()
    # Strip leading city for 1969-1971 bottom signatures like 'Toronto R. Armstrong'
    m_city = re.fullmatch(r"([A-Z][a-zA-Z'-]+)\s+((?:[A-Z]\.\s*){1,2}[A-Z][a-zA-Z'-]{2,20})", sig)
    if m_city and m_city.group(1).lower() in BYLINE_LOCATIONS:
        sig = m_city.group(2).strip()
    sig = re.sub(r"\.([A-Za-z])", r". \1", sig)
    upper = re.sub(r"\s+", " ", sig.upper())
    if upper in {"ED", "EDS", "EDITOR", "EDITORS", "THE EDITORS"}:
        return "The Editors"
    if upper in {"EDWIN M ATTHEW", "EDWIN MATTHEW"}:
        return "Matthew, Edwin"
    if "LUXMOOBE" in upper:
        upper = upper.replace("LUXMOOBE", "LUXMOORE")
    if "SAVIGAB" in upper:
        upper = upper.replace("SAVIGAB", "SAVIGAR")
    if upper in KNOWN_AUTHORS:
        return KNOWN_AUTHORS[upper]
    # Generic fallback: Title Case and move last token to front
    parts = [p.capitalize() if len(p) > 2 or not p.endswith(".") else p.upper() for p in sig.split()]
    if len(parts) >= 2:
        last = parts[-1].rstrip(",")
        first = " ".join(parts[:-1])
        return f"{last}, {first}"
    return sig.title()


def title_case_heading(s: str) -> str:
    """Convert ALL-CAPS heading to clean Title Case, preserving leading quotes."""
    small = {"of", "the", "and", "in", "to", "for", "with", "on", "at", "by", "from", "a", "an", "as"}
    s = s.strip().rstrip(".")
    # Remove stray spaces just inside quotes: '" THE TRUE' -> '"THE TRUE'
    s = re.sub(r'(["\'\u201c\u2018])\s+', r"\1", s)
    s = re.sub(r'\s+(["\'\u201d\u2019])', r"\1", s)
    # Strip leading part number like "(2)." or Roman prefix on History of the Fellowship
    s = re.sub(r"^\(\d+\)\.?\s*", "", s)
    s = re.sub(r"^(?:I|V)[.,]\s*[—\-–]?\s*(?=THE HISTORY OF THE FELLOWSHIP\b)", "", s, flags=re.IGNORECASE)
    words = s.split()
    out = []
    for i, w in enumerate(words):
        lead_q = ""
        core = w
        if core and core[0] in ('"', "'", "\u201c", "\u2018"):
            lead_q = core[0]
            core = core[1:]
        lw = core.lower()
        if lw == "oe":
            lw = "of"
        elif lw == "feom":
            lw = "from"
        elif lw == "mieiam":
            lw = "miriam"
        elif lw == "op":
            lw = "of"
        elif lw == "jehus":
            lw = "jesus"
        elif lw == "woed":
            lw = "word"
        elif lw == "fov":
            lw = "for"
        elif lw == "hjouna":
            lw = "young"
        elif lw == "believera":
            lw = "believers"
        elif lw == "1s":
            lw = "is"
        elif lw == "gon’s" or lw == "gon's":
            lw = "god's"
        elif lw == "mung":
            lw = "young"
        elif lw == "nohce":
            lw = "notice"
        elif lw == "nohces":
            lw = "notices"
        if i > 0 and i < len(words) - 1 and lw in small and not lead_q:
            out.append(lead_q + lw)
        else:
            if "'" in lw:
                base, rest = lw.split("'", 1)
                out.append(lead_q + base.capitalize() + "'" + rest)
            else:
                out.append(lead_q + lw.capitalize())
    res = " ".join(out)
    res = res.replace("History Or the Fellowship", "History of the Fellowship")
    res = re.sub(r"\.\s*\d{1,3}$", "", res)
    res = re.sub(r"([A-Za-z\"'\u201d?!])\d{1,3}$", r"\1", res)
    res = res.rstrip(" :,")
    if res.count('"') == 1 and res.endswith('"'):
        res = res[:-1].rstrip(".")
    if res.count("'") == 1 and res.endswith("'"):
        res = res[:-1].rstrip(".")
    return res


def is_all_caps_heading(line: str) -> bool:
    """Check if a line is an ALL-CAPS heading or subheading (not an author or mid-sentence shout)."""
    s = line.strip()
    if not s or len(s) < 3 or len(s) > 85:
        return False
    # Must contain at least 3 uppercase letters and no lowercase letters
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 3:
        return False
    if any(c.islower() for c in letters):
        return False
    # Exclude Roman numerals or page markers
    if re.fullmatch(r"[IVXLC\d\.\-\(\)\s]+", s):
        return False
    return True


def is_author_signature(line: str) -> bool:
    """Detect author signature lines (ALL-CAPS, mixed-case, or parenthesized like '(C. M. LUXMOORE.)')."""
    s = line.strip()
    if s.startswith("(") and s.endswith(")"):
        s = s[1:-1].strip()
    if not s or len(s) > 45:
        return False
    _non_name_tokens = {"GOD", "LORD", "THE", "AND", "FOR", "HIS", "OUR", "BUT", "NOT", "LET", "ALL", "MAN", "ONE", "NOW", "YES"}
    if any(tok.rstrip(".,") in _non_name_tokens for tok in s.upper().split()):
        return False
    if s.upper().rstrip(".,") in {"ED", "EDS", "EDITORS", "THE EDITORS"}:
        return True
    _non_name_tokens = {"GOD", "LORD", "THE", "AND", "FOR", "HIS", "OUR", "BUT", "NOT", "LET", "ALL", "MAN", "ONE", "NOW", "YES"}
    if any(tok.rstrip(".,") in _non_name_tokens for tok in s.upper().split()):
        return False
    if s.upper().rstrip(".,") in {
        "R.V", "A.V", "O.T", "N.T", "LXX", "R. V", "A. V", "O. T", "N. T",
        "V. NOTICES", "NOTICES",
        "JOHN BUNYAN", "JOHN WESLEY", "C. WHITFIELD", "GEORGE WHITFIELD", "G. WHITFIELD",
    }:
        return False
    # 1969-1971 bottom signature format: 'Toronto R. Armstrong'
    m_city = re.fullmatch(r"([A-Z][a-zA-Z'-]+)\s+((?:[A-Z]\.\s*){1,2}[A-Z][a-zA-Z'-]{2,20})", s)
    if m_city and m_city.group(1).lower() in BYLINE_LOCATIONS:
        return True
    # Mixed-case initials + surname: e.g. 'W. Laing.', 'J. A. Boswell.', 'Geo. E. Stockwell.'
    if re.fullmatch(r"(?:[A-Z][a-z]{0,3}\.\s*){1,3}[A-Z][a-zA-Z'-]{2,}\.?", s):
        return True
    # Mixed-case KNOWN_FIRST_NAME + Surname: e.g. 'John Brown.'
    mc_parts = s.rstrip(".").split()
    if (
        len(mc_parts) in (2, 3)
        and mc_parts[0].upper() in KNOWN_FIRST_NAMES
        and all(p[0].isupper() and p.replace("-", "").replace("'", "").isalpha() for p in mc_parts)
        and s.endswith(".")
    ):
        return True
    if not is_all_caps_heading(s) and not re.fullmatch(r"[A-Z]\.\s*[A-Z]\.?", s):
        return False
    # Pattern: initials + surname, or initials only (J.M.), or KNOWN_FIRST_NAME + SURNAME
    # Reject Roman-numeral section headings like 'VI. AHAZIAH.' or 'IX. UZZIAH.'
    if re.match(r"^(?:I|II|III|IV|V|VI|VII|VIII|IX|X|XI|XII)\.\s+", s, re.IGNORECASE):
        return False
    if re.fullmatch(r"(?:[A-Z]{1,4}\.\s*){1,3}[A-Z]{2,}(?:-[A-Z]{2,})?\.?", s):
        return True
    if re.fullmatch(r"(?:[A-Z]\.\s*){2,3}", s):
        return True
    parts = s.rstrip(".").split()
    if (
        len(parts) in (2, 3, 4)
        and parts[0] in KNOWN_FIRST_NAMES
        and all(p.rstrip(".").isalpha() for p in parts[1:-1])
        and parts[-1].replace("-", "").isalpha()
    ):
        return True
    norm_no_dots = re.sub(r"[.\s]+", " ", s.upper().rstrip("."))
    if norm_no_dots in {re.sub(r"[.\s]+", " ", k) for k in KNOWN_AUTHORS}:
        return True
    return False


BYLINE_LOCATIONS = {
    "england", "scotland", "wales", "ireland", "northern ireland", "uk",
    "canada", "usa", "australia", "new zealand", "india", "nigeria", "ghana",
    "ontario", "alberta", "manitoba", "british columbia", "saskatchewan",
    "toronto", "london", "glasgow", "belfast", "liverpool", "leicester",
    "birmingham", "manchester", "edinburgh", "cardiff", "stoke-on-trent",
    "north york", "hamilton", "vancouver", "sydney", "melbourne",
}


def parse_byline_author(line: str) -> Optional[str]:
    """Detect 1980s-2020s top/bottom bylines:
    - 'By Geoffrey Hydon, North York, Ontario, Canada'
    - 'Phil Capewell, Stoke-on-Trent, England' (2002+)
    - 'Toronto R. Armstrong' (1969-1971)
    """
    s = line.strip()
    m = re.match(r"^[Bb]y\s+([A-Z][A-Za-z.'-]+(?:\s+[A-Z][A-Za-z.'-]+){1,3})(?:,.*)?$", s)
    if m:
        name = m.group(1).strip().rstrip(".")
        first_word = name.split()[0].lower()
        if first_word in {"the", "this", "that", "faith", "grace", "god", "his", "all", "what", "which", "whom"}:
            return None
        if len(name.split()) < 2 or len(name.split()) > 4:
            return None
        return normalize_author(name)

    # 2002+ format: 'Phil Capewell, Stoke-on-Trent, England'
    m2 = re.fullmatch(r"([A-Z][a-z]{1,18}\s+(?:[A-Z]\.\s*)?[A-Z][a-zA-Z'-]{2,20}),\s*([A-Za-z\s,'-]{3,50})", s)
    if m2:
        name, loc = m2.group(1).strip(), m2.group(2).strip().lower()
        if any(re.search(rf"\b{re.escape(c)}\b", loc) for c in BYLINE_LOCATIONS):
            return normalize_author(name)

    return None


def is_invalid_title(line: str) -> bool:
    """Return True for bare page numbers, running headers, Roman numerals, Scripture footnotes, or number-heavy fragments."""
    s = line.strip()
    if not s:
        return True
    if re.fullmatch(r"[_*\-=~\s.]{3,}", s):
        return True
    if re.match(r"^\(?see\s+more\s+at\s+page\s+\d+\)?", s, re.IGNORECASE):
        return True
    if re.match(r"^\(.*\bto\s+appear\b", s, re.IGNORECASE):
        return True
    if re.match(r"^Articles\s+for\s+[\"'\u201c]?(?:Needed\s+Truth|Wholesome\s+Words)", s, re.IGNORECASE):
        return True
    if re.match(r"^Extracted\s+from\s+Needed\s+Truth\b", s, re.IGNORECASE):
        return True
    # Bare numbers & short page markers: '12', '120', 'Page 186', or OCR'd '8i', '3ls', or '2015-120', '2017/18 - 1'
    if re.fullmatch(r"(?:page\s*)?\d{1,4}\.?", s, re.IGNORECASE):
        return True
    if re.fullmatch(r"(?:18|19|20)\d{2}(?:[/\-]\d{1,4})?\s*[-–—]\s*\d{1,3}\.?", s):
        return True
    if re.match(r"^\d{1,3}:\d{1,3}(?:[-–,]\d{1,3})?\s*\(\d{1,3}\)", s):
        return True
    if re.fullmatch(r"\d{1,3}[a-z]{1,2}\.?", s):
        return True
    if re.match(r"^\(?to\s+[bh]e\s+continu", s, re.IGNORECASE):
        return True
    if re.match(r"^\(?continued\s+on\s+(?:pg|page|p)\.?\s*\d+", s, re.IGNORECASE):
        return True
    # Bare Roman numerals (e.g. 'XV.', 'XVIII.')
    if re.fullmatch(r"[IVXLC]{1,6}\.?", s, re.IGNORECASE):
        return True
    # Running headers: 'NEEDED TRUTH.', 'Vol. XV. January, 1903', 'Needed Truth 1903, Page 168', '2 Wholesome Words'
    if s.upper().rstrip(".") in {"NEEDED TRUTH", "WHOLESOME WORDS"}:
        return True
    if re.fullmatch(r"\d{1,3}\s+WHOLESOME\s+WORDS\.?", s, re.IGNORECASE):
        return True
    if re.fullmatch(r"Vol(?:ume)?\.?\s*[IVXLC\d]+\.?(?:[:.,\s]+[A-Za-z]+\.?,?\s*\d{0,2},?\s*\d{4})?\.?", s, re.IGNORECASE):
        return True
    if re.search(r"Needed\s+Truth\s+\d{4},?\s*Page\s+\d+", s, re.IGNORECASE):
        return True
    # Number-heavy OCR fragments: '460 Jared 162'
    if re.fullmatch(r"\d{1,4}\s+[A-Za-z]+\s+\d{1,4}\.?", s):
        return True
    # Footnote lines starting with '1 That is...', '1. Neh.7:3', '1 LXX.:...', '* N.B.—...', '31"the Field...', or 'See also Vol. II...'
    if re.match(r"^\*\s*N\.?B\.?\b", s, re.IGNORECASE):
        return True
    if re.match(r"^\d{1,3}\)\s+", s) and len(s) < 120:
        return True
    if re.match(r"^\(?Bible\s+quot(?:es|ations)\b", s, re.IGNORECASE):
        return True
    if re.match(r"^\d{1,3}\s+\d+\s+[A-Za-z]", s) and len(s) < 120:
        return True
    if re.match(r"^\d{1,3}[a-z]+\.?\s*\d+[:.]\d+", s, re.IGNORECASE) and len(s) < 120:
        return True
    if re.match(r"^\d{1,3}\.?\s+(?:[A-Za-z'\u0370-\u03ff]+[:.,]|See\s|LXX\b)", s) and len(s) < 120:
        return True
    if re.match(r"^\d{1,3}\s+[a-z\u0370-\u03ff]", s) and len(s) < 120:
        return True
    if re.match(r"^\d{1,3}\.?\s+[A-Z][a-z]+", s) and len(s) < 90:
        return True
    if re.match(r"^\d{1,3}\s*[\"'\u201c\u2018]", s):
        return True
    if re.match(r"^See\s+(?:also\s+)?(?:Needed\s+Truth|Vol\.?\s*|[A-Z][a-z]+\.?\s*\d+[:.]\d+)", s, re.IGNORECASE):
        return True
    # Footnote / Scripture-only lines
    if is_footnote_or_scripture_line(s):
        return True
    return False


def normalize_series_name(name: str) -> str:
    """Normalize series/group name to prevent punctuation variants like 'My Cup. -' or '\"Remnant Times,\"'."""
    s = re.sub(r"\s+", " ", name.strip())
    s = re.sub(r"[\s\-–—:,]+$", "", s)
    s = re.sub(r'([,\.;:])(["\u201d])$', r"\2", s)
    if not s.endswith(('"', "\u201d")):
        s = s.rstrip(".")
    # Strip unmatched trailing quote (e.g. 'The Churches of God."')
    if s.count('"') == 1 and s.endswith('"'):
        s = s[:-1].rstrip(".")
    return s.strip()


def is_running_header(line: str, year: int) -> Optional[int]:
    """Match running page headers across all eras, returning the issue page number."""
    s = line.strip()
    # 1930 - 1, 1891/2 - 1, 1891-92 - 1
    m = re.fullmatch(rf"{year}(?:[/\-]\d{{1,4}})?\s*[-–—]\s*(\d{{1,3}})", s)
    if m:
        return int(m.group(1))
    # Needed Truth 1902 page 1  or  Needed Truth 1894, page 120
    m = re.fullmatch(rf"Needed\s+Truth\s+{year},?\s+page\s+(\d{{1,3}})", s, re.IGNORECASE)
    if m:
        return int(m.group(1))
    # 2 NEEDED TRUTH. / 2 NEEDEDTRUTH. / 6o NEEDEDTRUTH. / 64 HEEDEDTRUTH. / 2 WHOLESOME WORDS.
    m = re.fullmatch(r"(\d{1,3}|[1-9]\d?[oO])\s*(?:[NH]EEDED\s*TRUTH|WHOLESOME\s*WORDS)\.?", s, re.IGNORECASE)
    if m:
        return int(m.group(1).replace("o", "0").replace("O", "0"))
    m = re.fullmatch(r"(?:[NH]EEDED\s*TRUTH|WHOLESOME\s*WORDS)\.?\s*(\d{1,3}|[1-9]\d?[oO])", s, re.IGNORECASE)
    if m:
        return int(m.group(1).replace("o", "0").replace("O", "0"))
    # Running title + page number on odd pages (e.g. 'THE WAY WHICH THEY CALL A SECT. 3')
    m = re.fullmatch(r"[A-Z0-9\s\"',.:;?!\-—()]{5,70}?(?:\s+|\.)(\d{1,3})", s)
    if m and s[: m.start(1)].strip().isupper() and 1 <= int(m.group(1)) <= 400:
        return int(m.group(1))
    # Bare page number at top of page (e.g. '12' in 1912 VOL 20b)
    if re.fullmatch(r"\d{1,3}", s):
        return int(s)
    return None


def looks_like_poetry_block(lines: list[str]) -> bool:
    """Heuristic to detect standalone poetry at the end of an issue."""
    if len(lines) < 4:
        return False
    short_cap_lines = sum(1 for l in lines if 10 <= len(l.strip()) <= 52 and l.strip()[0].isupper())
    return short_cap_lines >= max(4, int(len(lines) * 0.75))


def clean_ocr_text(text: str, anomalies: list[str]) -> str:
    """Apply OCR cleanup rules and record flagged anomalies."""
    # 1. Homoglyphs
    orig = text
    text = text.translate(HOMOGLYPH_MAP)
    if text != orig:
        anomalies.append("Normalized Greek/Cyrillic homoglyph characters")

    # 2. Collapse stray multiple spaces
    text = re.sub(r"[ \t]{2,}", " ", text)

    # 3. Fix known intra-word OCR splits
    for pat, repl in OCR_SPACE_FIXES:
        text = re.sub(pat, repl, text)

    # 4. Remove stray spaces inside matching quotation marks without eating outer spaces
    text = re.sub(r'"([^"]*)"', lambda m: f'"{m.group(1).strip()}"', text)
    text = re.sub(r"'\s+([^']+?)\s+'", r"'\1'", text)

    # 5. Stray space before punctuation
    text = re.sub(r"\s+([,;:\?\!])", r"\1", text)

    # 6. Obvious punctuation/OCR errors
    if re.search(r"A\.D:\s*\d+", text):
        text = re.sub(r"A\.D:\s*(\d+)", r"A.D. \1", text)
        anomalies.append("Fixed OCR punctuation: A.D: -> A.D.")
    if re.search(r"B\.C:\s*\d+", text):
        text = re.sub(r"B\.C:\s*(\d+)", r"B.C. \1", text)
        anomalies.append("Fixed OCR punctuation: B.C: -> B.C.")
    if '"?' in text:
        text = text.replace('"?', "?")
        anomalies.append('Fixed stray quote before question mark ("? -> ?)')
    if "'?" in text:
        text = text.replace("'?", "?")
        anomalies.append("Fixed stray apostrophe before question mark ('? -> ?)")

    # Broken Scripture colons (e.g., 1 Jn 4:2:3 -> 1 Jn 4:2,3, Matt.13:21:25 -> Matt. 13:21-25)
    if re.search(r"\b1\s*Jn\.?\s*4:2:3\b", text):
        text = re.sub(r"\b1\s*Jn\.?\s*4:2:3\b", "1 Jn 4:2,3", text)
        anomalies.append("Fixed broken Scripture colon: 1 Jn 4:2:3 -> 1 Jn 4:2,3")
    if re.search(r"\bMatt\.?\s*13:21:25\b", text):
        text = re.sub(r"\bMatt\.?\s*13:21:25\b", "Matt. 13:21-25", text)
        anomalies.append("Fixed broken Scripture colon: Matt.13:21:25 -> Matt. 13:21-25")
    if re.search(r"\bRev\.?\s*11:15:12:10\b", text):
        text = re.sub(r"\bRev\.?\s*11:15:12:10\b", "Rev. 11:15; 12:10", text)
        anomalies.append("Fixed broken Scripture colon: Rev.11:15:12:10 -> Rev. 11:15; 12:10")
    if re.search(r"\bJude\s*1:1:14,15\b", text):
        text = re.sub(r"\bJude\s*1:1:14,15\b", "Jude 1:14,15", text)
        anomalies.append("Fixed broken Scripture colon: Jude 1:1:14,15 -> Jude 1:14,15")
    if re.search(r"\bDeut\.?\s*12:18:14\b", text):
        text = re.sub(r"\bDeut\.?\s*12:18:14\b", "Deut. 12:18; 14", text)
        anomalies.append("Fixed broken Scripture colon: Deut.12:18:14 -> Deut. 12:18; 14")
    if re.search(r"\b1\s*Cor\.?\s*1:1:17\b", text):
        text = re.sub(r"\b1\s*Cor\.?\s*1:1:17\b", "1 Cor. 1:17", text)
        anomalies.append("Fixed broken Scripture colon: 1 Cor.1:1:17 -> 1 Cor. 1:17")
    if re.search(r"\bDan\.?\s*7:18:21\b", text):
        text = re.sub(r"\bDan\.?\s*7:18:21\b", "Dan. 7:18, 21", text)
        anomalies.append("Fixed broken Scripture colon: Dan.7:18:21 -> Dan. 7:18, 21")
    if re.search(r"\bMatt\.?\s*17:5:8\b", text):
        text = re.sub(r"\bMatt\.?\s*17:5:8\b", "Matt. 17:5, 8", text)
        anomalies.append("Fixed broken Scripture colon: Matt.17:5:8 -> Matt. 17:5, 8")
    if re.search(r"\bMatt\.?\s*1:21:23\b", text):
        text = re.sub(r"\bMatt\.?\s*1:21:23\b", "Matt. 1:21-23", text)
        anomalies.append("Fixed broken Scripture colon: Matt.1:21:23 -> Matt. 1:21-23")
    if re.search(r"\b1\s*Cor\.?\s*5:11:6:9,10\b", text):
        text = re.sub(r"\b1\s*Cor\.?\s*5:11:6:9,10\b", "1 Cor. 5:11; 6:9,10", text)
        anomalies.append("Fixed broken Scripture colon: 1 Cor.5:11:6:9,10 -> 1 Cor. 5:11; 6:9,10")

    def _fix_consecutive_colon(m: re.Match) -> str:
        ch, v1, v2 = m.group(1), int(m.group(2)), int(m.group(3))
        if v2 == v1 + 1:
            anomalies.append(f"Fixed broken Scripture colon: {m.group(0)} -> {ch}:{v1},{v2}")
            return f"{ch}:{v1},{v2}"
        return m.group(0)

    text = re.sub(r"\b(\d{1,3}):(\d{1,3}):(\d{1,3})\b", _fix_consecutive_colon, text)

    # Stray inline hyphens inside words/phrases
    inline_hyphen_fixes = [
        (r"\blawless-ness\b", "lawlessness"),
        (r"\brep-resentative\b", "representative"),
        (r"\bknow-that\b", "know that"),
        (r"\bmay-do\b", "may do"),
    ]
    for pat, repl in inline_hyphen_fixes:
        if re.search(pat, text, re.IGNORECASE):
            text = re.sub(pat, repl, text)
            anomalies.append(f"Fixed stray hyphen: -> '{repl}'")

    # Specific OCR phrase/punctuation fixes
    phrase_fixes = [
        ("shall he upon", "shall be upon"),
        ("doing—i AM", "doing—I AM"),
        ('"Hear. O Israel', '"Hear, O Israel'),
        ("admirable and, adorable", "admirable and adorable"),
        ("the great, adversary", "the great adversary"),
        ("1. Theological: 2. Moral;", "1. Theological; 2. Moral;"),
    ]
    for bad, good in phrase_fixes:
        if bad in text:
            text = text.replace(bad, good)
            anomalies.append(f"Fixed OCR text: '{bad}' -> '{good}'")

    # Period-instead-of-comma mid-sentence (e.g., "men. we wish")
    def _fix_mid_period(m: re.Match) -> str:
        prev_word = m.group(1)
        next_word = m.group(2)
        if prev_word.lower() in ABBREVIATIONS or len(prev_word) == 1:
            return m.group(0)
        anomalies.append(f"Fixed mid-sentence period -> comma: '{prev_word}. {next_word}'")
        return f"{prev_word}, {next_word}"

    text = re.sub(r"\b([A-Za-z]+)\.\s+([a-z]{2,})\b", _fix_mid_period, text)

    # 7. Flag Scripture reference typesetting slips (preserve original + [sic; ...])
    for ref_pat, ctx_pat, correction in SCRIPTURE_SLIP_RULES:
        if ref_pat.search(text) and ctx_pat.search(text):
            def _flag_ref(m: re.Match) -> str:
                anomalies.append(f"Flagged Scripture reference slip: {m.group(0)} [sic; {correction}]")
                return f"{m.group(0)} [sic; {correction}]"
            text = ref_pat.sub(_flag_ref, text)

    # Final punctuation spacing pass
    text = re.sub(r"\s+([,;:\?\!])", r"\1", text)
    text = re.sub(r'([\.!\?]")([A-Za-z])', r'\1 \2', text)

    return text.strip()


def rejoin_hyphenated_lines(lines: list[str]) -> list[str]:
    """Rejoin soft line-break hyphens across consecutive lines."""
    if not lines:
        return []
    out: list[str] = []
    i = 0
    while i < len(lines):
        cur = lines[i].rstrip()
        while cur.endswith("-") and i + 1 < len(lines):
            nxt = lines[i + 1].lstrip()
            if not nxt or not nxt[0].islower():
                break
            m_left = re.search(r"([A-Za-z]+)-$", cur)
            m_right = re.match(r"^([A-Za-z]+)(.*)", nxt)
            if not m_left or not m_right:
                break
            left_word = m_left.group(1).lower()
            right_word, rest = m_right.group(1), m_right.group(2)
            # Keep hyphen if it's a known compound prefix, otherwise rejoin
            if left_word in COMPOUND_HYPHEN_PREFIXES:
                cur = cur + right_word + rest
            else:
                cur = cur[:-1] + right_word + rest
            i += 1
        out.append(cur)
        i += 1
    return out


def extract_pages(reader: PdfReader, year: int) -> tuple[list[PageData], list[str]]:
    """Extract all pages, strip running headers, and classify front/back matter."""
    raw_pages: list[PageData] = []
    excluded: list[str] = []

    for idx, page in enumerate(reader.pages):
        pdf_num = idx + 1
        raw = (page.extract_text() or "").translate(HOMOGLYPH_MAP)
        raw = re.sub(r"[\u05f3\u05f4]+", "", raw)
        raw_lines = [re.sub(r"\s+", " ", l).strip() for l in raw.splitlines() if l.strip()]

        # Strip 'Needed Truth YYYY, page N' if it appears anywhere on the page (e.g. footer in 1894)
        cleaned_page_lines: list[str] = []
        footer_pg: Optional[int] = None
        for ln in raw_lines:
            m_nt = re.fullmatch(rf"Needed\s+Truth\s+{year},?\s+page\s+(\d{{1,3}})", ln, re.IGNORECASE)
            if m_nt:
                footer_pg = int(m_nt.group(1))
                continue
            cleaned_page_lines.append(ln)
        raw_lines = cleaned_page_lines

        issue_page: Optional[int] = None
        if raw_lines:
            maybe_pg = is_running_header(raw_lines[0], year)
            if maybe_pg is not None:
                issue_page = maybe_pg
                raw_lines = raw_lines[1:]
                # Strip standalone 'NEEDED TRUTH.' running header if present right under page number
                if raw_lines and raw_lines[0].upper().rstrip(".") == "NEEDED TRUTH" and len(raw_lines) > 2:
                    if not raw_lines[1].upper().startswith("A MAGAZINE"):
                        raw_lines = raw_lines[1:]
        if issue_page is None and len(raw_lines) >= 3 and raw_lines[0].isupper() and re.fullmatch(r"\d{1,3}", raw_lines[1]) and raw_lines[2][0].islower():
            issue_page = int(raw_lines[1])
            raw_lines = raw_lines[2:]
        if issue_page is None and footer_pg is not None:
            issue_page = footer_pg
        if issue_page is None and len(raw_lines) >= 3 and re.fullmatch(r"\d{1,3}", raw_lines[-1]):
            pg_bot = int(raw_lines[-1])
            if 1 <= pg_bot <= 400:
                issue_page = pg_bot
                raw_lines = raw_lines[:-1]
                if raw_lines and raw_lines[0].upper().rstrip(".") == "NEEDED TRUTH":
                    raw_lines = raw_lines[1:]

        # Strip Wholesome Words monthly masthead lines if present at top of page
        if raw_lines and raw_lines[0].upper().rstrip(".") == "WHOLESOME WORDS":
            raw_lines = raw_lines[1:]
        if raw_lines and raw_lines[0].upper().startswith("A MONTHLY PERIODICAL FOR THE NURTURE"):
            raw_lines = raw_lines[1:]
        if raw_lines and re.fullmatch(
            r"VOL\.?\s*[IVXLC\d]+\.?\s+[A-Z]+,?\s+\d{4}\.?\s*(?:NO\.?\s*\d+\.?)?",
            raw_lines[0],
            re.IGNORECASE,
        ):
            raw_lines = raw_lines[1:]

        excluded_reason: Optional[str] = None
        if issue_page is None:
            if not raw_lines:
                excluded_reason = f"PDF p.{pdf_num}: Chart / blank scanned page"
            else:
                head = raw_lines[0].upper()
                if "VOLUME" in head or head.startswith("JANUARY TO DECEMBER"):
                    excluded_reason = f"PDF p.{pdf_num}: Volume title page"
                elif any(t in head for t in FRONT_MATTER_TITLES):
                    excluded_reason = f"PDF p.{pdf_num}: Front matter ({raw_lines[0].strip()})"
                else:
                    excluded_reason = f"PDF p.{pdf_num}: Unnumbered front/back matter ({raw_lines[0].strip()[:40]})"
            excluded.append(excluded_reason)

        raw_pages.append(
            PageData(
                pdf_page=pdf_num,
                issue_page=issue_page,
                month=None,
                raw_text=raw,
                lines=raw_lines,
                excluded_reason=excluded_reason,
            )
        )

    # Exclude front-matter volume title/cover pages on PDF pp. 1-6 even if they carry a running header (e.g. 1889-1)
    for p in raw_pages:
        if p.pdf_page <= 6 and p.issue_page is not None and p.lines:
            top_block = " ".join(p.lines[:8]).upper()
            if "EDITED BY" in top_block and ("VOLUME" in top_block or "NEEDED" in top_block or "NNEDED" in top_block):
                p.issue_page = None
                p.excluded_reason = f"PDF p.{p.pdf_page}: Volume title page"
                excluded.append(p.excluded_reason)

    # Drop any front-matter pages that appear BEFORE the first 'issue_page == 1' (e.g. mis-OCR'd ii./iv.)
    first_p1_idx = next((idx for idx, p in enumerate(raw_pages) if p.issue_page == 1), None)
    if first_p1_idx is not None and first_p1_idx > 0:
        for p in raw_pages[:first_p1_idx]:
            if p.issue_page is not None:
                p.issue_page = None
                p.excluded_reason = f"PDF p.{p.pdf_page}: Front matter before page 1"
                excluded.append(p.excluded_reason)

    numbered = [p for p in raw_pages if p.issue_page is not None]
    # Interpolate any unnumbered interior content pages (e.g. garbled running header in the middle of a volume)
    if len(numbered) >= 10:
        last_num_idx = max(idx for idx, p in enumerate(raw_pages) if p.issue_page is not None)
        if first_p1_idx is not None:
            start_idx = first_p1_idx
            prev_pg = 0
        else:
            first_num_idx = next(idx for idx, p in enumerate(raw_pages) if p.issue_page is not None)
            start_idx = max(0, first_num_idx - 2)
            prev_pg = max(0, (raw_pages[first_num_idx].issue_page or 1) - 2)
        for idx, p in enumerate(raw_pages):
            if p.issue_page is not None:
                prev_pg = p.issue_page
            elif start_idx < idx < last_num_idx and len(p.lines) >= 8:
                head = p.lines[0].upper()
                if "VOLUME" not in head and not head.startswith("JANUARY TO DECEMBER") and not any(t in head for t in FRONT_MATTER_TITLES):
                    prev_pg += 1
                    p.issue_page = prev_pg
                    if p.excluded_reason and p.excluded_reason in excluded:
                        excluded.remove(p.excluded_reason)
                    p.excluded_reason = None
        numbered = [p for p in raw_pages if p.issue_page is not None]
    # Fallback for volumes with no (or <10) numbered running page headers (e.g., 1894, 1897, 1905, 1908)
    if len(numbered) < 10:
        excluded.clear()
        seq = 0
        for p in raw_pages:
            p.issue_page = None
            if not p.lines:
                excluded.append(f"PDF p.{p.pdf_page}: Chart / blank scanned page")
                continue
            head = p.lines[0].upper()
            is_front = p.pdf_page <= 6 and (
                "VOLUME" in head
                or "ISSUED BY" in " ".join(p.lines[:4]).upper()
                or "EDITED BY" in " ".join(p.lines[:4]).upper()
                or (p.pdf_page <= 4 and any(k in head for k in ("NEEDED", "NNEDED")))
                or any(t in head for t in FRONT_MATTER_TITLES)
                or re.fullmatch(r"[ivxlc]+\.?", p.lines[0].strip(), re.IGNORECASE)
            )
            is_back_index = p.pdf_page >= len(raw_pages) - 4 and any(
                t in head for t in ("INDEX", "CONTENTS")
            )
            if is_front or is_back_index:
                excluded.append(f"PDF p.{p.pdf_page}: Front/back matter ({p.lines[0][:40]})")
                continue
            if p.lines and p.lines[0].upper().rstrip(".") == "NEEDED TRUTH" and len(p.lines) > 1:
                p.lines = p.lines[1:]
            seq += 1
            p.issue_page = seq
            p.excluded_reason = None
        # Drop any front-matter pages that appear BEFORE the first 'issue_page == 1' (e.g. mis-OCR'd ii./iv.)
    first_p1_idx = next((idx for idx, p in enumerate(raw_pages) if p.issue_page == 1), None)
    if first_p1_idx is not None and first_p1_idx > 0:
        for p in raw_pages[:first_p1_idx]:
            if p.issue_page is not None:
                p.issue_page = None
                p.excluded_reason = f"PDF p.{p.pdf_page}: Front matter before page 1"
                excluded.append(p.excluded_reason)

    numbered = [p for p in raw_pages if p.issue_page is not None]
    # Interpolate any unnumbered interior content pages (e.g. garbled running header in the middle of a volume)
    if len(numbered) >= 10:
        last_num_idx = max(idx for idx, p in enumerate(raw_pages) if p.issue_page is not None)
        if first_p1_idx is not None:
            start_idx = first_p1_idx
            prev_pg = 0
        else:
            first_num_idx = next(idx for idx, p in enumerate(raw_pages) if p.issue_page is not None)
            start_idx = max(0, first_num_idx - 2)
            prev_pg = max(0, (raw_pages[first_num_idx].issue_page or 1) - 2)
        for idx, p in enumerate(raw_pages):
            if p.issue_page is not None:
                prev_pg = p.issue_page
            elif start_idx < idx < last_num_idx and len(p.lines) >= 8:
                head = p.lines[0].upper()
                if "VOLUME" not in head and not head.startswith("JANUARY TO DECEMBER") and not any(t in head for t in FRONT_MATTER_TITLES):
                    prev_pg += 1
                    p.issue_page = prev_pg
                    if p.excluded_reason and p.excluded_reason in excluded:
                        excluded.remove(p.excluded_reason)
                    p.excluded_reason = None
        numbered = [p for p in raw_pages if p.issue_page is not None]

    if numbered:
        max_issue_pg = max(p.issue_page for p in numbered if p.issue_page is not None)
        pages_per_month = max(1, round(max_issue_pg / 12))
        for p in numbered:
            assert p.issue_page is not None
            p.month = min(12, ((p.issue_page - 1) // pages_per_month) + 1)

    return raw_pages, excluded


def classify_group(title_upper: str, text_sample: str) -> tuple[str, Optional[str]]:
    """Determine canonical (group, series_key) for an article."""
    clean_upper = re.sub(r"\s+", " ", title_upper.strip().rstrip("."))
    if clean_upper == "JOTTINGS":
        return "Jottings", None
    if clean_upper in {"FOR YOUNG BELIEVERS", "FOR YOUNG BELIEVERA", "PAGES FOR YOUNG BELIEVERS", "PAGE FOR YOUNG BELIEVERS"}:
        return "For Young Believers", None
    for key, (grp, _) in KNOWN_SERIES.items():
        if clean_upper.startswith(key):
            # Always return canonical casing via title_case_heading
            return title_case_heading(grp), key
    # Heuristic theology vs practical
    theology_kw = ("god", "christ", "spirit", "trinity", "scripture", "atonement", "faith", "resurrection")
    low = (title_upper + " " + text_sample[:400]).lower()
    if any(k in low for k in theology_kw):
        return "General - Theology", None
    return "General - Practical", None


def parse_month_articles(
    pages: list[PageData],
    year: int,
    volume: int,
    month: int,
    series_counters: dict[str, int],
    excluded: list[str],
    carry_in: Optional[list[tuple[int, str]]] = None,
    allow_carry_out: bool = False,
    next_first_line: Optional[str] = None,
) -> list[Article]:
    """Parse all regular articles within a single month's pages."""
    # Extract monthly TOC map if present and filter out cover / editorial-TOC pages
    toc_map = extract_toc_map(pages)
    filtered_pages: list[PageData] = []
    for p in pages:
        top_join = " ".join(p.lines[:5]).upper()
        if "A MAGAZINE FOR THE TEACHING OF THE WORD OF GOD" in top_join and "HAYES PRESS" in " ".join(p.lines).upper():
            excluded.append(f"{MONTH_NAMES[month-1]} {year} p.{p.issue_page}: Monthly cover page")
            continue
        if p.lines and p.lines[0].upper().rstrip(".") == "EDITORIAL" and sum(1 for l in p.lines if "...." in l) >= 2:
            excluded.append(f"{MONTH_NAMES[month-1]} {year} p.{p.issue_page}: Editorial & Contents page")
            continue
        filtered_pages.append(p)
    pages = filtered_pages

    # Flatten lines with their issue page number
    stream: list[tuple[int, str]] = list(carry_in) if carry_in else []
    first_page_lines = True
    for p in pages:
        assert p.issue_page is not None
        p_lines = p.lines
        if first_page_lines and carry_in and len(p_lines) >= 2 and is_all_caps_heading(p_lines[0]) and p_lines[1] and p_lines[1][0].islower():
            p_lines = p_lines[1:]
        first_page_lines = False
        for l in p_lines:
            stream.append((p.issue_page, l))

    if not stream:
        return []

    # Trim trailing standalone poetry at the end of an issue
    # (occurs after an author signature near the end of the month)
    last_sig_idx = -1
    for idx, (_, l) in enumerate(stream):
        if is_author_signature(l):
            last_sig_idx = idx
    if last_sig_idx != -1 and last_sig_idx < len(stream) - 1:
        tail_lines = [l for _, l in stream[last_sig_idx + 1 :]]
        if looks_like_poetry_block(tail_lines):
            excluded.append(
                f"{MONTH_NAMES[month-1]} {year} p.{stream[last_sig_idx+1][0]}: "
                f"Trailing poetry ({tail_lines[0][:35]}...)"
            )
            stream = stream[: last_sig_idx + 1]

    # Split stream into articles by bottom author signatures OR top-of-article 'By <Author>' bylines
    articles: list[Article] = []
    cur_lines: list[tuple[int, str]] = []
    pending_top_author: Optional[str] = None
    i = 0
    while i < len(stream):
        pg, line = stream[i]
        byline_author = parse_byline_author(line)
        if byline_author and len(cur_lines) >= 3:
            # Flush previous article (lines before the 1-2 line title+subtitle preceding this byline)
            split_back = 1
            if len(cur_lines) >= 2 and len(cur_lines[-2][1]) <= 80 and not cur_lines[-2][1].endswith("."):
                split_back = 2
            prev_items = cur_lines[:-split_back]
            new_header = cur_lines[-split_back:]
            if prev_items:
                art = _build_article(
                    prev_items, pending_top_author or "Unknown", year, volume, month, False, series_counters
                )
                if art:
                    reason = is_excluded_article(art)
                    if reason:
                        excluded.append(
                            f"{MONTH_NAMES[month-1]} {year} pp.{art.start_page}-{art.end_page}: {art.title} [{reason}]"
                        )
                    else:
                        articles.append(art)
            cur_lines = new_header
            pending_top_author = byline_author
            i += 1
            continue
        elif byline_author and len(cur_lines) in (1, 2):
            pending_top_author = byline_author
            i += 1
            continue

        prev_line_ok = bool(cur_lines) and cur_lines[-1][1].rstrip().endswith((".", "!", "?", '"', "\u201d", ")"))
        # Split Vol. 1 No. 1 opening editorial ('WELL-NIGH three thousand years...') right before 'THE WORD OF GOD.'
        is_vol1_intro_split = (
            year == 1888
            and month == 1
            and line.strip().upper().rstrip(".") == "THE WORD OF GOD"
            and cur_lines
            and "WELL-NIGH" in cur_lines[0][1].upper()
        )
        if is_vol1_intro_split or (is_known_section_header(line) and len(cur_lines) >= 12 and prev_line_ok):
            if is_vol1_intro_split:
                excluded.append(
                    f"{MONTH_NAMES[month-1]} {year} pp.{cur_lines[0][0]}-{cur_lines[-1][0]}: Opening Editorial [Editorial]"
                )
            else:
                art = _build_article(
                    cur_lines, pending_top_author or "Unknown", year, volume, month, False, series_counters, toc_map
                )
                if art:
                    reason = is_excluded_article(art)
                    if reason:
                        excluded.append(
                            f"{MONTH_NAMES[month-1]} {year} pp.{art.start_page}-{art.end_page}: {art.title} [{reason}]"
                        )
                    else:
                        articles.append(art)
            cur_lines = [(pg, line)]
            pending_top_author = None
            i += 1
            continue

        if is_author_signature(line):
            if cur_lines:
                author = normalize_author(line)
                # Check for "(To be continued)." or "(To be concluded)." on next line
                to_be_continued = False
                if i + 1 < len(stream) and any(
                    k in stream[i + 1][1].lower() for k in ("to be continued", "to be concluded", "to follow")
                ):
                    to_be_continued = True
                    i += 1
                art = _build_article(cur_lines, author, year, volume, month, to_be_continued, series_counters, toc_map)
                if art:
                    reason = is_excluded_article(art)
                    if reason:
                        excluded.append(
                            f"{MONTH_NAMES[month-1]} {year} pp.{art.start_page}-{art.end_page}: {art.title} [{reason}]"
                        )
                    else:
                        articles.append(art)
                cur_lines = []
                pending_top_author = None
            elif articles and articles[-1].author == "Unknown":
                # Author signature appeared right after "(To be continued.)"
                articles[-1].author = normalize_author(line)
            i += 1
            continue
        elif cur_lines and re.match(
            r"^\((?:to be continued|to be concluded|to follow|selected|communicated|extract)\b",
            line.strip(),
            re.IGNORECASE,
        ):
            # Unsigned article ending with "(To be continued.)" or "(Selected.)" — peek if author follows
            low_l = line.lower()
            is_cont = any(k in low_l for k in ("to be continued", "to be concluded", "to follow"))
            author_here = pending_top_author or "Unknown"
            if i + 1 < len(stream) and is_author_signature(stream[i + 1][1]):
                author_here = normalize_author(stream[i + 1][1])
                i += 1
            art = _build_article(
                cur_lines, author_here, year, volume, month, is_cont, series_counters, toc_map
            )
            if art:
                reason = is_excluded_article(art)
                if reason:
                    excluded.append(
                        f"{MONTH_NAMES[month-1]} {year} pp.{art.start_page}-{art.end_page}: {art.title} [{reason}]"
                    )
                else:
                    articles.append(art)
            cur_lines = []
            pending_top_author = None
        else:
            cur_lines.append((pg, line))
        i += 1

    # If the month ends mid-sentence (ignoring trailing footnotes), carry over to next month
    if allow_carry_out and cur_lines:
        # Find last non-footnote line
        chk_idx = len(cur_lines) - 1
        while chk_idx > 0 and (
            is_footnote_or_scripture_line(cur_lines[chk_idx][1])
            or is_invalid_title(cur_lines[chk_idx][1])
            or re.match(r"^\(See\s+note\b", cur_lines[chk_idx][1], re.IGNORECASE)
        ):
            chk_idx -= 1
        last_ch = cur_lines[chk_idx][1].rstrip()[-1:] if cur_lines[chk_idx][1].rstrip() else ""
        next_continues = False
        if year < 1950 and next_first_line:
            nf = next_first_line.strip()
            if (
                nf
                and not is_all_caps_heading(nf)
                and not is_known_section_header(nf)
                and not parse_byline_author(nf)
                and not re.match(r"^(?:QUESTION\s+\d+|EDITORIAL|POEM|POETRY)\b", nf, re.IGNORECASE)
                and not (nf.startswith("(") and "continued from" in nf.lower())
            ):
                next_continues = True
        if len(cur_lines) <= 4 or next_continues or last_ch not in (".", "!", "?", '"', "\u201d", "'", "\u2019") or (
            last_ch == ")" and re.match(r"^\(See\s+note\b", cur_lines[-1][1], re.IGNORECASE)
        ):
            if carry_in is not None:
                carry_in.clear()
                carry_in.extend(cur_lines)
            return articles

    # Handle any leftover lines if not empty (e.g. unsigned or top-byline article)
    if cur_lines and len(cur_lines) > 5:
        art = _build_article(
            cur_lines, pending_top_author or "Unknown", year, volume, month, False, series_counters, toc_map
        )
        if art:
            reason = is_excluded_article(art)
            if reason:
                excluded.append(
                    f"{MONTH_NAMES[month-1]} {year} pp.{art.start_page}-{art.end_page}: {art.title} [{reason}]"
                )
            else:
                articles.append(art)

    if carry_in is not None:
        carry_in.clear()
    return articles


TOPIC_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("Miracles", ("miracle", "miracles", "signs and wonders")),
    ("Redemption", ("redemption", "redeemed", "redeem", "ransom")),
    ("Ground of Gathering", ("ground of gathering", "ground of fellowship", "gathered together")),
    ("The House of God", ("house of god", "house of the lord", "tabernacle", "sanctuary")),
    ("The Church of God", ("church of god", "churches of god", "body of christ")),
    ("The Assembly", ("the assembly", "assembly of god", "assemblies")),
    ("Baptism", ("baptism", "baptized", "baptised")),
    ("The Lord's Supper", ("breaking of bread", "lord's supper", "his memorial", "remembrance")),
    ("Separation", ("separation", "separated", "come out from among")),
    ("Holiness and Sanctification", ("sanctification", "sanctified", "holiness", "holy")),
    ("Resurrection", ("resurrection", "risen from the dead")),
    ("The Second Coming", ("second coming", "coming of the lord", "until he come", "blessed hope")),
    ("The Kingdom of God", ("kingdom of god", "kingdom of heaven", "millennial")),
    ("The Holy Spirit", ("holy spirit", "spirit of god", "comforter", "paraclete")),
    ("Atonement and Sacrifice", ("atonement", "sacrifice", "blood of christ", "lamb of god", "cross of christ")),
    ("Priesthood", ("priesthood", "priests", "high priest")),
    ("Overseers and Ministry", ("overseers", "elders", "deacons", "ministry", "shepherd")),
    ("Prayer", ("prayer", "praying", "supplication", "intercession")),
    ("Worship", ("worship", "worshippers", "adoration")),
    ("Faith", ("faith", "believing", "trust in god")),
    ("Grace", ("grace of god", "divine grace", "riches of his grace")),
    ("Salvation", ("salvation", "saved", "saviour")),
    ("Prophecy", ("prophecy", "prophetic", "prophet", "seventy weeks")),
    ("Israel", ("israel", "jerusalem", "zion", "jehoshaphat", "judah")),
    ("Service and Testimony", ("service", "servants", "testimony", "witnesses")),
    ("Suffering and Trials", ("suffering", "affliction", "trials", "chastening")),
    ("The Word of God", ("word of god", "holy scriptures", "written word", "sacred writings", "every scripture is inspired")),
    ("Love and Fellowship", ("love", "fellowship", "brotherly love")),
]


def is_footnote_or_scripture_line(line: str) -> bool:
    """Detect footnote lines ('1 2 Tim. 4:3...') or Scripture-only lines ('Matt.18:20')."""
    s = line.strip()
    if re.match(r"^\d+\s+(?:[1-3]\s+)?[A-Z][a-z]{1,8}\.", s):
        return True
    if re.fullmatch(r"(?:[1-3]\s+)?[A-Z][a-z]{1,10}\.?\s*\d{1,3}(?:[:\.]\d{1,3}(?:[-–,]\d{1,3})*)?\.?", s):
        return True
    return False


def infer_topic_from_body(body_lines: list[str], fallback_raw: str = "") -> Optional[str]:
    """Infer a concise topic title from the opening paragraphs of an untitled article."""
    sample = " ".join(body_lines[:18]).lower()
    if not sample:
        return None
    # Check Q&A articles
    if re.match(r"^question\s+\d+", sample):
        m_q = re.match(r"^questions?\s+([\d,\s]+)", sample)
        if m_q:
            return f"Questions and Answers (Q. {m_q.group(1).strip()})"
        return "Questions and Answers"

    best_topic = None
    best_score = 0
    for topic, kws in TOPIC_KEYWORDS:
        score = 0
        for kw in kws:
            # Weight earlier occurrences and multi-word phrases higher
            cnt = len(re.findall(rf"\b{re.escape(kw)}\b", sample))
            if cnt:
                score += cnt * (2 if " " in kw else 1)
        if score > best_score:
            best_score = score
            best_topic = topic
    if best_topic and best_score >= 2:
        return best_topic
    return None


def _build_article(
    items: list[tuple[int, str]],
    author: str,
    year: int,
    volume: int,
    month: int,
    to_be_continued: bool,
    series_counters: dict[str, int],
    toc_map: Optional[dict[int, str]] = None,
) -> Optional[Article]:
    start_page = items[0][0]
    end_page = items[-1][0]
    raw_lines = [l for _, l in items]
    if not raw_lines:
        return None

    # Strip any leading stray author signature, bare page numbers, running headers, or footnote lines
    stripped_invalid = False
    while len(raw_lines) > 1 and (
        is_author_signature(raw_lines[0])
        or is_invalid_title(raw_lines[0])
    ):
        if is_invalid_title(raw_lines[0]):
            stripped_invalid = True
        raw_lines = raw_lines[1:]
    if len(raw_lines) == 1 and (is_author_signature(raw_lines[0]) or is_invalid_title(raw_lines[0])):
        return None
    if stripped_invalid:
        while len(raw_lines) > 1 and raw_lines[0] and (
            (raw_lines[0][0].islower() and not is_all_caps_heading(raw_lines[0]))
            or (raw_lines[0].rstrip().endswith(")") and "(" not in raw_lines[0])
        ):
            ended = raw_lines[0].rstrip().endswith((".", "!", "?"))
            raw_lines = raw_lines[1:]
            if ended:
                break

    # Ground title in TOC if available, else printed heading, else inferred from body
    raw_title = raw_lines[0]
    body_start = 1
    title_source = "printed"
    toc_hit = toc_map.get(start_page) if toc_map else None

    m_conc = re.match(r"^\(?(?:concluded|continued)\s+from\s+page\s+(\d+)\.?\)?$", raw_title.strip(), re.IGNORECASE)
    m_quest = re.match(r"^QUEST\s*IONS?\s+(\d+(?:\s*,\s*\d+)?)\b", raw_title.strip(), re.IGNORECASE)
    next_is_lower = len(raw_lines) > 1 and bool(raw_lines[1]) and raw_lines[1][0].islower()
    if m_quest:
        title = f"Questions and Answers (Q. {m_quest.group(1)})"
        title_source = "inferred"
        body_start = 0
    elif toc_hit and (m_conc or is_footnote_or_scripture_line(raw_title) or (not is_all_caps_heading(raw_title) and len(raw_title) > 55)):
        title = title_case_heading(toc_hit)
        title_source = "toc"
        body_start = 0 if len(raw_title) > 55 else 1
    elif m_conc:
        inferred = infer_topic_from_body(raw_lines[1:])
        title = inferred if inferred else f"Continued Article (from p. {m_conc.group(1)})"
        title_source = "inferred"
    elif is_footnote_or_scripture_line(raw_title) or (not is_all_caps_heading(raw_title) and (len(raw_title) > 65 or next_is_lower)):
        found_idx = next(
            (j for j in range(1, min(5, len(raw_lines))) if is_all_caps_heading(raw_lines[j])),
            None,
        )
        if found_idx is not None:
            raw_title = raw_lines[found_idx]
            title = title_case_heading(raw_title)
            body_start = found_idx + 1
            title_source = "printed"
        else:
            inferred = infer_topic_from_body(raw_lines)
            if inferred:
                title = inferred
            else:
                short = title_case_heading(raw_title)[:60].rsplit(" ", 1)[0].rstrip(",;:")
                title = f"{short}..."
            body_start = 0
            title_source = "inferred"
    else:
        title = title_case_heading(raw_title)
        title_source = "printed"

    # Fallback author detection for notes/addresses/letters in head or tail lines
    if author == "Unknown":
        head_tail = " ".join(raw_lines[:4] + raw_lines[-4:])
        m_addr = re.search(
            r"(?:Notes of )?Address(?:es)? by (?:Mr\.?\s+)?((?:[A-Z]\.\s*){1,3}[A-Z][a-zA-Z'-]+|[A-Z][a-z]+\s+[A-Z][a-zA-Z'-]+)",
            head_tail,
        )
        if m_addr:
            author = normalize_author(m_addr.group(1))
        elif len(raw_lines) >= 2 and re.search(r"Yours sincerely", raw_lines[-2], re.IGNORECASE):
            author = normalize_author(raw_lines[-1])

    # Check if second line is also ALL-CAPS (series subtitle, e.g., "THE HIGH AND LOFTY ONE.")
    subheadings: list[str] = []
    if body_start < len(raw_lines) and is_all_caps_heading(raw_lines[body_start]):
        sub = title_case_heading(raw_lines[body_start])
        subheadings.append(sub)

    anomalies: list[str] = []
    body_lines = rejoin_hyphenated_lines(raw_lines[body_start:])

    sample_text = " ".join(body_lines[:8])
    group, series_key = classify_group(raw_title.upper(), sample_text)

    key = re.sub(r"\s+", " ", raw_title.upper().strip().rstrip("."))
    part_num: Optional[int] = None
    if series_key:
        series_counters[series_key] = series_counters.get(series_key, 0) + 1
        part_num = series_counters[series_key]
    elif to_be_continued or key in series_counters:
        series_counters[key] = series_counters.get(key, 0) + 1
        part_num = series_counters[key]
        group = title

    # Reconstruct paragraphs, verse/hymn stanzas, & H2 subheadings
    blocks: list[tuple[str, object]] = []
    cur_para: list[str] = []

    def _is_stanza_line(line: str) -> bool:
        s = line.strip()
        if not (10 <= len(s) <= 58):
            return False
        if is_all_caps_heading(s):
            return False
        first = s.lstrip('"\'')[0] if s.lstrip('"\'') else ""
        return bool(first and first.isupper())

    def _flush_para() -> None:
        if cur_para:
            joined = " ".join(cur_para)
            cleaned = clean_ocr_text(joined, anomalies)
            if cleaned:
                blocks.append(("p", cleaned))
            cur_para.clear()

    idx = 0
    while idx < len(body_lines):
        s = body_lines[idx].strip()
        # Check if this is a standalone ALL-CAPS subheading (not mid-sentence like "And\nWHAT SCOPE FOR HIS DISCIPLES!")
        prev_ends_sentence = (not cur_para) or cur_para[-1].rstrip().endswith((".", "!", "?", '"', ")"))
        if is_all_caps_heading(s) and prev_ends_sentence:
            _flush_para()
            h3_text = title_case_heading(s)
            if h3_text not in subheadings:
                subheadings.append(h3_text)
            blocks.append(("h3", h3_text))
            idx += 1
            continue

        # Detect quoted hymn/verse stanza (4+ consecutive short capitalized lines)
        if not cur_para and idx + 3 < len(body_lines) and all(_is_stanza_line(body_lines[j]) for j in range(idx, idx + 4)):
            stanza_lines: list[str] = []
            while idx < len(body_lines) and _is_stanza_line(body_lines[idx]):
                stanza_lines.append(clean_ocr_text(body_lines[idx].strip(), anomalies))
                idx += 1
            blocks.append(("verse", stanza_lines))
            continue

        cur_para.append(s)
        # Paragraph break heuristic: short line ending in sentence-ending punctuation
        if len(s) < 62 and s.endswith((".", "!", "?", '."', '!"', '?"', ").", ".)")):
            _flush_para()
        idx += 1

    _flush_para()

    return Article(
        title=title,
        raw_title=raw_title,
        author=author,
        group=group,
        year=year,
        volume=volume,
        month=month,
        start_page=start_page,
        end_page=end_page,
        part_num=part_num,
        title_source=title_source,
        subheadings=subheadings,
        paragraphs=blocks,
        anomalies=anomalies,
    )


def render_html(art: Article, series_links: Optional[list[tuple[str, str, bool]]] = None) -> str:
    """Render an Article to a standalone semantic HTML5 document."""
    month_name = MONTH_NAMES[art.month - 1]
    page_range = f"{art.start_page}" if art.start_page == art.end_page else f"{art.start_page}\u2013{art.end_page}"
    source_meta = f"Needed Truth, Volume {art.volume}, {month_name} {art.year}, pp. {page_range}"

    body_parts = []
    for kind, content in art.paragraphs:
        if kind in ("h2", "h3"):
            body_parts.append(f"      <{kind}>{tag_plain_text_as_html(str(content))}</{kind}>")
        elif kind == "verse":
            verse_lines = "<br>\n        ".join(tag_plain_text_as_html(v) for v in content)
            body_parts.append(f'      <blockquote class="verse"><p>{verse_lines}</p></blockquote>')
        else:
            body_parts.append(f"      <p>{tag_plain_text_as_html(str(content))}</p>")
    body_html = "\n".join(body_parts)

    series_nav_html = ""
    if series_links and len(series_links) > 1:
        cur_idx = next((idx for idx, (_, _, is_cur) in enumerate(series_links) if is_cur), -1)
        part_pills = []
        for label, href, is_cur in series_links:
            if is_cur:
                part_pills.append(f'<strong>{html.escape(label)}</strong>')
            else:
                part_pills.append(f'<a href="{html.escape(href)}">{html.escape(label)}</a>')
        prev_next = []
        if cur_idx > 0:
            plabel, phref, _ = series_links[cur_idx - 1]
            prev_next.append(f'<a href="{html.escape(phref)}">&larr; Previous: {html.escape(plabel)}</a>')
        if 0 <= cur_idx < len(series_links) - 1:
            nlabel, nhref, _ = series_links[cur_idx + 1]
            prev_next.append(f'<a href="{html.escape(nhref)}">Next: {html.escape(nlabel)} &rarr;</a>')
        pn_html = f'<div class="series-pn">{" &middot; ".join(prev_next)}</div>' if prev_next else ""
        series_nav_html = (
            f'\n    <nav class="series-nav" aria-label="Series parts">\n'
            f'      <div><strong>Series ({html.escape(art.group)}):</strong> {" &middot; ".join(part_pills)}</div>\n'
            f'      {pn_html}\n'
            f'    </nav>'
        )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(art.display_title)} — Needed Truth ({art.year})</title>
  <meta name="author" content="{html.escape(art.author)}">
  <meta name="group" content="{html.escape(art.group)}">
  <meta name="year" content="{art.year}">
  <meta name="source" content="{html.escape(source_meta)}">
  <style>
    body {{
      font-family: Georgia, "Times New Roman", serif;
      line-height: 1.7;
      color: #222;
      background: #fdfcf9;
      margin: 0;
      padding: 2rem 1rem;
    }}
    article {{
      max-width: 740px;
      margin: 0 auto;
    }}
    header {{
      border-bottom: 1px solid #d8d2c5;
      margin-bottom: 1.75rem;
      padding-bottom: 1rem;
    }}
    h1 {{
      color: #1f3a52;
      font-size: 1.85rem;
      line-height: 1.25;
      margin: 0 0 0.4rem 0;
    }}
    h2, h3 {{
      color: #1f3a52;
      font-size: 1.25rem;
      margin: 1.8rem 0 0.6rem 0;
    }}
    .meta {{
      color: #5a6570;
      font-size: 0.95rem;
      margin: 0;
    }}
    .article-nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.9rem;
      margin-bottom: 1.25rem;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 0.9rem;
    }}
    .article-nav a {{
      color: #2d7fa3;
      text-decoration: none;
      font-weight: 500;
    }}
    .article-nav a:hover {{
      color: #e46134;
      text-decoration: underline;
    }}
    span[data-ref] {{
      color: #1f5c7a;
      border-bottom: 1px dotted #9ab8c8;
      cursor: pointer;
    }}
    span[data-ref]:hover,
    span[data-ref]:focus {{
      color: #e46134;
      border-bottom-color: #e46134;
      outline: none;
    }}
    p {{
      margin: 0 0 1.05rem 0;
      text-align: justify;
    }}
    blockquote.verse {{
      margin: 1.1rem 0 1.25rem 1.5rem;
      padding-left: 1rem;
      border-left: 2px solid #d8d2c5;
      font-style: italic;
    }}
    blockquote.verse p {{
      text-align: left;
      margin: 0;
    }}
    .series-nav {{
      background: #f5f2eb;
      border: 1px solid #d8d2c5;
      border-radius: 6px;
      padding: 0.85rem 1rem;
      margin-top: 2rem;
      font-size: 0.92rem;
    }}
    .series-nav a {{
      color: #2d7fa3;
      text-decoration: none;
      font-weight: 500;
    }}
    .series-nav a:hover {{
      color: #e46134;
      text-decoration: underline;
    }}
    .series-pn {{
      margin-top: 0.4rem;
    }}
    footer {{
      border-top: 1px solid #d8d2c5;
      margin-top: 2.25rem;
      padding-top: 0.9rem;
      color: #5a6570;
      font-size: 0.9rem;
    }}
  </style>
</head>
<body>
  <article>
    <nav class="article-nav" aria-label="Article navigation">
      <a href="../study.html">&larr; Back to Study Q&amp;A</a>
      <a href="../nt_by_year.html">&larr; Back to NT Articles</a>
      <a href="../index.html">Archive Home</a>
    </nav>
    <header>
      <h1>{html.escape(art.display_title)}</h1>
      <p class="meta">By {html.escape(art.author)} &middot; {html.escape(art.group)} &middot; {html.escape(source_meta)}</p>
    </header>
{body_html}{series_nav_html}
    <footer>
      <p>Source: {html.escape(source_meta)}.</p>
      <p class="article-nav" style="margin: 0.6rem 0 0;"><a href="../study.html">&larr; Back to Study Q&amp;A</a> <a href="../nt_by_year.html">&larr; Back to NT Articles</a> <a href="../index.html">Archive Home</a></p>
    </footer>
  </article>
  <script>
    (function () {{
      function openRef(ref) {{
        if (!ref) return;
        if (typeof window.openScriptureRef === "function") {{
          window.openScriptureRef(ref);
          return;
        }}
        var url = "https://www.biblegateway.com/passage/?search=" + encodeURIComponent(ref);
        window.open(url, "_blank", "noopener,noreferrer");
      }}
      document.querySelectorAll("span[data-ref]").forEach(function (el) {{
        var ref = el.getAttribute("data-ref");
        if (!el.getAttribute("title")) el.setAttribute("title", "Read " + ref + " in Bible");
        el.setAttribute("role", "link");
        el.setAttribute("tabindex", "0");
        el.addEventListener("click", function () {{ openRef(ref); }});
        el.addEventListener("keydown", function (e) {{
          if (e.key === "Enter" || e.key === " ") {{ e.preventDefault(); openRef(ref); }}
        }});
      }});
    }})();
  </script>
</body>
</html>
"""


def write_review_report(
    out_dir: Path,
    year: int,
    volume: int,
    pdf_name: str,
    articles: list[Article],
    excluded: list[str],
    month_filter: Optional[int] = None,
) -> Path:
    """Generate output/<YEAR>/review_report.md."""
    out_dir.mkdir(parents=True, exist_ok=True)
    report_path = out_dir / "review_report.md"

    lines = [
        f"# Review Report: Needed Truth Volume {volume} ({year})",
        f"- **Source PDF:** `{pdf_name}`",
        f"- **Scope:** {MONTH_NAMES[month_filter - 1] + ' only' if month_filter else 'Full Year (Jan–Dec)'}",
        f"- **Detected Regular Articles:** {len(articles)}",
        "",
        "## Detected Articles by Month",
        "",
    ]

    by_month: dict[int, list[Article]] = {}
    for a in articles:
        by_month.setdefault(a.month, []).append(a)

    for m in sorted(by_month):
        lines.append(f"### {MONTH_NAMES[m - 1]} {year}")
        lines.append("")
        for a in by_month[m]:
            lines.append(
                f"- **{a.display_title}** (`{a.filename}`)  \n"
                f"  - Author: `{a.author}` | Group: `{a.group}` | Pages: {a.start_page}–{a.end_page}"
            )
            if a.subheadings:
                lines.append(f"  - Subheadings: {', '.join(a.subheadings)}")
            if a.anomalies:
                lines.append(f"  - Flagged OCR / Reference Anomalies ({len(a.anomalies)}):")
                for anom in a.anomalies:
                    lines.append(f"    - {anom}")
            else:
                lines.append("  - Flagged OCR / Reference Anomalies: None")
        lines.append("")

    inferred_arts = [a for a in articles if a.title_source == "inferred"]
    lines.append(f"## Inferred Titles (For Human Review) ({len(inferred_arts)})")
    lines.append("")
    if inferred_arts:
        for a in inferred_arts:
            lines.append(f"- **{a.display_title}** (`{a.filename}`, {MONTH_NAMES[a.month - 1]} pp. {a.start_page}–{a.end_page}, Author: `{a.author}`)")
    else:
        lines.append("- None")
    lines.append("")

    lines.append("## Excluded Items (Front Matter, Charts, Poetry, Editorials)")
    lines.append("")
    if excluded:
        for ex in excluded:
            lines.append(f"- {ex}")
    else:
        lines.append("- None")
    lines.append("")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def _process_single_year_pages(
    pages: list[PageData],
    excluded: list[str],
    year: int,
    volume: str,
    pdf_name: str,
    output_root: Path,
    dry_run: bool,
    month_filter: Optional[int],
) -> list[dict]:
    """Parse, write HTML/index.json/review_report.md for one year's PageData list."""
    series_counters: dict[str, int] = {}
    all_articles: list[Article] = []
    carry_buf: list[tuple[int, str]] = []

    active_months = [m for m in range(1, 13) if any(p.month == m for p in pages) and (month_filter is None or m == month_filter)]
    for idx_m, m in enumerate(active_months):
        month_pages = [p for p in pages if p.month == m]
        is_last = idx_m == len(active_months) - 1
        next_first_line: Optional[str] = None
        if not is_last and month_filter is None:
            next_pages = [p for p in pages if p.month == active_months[idx_m + 1]]
            for np in next_pages:
                clean_nl = [nl for nl in np.lines if not is_invalid_title(nl)]
                if clean_nl:
                    if len(clean_nl) >= 2 and is_all_caps_heading(clean_nl[0]) and clean_nl[1] and clean_nl[1][0].islower():
                        next_first_line = clean_nl[1]
                    else:
                        next_first_line = clean_nl[0]
                    break
        arts = parse_month_articles(
            month_pages, year, volume, m, series_counters, excluded,
            carry_in=carry_buf, allow_carry_out=(not is_last and month_filter is None),
            next_first_line=next_first_line,
        )
        all_articles.extend(arts)

    # Second pass: group recurring non-column titles (2+ occurrences) & strip single-entry fake series
    recurring_exclude = {s.lower() for s in KNOWN_SECTION_HEADERS}
    for a in all_articles:
        a.group = normalize_series_name(a.group)
        if is_invalid_title(a.group):
            sample = " ".join(str(c) for _, c in a.paragraphs[:3])
            a.group, _ = classify_group(a.raw_title.upper(), sample)
            a.part_num = None

    # Normalize 'The History of the Fellowship' (1904-1908) by Section number (Section 1..30)
    if 1904 <= year <= 1908:
        sec_counts: dict[str, int] = {}
        hf_arts: list[tuple[Article, str]] = []
        for a in all_articles:
            is_hf = (
                "history of the fellowship" in a.title.lower()
                or bool(re.match(r"^Section\s+(?:\d{1,2}|I)\b.*\bActs\b", a.title, re.IGNORECASE))
            )
            if is_hf:
                head_txt = a.title + " " + " ".join(str(c) for _, c in a.paragraphs[:3])
                m_sec = re.search(r"\bSection\s+(I|\d{1,2})\b", head_txt, re.IGNORECASE)
                sec_lbl = "1" if (m_sec and m_sec.group(1).upper() == "I") else (m_sec.group(1) if m_sec else "")
                if sec_lbl:
                    a.title = f"The History of the Fellowship - Section {sec_lbl}"
                else:
                    a.title = "The History of the Fellowship"
                a.group = "The History of the Fellowship"
                a.part_num = None
                sec_counts[a.title] = sec_counts.get(a.title, 0) + 1
                hf_arts.append((a, a.title))
        sec_idx: dict[str, int] = {}
        for a, t in hf_arts:
            if sec_counts[t] > 1:
                sec_idx[t] = sec_idx.get(t, 0) + 1
                a.part_num = sec_idx[t]

    # Link '(Continued/Concluded from page X)' articles to their parent article ending on page X if unmatched
    for idx_a, a in enumerate(all_articles):
        first_txt = str(a.paragraphs[0][1]) if a.paragraphs else ""
        m_cf = re.search(r"\b(?:continued|concluded)\s+from\s+page\s+(\d+)\b", first_txt, re.IGNORECASE)
        if not m_cf:
            continue
        ref_pg = int(m_cf.group(1))
        a_norm = normalize_series_name(a.title).lower()
        # Check if already matched by title
        if any(
            j < idx_a and normalize_series_name(all_articles[j].title).lower() == a_norm
            for j in range(idx_a)
        ):
            continue
        # Find earlier article ending at ref_pg (or containing ref_pg) with compatible author
        for j in range(idx_a - 1, -1, -1):
            prev = all_articles[j]
            if prev.end_page == ref_pg and (prev.author == a.author or prev.author == "Unknown" or a.author == "Unknown"):
                if prev.title_source == "inferred" and a.title_source != "inferred":
                    prev.title = a.title
                    prev.title_source = a.title_source
                elif a.title in {"Toronto, Canada"} or a.title_source == "inferred":
                    a.title = prev.title
                series_lbl = normalize_series_name(prev.title if prev.title == a.title else a.title)
                prev.group = series_lbl
                a.group = series_lbl
                break

    title_counts: dict[str, int] = {}
    for a in all_articles:
        tl = normalize_series_name(a.title).lower()
        title_counts[tl] = title_counts.get(tl, 0) + 1

    series_titles_with_parts = {
        normalize_series_name(a.title).lower()
        for a in all_articles
        if a.part_num is not None and not is_invalid_title(a.title)
    } | {
        tl
        for tl, cnt in title_counts.items()
        if cnt >= 2 and tl not in recurring_exclude and not is_invalid_title(tl)
        and any(a.title_source != "inferred" for a in all_articles if normalize_series_name(a.title).lower() == tl)
    }

    for stitle in series_titles_with_parts:
        matching = [a for a in all_articles if normalize_series_name(a.title).lower() == stitle]
        if len(matching) > 1:
            canon_group = normalize_series_name(
                next((a.group for a in matching if not a.group.startswith("General -")), matching[0].title)
            )
            for idx_p, a in enumerate(matching, start=1):
                a.part_num = idx_p
                a.group = canon_group

    # Prevent single-entry fake series: if a non-General group has only 1 article (and isn't in KNOWN_SERIES), revert to General
    known_series_names = {v[0] for v in KNOWN_SERIES.values()}
    group_counts: dict[str, int] = {}
    for a in all_articles:
        group_counts[a.group] = group_counts.get(a.group, 0) + 1
    for a in all_articles:
        if not a.group.startswith("General -") and group_counts.get(a.group, 0) == 1 and a.group not in known_series_names:
            sample = " ".join(str(c) for _, c in a.paragraphs[:3])
            a.group, _ = classify_group(a.raw_title.upper(), sample)
            a.part_num = None

    overrides = load_metadata_overrides()
    index_entries: list[dict] = []
    seen_filenames: dict[str, int] = {}
    resolved_articles: list[tuple[Article, str]] = []
    for a in all_articles:
        fname = a.filename
        if fname in seen_filenames:
            seen_filenames[fname] += 1
            stem = fname[:-5]
            fname = f"{stem}-{seen_filenames[fname]}.html"
        else:
            seen_filenames[fname] = 1
        art_id = fname[:-5]
        ov = overrides.get(art_id) or overrides.get(fname)
        if ov:
            if "author" in ov:
                a.author = ov["author"]
            if "group" in ov:
                a.group = ov["group"]
            if "title" in ov:
                a.title = ov["title"]
                a.part_num = None
        entry = {
            "id": art_id,
            "title": a.display_title,
            "title_source": a.title_source,
            "author": a.author,
            "group": a.group,
            "year": a.year,
            "volume": a.volume,
            "month": a.month,
            "pages": f"{a.start_page}-{a.end_page}",
            "filename": fname,
        }
        index_entries.append(entry)
        resolved_articles.append((a, fname))

    year_dir = output_root / str(year)
    report_path = write_review_report(year_dir, year, volume, pdf_name, all_articles, excluded, month_filter)
    print(f"[{year} Vol {volume}] Report written: {report_path}")

    # Build per-series navigation links (Part 1 -> Part 2 -> Part 3...)
    series_map: dict[str, list[tuple[Article, str]]] = {}
    for a, fname in resolved_articles:
        if a.part_num is not None:
            series_map.setdefault(a.group, []).append((a, fname))

    if not dry_run:
        year_dir.mkdir(parents=True, exist_ok=True)
        for f in year_dir.glob("*.html"):
            f.unlink()
        for a, fname in resolved_articles:
            s_items = series_map.get(a.group, [])
            s_links = [
                (f"Part {sa.part_num}", sfname, sfname == fname)
                for sa, sfname in s_items
            ] if len(s_items) > 1 else None
            (year_dir / fname).write_text(render_html(a, series_links=s_links), encoding="utf-8")
        (year_dir / "index.json").write_text(json.dumps(index_entries, indent=2), encoding="utf-8")
        print(f"[{year} Vol {volume}] Wrote {len(all_articles)} HTML files + index.json")
    else:
        print(f"[{year} Vol {volume}] Dry-run complete ({len(all_articles)} articles detected, no HTML written)")

    return index_entries


def process_pdf(
    pdf_path: Path,
    output_root: Path,
    dry_run: bool = False,
    month_filter: Optional[int] = None,
) -> tuple[str, int, list[dict]]:
    """Process a single PDF (or multi-year combined PDF like 2019-2022) and return (volume, year, index_entries)."""
    reader = PdfReader(str(pdf_path))
    volume, year = detect_volume_year(pdf_path, reader)

    # Check if this is a multi-year 2015-2024 combined PDF (e.g. '2015-2016', '2019-2022')
    m_multi = re.search(r"(\d{4})-(\d{4})", pdf_path.stem)
    if m_multi:
        y_start, y_end = int(m_multi.group(1)), int(m_multi.group(2))
        vol_start = int(volume.split("-")[0]) if volume.split("-")[0].isdigit() else None
        cur_year = y_start
        cur_month = 1
        year_buckets: dict[int, list[PageData]] = {y: [] for y in range(y_start, y_end + 1)}
        year_excluded: dict[int, list[str]] = {y: [] for y in range(y_start, y_end + 1)}
        for idx, page in enumerate(reader.pages):
            pdf_num = idx + 1
            raw = (page.extract_text() or "").translate(HOMOGLYPH_MAP)
            lines = [re.sub(r"\s+", " ", l).strip() for l in raw.splitlines() if l.strip()]
            if not lines:
                year_excluded[cur_year].append(f"PDF p.{pdf_num}: Blank/image page")
                continue
            # Detect 'Issue <1-4> <YYYY>' (or 'Issue 1, 2016' / 'Issue 1 – 2024')
            joined_top = " ".join(lines[:5])
            m_iss = re.search(r"\bIssue\s+([1-4])[,\s\u2013\u2014-]+(20\d{2})\b", joined_top, re.IGNORECASE)
            if m_iss:
                iss_num = int(m_iss.group(1))
                iss_yr = int(m_iss.group(2))
                if y_start <= iss_yr <= y_end:
                    cur_year = iss_yr
                    cur_month = {1: 1, 2: 4, 3: 7, 4: 10}[iss_num]
            if pdf_num == 1 and ("VOLUME" in joined_top.upper() or "FIRST PUBLISHED" in joined_top.upper()):
                year_excluded[cur_year].append(f"PDF p.{pdf_num}: Volume cover page")
                continue
            # Strip leading bare page number if present
            issue_pg = pdf_num
            if lines and re.fullmatch(r"\d{1,3}", lines[0]):
                issue_pg = int(lines[0])
                lines = lines[1:]
            year_buckets[cur_year].append(
                PageData(pdf_page=pdf_num, issue_page=issue_pg, month=cur_month, raw_text=raw, lines=lines)
            )
        all_entries: list[dict] = []
        for y in range(y_start, y_end + 1):
            y_vol = str(vol_start + (y - y_start)) if vol_start is not None else volume
            entries = _process_single_year_pages(
                year_buckets[y], year_excluded[y], y, y_vol, pdf_path.name, output_root, dry_run, month_filter
            )
            all_entries.extend(entries)
        return volume, year, all_entries

    pages, excluded = extract_pages(reader, year)
    entries = _process_single_year_pages(
        pages, excluded, year, volume, pdf_path.name, output_root, dry_run, month_filter
    )
    return volume, year, entries


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract Needed Truth PDFs to clean HTML & JSON.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--file", type=Path, help="Single PDF file to process")
    group.add_argument("--folder", type=Path, help="Folder containing PDF files to batch-process")
    group.add_argument(
        "--reindex-scripture",
        action="store_true",
        help="Rebuild master_index.json, nt_by_year_index.json, scripture_index.json, and review reports",
    )
    parser.add_argument("--output", type=Path, default=Path("output"), help="Output directory (default: output)")
    parser.add_argument("--dry-run", action="store_true", help="Generate review_report.md without writing HTML files")
    parser.add_argument("--month", type=int, choices=range(1, 13), help="Optional month number (1-12) to filter")
    args = parser.parse_args()

    if args.reindex_scripture:
        import sys
        import nt_index

        sys.argv = ["nt_index.py", "--output", str(args.output)]
        nt_index.main()
        return

    pdfs = [args.file] if args.file else sorted(args.folder.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("No PDF files found.")

    master_entries: list[dict] = []
    for pdf_path in pdfs:
        _, _, entries = process_pdf(pdf_path, args.output, dry_run=args.dry_run, month_filter=args.month)
        master_entries.extend(entries)

    if not args.dry_run:
        args.output.mkdir(parents=True, exist_ok=True)
        master_path = args.output / "master_index.json"
        master_path.write_text(json.dumps(master_entries, indent=2), encoding="utf-8")
        print(f"Wrote {master_path} ({len(master_entries)} total articles)")


if __name__ == "__main__":
    main()
