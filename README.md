# Needed Truth Archive & Study Q&A

Digital archive and searchable study tool for *Needed Truth* volumes (1888–2026).

## What's in this repository

- `output/` — Generated static HTML archive (`index.html`, `nt_by_year.html`, `hymns.html`, `scripture_audit.html`, and article pages). Ready for **GitHub Pages** or local viewing.
- `study_server.py` — Local Python HTTP & Q&A API server (`http://localhost:8001/` and `/study`) backed by SQLite FTS5.
- `build_study_kb.py` — Builds `study_kb/needed_truth.db` (SQLite FTS5 search index) from the extracted archive.
- `extract_archive.py`, `extract_hymns.py`, `import_docx_2025_2026.py`, `nt_index.py`, `scripture_ref.py` — Extraction, indexing, and Scripture reference parsing pipeline.
- `metadata_overrides.json` — Manual metadata corrections.
- `tests/` — Test suite.

> **Excluded from Git (file-size limits):** Raw source PDFs, zip bundles, `ALLNTs/`, `NT_VOLUMES/`, and the generated `study_kb/needed_truth.db` (117.3 MB).

## Previewing the live site

Once **GitHub Pages** is enabled on the `main` branch (pointing to `/output` or via GitHub Actions), reviewers can browse the full static archive online.

## Running the Study Q&A server locally

```bash
python study_server.py --port 8001
```

Then open:
- Archive Home: `http://localhost:8001/`
- Study Q&A: `http://localhost:8001/study`
- Health check: `http://localhost:8001/api/health`
