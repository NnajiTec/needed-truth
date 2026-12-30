#!/usr/bin/env python3
"""
Build an offline-first Study App Knowledge Base from all extracted Needed Truth articles:
  - study_kb/chunks.jsonl       (section/paragraph chunks with metadata & Scripture refs)
  - study_kb/needed_truth.db    (SQLite FTS5 BM25-indexed database for instant Q&A retrieval)
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
from pathlib import Path


def _clean_text(s: str) -> str:
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s).strip()


def _extract_article_chunks(article: dict, html_path: Path, max_words: int = 340) -> list[dict]:
    raw = html_path.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"</header>(.*?)(?:<nav class=\"series-nav\"|<footer>)", raw, re.S)
    body_html = m.group(1) if m else ""
    if not body_html:
        return []

    elems = re.findall(r"<(p|h2|h3|blockquote)[^>]*>(.*?)</\1>", body_html, re.S)
    chunks: list[dict] = []
    cur_section = ""
    cur_paras: list[str] = []
    cur_refs: list[str] = []
    cur_words = 0

    def flush() -> None:
        nonlocal cur_paras, cur_refs, cur_words
        if not cur_paras:
            return
        text = "\n\n".join(cur_paras)
        # Deduplicate refs preserving order
        seen_refs: list[str] = []
        for r in cur_refs:
            if r not in seen_refs:
                seen_refs.append(r)
        chunks.append(
            {
                "article_id": article.get("id", html_path.stem),
                "year": int(article["year"]),
                "month": int(article.get("month", 1)),
                "pages": str(article.get("pages", "")),
                "title": article.get("title", ""),
                "author": article.get("author", "Unknown"),
                "group_name": article.get("group", ""),
                "filename": f"{article['year']}/{article['filename']}",
                "section": cur_section,
                "scripture_refs": seen_refs,
                "text": text,
                "word_count": cur_words,
            }
        )
        cur_paras = []
        cur_refs = []
        cur_words = 0

    for tag, inner in elems:
        if tag in ("h2", "h3"):
            heading = _clean_text(inner)
            if heading:
                if cur_words >= 80:
                    flush()
                cur_section = heading
            continue

        refs = re.findall(r'data-ref="([^"]+)"', inner)
        txt = _clean_text(inner)
        if not txt:
            continue
        w = len(txt.split())
        if cur_words > 0 and cur_words + w > max_words:
            flush()
        cur_paras.append(txt)
        cur_refs.extend(refs)
        cur_words += w

    flush()
    return chunks


def main() -> None:
    out_dir = Path("output")
    kb_dir = Path("study_kb")
    kb_dir.mkdir(parents=True, exist_ok=True)

    master = json.loads((out_dir / "master_index.json").read_text(encoding="utf-8"))
    jsonl_path = kb_dir / "chunks.jsonl"
    db_path = kb_dir / "needed_truth.db"
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute(
        """
        CREATE TABLE chunks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            article_id TEXT NOT NULL,
            year INTEGER NOT NULL,
            month INTEGER NOT NULL,
            pages TEXT NOT NULL,
            title TEXT NOT NULL,
            author TEXT NOT NULL,
            group_name TEXT NOT NULL,
            filename TEXT NOT NULL,
            section TEXT NOT NULL,
            scripture_refs TEXT NOT NULL,
            text TEXT NOT NULL,
            word_count INTEGER NOT NULL
        );
        """
    )
    conn.execute(
        """
        CREATE VIRTUAL TABLE chunks_fts USING fts5(
            title,
            section,
            group_name,
            author,
            scripture_refs,
            text,
            content='chunks',
            content_rowid='id',
            tokenize='porter unicode61'
        );
        """
    )

    total_chunks = 0
    articles_processed = 0
    batch: list[tuple] = []

    with jsonl_path.open("w", encoding="utf-8") as jf:
        for art in master:
            hp = out_dir / str(art["year"]) / art["filename"]
            if not hp.exists():
                continue
            art_chunks = _extract_article_chunks(art, hp)
            articles_processed += 1
            for ch in art_chunks:
                total_chunks += 1
                jf.write(json.dumps(ch, ensure_ascii=False) + "\n")
                batch.append(
                    (
                        ch["article_id"],
                        ch["year"],
                        ch["month"],
                        ch["pages"],
                        ch["title"],
                        ch["author"],
                        ch["group_name"],
                        ch["filename"],
                        ch["section"],
                        ", ".join(ch["scripture_refs"]),
                        ch["text"],
                        ch["word_count"],
                    )
                )
            if len(batch) >= 1000:
                conn.executemany(
                    """
                    INSERT INTO chunks (
                        article_id, year, month, pages, title, author,
                        group_name, filename, section, scripture_refs, text, word_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    batch,
                )
                batch.clear()

        if batch:
            conn.executemany(
                """
                INSERT INTO chunks (
                    article_id, year, month, pages, title, author,
                    group_name, filename, section, scripture_refs, text, word_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                batch,
            )

    conn.execute("INSERT INTO chunks_fts(chunks_fts) VALUES ('rebuild');")
    conn.execute("CREATE INDEX idx_chunks_year ON chunks(year);")
    conn.commit()
    conn.close()

    db_mb = db_path.stat().st_size / (1024 * 1024)
    print(f"Processed {articles_processed} articles -> {total_chunks} chunks")
    print(f"Wrote {jsonl_path} and {db_path} ({db_mb:.2f} MB)")


if __name__ == "__main__":
    main()
