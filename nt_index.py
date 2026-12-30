#!/usr/bin/env python3
"""Build normalized Scripture indexes, NT-by-Year JSON & HTML, and main archive navigation.

Features:
- Optionally tags existing HTML articles non-destructively with <span data-ref="...">.
- Reads metadata (year, volume, month, title, author, group, pages, relative link)
  from each year's index.json and <meta name="source"> tag inside the HTML article.
- Indexes Scripture references using the canonical "<Book> <Chapter>:<Verse>" format
  from scripture_ref.py (e.g., "Isaiah 43:6").
- Generates:
  - output/scripture_index.json   (canonical key -> list of article occurrences)
  - output/nt_by_year_index.json  (year -> volume, article_count, articles + refs)
  - output/scripture_audit.md     (coverage & top books report)
  - output/nt_by_year.html        (offline-first NT by Year index with canonical search)
  - output/index.html             (main offline navigation page wired to NT by Year)
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import html
import json
from pathlib import Path
import re
from typing import Optional

from scripture_ref import (
    export_js_alias_map,
    extract_references_from_html,
    tag_html_references,
)

MONTH_NAMES = [
    "",
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]

# Known Needed Truth volume mapping (fallback when HTML meta lacks Volume N)
YEAR_VOLUME_FALLBACK = {year: 37 + (year - 1930) for year in range(1900, 2000)}

_VOLUME_META_RE = re.compile(
    r'<meta\s+name="source"\s+content="[^"]*Volume\s+(\d+)',
    re.IGNORECASE,
)


def extract_volume_from_html(html_text: str, year: int) -> int:
    """Extract volume number from <meta name="source"> or fall back to year offset."""
    m = _VOLUME_META_RE.search(html_text)
    if m:
        return int(m.group(1))
    return YEAR_VOLUME_FALLBACK.get(year, 0)


def extract_excerpt_from_html(html_text: str, max_len: int = 190) -> str:
    """Extract a clean plain-text excerpt from the first article body paragraph."""
    # Find <p> tags that are not header metadata or footer
    body_m = re.search(r"<article[^>]*>(.*?)</article>", html_text, re.S | re.I)
    scope = body_m.group(1) if body_m else html_text
    # Remove header and footer sections
    scope = re.sub(r"<header[^>]*>.*?</header>", "", scope, flags=re.S | re.I)
    scope = re.sub(r"<footer[^>]*>.*?</footer>", "", scope, flags=re.S | re.I)
    p_m = re.search(r"<p[^>]*>(.*?)</p>", scope, re.S | re.I)
    if not p_m:
        return ""
    text = re.sub(r"<[^>]+>", "", p_m.group(1))
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= max_len:
        return text
    cut = text[:max_len].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + "..."


def collect_articles(output_root: Path, tag_html: bool = False) -> tuple[dict[int, dict], dict[str, list[dict]], dict]:
    """Scan output/<YEAR>/ folders, optionally tag HTML, and build normalized indexes."""
    year_dirs = sorted(
        [d for d in output_root.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}", d.name)],
        key=lambda p: int(p.name),
    )

    by_year: dict[int, dict] = {}
    scripture_index: dict[str, list[dict]] = defaultdict(list)
    book_counts: Counter[str] = Counter()
    total_citations = 0
    total_articles = 0
    tagged_files = 0
    low_confidence: list[tuple[str, str]] = []

    for ydir in year_dirs:
        year = int(ydir.name)
        idx_path = ydir / "index.json"
        if not idx_path.exists():
            continue

        entries: list[dict] = json.loads(idx_path.read_text(encoding="utf-8"))
        # Sort chronologically by month, then by starting page
        def _sort_key(e: dict) -> tuple[int, int, str]:
            pages = str(e.get("pages", "0"))
            m_pg = re.match(r"(\d+)", pages)
            start_pg = int(m_pg.group(1)) if m_pg else 0
            return (int(e.get("month", 0)), start_pg, str(e.get("filename", "")))

        entries.sort(key=_sort_key)

        year_articles: list[dict] = []
        year_volume: Optional[int] = None

        for entry in entries:
            fname = entry["filename"]
            html_path = ydir / fname
            if not html_path.exists():
                continue

            raw_html = html_path.read_text(encoding="utf-8")
            volume = entry.get("volume") or extract_volume_from_html(raw_html, year)
            if year_volume is None and volume:
                year_volume = volume

            if tag_html:
                tagged = tag_html_references(raw_html)
                if tagged != raw_html:
                    html_path.write_text(tagged, encoding="utf-8")
                    raw_html = tagged
                    tagged_files += 1

            matches = extract_references_from_html(raw_html)
            refs_payload: list[dict] = []
            seen_article_keys: set[str] = set()

            for ref in matches:
                total_citations += 1
                book_counts[ref.book] += 1
                if ref.verse == 0:
                    low_confidence.append((entry["id"], ref.raw))
                for key in ref.keys:
                    refs_payload.append({"key": key, "raw": ref.raw})
                    if key not in seen_article_keys:
                        seen_article_keys.add(key)
                        scripture_index[key].append(
                            {
                                "article_id": entry["id"],
                                "title": entry["title"],
                                "author": entry.get("author", "Unknown"),
                                "group": entry.get("group", ""),
                                "year": year,
                                "volume": volume,
                                "month": int(entry.get("month", 0)),
                                "pages": entry.get("pages", ""),
                                "filename": fname,
                                "href": f"{year}/{fname}",
                                "raw": ref.raw,
                            }
                        )

            rel_link = f"{year}/{fname}"
            excerpt = extract_excerpt_from_html(raw_html)
            year_articles.append(
                {
                    "id": entry["id"],
                    "title": entry["title"],
                    "author": entry.get("author", "Unknown"),
                    "group": entry.get("group", ""),
                    "year": year,
                    "volume": volume,
                    "month": int(entry.get("month", 0)),
                    "pages": entry.get("pages", ""),
                    "filename": fname,
                    "href": rel_link,
                    "excerpt": excerpt,
                    "scripture_keys": sorted(seen_article_keys),
                    "scripture_refs": refs_payload,
                }
            )
            total_articles += 1

        by_year[year] = {
            "year": year,
            "volume": year_volume or YEAR_VOLUME_FALLBACK.get(year, 0),
            "article_count": len(year_articles),
            "articles": year_articles,
        }

    # Sort scripture index keys deterministically
    sorted_scripture = {k: scripture_index[k] for k in sorted(scripture_index.keys())}

    stats = {
        "total_articles": total_articles,
        "years": sorted(by_year.keys()),
        "total_citations": total_citations,
        "unique_keys": len(sorted_scripture),
        "book_counts": book_counts,
        "tagged_files": tagged_files,
        "low_confidence": low_confidence,
    }
    return by_year, sorted_scripture, stats


def write_audit_report(output_root: Path, stats: dict) -> Path:
    """Write output/scripture_audit.md."""
    audit_path = output_root / "scripture_audit.md"
    lines = [
        "# Scripture Reference Indexing Audit",
        f"- **Articles indexed:** {stats['total_articles']}",
        f"- **Years covered:** {', '.join(str(y) for y in stats['years'])}",
        f"- **Total canonical Scripture citations:** {stats['total_citations']}",
        f"- **Unique canonical keys (verse + chapter hooks):** {stats['unique_keys']}",
        f"- **HTML files updated with `data-ref` tags:** {stats['tagged_files']}",
        "",
        "## Top Cited Books",
        "",
    ]
    for book, count in stats["book_counts"].most_common(15):
        lines.append(f"- `{book}`: {count}")
    lines.append("")
    lines.append(f"## Low-Confidence / Unmatched Citations ({len(stats['low_confidence'])})")
    lines.append("")
    if stats["low_confidence"]:
        for aid, raw in stats["low_confidence"][:50]:
            lines.append(f"- `{aid}`: `{raw}`")
    else:
        lines.append("- None")
    lines.append("")
    audit_path.write_text("\n".join(lines), encoding="utf-8")
    return audit_path


def render_scripture_audit_html(stats: dict) -> str:
    """Render readable HTML page output/scripture_audit.html for the Scripture Index Data card."""
    years = stats["years"]
    year_range = f"{years[0]}–{years[-1]}" if years else ""
    book_rows = "\n".join(
        f'          <tr><td>{book}</td><td style="text-align:right;font-variant-numeric:tabular-nums">{count:,}</td></tr>'
        for book, count in stats["book_counts"].most_common()
    )
    low_conf = stats["low_confidence"]
    low_html = (
        "<ul>" + "".join(f"<li><code>{aid}</code>: <code>{raw}</code></li>" for aid, raw in low_conf[:50]) + "</ul>"
        if low_conf
        else "<p>None — all extracted citations resolved cleanly.</p>"
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Scripture Index Data — Needed Truth Archive</title>
  <style>{_shared_css()}
    .stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.9rem; margin: 1.2rem 0 1.6rem; }}
    .stat-box {{ background: #fff; border: 1px solid #e5e5e5; border-radius: 6px; padding: 0.9rem 1rem; }}
    .stat-val {{ font-size: 1.5rem; font-weight: 700; color: #1f3a52; }}
    .stat-lbl {{ font-size: 0.85rem; color: #555; }}
    table.books {{ width: 100%; max-width: 560px; border-collapse: collapse; background: #fff; border: 1px solid #e5e5e5; }}
    table.books th, table.books td {{ padding: 0.45rem 0.75rem; border-bottom: 1px solid #eee; text-align: left; font-size: 0.92rem; }}
    table.books th {{ background: #f7f5f0; color: #1f3a52; }}
  </style>
</head>
<body>
  <div class="page-wrap">
    <nav class="site-nav" aria-label="Archive navigation">
      <a href="index.html">Archive Home</a>
      <a href="nt_by_year.html">NT by Year</a>
      <a href="hymns.html">Hymns</a>
      <a href="study.html">Study Q&amp;A</a>
      <a href="scripture_audit.html" class="active">Scripture Audit</a>
    </nav>

    <header class="page-header">
      <h1>Scripture Index Data</h1>
      <p class="subtitle">Canonical Scripture reference index across {len(years)} volumes ({year_range})</p>
    </header>

    <div class="stat-grid">
      <div class="stat-box"><div class="stat-val">{stats['total_articles']:,}</div><div class="stat-lbl">Articles Indexed</div></div>
      <div class="stat-box"><div class="stat-val">{stats['total_citations']:,}</div><div class="stat-lbl">Canonical Citations</div></div>
      <div class="stat-box"><div class="stat-val">{stats['unique_keys']:,}</div><div class="stat-lbl">Unique Scripture Keys</div></div>
      <div class="stat-box"><div class="stat-val">{len(stats['book_counts'])}</div><div class="stat-lbl">Bible Books Cited</div></div>
    </div>

    <p style="margin-bottom:1.4rem;">
      Machine-readable files:
      <a href="scripture_index.json">scripture_index.json</a> &middot;
      <a href="nt_by_year_index.json">nt_by_year_index.json</a> &middot;
      <a href="master_index.json">master_index.json</a> &middot;
      <a href="scripture_audit.md">scripture_audit.md</a>
    </p>

    <h2>Citations by Bible Book ({len(stats['book_counts'])} Books)</h2>
    <table class="books">
      <thead><tr><th>Book</th><th style="text-align:right">Citations</th></tr></thead>
      <tbody>
{book_rows}
      </tbody>
    </table>

    <h2 style="margin-top:1.8rem;">Low-Confidence / Unmatched Citations ({len(low_conf)})</h2>
    {low_html}

    <footer class="page-footer">
      <p>Offline archive navigation &middot; Needed Truth ({year_range}).</p>
    </footer>
  </div>
</body>
</html>
"""


def _shared_css() -> str:
    """Editorial offline-first CSS matching the existing Needed Truth HTML article theme."""
    return """
    :root {
      --bg: #fdfcf9;
      --card: #ffffff;
      --ink: #222222;
      --muted: #5a6570;
      --accent: #1f3a52;
      --accent-soft: #e9eff5;
      --border: #d8d2c5;
      --highlight: #fff3cd;
    }
    * { box-sizing: border-box; }
    body {
      font-family: Georgia, "Times New Roman", serif;
      line-height: 1.65;
      color: var(--ink);
      background: var(--bg);
      margin: 0;
      padding: 0;
    }
    .page-wrap {
      max-width: 980px;
      margin: 0 auto;
      padding: 1.5rem 1.25rem 3rem;
    }
    nav.site-nav {
      display: flex;
      flex-wrap: wrap;
      gap: 0.75rem 1.25rem;
      align-items: center;
      padding: 0.85rem 0;
      margin-bottom: 1.25rem;
      border-bottom: 1px solid var(--border);
      font-size: 0.95rem;
    }
    nav.site-nav a {
      color: var(--accent);
      text-decoration: none;
      font-weight: 600;
    }
    nav.site-nav a:hover,
    nav.site-nav a.active {
      text-decoration: underline;
    }
    header.page-header {
      border-bottom: 2px solid var(--accent);
      padding-bottom: 1rem;
      margin-bottom: 1.5rem;
    }
    h1 {
      color: var(--accent);
      font-size: 2rem;
      margin: 0 0 0.35rem 0;
      line-height: 1.2;
    }
    h2 {
      color: var(--accent);
      font-size: 1.35rem;
      margin: 0;
    }
    .subtitle {
      color: var(--muted);
      margin: 0;
      font-size: 0.98rem;
    }
    .search-bar {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 1rem;
      margin-bottom: 1.5rem;
    }
    .search-row {
      display: flex;
      flex-wrap: wrap;
      gap: 0.6rem;
      align-items: center;
    }
    .search-row input[type="search"] {
      flex: 1 1 280px;
      font-family: inherit;
      font-size: 1rem;
      padding: 0.55rem 0.75rem;
      border: 1px solid var(--border);
      border-radius: 4px;
      color: var(--ink);
      background: #fff;
    }
    .search-row button {
      font-family: inherit;
      font-size: 0.95rem;
      padding: 0.55rem 1rem;
      border: 1px solid var(--accent);
      border-radius: 4px;
      background: var(--accent);
      color: #fff;
      cursor: pointer;
    }
    .search-row button.secondary {
      background: var(--bg);
      color: var(--accent);
    }
    .search-status {
      margin: 0.65rem 0 0;
      font-size: 0.9rem;
      color: var(--muted);
    }
    .search-status strong {
      color: var(--accent);
    }
    .year-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 0.4rem;
      margin-bottom: 1.5rem;
    }
    .year-pills a {
      display: inline-block;
      padding: 0.25rem 0.65rem;
      border: 1px solid var(--border);
      border-radius: 4px;
      background: var(--card);
      color: var(--accent);
      text-decoration: none;
      font-size: 0.88rem;
    }
    .year-pills a:hover {
      background: var(--accent-soft);
      border-color: var(--accent);
    }
    section.year-section {
      margin-bottom: 2rem;
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 6px;
      overflow: hidden;
    }
    .year-header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.5rem;
      padding: 0.85rem 1.15rem;
      background: var(--accent-soft);
      border-bottom: 1px solid var(--border);
    }
    .year-meta {
      color: var(--muted);
      font-size: 0.9rem;
    }
    table.article-table {
      width: 100%;
      border-collapse: collapse;
      font-size: 0.95rem;
    }
    table.article-table th,
    table.article-table td {
      padding: 0.6rem 0.9rem;
      border-bottom: 1px solid #ece7dc;
      text-align: left;
      vertical-align: top;
    }
    table.article-table th {
      font-size: 0.82rem;
      text-transform: uppercase;
      letter-spacing: 0.04em;
      color: var(--muted);
      background: #faf8f4;
    }
    table.article-table tr:last-child td {
      border-bottom: none;
    }
    table.article-table a {
      color: var(--accent);
      text-decoration: none;
      font-weight: 600;
    }
    table.article-table a:hover {
      text-decoration: underline;
    }
    .muted {
      color: var(--muted);
      font-size: 0.88rem;
    }
    .card-grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
      gap: 1rem;
      margin-top: 1.5rem;
    }
    .nav-card {
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 6px;
      padding: 1.25rem;
    }
    .nav-card h2 {
      font-size: 1.2rem;
      margin-bottom: 0.4rem;
    }
    .nav-card p {
      margin: 0 0 0.8rem;
      color: var(--muted);
      font-size: 0.94rem;
    }
    .nav-card a.btn {
      display: inline-block;
      padding: 0.45rem 0.9rem;
      border-radius: 4px;
      background: var(--accent);
      color: #fff;
      text-decoration: none;
      font-size: 0.9rem;
    }
    .nav-card a.btn:hover {
      opacity: 0.92;
    }
    .hidden { display: none !important; }
    footer.page-footer {
      border-top: 1px solid var(--border);
      margin-top: 2.5rem;
      padding-top: 1rem;
      color: var(--muted);
      font-size: 0.88rem;
    }
    """


def _build_client_search_js() -> str:
    """Return offline JavaScript that normalizes Bible queries using the exact same alias map."""
    alias_json = json.dumps(export_js_alias_map(), ensure_ascii=False, separators=(",", ":"))
    sorted_keys = sorted(export_js_alias_map().keys(), key=lambda k: (-len(k), k))
    # Build regex alternation matching Python's scripture_ref.py
    parts = []
    for k in sorted_keys:
        esc = re.escape(k).replace(r"\ ", r"\s+")
        if k[:1] in ("1", "2", "3") and len(k) > 1 and k[1] != " ":
            esc = re.escape(k[0]) + r"\s*" + re.escape(k[1:])
        parts.append(esc)
    book_alt_json = json.dumps("|".join(parts), ensure_ascii=False)

    return f"""
    const BOOK_ALIASES = {alias_json};
    const BOOK_ALT = {book_alt_json};
    const SCRIPTURE_QUERY_RE = new RegExp(
      "(?:^|[^A-Za-z0-9_])(" + BOOK_ALT + ")\\\\.?\\\\s*(\\\\d{{1,3}})(?:[:\\\\.](\\\\d{{1,3}}))?(?=$|[^A-Za-z0-9_])",
      "i"
    );

    function normalizeBookKey(raw) {{
      const k = raw.trim().toLowerCase().replace(/\\./g, "").replace(/\\s+/g, " ");
      if (BOOK_ALIASES[k]) return BOOK_ALIASES[k];
      const compact = k.replace(/\\s+/g, "");
      return BOOK_ALIASES[compact] || null;
    }}

    function normalizeScriptureQuery(query) {{
      if (!query) return null;
      const m = query.trim().match(SCRIPTURE_QUERY_RE);
      if (!m) return null;
      const book = normalizeBookKey(m[1]);
      if (!book) return null;
      const chapter = parseInt(m[2], 10);
      if (!chapter || chapter < 1 || chapter > 150) return null;
      if (m[3] !== undefined) {{
        const verse = parseInt(m[3], 10);
        return book + " " + chapter + ":" + verse;
      }}
      return book + " " + chapter;
    }}

    (function initSearch() {{
      const input = document.getElementById("nt-search");
      const clearBtn = document.getElementById("nt-clear");
      const status = document.getElementById("search-status");
      const rows = Array.from(document.querySelectorAll("tr.article-row"));
      const sections = Array.from(document.querySelectorAll("section.year-section"));
      const total = rows.length;

      function runFilter() {{
        const raw = (input.value || "").trim();
        if (!raw) {{
          rows.forEach((r) => r.classList.remove("hidden"));
          sections.forEach((s) => s.classList.remove("hidden"));
          status.textContent = "Showing all " + total + " articles.";
          return;
        }}

        const canonicalRef = normalizeScriptureQuery(raw);
        const needle = raw.toLowerCase();
        let shown = 0;

        rows.forEach((r) => {{
          let matched = false;
          if (canonicalRef) {{
            const refs = (r.getAttribute("data-refs") || "").split("|");
            if (refs.indexOf(canonicalRef) !== -1) {{
              matched = true;
            }}
          }}
          if (!matched) {{
            const text = (r.getAttribute("data-search") || "").toLowerCase();
            if (text.indexOf(needle) !== -1) {{
              matched = true;
            }}
          }}
          if (matched) {{
            r.classList.remove("hidden");
            shown++;
          }} else {{
            r.classList.add("hidden");
          }}
        }});

        sections.forEach((s) => {{
          const visible = s.querySelectorAll("tr.article-row:not(.hidden)").length;
          if (visible > 0) {{
            s.classList.remove("hidden");
          }} else {{
            s.classList.add("hidden");
          }}
        }});

        if (canonicalRef) {{
          status.innerHTML =
            "Normalized reference: <strong>" + canonicalRef + "</strong> &middot; " +
            shown + " matching article" + (shown === 1 ? "" : "s") + ".";
        }} else {{
          status.textContent =
            "Showing " + shown + " matching article" + (shown === 1 ? "" : "s") + " for \\"" + raw + "\\".";
        }}
      }}

      input.addEventListener("input", runFilter);
      clearBtn.addEventListener("click", () => {{
        input.value = "";
        runFilter();
        input.focus();
      }});
      runFilter();
    }})();
    """


def render_nt_by_year_html(by_year: dict[int, dict], stats: dict) -> str:
    """Render standalone offline-first output/nt_by_year.html matching the Articles search UI."""
    years = sorted(by_year.keys(), reverse=True)
    all_articles: list[dict] = []
    authors_set: set[str] = set()
    series_set: set[str] = set()

    for y in sorted(by_year.keys()):
        for art in by_year[y]["articles"]:
            author = art.get("author", "Unknown")
            group = art.get("group", "")
            if author:
                authors_set.add(author)
            if group:
                series_set.add(group)
            all_articles.append(
                {
                    "title": art["title"],
                    "author": author,
                    "group": group,
                    "year": y,
                    "volume": art.get("volume", by_year[y]["volume"]),
                    "month": int(art.get("month", 0)),
                    "pages": str(art.get("pages", "")),
                    "href": art["href"],
                    "excerpt": art.get("excerpt", ""),
                    "refs": art["scripture_keys"],
                }
            )

    year_options = "\n".join(f'            <option value="{y}">{y}</option>' for y in years)
    author_options = "\n".join(
        f'            <option value="{html.escape(a, quote=True)}">{html.escape(a)}</option>'
        for a in sorted(authors_set)
    )
    series_options = "\n".join(
        f'            <option value="{html.escape(s, quote=True)}">{html.escape(s)}</option>'
        for s in sorted(series_set)
    )

    articles_json = json.dumps(all_articles, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    alias_json = json.dumps(export_js_alias_map(), ensure_ascii=False, separators=(",", ":"))
    sorted_keys = sorted(export_js_alias_map().keys(), key=lambda k: (-len(k), k))
    parts = []
    for k in sorted_keys:
        esc = re.escape(k).replace(r"\ ", r"\s+")
        if k[:1] in ("1", "2", "3") and len(k) > 1 and k[1] != " ":
            esc = re.escape(k[0]) + r"\s*" + re.escape(k[1:])
        parts.append(esc)
    book_alt_json = json.dumps("|".join(parts), ensure_ascii=False)
    year_range = f"{min(years)}–{max(years)}" if years else ""

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>NT Articles ({year_range}) — Needed Truth Archive</title>
  <style>
    :root {{
      --page-bg: #eeeeee;
      --card-bg: #ffffff;
      --input-bg: #f1f0ec;
      --ink: #222222;
      --muted: #8b8f94;
      --accent-orange: #e46134;
      --accent-blue: #2d7fa3;
      --border: #e5e5e5;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif;
      background: var(--page-bg);
      color: var(--ink);
      margin: 0;
      padding: 1.25rem 1rem 3rem;
      line-height: 1.5;
    }}
    .wrap {{
      max-width: 1120px;
      margin: 0 auto;
    }}
    nav.top-nav {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 0.75rem;
      margin-bottom: 1rem;
      font-size: 0.9rem;
    }}
    nav.top-nav .brand {{
      font-weight: 700;
      color: var(--ink);
    }}
    nav.top-nav .links {{
      display: flex;
      gap: 1rem;
      flex-wrap: wrap;
    }}
    nav.top-nav a {{
      color: var(--accent-blue);
      text-decoration: none;
      font-weight: 500;
    }}
    nav.top-nav a:hover,
    nav.top-nav a.active {{
      color: var(--accent-orange);
      text-decoration: underline;
    }}
    .card {{
      background: var(--card-bg);
      border-radius: 8px;
      padding: 1.5rem 2rem;
      margin-bottom: 1.25rem;
      box-shadow: 0 1px 2px rgba(0, 0, 0, 0.04);
    }}
    .filter-grid {{
      display: grid;
      grid-template-columns: repeat(3, minmax(180px, 1fr));
      gap: 1.25rem;
      margin-bottom: 1rem;
    }}
    .filter-group label {{
      display: block;
      font-size: 0.9rem;
      font-weight: 600;
      margin-bottom: 0.35rem;
      color: var(--ink);
    }}
    .filter-group select {{
      width: 100%;
      padding: 0.6rem 0.75rem;
      font-family: inherit;
      font-size: 0.92rem;
      color: #555;
      background: var(--input-bg);
      border: 1px solid #e2e0da;
      border-radius: 4px;
    }}
    .search-input-wrap {{
      margin-bottom: 1rem;
    }}
    .search-input-wrap input {{
      width: 100%;
      padding: 0.7rem 0.9rem;
      font-family: inherit;
      font-size: 0.95rem;
      color: var(--ink);
      background: var(--input-bg);
      border: 1px solid #e2e0da;
      border-radius: 4px;
    }}
    .search-input-wrap input::placeholder {{
      color: #aaa;
    }}
    .search-actions {{
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 0.85rem;
    }}
    button.btn-search {{
      font-family: inherit;
      font-size: 0.92rem;
      font-weight: 600;
      color: var(--accent-orange);
      background: #fff;
      border: 1.5px solid #8a8a8a;
      border-radius: 999px;
      padding: 0.5rem 1.35rem;
      cursor: pointer;
    }}
    button.btn-search:hover {{
      border-color: var(--accent-orange);
      background: #fff7f4;
    }}
    button.btn-reset {{
      font-family: inherit;
      font-size: 0.88rem;
      color: var(--accent-blue);
      background: transparent;
      border: none;
      cursor: pointer;
      padding: 0.25rem 0.4rem;
    }}
    button.btn-reset:hover {{
      text-decoration: underline;
    }}
    .ref-badge {{
      font-size: 0.88rem;
      color: var(--muted);
    }}
    .ref-badge strong {{
      color: var(--accent-orange);
    }}
    .articles-header {{
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: baseline;
      gap: 0.75rem;
      margin-bottom: 0.4rem;
    }}
    .articles-header h1 {{
      font-size: 1.75rem;
      font-weight: 700;
      margin: 0;
      color: var(--ink);
    }}
    .sort-bar {{
      font-size: 0.95rem;
      color: var(--ink);
      font-weight: 600;
    }}
    .sort-bar button {{
      font-family: inherit;
      font-size: 0.95rem;
      font-weight: 600;
      background: transparent;
      border: none;
      padding: 0.1rem 0.25rem;
      cursor: pointer;
      color: var(--accent-blue);
    }}
    .sort-bar button.active {{
      color: var(--accent-orange);
    }}
    .sort-bar .sep {{
      color: #bbb;
      font-weight: 400;
      margin: 0 0.15rem;
    }}
    .results-meta {{
      color: var(--muted);
      font-size: 0.92rem;
      padding-bottom: 1.1rem;
      border-bottom: 1px solid var(--border);
      margin-bottom: 0.5rem;
    }}
    .article-item {{
      padding: 1.25rem 2.25rem;
      border-bottom: 1px solid #f0f0f0;
    }}
    .article-item:last-child {{
      border-bottom: none;
    }}
    .article-item h2 {{
      font-size: 1.25rem;
      font-weight: 600;
      margin: 0 0 0.4rem 0;
      line-height: 1.3;
    }}
    .article-item h2 a {{
      color: var(--ink);
      text-decoration: none;
    }}
    .article-item h2 a:hover {{
      color: var(--accent-blue);
      text-decoration: underline;
    }}
    .article-meta {{
      font-size: 0.86rem;
      margin: 0 0 0.5rem 0;
      color: #444;
    }}
    .article-meta span.lbl {{
      color: var(--accent-orange);
      font-weight: 500;
    }}
    .article-excerpt {{
      margin: 0;
      font-size: 0.95rem;
      color: #2f2f2f;
      line-height: 1.55;
    }}
    .empty-state {{
      padding: 2rem;
      text-align: center;
      color: var(--muted);
    }}
    .pagination {{
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      align-items: center;
      gap: 0.4rem;
      padding-top: 1.25rem;
      margin-top: 0.5rem;
      border-top: 1px solid var(--border);
    }}
    .pagination button {{
      font-family: inherit;
      font-size: 0.88rem;
      min-width: 2.1rem;
      padding: 0.35rem 0.65rem;
      border: 1px solid #d5d5d5;
      border-radius: 4px;
      background: #fff;
      color: var(--accent-blue);
      cursor: pointer;
    }}
    .pagination button.active {{
      background: var(--accent-orange);
      border-color: var(--accent-orange);
      color: #fff;
      font-weight: 600;
    }}
    .pagination button:disabled {{
      color: #bbb;
      cursor: default;
    }}
    @media (max-width: 720px) {{
      .filter-grid {{
        grid-template-columns: 1fr;
        gap: 0.75rem;
      }}
      .card {{
        padding: 1.15rem 1.1rem;
      }}
      .article-item {{
        padding: 1rem 0.5rem;
      }}
    }}
  </style>
</head>
<body>
  <div class="wrap">
    <nav class="top-nav" aria-label="Archive navigation">
      <div class="brand">Needed Truth Archive ({year_range})</div>
      <div class="links">
        <a href="index.html">Archive Home</a>
        <a href="nt_by_year.html" class="active">NT by Year</a>
        <a href="hymns.html">Hymns</a>
        <a href="study.html">Study Q&amp;A</a>
        <a href="scripture_audit.html">Scripture Audit</a>
      </div>
    </nav>

    <section class="card" aria-label="Search and filter articles">
      <form id="search-form">
        <div class="filter-grid">
          <div class="filter-group">
            <label for="filter-year">Year</label>
            <select id="filter-year">
              <option value="">Select</option>
{year_options}
            </select>
          </div>
          <div class="filter-group">
            <label for="filter-author">Author</label>
            <select id="filter-author">
              <option value="">Select</option>
{author_options}
            </select>
          </div>
          <div class="filter-group">
            <label for="filter-series">Series</label>
            <select id="filter-series">
              <option value="">Select</option>
{series_options}
            </select>
          </div>
        </div>
        <div class="search-input-wrap">
          <input id="nt-search" type="search" placeholder="enter search text here (title, author, or Bible ref e.g. Is. 43.6, 1 Cor. 13.4, Rom 8:28)" aria-label="Search articles">
        </div>
        <div class="search-actions">
          <button type="submit" class="btn-search">Search Articles</button>
          <button type="button" id="btn-reset" class="btn-reset">Reset</button>
          <span id="ref-badge" class="ref-badge"></span>
        </div>
      </form>
    </section>

    <section class="card" aria-label="Articles list">
      <div class="articles-header">
        <h1>Articles</h1>
        <div class="sort-bar" role="group" aria-label="Sort articles">
          Sort By:
          <button type="button" data-sort="year" class="active">Year</button>
          <span class="sep">|</span>
          <button type="button" data-sort="writer">Writer</button>
          <span class="sep">|</span>
          <button type="button" data-sort="category">Category</button>
        </div>
      </div>
      <div class="results-meta">
        <div id="count-line">{stats["total_articles"]} articles found</div>
        <div id="page-line">Page 1 out of 1</div>
      </div>
      <div id="articles-list"></div>
      <div id="pagination" class="pagination" aria-label="Pagination"></div>
    </section>
  </div>

  <script>
    const ARTICLES = {articles_json};
    const BOOK_ALIASES = {alias_json};
    const BOOK_ALT = {book_alt_json};
    const SCRIPTURE_QUERY_RE = new RegExp(
      "(?:^|[^A-Za-z0-9_])(" + BOOK_ALT + ")\\\\.?\\\\s*(\\\\d{{1,3}})(?:[:\\\\.](\\\\d{{1,3}}))?(?=$|[^A-Za-z0-9_])",
      "i"
    );

    function normalizeBookKey(raw) {{
      const k = raw.trim().toLowerCase().replace(/\\./g, "").replace(/\\s+/g, " ");
      if (BOOK_ALIASES[k]) return BOOK_ALIASES[k];
      const compact = k.replace(/\\s+/g, "");
      return BOOK_ALIASES[compact] || null;
    }}

    function normalizeScriptureQuery(query) {{
      if (!query) return null;
      const m = query.trim().match(SCRIPTURE_QUERY_RE);
      if (!m) return null;
      const book = normalizeBookKey(m[1]);
      if (!book) return null;
      const chapter = parseInt(m[2], 10);
      if (!chapter || chapter < 1 || chapter > 150) return null;
      if (m[3] !== undefined) {{
        const verse = parseInt(m[3], 10);
        return book + " " + chapter + ":" + verse;
      }}
      return book + " " + chapter;
    }}

    function escHtml(s) {{
      return String(s || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    (function initPortal() {{
      const PAGE_SIZE = 10;
      let sortMode = "year";
      let currentPage = 1;
      let filtered = ARTICLES.slice();

      const form = document.getElementById("search-form");
      const yearSel = document.getElementById("filter-year");
      const authorSel = document.getElementById("filter-author");
      const seriesSel = document.getElementById("filter-series");
      const input = document.getElementById("nt-search");
      const resetBtn = document.getElementById("btn-reset");
      const refBadge = document.getElementById("ref-badge");
      const countLine = document.getElementById("count-line");
      const pageLine = document.getElementById("page-line");
      const listEl = document.getElementById("articles-list");
      const pagEl = document.getElementById("pagination");
      const sortBtns = Array.from(document.querySelectorAll(".sort-bar button[data-sort]"));

      function applySort(arr) {{
        return arr.slice().sort((a, b) => {{
          if (sortMode === "writer") {{
            const c = (a.author || "").localeCompare(b.author || "");
            if (c !== 0) return c;
          }} else if (sortMode === "category") {{
            const c = (a.group || "").localeCompare(b.group || "");
            if (c !== 0) return c;
          }}
          if (b.year !== a.year) return b.year - a.year;
          if (a.month !== b.month) return a.month - b.month;
          return (a.title || "").localeCompare(b.title || "");
        }});
      }}

      function render() {{
        const total = filtered.length;
        const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
        if (currentPage > totalPages) currentPage = totalPages;

        countLine.textContent = total.toLocaleString() + " article" + (total === 1 ? "" : "s") + " found";
        pageLine.textContent = "Page " + currentPage + " out of " + totalPages;

        if (total === 0) {{
          listEl.innerHTML = '<div class="empty-state">No articles match your current filter or search query.</div>';
          pagEl.innerHTML = "";
          return;
        }}

        const start = (currentPage - 1) * PAGE_SIZE;
        const slice = filtered.slice(start, start + PAGE_SIZE);
        listEl.innerHTML = slice.map((a) => (
          '<article class="article-item">' +
            '<h2><a href="' + escHtml(a.href) + '">' + escHtml(a.title) + '</a></h2>' +
            '<p class="article-meta">' +
              '<span class="lbl">Author:</span> ' + escHtml(a.author) + ' ' +
              '<span class="lbl">Group:</span> ' + escHtml(a.group) + ' ' +
              '<span class="lbl">Year:</span> ' + escHtml(a.year) +
            '</p>' +
            (a.excerpt ? '<p class="article-excerpt">' + escHtml(a.excerpt) + '</p>' : '') +
          '</article>'
        )).join("");

        // Pagination buttons
        const btns = [];
        btns.push('<button type="button" data-page="' + (currentPage - 1) + '"' + (currentPage === 1 ? ' disabled' : '') + '>&lsaquo; Prev</button>');
        const winStart = Math.max(1, currentPage - 2);
        const winEnd = Math.min(totalPages, currentPage + 2);
        if (winStart > 1) {{
          btns.push('<button type="button" data-page="1">1</button>');
          if (winStart > 2) btns.push('<span class="ref-badge">&hellip;</span>');
        }}
        for (let p = winStart; p <= winEnd; p++) {{
          btns.push('<button type="button" data-page="' + p + '"' + (p === currentPage ? ' class="active"' : '') + '>' + p + '</button>');
        }}
        if (winEnd < totalPages) {{
          if (winEnd < totalPages - 1) btns.push('<span class="ref-badge">&hellip;</span>');
          btns.push('<button type="button" data-page="' + totalPages + '">' + totalPages + '</button>');
        }}
        btns.push('<button type="button" data-page="' + (currentPage + 1) + '"' + (currentPage === totalPages ? ' disabled' : '') + '>Next &rsaquo;</button>');
        pagEl.innerHTML = btns.join("");
      }}

      function runSearch() {{
        const y = yearSel.value;
        const auth = authorSel.value;
        const ser = seriesSel.value;
        const raw = (input.value || "").trim();
        const canonicalRef = normalizeScriptureQuery(raw);
        const needle = raw.toLowerCase();

        filtered = ARTICLES.filter((a) => {{
          if (y && String(a.year) !== y) return false;
          if (auth && a.author !== auth) return false;
          if (ser && a.group !== ser) return false;
          if (!raw) return true;
          if (canonicalRef && a.refs && a.refs.indexOf(canonicalRef) !== -1) {{
            return true;
          }}
          const blob = (a.title + " " + a.author + " " + a.group + " " + a.year + " " + (a.excerpt || "")).toLowerCase();
          return blob.indexOf(needle) !== -1;
        }});

        filtered = applySort(filtered);
        currentPage = 1;

        if (canonicalRef) {{
          refBadge.innerHTML = "Normalized Scripture ref: <strong>" + escHtml(canonicalRef) + "</strong>";
        }} else {{
          refBadge.textContent = "";
        }}
        render();
      }}

      form.addEventListener("submit", (e) => {{
        e.preventDefault();
        runSearch();
      }});
      yearSel.addEventListener("change", runSearch);
      authorSel.addEventListener("change", runSearch);
      seriesSel.addEventListener("change", runSearch);
      input.addEventListener("input", runSearch);
      resetBtn.addEventListener("click", () => {{
        yearSel.value = "";
        authorSel.value = "";
        seriesSel.value = "";
        input.value = "";
        runSearch();
      }});
      sortBtns.forEach((btn) => {{
        btn.addEventListener("click", () => {{
          sortMode = btn.getAttribute("data-sort");
          sortBtns.forEach((b) => b.classList.toggle("active", b === btn));
          filtered = applySort(filtered);
          currentPage = 1;
          render();
        }});
      }});
      pagEl.addEventListener("click", (e) => {{
        const btn = e.target.closest("button[data-page]");
        if (!btn || btn.disabled) return;
        currentPage = parseInt(btn.getAttribute("data-page"), 10);
        render();
        window.scrollTo({{ top: 0, behavior: "smooth" }});
      }});

      runSearch();
    }})();
  </script>
</body>
</html>
"""


def render_main_index_html(by_year: dict[int, dict], stats: dict, hymn_count: int = 0) -> str:
    """Render main offline navigation page output/index.html."""
    years = sorted(by_year.keys())
    year_range = f"{years[0]}–{years[-1]}" if years else ""
    hymns_card = (
        f'<p>Browse the {hymn_count} standalone hymns printed in <em>Needed Truth</em> '
        f'(including PHSS Hymn 474), with tune, author, and verse formatting.</p>\n'
        f'        <a class="btn" href="hymns.html">Open Hymns ({hymn_count})</a>'
        if hymn_count > 0
        else '<p>Connect your existing <em>Psalms, Hymns and Spiritual Songs</em> index here when placed alongside this archive folder.</p>\n'
        '        <span class="muted">Not found in this workspace</span>'
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Needed Truth Archive — Home</title>
  <style>{_shared_css()}</style>
</head>
<body>
  <div class="page-wrap">
    <nav class="site-nav" aria-label="Archive navigation">
      <a href="index.html" class="active">Archive Home</a>
      <a href="nt_by_year.html">NT by Year</a>
      <a href="hymns.html">Hymns</a>
      <a href="study.html">Study Q&amp;A</a>
      <a href="scripture_audit.html">Scripture Audit</a>
    </nav>

    <header class="page-header">
      <h1>Needed Truth Archive</h1>
      <p class="subtitle">Offline-first historical archive ({year_range}) &middot; {stats["total_articles"]} articles &middot; {stats["unique_keys"]} canonical Scripture keys</p>
    </header>

    <div class="card-grid">
      <div class="nav-card">
        <h2>NT by Year</h2>
        <p>Browse every <em>Needed Truth</em> volume chronologically by year with issue, title, author, volume, page range, and canonical Bible reference search.</p>
        <a class="btn" href="nt_by_year.html">Open NT by Year</a>
      </div>
      <div class="nav-card">
        <h2>Hymns (PHSS &amp; NT)</h2>
        {hymns_card}
      </div>
      <div class="nav-card">
        <h2>Study &amp; Doctrine Q&amp;A</h2>
        <p>Ask doctrinal or practical questions across all {stats["total_articles"]:,} articles and get cited answers with Scripture references.</p>
        <a class="btn" href="study.html">Open Study Q&amp;A</a>
      </div>
      <div class="nav-card">
        <h2>Scripture Index Data</h2>
        <p>Canonical machine-readable indexes covering all 66 Bible books across early and late volumes ({stats["total_citations"]:,} citations).</p>
        <a class="btn" href="scripture_audit.html">View Scripture Index</a>
      </div>
    </div>

    <footer class="page-footer">
      <p>Offline archive navigation &middot; Needed Truth ({year_range}).</p>
    </footer>
  </div>
</body>
</html>
"""


def _ensure_year_review_report(year_dir: Path, year: int, articles: list[dict]) -> None:
    """Generate a basic review_report.md for pre-extracted years (e.g. 2025, 2026) if missing."""
    report_path = year_dir / "review_report.md"
    if report_path.exists():
        return
    vol = articles[0].get("volume", "?") if articles else "?"
    lines = [
        f"# Review Report: Needed Truth Volume {vol} ({year})",
        "- **Source:** Pre-extracted HTML & `index.json`",
        f"- **Detected Articles:** {len(articles)}",
        "",
        "## Articles",
        "",
    ]
    for a in articles:
        lines.append(
            f"- **{a.get('title', '')}** (`{a.get('filename', '')}`) — "
            f"Author: `{a.get('author', 'Unknown')}` | Group: `{a.get('group', '')}` | "
            f"Month: {a.get('month', '?')} | Pages: {a.get('pages', '')}"
        )
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build canonical Scripture & NT-by-Year indexes.")
    parser.add_argument("--output", type=Path, default=Path("output"), help="Archive output directory (default: output)")
    parser.add_argument("--tag-html", action="store_true", help="Non-destructively wrap Scripture refs in existing HTML files with <span data-ref='...'>")
    args = parser.parse_args()

    by_year, scripture_index, stats = collect_articles(args.output, tag_html=args.tag_html)

    # Rebuild master_index.json across all output/<YEAR>/index.json (including 2025 & 2026)
    master_entries: list[dict] = []
    for ydir in sorted(
        (d for d in args.output.iterdir() if d.is_dir() and re.fullmatch(r"\d{4}", d.name)),
        key=lambda p: int(p.name),
    ):
        idx_p = ydir / "index.json"
        if idx_p.exists():
            y_entries = json.loads(idx_p.read_text(encoding="utf-8"))
            master_entries.extend(y_entries)
            _ensure_year_review_report(ydir, int(ydir.name), y_entries)
    (args.output / "master_index.json").write_text(
        json.dumps(master_entries, indent=2), encoding="utf-8"
    )

    (args.output / "nt_by_year_index.json").write_text(
        json.dumps(by_year, indent=2), encoding="utf-8"
    )
    (args.output / "scripture_index.json").write_text(
        json.dumps(scripture_index, indent=2), encoding="utf-8"
    )
    audit_path = write_audit_report(args.output, stats)
    audit_html_path = args.output / "scripture_audit.html"
    audit_html_path.write_text(render_scripture_audit_html(stats), encoding="utf-8")
    nt_html_path = args.output / "nt_by_year.html"
    nt_html_path.write_text(render_nt_by_year_html(by_year, stats), encoding="utf-8")
    hymns_idx_path = args.output / "hymns_index.json"
    hymn_count = len(json.loads(hymns_idx_path.read_text(encoding="utf-8"))) if hymns_idx_path.exists() else 0
    main_index_path = args.output / "index.html"
    main_index_path.write_text(render_main_index_html(by_year, stats, hymn_count=hymn_count), encoding="utf-8")

    print(f"Indexed {stats['total_articles']} articles across {len(stats['years'])} years")
    print(f"Total canonical citations: {stats['total_citations']} ({stats['unique_keys']} unique keys)")
    if args.tag_html:
        print(f"Updated HTML files with data-ref spans: {stats['tagged_files']}")
    print(f"Wrote {nt_html_path}, {main_index_path}, and {audit_path}")


if __name__ == "__main__":
    main()
