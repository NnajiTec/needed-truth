#!/usr/bin/env python3
"""
Localhost Needed Truth Study App & Q&A API Server.
Serves an interactive study Q&A interface at http://localhost:8001/
backed by study_kb/needed_truth.db (SQLite FTS5) and output/ (full article HTMLs).
"""

from __future__ import annotations

import argparse
import html
import json
import mimetypes
import re
import sqlite3
import urllib.parse
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from scripture_ref import find_references


DB_PATH = Path("study_kb/needed_truth.db")
OUTPUT_DIR = Path("output")

STOPWORDS = {
    "a", "about", "according", "all", "am", "an", "and", "any", "are", "as", "at",
    "be", "because", "believe", "believes", "between", "but", "by", "can", "church",
    "churches", "do", "does", "for", "from", "get", "god", "have", "how", "i", "in",
    "information", "is", "it", "know", "me", "more", "of", "on", "or", "our", "say",
    "says", "series", "show", "teach", "teaches", "teaching", "tell", "that", "the",
    "their", "them", "there", "these", "they", "this", "to", "us", "want", "what",
    "when", "where", "which", "who", "why", "will", "with", "would", "you", "your",
}

PHRASE_EXPANSIONS = [
    (r"\binternal\s+security\b", '("eternal security" OR "everlasting life" OR "perish" OR "pluck")'),
    (r"\beternal\s+security\b", '("eternal security" OR "once saved" OR "perseverance" OR "never perish")'),
    (r"\btrinity\b", '(trinity OR triune OR godhead OR "three persons" OR "Father, Son")'),
    (r"\bsex\s+before\s+marriage\b|\bpremarital\b", '(fornication OR immorality OR purity OR chastity OR defile OR marriage)'),
    (r"\bdivorce\b", '(divorce OR divorcement OR "put away" OR "putting away" OR remarriage OR adultery)'),
    (r"\bbaptism\b", '(baptism OR baptize OR baptised OR baptized OR immersion)'),
    (r"\bbreaking\s+of\s+bread\b|\blord'?s\s+supper\b", '("breaking of bread" OR "Lord\'s supper" OR remembrance)'),
    (r"\bfellowship\b|\bchurch\s+of\s+god\b", '("fellowship" OR "church of God" OR "house of God" OR assembly)'),
]

PRESET_TOPICS = [
    {"label": "Eternal Security", "q": "What does the Church of God believe about eternal security?"},
    {"label": "The Trinity", "q": "What does the Church of God believe about the Trinity?"},
    {"label": "Sex Before Marriage & Purity", "q": "What does Needed Truth teach about sex before marriage and moral purity?"},
    {"label": "Divorce & Remarriage", "q": "What does the Church of God teach about divorce and remarriage?"},
    {"label": "The Church of God & Fellowship", "q": "What is the Church of God and reception to fellowship?"},
    {"label": "Baptism", "q": "What is the teaching on baptism of believers?"},
    {"label": "Breaking of Bread", "q": "What is the teaching on the breaking of bread and remembrance?"},
    {"label": "The Lord's Coming", "q": "What does Needed Truth teach about the Lord's coming and rapture?"},
]


def _build_fts_query(raw_query: str) -> tuple[str, list[str], list[str]]:
    """Build an FTS5 query string, highlight terms, and canonical Scripture refs."""
    q = raw_query.strip()
    refs = [r.canonical for r in find_references(q)]

    extra_clauses: list[str] = []
    highlight_terms: list[str] = []
    low = q.lower()

    for pat, expansion in PHRASE_EXPANSIONS:
        if re.search(pat, low):
            extra_clauses.append(expansion)
            for tok in re.findall(r"[a-z]{4,}", expansion.lower()):
                if tok not in highlight_terms:
                    highlight_terms.append(tok)

    # Extract meaningful content words
    words = [w for w in re.findall(r"[a-z0-9']+", low) if len(w) >= 3 and w not in STOPWORDS]
    for w in words:
        if w not in highlight_terms:
            highlight_terms.append(w)

    if extra_clauses:
        fts = " OR ".join(extra_clauses)
        if words:
            word_part = " OR ".join(f'"{w}"' for w in words[:8])
            fts = f"({fts}) OR ({word_part})"
    elif refs:
        fts = " OR ".join(f'"{r}"' for r in refs)
    elif words:
        fts = " AND ".join(f'"{w}"' for w in words[:6])
    else:
        fts = f'"{q}"'

    return fts, highlight_terms, refs


def _best_sentences(text: str, terms: list[str], limit: int = 2) -> list[str]:
    sents = re.split(r"(?<=[.!?])\s+", text.replace("\n", " "))
    scored: list[tuple[int, str]] = []
    for s in sents:
        s_clean = s.strip()
        if len(s_clean) < 40 or len(s_clean) > 360:
            continue
        low = s_clean.lower()
        hits = sum(1 for t in terms if t in low)
        if hits > 0:
            scored.append((hits, s_clean))
    scored.sort(key=lambda x: (-x[0], len(x[1])))
    return [x[1] for x in scored[:limit]]


def query_study_kb(raw_query: str, limit: int = 12) -> dict:
    """Query study_kb/needed_truth.db and return ranked, cited passages + grounded summary."""
    if not DB_PATH.exists():
        return {"error": "study_kb/needed_truth.db not found. Run build_study_kb.py first."}

    fts_query, terms, refs = _build_fts_query(raw_query)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row

    sql = """
        SELECT
            c.id, c.article_id, c.year, c.month, c.pages, c.title,
            c.author, c.group_name, c.filename, c.section,
            c.scripture_refs, c.text, c.word_count,
            bm25(chunks_fts, 4.0, 3.0, 2.0, 1.0, 2.0, 1.0) AS rank
        FROM chunks_fts
        JOIN chunks c ON chunks_fts.rowid = c.id
        WHERE chunks_fts MATCH ?
        ORDER BY rank
        LIMIT 80
    """
    try:
        rows = conn.execute(sql, (fts_query,)).fetchall()
    except sqlite3.OperationalError:
        # Fallback to simple OR query if FTS syntax hits edge punctuation
        safe_words = [w for w in re.findall(r"[a-z0-9]+", raw_query.lower()) if len(w) >= 3 and w not in STOPWORDS]
        fallback = " OR ".join(safe_words[:6]) or '"truth"'
        rows = conn.execute(sql, (fallback,)).fetchall()
    finally:
        conn.close()

    # Deduplicate to 1 best chunk per article_id, preferring diverse years/authors
    seen_articles: set[str] = set()
    results: list[dict] = []
    ref_counter: Counter[str] = Counter()
    key_points: list[dict] = []

    for r in rows:
        aid = r["article_id"]
        if aid in seen_articles:
            continue
        seen_articles.add(aid)

        r_refs = [x.strip() for x in (r["scripture_refs"] or "").split(",") if x.strip()]
        for sr in r_refs:
            ref_counter[sr] += 1

        excerpt_sents = _best_sentences(r["text"], terms, limit=2)
        excerpt = " ".join(excerpt_sents) if excerpt_sents else r["text"][:380] + ("..." if len(r["text"]) > 380 else "")

        item = {
            "article_id": aid,
            "year": r["year"],
            "month": r["month"],
            "pages": r["pages"],
            "title": r["title"],
            "author": r["author"],
            "group": r["group_name"],
            "section": r["section"],
            "filename": r["filename"],
            "scripture_refs": r_refs[:12],
            "excerpt": excerpt,
            "full_chunk": r["text"],
        }
        results.append(item)
        if len(key_points) < 5 and excerpt_sents:
            key_points.append(
                {
                    "quote": excerpt_sents[0],
                    "citation": f"{r['title']} ({r['author']}, {r['year']}, pp. {r['pages']})",
                    "filename": r["filename"],
                }
            )
        if len(results) >= limit:
            break

    top_refs = [ref for ref, _ in ref_counter.most_common(12)]
    return {
        "query": raw_query,
        "fts_query": fts_query,
        "matched_articles": len(results),
        "top_scriptures": top_refs,
        "key_points": key_points,
        "results": results,
    }


def _render_study_html() -> str:
    presets_json = json.dumps(PRESET_TOPICS, ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Needed Truth — Study &amp; Doctrine Q&amp;A</title>
  <style>
    :root {{
      --bg: #f6f4ef;
      --card: #ffffff;
      --ink: #1e242b;
      --muted: #5a6570;
      --navy: #1f3a52;
      --accent: #b85d19;
      --border: #dfd9cc;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      font-family: Georgia, "Times New Roman", serif;
      background: var(--bg);
      color: var(--ink);
      margin: 0;
      padding: 1.1rem 1.25rem 2rem;
      line-height: 1.65;
    }}
    .wrap {{ max-width: 980px; margin: 0 auto; }}
    nav.top {{
      display: flex; flex-wrap: wrap; gap: 1rem; align-items: center;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 0.9rem; margin-bottom: 1rem; padding-bottom: 0.7rem;
      border-bottom: 1px solid var(--border);
    }}
    nav.top a {{ color: var(--navy); text-decoration: none; font-weight: 600; }}
    nav.top a:hover {{ text-decoration: underline; }}
    .hdr-row {{ display: flex; flex-wrap: wrap; justify-content: space-between; align-items: flex-end; gap: 0.75rem; margin-bottom: 0.9rem; }}
    h1 {{ color: var(--navy); margin: 0 0 0.2rem; font-size: 1.7rem; }}
    .sub {{ color: var(--muted); margin: 0; font-size: 0.95rem; }}
    .search-box {{
      background: var(--card); border: 1px solid var(--border); border-radius: 8px;
      padding: 0.95rem; box-shadow: 0 1px 3px rgba(0,0,0,0.04); margin-bottom: 1rem;
    }}
    .search-row {{ display: flex; gap: 0.6rem; flex-wrap: wrap; }}
    .search-row input {{
      flex: 1; min-width: 240px; padding: 0.65rem 0.9rem; font-size: 1rem;
      border: 1px solid #c9c1b2; border-radius: 6px; font-family: inherit;
    }}
    .search-row button {{
      background: var(--navy); color: #fff; border: 0; border-radius: 6px;
      padding: 0.65rem 1.2rem; font-size: 0.95rem; cursor: pointer;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; font-weight: 600;
    }}
    .search-row button:hover {{ background: #162a3d; }}
    .presets {{ display: flex; flex-wrap: wrap; gap: 0.4rem; margin-top: 0.7rem; }}
    .preset-btn {{
      background: #efeae0; color: var(--navy); border: 1px solid var(--border);
      border-radius: 999px; padding: 0.26rem 0.7rem; font-size: 0.8rem; cursor: pointer;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .preset-btn:hover {{ background: #e3dccd; }}
    .summary-card {{
      background: #fffdf8; border: 1px solid var(--border); border-left: 4px solid var(--accent);
      border-radius: 6px; padding: 0.95rem 1.1rem; margin-bottom: 1rem;
    }}
    .summary-card h2 {{ margin: 0 0 0.5rem; color: var(--navy); font-size: 1.12rem; }}
    .chips {{ display: flex; flex-wrap: wrap; gap: 0.35rem; margin-top: 0.45rem; }}
    .chip {{
      background: #eef3f7; color: var(--navy); padding: 0.12rem 0.5rem;
      border-radius: 4px; font-size: 0.8rem;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .result-card {{
      background: var(--card); border: 1px solid var(--border); border-radius: 6px;
      padding: 0.9rem 1.05rem; margin-bottom: 0.8rem;
    }}
    .result-head {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 0.5rem; }}
    .result-title {{
      font-size: 1.06rem; font-weight: 700; color: var(--navy); text-decoration: none;
    }}
    .result-title:hover {{ text-decoration: underline; }}
    .result-meta {{
      color: var(--muted); font-size: 0.84rem; margin: 0.2rem 0 0.45rem;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    }}
    .excerpt {{ margin: 0; font-size: 0.94rem; }}
  </style>
</head>
<body>
  <div class="wrap">
    <nav class="top">
      <a href="/index.html">Archive Home</a>
      <a href="/nt_by_year.html">NT by Year</a>
      <a href="/hymns.html">Hymns</a>
      <a href="/study.html" style="color:#e46134;text-decoration:underline;">Study Q&amp;A</a>
      <a href="/scripture_audit.html">Scripture Audit</a>
      <span style="margin-left:auto;color:#5a6570;">API: <code>/api/ask?q=...</code></span>
    </nav>

    <div class="hdr-row">
      <div>
        <h1>Needed Truth — Study &amp; Doctrine Q&amp;A</h1>
        <p class="sub">Ask any doctrinal or practical question across all 6,990 articles (1888–2026) with cited sources and Scripture references.</p>
      </div>
    </div>

    <section class="search-box">
      <form id="ask-form" class="search-row">
        <input id="q-input" type="search" placeholder="e.g. What does the Church of God believe about eternal security, the Trinity, or divorce?" autofocus>
        <button type="submit">Ask Needed Truth</button>
      </form>
      <div id="presets" class="presets"></div>
    </section>

    <div id="status" style="color:#5a6570;margin-bottom:0.7rem;font-size:0.9rem;"></div>

    <div id="summary"></div>
    <div id="results"></div>
  </div>

  <script>
    (function() {{
      const PRESETS = {presets_json};
      const form = document.getElementById("ask-form");
      const input = document.getElementById("q-input");
      const presetsEl = document.getElementById("presets");
      const statusEl = document.getElementById("status");
      const summaryEl = document.getElementById("summary");
      const resultsEl = document.getElementById("results");

      function esc(s) {{
        return String(s || "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}})[c]);
      }}

      PRESETS.forEach(p => {{
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "preset-btn";
        btn.textContent = p.label;
        btn.addEventListener("click", () => {{
          input.value = p.q;
          ask(p.q);
        }});
        presetsEl.appendChild(btn);
      }});

      async function ask(q) {{
        if (!q.trim()) return;
        statusEl.textContent = "Searching 6,990 Needed Truth articles...";
        summaryEl.innerHTML = "";
        resultsEl.innerHTML = "";
        const resp = await fetch("/api/ask?q=" + encodeURIComponent(q));
        const data = await resp.json();
        if (data.error) {{
          statusEl.textContent = data.error;
          return;
        }}
        statusEl.textContent = `Found ${{data.matched_articles}} top matching articles for "${{data.query}}"`;

        if (data.key_points && data.key_points.length) {{
          const pts = data.key_points.map(kp =>
            `<li>“${{esc(kp.quote)}}” — <a href="/${{esc(kp.filename)}}">${{esc(kp.citation)}}</a></li>`
          ).join("");
          const refs = (data.top_scriptures || []).map(r => `<span class="chip">${{esc(r)}}</span>`).join("");
          summaryEl.innerHTML = `
            <div class="summary-card">
              <h2>Key Teaching Excerpts from <em>Needed Truth</em></h2>
              <ul style="margin:0.4rem 0 0.7rem;padding-left:1.2rem;">${{pts}}</ul>
              ${{refs ? `<div><strong>Frequently Cited Scriptures:</strong><div class="chips">${{refs}}</div></div>` : ""}}
            </div>
          `;
        }}

        resultsEl.innerHTML = (data.results || []).map(item => {{
          const refs = (item.scripture_refs || []).slice(0, 6).map(r => `<span class="chip">${{esc(r)}}</span>`).join("");
          return `
            <article class="result-card">
              <div class="result-head">
                <a class="result-title" href="/${{esc(item.filename)}}">${{esc(item.title)}}</a>
              </div>
              <div class="result-meta">
                By ${{esc(item.author)}} &middot; ${{esc(item.group)}} &middot; ${{item.year}}, pp. ${{esc(item.pages)}}
                ${{item.section ? ` &middot; Section: <em>${{esc(item.section)}}</em>` : ""}}
              </div>
              <p class="excerpt">${{esc(item.excerpt)}}</p>
              ${{refs ? `<div class="chips">${{refs}}</div>` : ""}}
            </article>
          `;
        }}).join("");
      }}

      form.addEventListener("submit", e => {{
        e.preventDefault();
        ask(input.value);
      }});

      input.value = PRESETS[0].q;
      ask(PRESETS[0].q);
    }})();
  </script>
</body>
</html>
"""


class StudyHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, content: str, status: int = 200) -> None:
        body = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = urllib.parse.unquote(parsed.path)

        if path == "/":
            idx = OUTPUT_DIR / "index.html"
            if idx.is_file():
                self._send_html(idx.read_text(encoding="utf-8"))
                return

        if path in ("/study", "/study.html"):
            self._send_html(_render_study_html())
            return

        if path == "/api/health":
            self._send_json({"ok": DB_PATH.exists(), "db": str(DB_PATH)})
            return

        if path == "/api/topics":
            self._send_json({"topics": PRESET_TOPICS})
            return

        if path == "/api/ask":
            qs = urllib.parse.parse_qs(parsed.query)
            q = (qs.get("q") or [""])[0]
            limit = int((qs.get("limit") or ["12"])[0])
            self._send_json(query_study_kb(q, limit=max(1, min(limit, 30))))
            return

        # Serve static archive files from output/ so cited articles & archive links work seamlessly
        rel = path.lstrip("/")
        target = (OUTPUT_DIR / rel).resolve()
        if target.is_file() and str(target).startswith(str(OUTPUT_DIR.resolve())):
            ctype, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        self._send_html("<h1>404 Not Found</h1>", status=404)

    def log_message(self, format: str, *args) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Needed Truth Study Q&A server on localhost.")
    parser.add_argument("--port", type=int, default=8001, help="Port to listen on (default: 8001)")
    args = parser.parse_args()
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), StudyHandler)
    print(f"Needed Truth Study App running at http://localhost:{args.port}/")
    srv.serve_forever()


if __name__ == "__main__":
    main()
