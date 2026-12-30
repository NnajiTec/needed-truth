#!/usr/bin/env python3
"""
Extract standalone hymns from Needed Truth PDFs into output/hymns/ and output/hymns.html.
Keeps output/<YEAR>/ regular articles untouched while providing a dedicated Hymns page
linked from output/index.html.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path
from pypdf import PdfReader

from nt_index import _shared_css


# Verified standalone hymns printed in Needed Truth PDFs (non-hymn poetry & prose excluded).
STANDALONE_HYMNS = [
    {
        "id": "1889-03-because-i-may",
        "year": 1889,
        "month": "March",
        "volume": 2,
        "pages": "41",
        "pdf": "NT VOL 2 1889-90 Final.pdf",
        "pdf_pages": [42],
        "title": "Because I May",
        "tune": "",
        "motto": "",
        "author": "W. Blane",
        "phss_note": "",
        "start_marker": "BECAUSE I MAY.",
        "end_marker": "W. BLANE.",
        "stanza_size": 8,
    },
    {
        "id": "1899-05-he-led-them-forth-by-the-right-way",
        "year": 1899,
        "month": "May",
        "volume": 11,
        "pages": "120",
        "pdf": "NT VOL 11 1899 Final.pdf",
        "pdf_pages": [121],
        "title": "He Led Them Forth by the Right Way (Ps. 107:7)",
        "tune": "",
        "motto": "",
        "author": "W. G.",
        "phss_note": "",
        "start_marker": '"HE LED THEM FORTH BY THE RIGHT WAY."',
        "end_marker": "W. G.",
        "stanza_size": 4,
    },
    {
        "id": "1899-11-ps-132-5-8-9",
        "year": 1899,
        "month": "November",
        "volume": 11,
        "pages": "253–254",
        "pdf": "NT VOL 11 1899 Final.pdf",
        "pdf_pages": [253, 254],
        "title": "Ps. 132:5,8-9 (Oh! for the joy, to share the grace)",
        "tune": "",
        "motto": "",
        "author": "E. I.",
        "phss_note": "",
        "start_marker": "PS.132:5,8-9.",
        "end_marker": "E. I.",
        "stanza_size": 4,
    },
    {
        "id": "1900-11-now-and-then",
        "year": 1900,
        "month": "November",
        "volume": 12,
        "pages": "226",
        "pdf": "NT VOL 12 1900 Final.pdf",
        "pdf_pages": [228],
        "title": "Now and Then (1 Cor. 13:9-12)",
        "tune": "",
        "motto": "",
        "author": "David Smith",
        "phss_note": "",
        "start_marker": "(1 COR:13:9-12)",
        "end_marker": "DAVID SMITH.",
        "stanza_size": 4,
    },
    {
        "id": "1901-05-a-song-in-the-night",
        "year": 1901,
        "month": "May",
        "volume": 13,
        "pages": "97",
        "pdf": "NT VOL 13 1901 Final.pdf",
        "pdf_pages": [100],
        "title": "A Song in the Night",
        "tune": "Heber",
        "motto": "",
        "author": "A. F.",
        "phss_note": "",
        "start_marker": "A SONG IN THE NIGHT",
        "end_marker": "A. F.",
    },
    {
        "id": "1901-07-hymn-gathered-o-lord-unto-thee",
        "year": 1901,
        "month": "July",
        "volume": 13,
        "pages": "153",
        "pdf": "NT VOL 13 1901 Final.pdf",
        "pdf_pages": [156],
        "title": "Hymn (Gathered, O Lord, unto Thee)",
        "tune": "AURELIA",
        "motto": "Where two or three are gathered into My Name, there am I in the midst of them.",
        "author": "E. J. O.",
        "phss_note": "",
        "start_marker": "HYMN.",
        "end_marker": "E. J. O.",
    },
    {
        "id": "1902-05-blessed-be-god",
        "year": 1902,
        "month": "May",
        "volume": 14,
        "pages": "105",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [107],
        "title": "Blessed Be God",
        "tune": "RETREAT",
        "motto": "",
        "author": "R. G. D.",
        "phss_note": "",
        "start_marker": "“BLESSED BE GOD.”",
        "end_marker": "R.G.D.",
    },
    {
        "id": "1902-05-rejoice-in-the-lord",
        "year": 1902,
        "month": "May",
        "volume": 14,
        "pages": "115",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [117],
        "title": "Rejoice in the Lord",
        "tune": "ANTICIPATION",
        "motto": "",
        "author": "R. G. D.",
        "phss_note": "",
        "start_marker": "“REJOICE IN THE LORD.”",
        "end_marker": "R.G.D.",
    },
    {
        "id": "1902-07-hymn-o-god-to-thee-our-voice-we-lift",
        "year": 1902,
        "month": "July",
        "volume": 14,
        "pages": "162–163",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [164, 165],
        "title": "Hymn (O God, to Thee our voice we lift)",
        "tune": "",
        "motto": "",
        "author": "C. B.",
        "phss_note": "",
        "start_marker": "HYMN.",
        "end_marker": "C. B.",
        "stanza_size": 6,
    },
    {
        "id": "1902-09-teach-us-o-lord",
        "year": 1902,
        "month": "September",
        "volume": 14,
        "pages": "231",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [233],
        "title": "Teach Us, O Lord",
        "tune": "",
        "motto": "",
        "author": "D. R.",
        "phss_note": "",
        "start_marker": "“TEACH US, O LORD.”",
        "end_marker": "PLEASURE AND TREASURE.",
        "stanza_size": 4,
    },
    {
        "id": "1902-09-pleasure-and-treasure",
        "year": 1902,
        "month": "September",
        "volume": 14,
        "pages": "231",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [233],
        "title": "Pleasure and Treasure",
        "tune": "",
        "motto": "",
        "author": "C. B.",
        "phss_note": "",
        "start_marker": "PLEASURE AND TREASURE.",
        "end_marker": "D.R.",
        "stanza_size": 4,
    },
    {
        "id": "1902-09-troublous-times",
        "year": 1902,
        "month": "September",
        "volume": 14,
        "pages": "232",
        "pdf": "NT VOL 14 1902 Final.pdf",
        "pdf_pages": [234],
        "title": "Troublous Times",
        "tune": "",
        "motto": "",
        "author": "J. M. N.",
        "phss_note": "",
        "start_marker": "TROUBLOUS TIMES.",
        "end_marker": "J. M. N.",
        "stanza_size": 4,
    },
    {
        "id": "1903-04-glory-to-god-in-the-highest",
        "year": 1903,
        "month": "April",
        "volume": 15,
        "pages": "80",
        "pdf": "NT VOL 15 1903 Final.pdf",
        "pdf_pages": [82],
        "title": "Glory to God in the Highest",
        "tune": "Ninety and Nine",
        "motto": "Said I not unto thee, that if thou believedst thou shouldst see the Glory of God?",
        "author": "W. E.",
        "phss_note": "",
        "start_marker": "“GLORY TO GOD IN THE HIGHEST.”",
        "end_marker": "W. E.",
        "stanza_size": 7,
    },
    {
        "id": "1903-11-casting-all-your-care-upon-him",
        "year": 1903,
        "month": "November",
        "volume": 15,
        "pages": "264–265",
        "pdf": "NT VOL 15 1903 Final.pdf",
        "pdf_pages": [266, 267],
        "title": "Casting All Your Care Upon Him, For He Careth for You",
        "tune": "",
        "motto": "",
        "author": "Unknown",
        "phss_note": "",
        "start_marker": "FOR HE CARETH FOR YOU.",
        "end_marker": "Prepared for thee.",
        "include_end_marker": True,
        "stanza_size": 8,
    },
    {
        "id": "1904-08-he-careth-for-you",
        "year": 1904,
        "month": "August",
        "volume": 16,
        "pages": "183",
        "pdf": "NT VOL 16 1904 Final.pdf",
        "pdf_pages": [185],
        "title": "He Careth for You",
        "tune": "",
        "motto": "",
        "author": "R. S.",
        "phss_note": "",
        "start_marker": "HE CARETH FOR YOU.",
        "end_marker": "R. S.",
        "stanza_size": 4,
    },
    {
        "id": "1917-01-a-hymn-god-is-faithful",
        "year": 1917,
        "month": "Front Matter",
        "volume": 24,
        "pages": "Front Matter (PDF p. 3)",
        "pdf": "NT VOL 24 1917 Final.pdf",
        "pdf_pages": [3],
        "title": "A Hymn (God is faithful, who forgave us)",
        "tune": "",
        "motto": "",
        "author": "C. B.",
        "phss_note": "",
        "start_marker": "A HYMN.",
        "end_marker": "C. B.",
    },
    {
        "id": "1917-12-a-hymn-for-saturday-night-prayer-meeting",
        "year": 1917,
        "month": "December",
        "volume": 24,
        "pages": "248",
        "pdf": "NT VOL 24 1917 Final.pdf",
        "pdf_pages": [251],
        "title": "A Hymn for Saturday Night Prayer Meeting",
        "tune": "",
        "motto": "",
        "author": "Unknown",
        "phss_note": "PHSS Hymn 474",
        "start_marker": "A HYMN",
        "end_marker": "Amen.",
        "include_end_marker": True,
        "stanza_size": 6,
    },
    {
        "id": "1922-10-joy-after-sorrow",
        "year": 1922,
        "month": "October",
        "volume": 29,
        "pages": "179",
        "pdf": "NT VOL 29 1922 Final.pdf",
        "pdf_pages": [181],
        "title": "Joy After Sorrow",
        "tune": "",
        "motto": "",
        "author": "S. Easton",
        "phss_note": "",
        "start_marker": "JOY AFTER SORROW.",
        "end_marker": "S. EASTON.",
        "stanza_size": 4,
    },
    {
        "id": "1928-04-i-travel-through-a-desert-wide",
        "year": 1928,
        "month": "April",
        "volume": 35,
        "pages": "64",
        "pdf": "NT VOL 35 1928 Final.pdf",
        "pdf_pages": [67],
        "title": "I Travel Through a Desert Wide",
        "tune": "",
        "motto": "",
        "author": "John Newton (1779)",
        "phss_note": "",
        "start_marker": "Η. E.",
        "end_marker": "JOHN NEWTON,1779.",
        "stanza_size": 4,
    },
    {
        "id": "1929-07-brought-safely-by-his-hand-thus-far",
        "year": 1929,
        "month": "July",
        "volume": 36,
        "pages": "112",
        "pdf": "NT VOL 36 1929 Final.pdf",
        "pdf_pages": [115],
        "title": "Brought Safely by His Hand Thus Far",
        "tune": "",
        "motto": "",
        "author": "John Newton (1779)",
        "phss_note": "",
        "start_marker": "J.M.",
        "end_marker": "John Newton, 1779.",
        "stanza_size": 4,
    },
    {
        "id": "1929-12-rest-in-the-lord",
        "year": 1929,
        "month": "December",
        "volume": 36,
        "pages": "189",
        "pdf": "NT VOL 36 1929 Final.pdf",
        "pdf_pages": [192],
        "title": "Rest in the Lord (Ps. 37:7)",
        "tune": "",
        "motto": "",
        "author": "Unknown",
        "phss_note": "",
        "start_marker": "PS.37:7.",
        "end_marker": "JOTTINGS.",
        "stanza_size": 4,
    },
    {
        "id": "1930-09-oh-may-that-mind-in-us-be-found",
        "year": 1930,
        "month": "September",
        "volume": 37,
        "pages": "144",
        "pdf": "NT VOL 37 1930 Final.pdf",
        "pdf_pages": [148],
        "title": "Oh, May That Mind in Us Be Found",
        "tune": "",
        "motto": "",
        "author": "Unknown",
        "phss_note": "",
        "start_marker": "GEO. E. STOCKWELL.",
        "end_marker": "From pride and envy free.",
        "include_end_marker": True,
        "stanza_size": 4,
    },
    {
        "id": "1930-11-the-saints-should-never-be-dismayd",
        "year": 1930,
        "month": "November",
        "volume": 37,
        "pages": "176",
        "pdf": "NT VOL 37 1930 Final.pdf",
        "pdf_pages": [180],
        "title": "The Saints Should Never Be Dismay'd",
        "tune": "",
        "motto": "",
        "author": "William Cowper",
        "phss_note": "",
        "start_marker": "J.M.",
        "end_marker": "But cannot come too late.",
        "include_end_marker": True,
        "stanza_size": 4,
    },
    {
        "id": "1930-12-lord-thy-word-abideth",
        "year": 1930,
        "month": "December",
        "volume": 37,
        "pages": "192",
        "pdf": "NT VOL 37 1930 Final.pdf",
        "pdf_pages": [196],
        "title": "Lord, Thy Word Abideth",
        "tune": "",
        "motto": "",
        "author": "H. W. Baker",
        "phss_note": "",
        "start_marker": "J.M.",
        "end_marker": "Evermore be near Thee.",
        "include_end_marker": True,
        "stanza_size": 4,
    },
    {
        "id": "1931-01-awake-my-soul-stretch-every-nerve",
        "year": 1931,
        "month": "January",
        "volume": 38,
        "pages": "20",
        "pdf": "NT VOL 38 1931 Final.pdf",
        "pdf_pages": [24],
        "title": "Awake, My Soul, Stretch Every Nerve",
        "tune": "",
        "motto": "",
        "author": "Philip Doddridge",
        "phss_note": "",
        "start_marker": "W. LEWIS.",
        "end_marker": "Doddridge.",
        "stanza_size": 4,
    },
    {
        "id": "1941-11-christ-and-him-crucified",
        "year": 1941,
        "month": "November",
        "volume": 48,
        "pages": "198",
        "pdf": "NT VOL 48 1941.pdf",
        "pdf_pages": [201],
        "title": "Christ and Him Crucified (1 Cor. 2:2)",
        "tune": "",
        "motto": "",
        "author": "J. Belton",
        "phss_note": "",
        "start_marker": "(1 Cor.2:2).",
        "end_marker": "J. BELTON.",
        "stanza_size": 4,
    },
    {
        "id": "1949-06-he-is-able",
        "year": 1949,
        "month": "June",
        "volume": 56,
        "pages": "82",
        "pdf": "NT VOL 56 1949.pdf",
        "pdf_pages": [83],
        "title": "He Is Able",
        "tune": "",
        "motto": "",
        "author": "A. G. Jarvis",
        "phss_note": "",
        "start_marker": '"HE IS ABLE."',
        "end_marker": "A. G. JARVIS.",
        "stanza_size": 8,
    },
    {
        "id": "1950-02-joy-unspeakable",
        "year": 1950,
        "month": "February",
        "volume": 57,
        "pages": "32",
        "pdf": "NT VOL 57 1950.pdf",
        "pdf_pages": [33],
        "title": "Joy Unspeakable",
        "tune": "",
        "motto": "",
        "author": "John M'Culloch",
        "phss_note": "",
        "start_marker": "JOY UNSPEAKABLE.",
        "end_marker": "JOHN M'CULLOCH.",
        "stanza_size": 4,
    },
    {
        "id": "1969-04-for-heavenly-things",
        "year": 1969,
        "month": "April",
        "volume": 76,
        "pages": "49",
        "pdf": "NT VOL 76 1969.pdf",
        "pdf_pages": [50],
        "title": "For Heavenly Things",
        "tune": "",
        "motto": "",
        "author": "M. M. B.",
        "phss_note": "",
        "start_marker": "For Heavenly Things",
        "end_marker": "M.M.B.",
        "stanza_size": 4,
    },
    {
        "id": "1969-04-aspirations",
        "year": 1969,
        "month": "April",
        "volume": 76,
        "pages": "64",
        "pdf": "NT VOL 76 1969.pdf",
        "pdf_pages": [65],
        "title": "Aspirations",
        "tune": "",
        "motto": "",
        "author": "F. R. Havergal (1858)",
        "phss_note": "",
        "start_marker": "Aspirations",
        "end_marker": "F. R. Havergal (1858)",
        "stanza_size": 4,
    },
    {
        "id": "1969-05-not-your-own",
        "year": 1969,
        "month": "May",
        "volume": 76,
        "pages": "65",
        "pdf": "NT VOL 76 1969.pdf",
        "pdf_pages": [66],
        "title": "Not Your Own",
        "tune": "",
        "motto": "",
        "author": "F. R. Havergal",
        "phss_note": "",
        "start_marker": "Not your own",
        "end_marker": "F. R. Havergal",
        "stanza_size": 8,
    },
    {
        "id": "1969-09-our-lord-is-now-rejected",
        "year": 1969,
        "month": "September",
        "volume": 76,
        "pages": "144",
        "pdf": "NT VOL 76 1969.pdf",
        "pdf_pages": [145],
        "title": "Our Lord Is Now Rejected",
        "tune": "",
        "motto": "",
        "author": "Unknown",
        "phss_note": "",
        "start_marker": "Glasgow G. Jarvie",
        "end_marker": "By-and-by!",
        "include_end_marker": True,
        "stanza_size": 8,
    },
    {
        "id": "1988-06-close-of-day",
        "year": 1988,
        "month": "June",
        "volume": 95,
        "pages": "96",
        "pdf": "NT VOL 95 1988.pdf",
        "pdf_pages": [97],
        "title": "Close of Day",
        "tune": "",
        "motto": "",
        "author": "Ellen J. Bairnson",
        "phss_note": "",
        "start_marker": "Close of Day",
        "end_marker": "Ellen J. Bairnson.",
        "stanza_size": 4,
    },
    {
        "id": "1988-11-praising",
        "year": 1988,
        "month": "November",
        "volume": 95,
        "pages": "176",
        "pdf": "NT VOL 95 1988.pdf",
        "pdf_pages": [177],
        "title": "Praising (Praise the Lord, I love my Saviour)",
        "tune": "",
        "motto": "",
        "author": "Ellen J. Bairnson",
        "phss_note": "",
        "start_marker": "Praising",
        "end_marker": "Ellen J. Bairnson.",
        "stanza_size": 4,
    },
]

RUNNING_HDR_RE = re.compile(
    r"^(?:Needed\s+Truth\s+\d{4},?\s*page\s+\d+|\d{4}\s*[-–]\s*\d+)$",
    re.IGNORECASE,
)


def _clean_line(line: str) -> str:
    s = re.sub(r"\s{2,}", " ", line.strip())
    s = s.replace("That-guilty", "That guilty")
    s = s.replace("that -we", "that we")
    s = s.replace("’through", "through")
    s = s.replace("bless. Thee", "bless Thee")
    s = s.replace("In spirit We", "In spirit we")
    s = re.sub(r"^\-\s+(?=We have in Him)", "", s)
    return s


def _extract_hymn_stanzas(spec: dict) -> list[list[str]]:
    reader = PdfReader(spec["pdf"])
    raw_lines: list[str] = []
    for pno in spec["pdf_pages"]:
        txt = reader.pages[pno - 1].extract_text() or ""
        raw_lines.extend(txt.splitlines())

    started = False
    body_lines: list[str] = []
    for raw in raw_lines:
        s = _clean_line(raw)
        if not started:
            if spec["start_marker"] in s:
                started = True
            continue
        if not s:
            if body_lines and body_lines[-1] != "":
                body_lines.append("")
            continue
        if RUNNING_HDR_RE.match(s):
            continue
        if re.match(r"^(?:\(?Tune[,:\s—-]+)", s, re.IGNORECASE):
            continue
        if spec["title"].startswith("A Hymn for Saturday Night") and s == "FOR SATURDAY NIGHT PRAYER MEETING.":
            continue
        if spec["motto"] and (s in spec["motto"] or spec["motto"] in s or s.startswith("“Said I not unto thee") or s.startswith("Glory of God?”")):
            continue
        if spec["end_marker"] in s:
            if spec.get("include_end_marker"):
                body_lines.append(s)
            break
        body_lines.append(s)

    non_empty = [ln for ln in body_lines if ln]
    stanza_size = spec.get("stanza_size") or 4
    if not spec.get("stanza_size") and "" in body_lines and sum(1 for ln in body_lines if ln == "") >= 2:
        stanzas: list[list[str]] = []
        cur: list[str] = []
        for ln in body_lines:
            if ln == "":
                if cur:
                    stanzas.append(cur)
                    cur = []
            else:
                cur.append(ln)
        if cur:
            stanzas.append(cur)
        return stanzas

    stanzas = []
    for i in range(0, len(non_empty), stanza_size):
        chunk = non_empty[i : i + stanza_size]
        if chunk == ["Amen."] and stanzas:
            stanzas[-1].append("Amen.")
        else:
            stanzas.append(chunk)
    return stanzas


def _render_hymn_html(spec: dict, stanzas: list[list[str]]) -> str:
    title_esc = html.escape(spec["title"])
    author_esc = html.escape(spec["author"])
    meta_bits = [f"By {author_esc}"]
    if spec["tune"]:
        meta_bits.append(f"Tune: {html.escape(spec['tune'])}")
    if spec["phss_note"]:
        meta_bits.append(html.escape(spec["phss_note"]))
    meta_bits.append(
        f"Needed Truth, Volume {spec['volume']}, {spec['month']} {spec['year']}, pp. {spec['pages']}"
    )
    meta_line = " &middot; ".join(meta_bits)

    motto_html = ""
    if spec["motto"]:
        motto_html = f'      <p class="motto"><em>“{html.escape(spec["motto"])}”</em></p>\n'

    stanza_html_parts = []
    for idx, stanza in enumerate(stanzas, 1):
        lines = "<br>\n        ".join(html.escape(line) for line in stanza)
        stanza_html_parts.append(
            f'      <blockquote class="verse"><p><strong>{idx}.</strong> {lines}</p></blockquote>'
        )
    body_html = "\n".join(stanza_html_parts)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="author" content="{author_esc}">
  <meta name="year" content="{spec['year']}">
  <meta name="source" content="Needed Truth, Volume {spec['volume']}, {spec['month']} {spec['year']}, pp. {spec['pages']}">
  <title>{title_esc} — Needed Truth Hymns</title>
  <style>
    body {{ font-family: Georgia, serif; line-height: 1.7; max-width: 740px; margin: 2rem auto; padding: 0 1.2rem; color: #222; background: #fcfbf8; }}
    h1 {{ color: #1f3a52; margin-bottom: 0.35rem; }}
    .meta {{ color: #555; font-size: 0.95rem; margin-bottom: 1.4rem; padding-bottom: 0.8rem; border-bottom: 1px solid #ddd6c8; }}
    .nav {{ margin-bottom: 1.2rem; font-size: 0.9rem; }}
    .nav a {{ color: #1f3a52; text-decoration: none; margin-right: 1rem; }}
    .nav a:hover {{ text-decoration: underline; }}
    .motto {{ color: #444; margin-bottom: 1.2rem; }}
    blockquote.verse {{ margin: 1rem 0; padding: 0.55rem 1rem; border-left: 3px solid #9d5e24; background: #f6f2e9; }}
    blockquote.verse p {{ margin: 0; }}
    footer {{ margin-top: 2rem; padding-top: 0.8rem; border-top: 1px solid #ddd6c8; color: #666; font-size: 0.88rem; }}
  </style>
</head>
<body>
  <div class="nav">
    <a href="../hymns.html">&larr; Back to Hymns</a>
    <a href="../index.html">Archive Home</a>
    <a href="../nt_by_year.html">NT by Year</a>
  </div>
  <article>
    <header>
      <h1>{title_esc}</h1>
      <div class="meta">{meta_line}</div>
    </header>
{motto_html}{body_html}
    <footer>
      <p>Source: Needed Truth, Volume {spec['volume']}, {spec['month']} {spec['year']}, pp. {spec['pages']}.</p>
    </footer>
  </article>
</body>
</html>
"""


def _render_hymns_index_html(entries: list[dict]) -> str:
    payload = json.dumps(entries, ensure_ascii=False)
    years = sorted({e["year"] for e in entries})
    year_opts = "\n".join(f'          <option value="{y}">{y}</option>' for y in years)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Hymns in Needed Truth (PHSS)</title>
  <style>{_shared_css()}</style>
</head>
<body>
  <div class="page-wrap">
    <nav class="site-nav" aria-label="Archive navigation">
      <a href="index.html">Archive Home</a>
      <a href="nt_by_year.html">NT by Year</a>
      <a href="hymns.html" class="active">Hymns</a>
      <a href="study.html">Study Q&amp;A</a>
      <a href="scripture_audit.html">Scripture Audit</a>
    </nav>

    <header class="page-header">
      <h1>Hymns in <em>Needed Truth</em></h1>
      <p class="subtitle">{len(entries)} standalone hymns printed in <em>Needed Truth</em> (including PHSS Hymn 474) &middot; Non-hymn poetry excluded</p>
    </header>

    <section class="search-panel">
      <form id="hymn-search-form" class="search-row">
        <input id="q" type="search" placeholder="Search by title, first line, tune, author, or PHSS number..." aria-label="Search hymns">
        <select id="year-filter" aria-label="Filter by year">
          <option value="">All Years</option>
{year_opts}
        </select>
        <button type="button" id="reset-btn" class="btn-secondary">Reset</button>
      </form>
    </section>

    <div id="results-count" class="results-meta"></div>
    <ul id="hymn-list" class="article-list"></ul>

    <footer class="page-footer">
      <p>Offline archive navigation &middot; Standalone hymns from <em>Needed Truth</em>.</p>
    </footer>
  </div>

  <script>
    (function() {{
      const DATA = {payload};
      const qEl = document.getElementById("q");
      const yearEl = document.getElementById("year-filter");
      const resetEl = document.getElementById("reset-btn");
      const countEl = document.getElementById("results-count");
      const listEl = document.getElementById("hymn-list");

      function esc(s) {{
        return String(s || "").replace(/[&<>"]/g, c => ({{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}})[c]);
      }}

      function render() {{
        const q = qEl.value.trim().toLowerCase();
        const yr = yearEl.value;
        const filtered = DATA.filter(item => {{
          if (yr && String(item.year) !== yr) return false;
          if (!q) return true;
          const hay = [item.title, item.first_line, item.tune, item.author, item.phss_note, item.year, item.month].join(" ").toLowerCase();
          return hay.includes(q);
        }});
        countEl.textContent = `Showing ${{filtered.length}} of ${{DATA.length}} standalone hymns`;
        listEl.innerHTML = filtered.map(item => {{
          const bits = [`Author: ${{esc(item.author)}}`];
          if (item.tune) bits.push(`Tune: ${{esc(item.tune)}}`);
          if (item.phss_note) bits.push(`<strong>${{esc(item.phss_note)}}</strong>`);
          bits.push(`${{esc(item.month)}} ${{item.year}} (Vol. ${{item.volume}}, pp. ${{esc(item.pages)}})`);
          return `<li class="article-item">
            <a class="article-title" href="hymns/${{esc(item.filename)}}">${{esc(item.title)}}</a>
            <div class="article-meta">${{bits.join(" &middot; ")}}</div>
            <div class="article-excerpt"><em>“${{esc(item.first_line)}}”</em> (${{item.stanzas}} stanzas)</div>
          </li>`;
        }}).join("");
      }}

      qEl.addEventListener("input", render);
      yearEl.addEventListener("change", render);
      resetEl.addEventListener("click", () => {{ qEl.value = ""; yearEl.value = ""; render(); }});
      render();
    }})();
  </script>
</body>
</html>
"""


def main() -> None:
    out_dir = Path("output")
    hymns_dir = out_dir / "hymns"
    hymns_dir.mkdir(parents=True, exist_ok=True)

    entries: list[dict] = []
    for spec in STANDALONE_HYMNS:
        stanzas = _extract_hymn_stanzas(spec)
        filename = f"{spec['id']}.html"
        (hymns_dir / filename).write_text(_render_hymn_html(spec, stanzas), encoding="utf-8")
        first_line = stanzas[0][0] if stanzas and stanzas[0] else ""
        entries.append(
            {
                "id": spec["id"],
                "title": spec["title"],
                "author": spec["author"],
                "tune": spec["tune"],
                "phss_note": spec["phss_note"],
                "year": spec["year"],
                "month": spec["month"],
                "volume": spec["volume"],
                "pages": spec["pages"],
                "stanzas": len(stanzas),
                "first_line": first_line,
                "filename": filename,
            }
        )

    (out_dir / "hymns_index.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")
    (out_dir / "hymns.html").write_text(_render_hymns_index_html(entries), encoding="utf-8")
    print(f"Extracted {len(entries)} standalone hymns to {hymns_dir} and {out_dir / 'hymns.html'}")


if __name__ == "__main__":
    main()
