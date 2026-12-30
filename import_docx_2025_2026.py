#!/usr/bin/env python3
"""Import Needed Truth Volume 132-133 (2025 & 2026) DOCX into archive HTML & JSON.

Applies the exact same pipeline as extract_archive.py + scripture_ref.py:
- Skips front matter, copyright pages, TOC, and all 8 Editorials.
- Extracts clean series (group), title, author ("Last, First"), volume, issue/month,
  and body paragraphs/subheadings directly from DOCX XML (no OCR noise).
- Wraps Bible references non-destructively with <span data-ref="...">...</span>.
- Renders standalone HTML5 articles with top/bottom back-navigation and full <meta> tags.
- Writes output/2025/ and output/2026/ HTML files + index.json.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import html
import json
from pathlib import Path
import re
import zipfile
import xml.etree.ElementTree as ET

from scripture_ref import tag_plain_text_as_html

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}

# Map quarterly issue number (1-4) to representative month (1, 4, 7, 10)
ISSUE_MONTH_MAP = {1: 1, 2: 4, 3: 7, 4: 10}
ISSUE_LABEL_MAP = {1: "Issue 1", 2: "Issue 2", 3: "Issue 3", 4: "Issue 4"}
YEAR_VOLUME_MAP = {2025: 132, 2026: 133}

# Known canonical series names mapped from lowercase prefix
SERIES_PREFIXES: tuple[tuple[str, str], ...] = (
    ("moses, my servant", "Moses, My Servant"),
    ("the teaching of jesus in parables", "The Teaching of Jesus in Parables"),
    ("the teaching of jesus in parable", "The Teaching of Jesus in Parables"),
    ("understanding the will of god", "Understanding the Will of God"),
    ("christlikeness", "Christlikeness"),
    ("the lesser practised disciplines of godliness", "The Lesser Practised Disciplines of Godliness"),
    ("countercultural", "Countercultural"),
    ("god’s spiritual house", "God's Spiritual House - Christ & Us"),
    ("god's spiritual house", "God's Spiritual House - Christ & Us"),
    ("the supremacy of christ", "The Supremacy of Christ"),
    ("wisdom in winning souls", "Wisdom in Winning Souls"),
    ("honourable women", "Honourable Women - Serving the Purposes of God"),
    ("mission:", "Mission"),
    ("global issues", "Global Issues"),
    ("god and silence", "God and Silence"),
    ("the beauty of the lord", "The Beauty of the Lord"),
    ("beauty of the lord", "The Beauty of the Lord"),
    ("jesus christ, the father’s son", "Jesus Christ, the Father's Son"),
    ("jesus christ, the father's son", "Jesus Christ, the Father's Son"),
    ("bible time", "Bible Time"),
    ("moral issues", "Moral Issues"),
    ("god in public", "God in Public"),
    ("counterfeit gospel", "Counterfeit Gospel"),
    ("wild theology", "Wild Theology"),
    ("the breaking of the bread", "The Breaking of Bread"),
    ("the breaking of bread", "The Breaking of Bread"),
    ("god speaks", "God Speaks"),
    ("knowing the holy spirit", "Knowing the Holy Spirit"),
    ("the incommunicable attributes of god", "The Incommunicable Attributes of God"),
)


@dataclass
class Para:
    style: str
    text: str


@dataclass
class ModernArticle:
    title: str
    group: str
    author: str
    year: int
    volume: int
    issue: int
    month: int
    blocks: list[tuple[str, str]] = field(default_factory=list)  # ("h2"|"p", text)

    @property
    def slug(self) -> str:
        s = self.title.lower()
        s = s.replace("'", "").replace("\u2019", "").replace("\u201c", "").replace("\u201d", "")
        s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
        return s[:80].rstrip("-")

    @property
    def filename(self) -> str:
        return f"{self.year}-{self.month:02d}-{self.slug}.html"


def normalize_modern_author(raw: str) -> str:
    """Convert 'Gilbert Grierson, Armagh, N. Ireland' -> 'Grierson, Gilbert'."""
    s = raw.strip()
    s = re.sub(r"^(?:By|by)\s+", "", s).strip()
    # Drop location after first comma
    name = s.split(",", 1)[0].strip()
    if not name or name.lower() in ("editors", "editor"):
        return "Editors" if name.lower() in ("editors", "editor") else "Unknown"
    # Co-authors (e.g., "Kevin Beal and Topesa Issa")
    if " and " in name.lower():
        return name
    # Already initials like "M. Chandrasekeran"
    parts = name.split()
    if len(parts) >= 2:
        last = parts[-1]
        first = " ".join(parts[:-1])
        return f"{last}, {first}"
    return name


def looks_like_author_line(text: str) -> bool:
    """Heuristic for author+location line when not styled as Heading3."""
    t = text.strip()
    if not t or len(t) > 75:
        return False
    if re.search(r"^(?:By\s+)?[A-Z][A-Za-z\.'\- ]+,\s*[A-Z][A-Za-z\- ]+,\s*(?:England|Wales|Scotland|N\.?\s*Ireland|Ireland|Canada|USA|Australia|India|Nigeria|The Philippines|Philippines|Trinidad)", t):
        return True
    if re.fullmatch(r"(?:By\s+)?[A-Z][A-Za-z\.\-]+(?:\s+[A-Z][A-Za-z\.\-]+){1,2}\s+and\s+[A-Z][A-Za-z\.\-]+(?:\s+[A-Z][A-Za-z\.\-]+){1,2}", t):
        return True
    return False


def title_case_smart(s: str) -> str:
    """Title-case ALL-CAPS segments while preserving mixed-case text."""
    s = re.sub(r"\s+", " ", s.strip())
    if not s:
        return s
    letters = [c for c in s if c.isalpha()]
    if letters and sum(1 for c in letters if c.isupper()) / len(letters) < 0.78:
        return s.replace("\u2019", "'")
    small = {"of", "the", "and", "in", "to", "for", "with", "on", "at", "by", "from", "a", "an", "as", "vs.", "vs"}
    words = s.split(" ")
    out = []
    for i, w in enumerate(words):
        lw = w.lower()
        if i > 0 and i < len(words) - 1 and lw in small:
            out.append(lw)
        elif w.startswith(("(", '"', "'", "\u201c", "\u2018")) and len(w) > 1:
            out.append(w[0] + w[1:].lower().capitalize())
        else:
            out.append(lw.capitalize())
    return " ".join(out).replace("\u2019", "'")


def detect_group_and_title(h_lines: list[str]) -> tuple[str, str]:
    """Derive canonical (group, display_title) from heading lines."""
    joined = " ".join(re.sub(r"\s+", " ", l.strip()) for l in h_lines if l.strip())
    low = joined.lower().replace("\u2019", "'")

    # Special standalone Global Issues titles in 2025
    global_2025 = {
        "a chipotle church",
        "how do you solve a problem like a caesar",
        "afflicting the comfortable",
    }
    clean_low = re.sub(r"[?!.:]+$", "", low).strip()
    if clean_low in global_2025:
        return "Global Issues", title_case_smart(joined)
    if clean_low == "when god says no":
        return "God and Silence", "God and Silence: When God Says No"

    for prefix, canonical in SERIES_PREFIXES:
        p_norm = prefix.replace("\u2019", "'")
        if low.startswith(p_norm):
            rest = joined[len(prefix):].lstrip(" ;:\u2013\u2014-\u2026.").strip()
            # Clean leading "Your Will be Done" / "Serving the Purposes of God" repetition
            if canonical == "Understanding the Will of God":
                rest = re.sub(r"^Your Will be Done\s*[-:\u2013\u2014]?\s*", "", rest, flags=re.I).strip()
            elif canonical == "Honourable Women - Serving the Purposes of God":
                rest = re.sub(r"^Serving the Purposes of God\s*[-:\u2013\u2014]?\s*", "", rest, flags=re.I).strip()
            if rest:
                sub = title_case_smart(rest)
                return canonical, f"{canonical}: {sub}"
            return canonical, canonical

    return "General", title_case_smart(joined)


def read_docx_paragraphs(docx_path: Path) -> list[Para]:
    with zipfile.ZipFile(docx_path) as z:
        xml_bytes = z.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    out: list[Para] = []
    for p in root.findall(".//w:body/w:p", NS):
        text = "".join(t.text or "" for t in p.findall(".//w:t", NS)).strip()
        if not text:
            continue
        pstyle = p.find("./w:pPr/w:pStyle", NS)
        sname = pstyle.attrib.get(f"{{{NS['w']}}}val", "") if pstyle is not None else ""
        out.append(Para(style=sname, text=text))
    return out


def parse_docx_articles(docx_path: Path) -> list[ModernArticle]:
    paras = read_docx_paragraphs(docx_path)
    articles: list[ModernArticle] = []

    cur_year: int | None = None
    cur_issue: int | None = None
    in_editorial = False
    cur_art: ModernArticle | None = None

    i = 0
    while i < len(paras):
        p = paras[i]

        # Skip everything before the first Editorial / Issue 1 - 2025
        if cur_year is None:
            if p.style == "Heading1" and ("FROM THE EDITORS" in p.text.upper() or p.text.upper() == "EDITORIAL"):
                if i + 1 < len(paras):
                    m = re.search(r"Issue\s+(\d)\s*[-–—]?\s*(202[56])", paras[i + 1].text, re.I)
                    if m:
                        cur_issue = int(m.group(1))
                        cur_year = int(m.group(2))
                        in_editorial = True
                        i += 2
                        continue
            i += 1
            continue

        # Detect start of a new Editorial / Issue marker
        if p.style == "Heading1" and ("FROM THE EDITORS" in p.text.upper() or p.text.upper().startswith("EDITORIAL")):
            if cur_art:
                articles.append(cur_art)
                cur_art = None
            if i + 1 < len(paras):
                m = re.search(r"Issue\s+(\d)\s*[-–—]?\s*(202[56])", paras[i + 1].text, re.I)
                if m:
                    cur_issue = int(m.group(1))
                    cur_year = int(m.group(2))
                    i += 1
            in_editorial = True
            i += 1
            continue

        # Detect start of an article (Heading1)
        if p.style == "Heading1":
            # Flush previous article
            if cur_art:
                articles.append(cur_art)
                cur_art = None
            in_editorial = False

            # Collect consecutive Heading1 / Heading2 lines for series + title
            h_lines: list[str] = [p.text]
            i += 1
            while i < len(paras) and (
                paras[i].style in ("Heading1", "Heading2")
                or (paras[i].style == "" and paras[i].text.startswith("(") and paras[i].text.endswith(")") and len(paras[i].text) < 55)
            ):
                # Don't swallow author line accidentally styled as Heading2 ("By Richard Hutchinson...")
                if paras[i].style == "Heading2" and looks_like_author_line(paras[i].text):
                    break
                if paras[i].style in ("Heading1", "Heading2"):
                    h_lines.append(paras[i].text)
                i += 1

            # Collect author line if present
            author = "Unknown"
            if i < len(paras) and (paras[i].style == "Heading3" or looks_like_author_line(paras[i].text)):
                # Only treat Heading3 as author if it looks like a name/location, not a section subheading
                cand = paras[i].text
                if looks_like_author_line(cand) or (paras[i].style == "Heading3" and len(cand.split()) <= 6 and "," in cand):
                    author = normalize_modern_author(cand)
                    i += 1
                elif paras[i].style == "Heading3":
                    # Not an author, fall through so it becomes an <h2>
                    pass

            group, title = detect_group_and_title(h_lines)
            assert cur_year is not None and cur_issue is not None
            cur_art = ModernArticle(
                title=title,
                group=group,
                author=author,
                year=cur_year,
                volume=YEAR_VOLUME_MAP[cur_year],
                issue=cur_issue,
                month=ISSUE_MONTH_MAP[cur_issue],
            )
            continue

        # Skip Editorial body
        if in_editorial or cur_art is None:
            i += 1
            continue

        # Skip standalone "NEEDED TRUTH / VOLUME 133 / 2026" divider page between 2025 & 2026
        if cur_art.year == 2025 and p.text.strip().upper() == "NEEDED TRUTH":
            # Stop current 2025 article and skip until next EDITORIAL
            articles.append(cur_art)
            cur_art = None
            in_editorial = True
            i += 1
            continue

        # Check trailing "Editors" signature on Mission article
        if p.text.strip() == "Editors" and cur_art.author == "Unknown":
            cur_art.author = "Editors"
            i += 1
            continue

        if p.style in ("Heading3", "Heading4"):
            cur_art.blocks.append(("h2", p.text.replace("\u2019", "'")))
        else:
            cur_art.blocks.append(("p", p.text))
        i += 1

    if cur_art:
        articles.append(cur_art)

    return articles


def make_excerpt(art: ModernArticle, max_len: int = 180) -> str:
    for kind, text in art.blocks:
        if kind == "p" and len(text.strip()) > 30:
            t = re.sub(r"\s+", " ", text).strip()
            if len(t) <= max_len:
                return t
            return t[:max_len].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return ""


def render_modern_html(art: ModernArticle) -> str:
    issue_label = ISSUE_LABEL_MAP[art.issue]
    source_meta = f"Needed Truth, Volume {art.volume}, {issue_label} {art.year}"
    desc = make_excerpt(art)

    body_parts = []
    for kind, text in art.blocks:
        if kind == "h2":
            body_parts.append(f"      <h2>{tag_plain_text_as_html(text)}</h2>")
        else:
            body_parts.append(f"      <p>{tag_plain_text_as_html(text)}</p>")
    body_html = "\n".join(body_parts)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{html.escape(art.title)} — Needed Truth ({art.year})</title>
  <meta name="author" content="{html.escape(art.author)}">
  <meta name="group" content="{html.escape(art.group)}">
  <meta name="year" content="{art.year}">
  <meta name="volume" content="{art.volume}">
  <meta name="month" content="{html.escape(issue_label)}">
  <meta name="source" content="{html.escape(source_meta)}">
  <meta name="description" content="{html.escape(desc, quote=True)}">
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
    h2 {{
      color: #1f3a52;
      font-size: 1.25rem;
      margin: 1.8rem 0 0.6rem 0;
    }}
    .meta {{
      color: #5a6570;
      font-size: 0.95rem;
      margin: 0;
    }}
    p {{
      margin: 0 0 1.05rem 0;
      text-align: justify;
    }}
    footer {{
      border-top: 1px solid #d8d2c5;
      margin-top: 2.25rem;
      padding-top: 0.9rem;
      color: #5a6570;
      font-size: 0.9rem;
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
  </style>
</head>
<body>
  <article>
    <nav class="article-nav" aria-label="Article navigation">
      <a href="../nt_by_year.html">&larr; Back to NT Articles</a>
      <a href="../index.html">Archive Home</a>
    </nav>
    <header>
      <h1>{html.escape(art.title)}</h1>
      <p class="meta">By {html.escape(art.author)} &middot; {html.escape(art.group)} &middot; {html.escape(source_meta)}</p>
    </header>
{body_html}
    <footer>
      <p>Source: {html.escape(source_meta)}.</p>
      <p class="article-nav" style="margin: 0.6rem 0 0;"><a href="../nt_by_year.html">&larr; Back to NT Articles</a> <a href="../index.html">Archive Home</a></p>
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


def main() -> None:
    parser = argparse.ArgumentParser(description="Import Needed Truth 2025-2026 DOCX into output/")
    parser.add_argument("--docx", type=Path, required=True, help="Path to the 2025-2026 DOCX file")
    parser.add_argument("--output", type=Path, default=Path("output"), help="Output directory (default: output)")
    args = parser.parse_args()

    articles = parse_docx_articles(args.docx)
    by_year: dict[int, list[ModernArticle]] = {}
    for a in articles:
        by_year.setdefault(a.year, []).append(a)

    for year in sorted(by_year):
        ydir = args.output / str(year)
        ydir.mkdir(parents=True, exist_ok=True)
        entries: list[dict] = []
        seen: dict[str, int] = {}
        for a in by_year[year]:
            fname = a.filename
            if fname in seen:
                seen[fname] += 1
                fname = f"{fname[:-5]}-{seen[fname]}.html"
            else:
                seen[fname] = 1
            (ydir / fname).write_text(render_modern_html(a), encoding="utf-8")
            entries.append(
                {
                    "id": fname[:-5],
                    "title": a.title,
                    "author": a.author,
                    "group": a.group,
                    "year": a.year,
                    "volume": a.volume,
                    "month": a.month,
                    "pages": ISSUE_LABEL_MAP[a.issue],
                    "filename": fname,
                }
            )
        (ydir / "index.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")
        print(f"[{year} Vol {YEAR_VOLUME_MAP[year]}] Wrote {len(entries)} HTML files + index.json")

    unknown = [a for a in articles if a.author == "Unknown"]
    print(f"Total imported: {len(articles)} articles ({len(unknown)} Unknown author)")
    for a in unknown:
        print(f"  UNKNOWN: {a.year} Issue {a.issue} | {a.title}")


if __name__ == "__main__":
    main()
