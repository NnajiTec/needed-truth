#!/usr/bin/env python3
"""Unit tests for canonical Bible reference normalization and non-destructive HTML tagging."""

import unittest

from scripture_ref import (
    BIBLE_BOOKS,
    BOOK_ALIASES,
    find_references,
    normalize_book,
    normalize_reference,
    tag_html_references,
    tag_plain_text_as_html,
)


class TestScriptureRef(unittest.TestCase):
    def test_all_66_books_present(self) -> None:
        self.assertEqual(len(BIBLE_BOOKS), 66)
        for canonical, _usfm, aliases in BIBLE_BOOKS:
            self.assertEqual(normalize_book(canonical), canonical)
            for alias in aliases:
                self.assertEqual(normalize_book(alias), canonical, f"Alias failed: {alias}")

    def test_requested_sample_variations(self) -> None:
        cases = [
            ("Isa. 43:6", "Isaiah 43:6"),
            ("Isa.43:6", "Isaiah 43:6"),
            ("Is. 43.6", "Isaiah 43:6"),
            ("Isa.43.6", "Isaiah 43:6"),
            ("Isaiah 43:6", "Isaiah 43:6"),
            ("1 Cor. 13.4", "1 Corinthians 13:4"),
            ("1Cor.13:4", "1 Corinthians 13:4"),
            ("Rom 8:28", "Romans 8:28"),
            ("Ro. 8.28", "Romans 8:28"),
            ("Gen. 1:1", "Genesis 1:1"),
            ("Gn.1.1", "Genesis 1:1"),
            ("Matt. 16:21", "Matthew 16:21"),
            ("Mt.16.21", "Matthew 16:21"),
            ("1 Jn 4:2,3", "1 John 4:2"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(normalize_reference(raw), expected)

    def test_multiple_references_in_sentence(self) -> None:
        sample = (
            "Compare Isa. 43:6, Isa.43:6, Is. 43.6, Isa.43.6, "
            "1 Cor. 13.4, and Rom 8:28 in this passage."
        )
        matches = find_references(sample)
        canonicals = [m.canonical for m in matches]
        self.assertEqual(
            canonicals,
            [
                "Isaiah 43:6",
                "Isaiah 43:6",
                "Isaiah 43:6",
                "Isaiah 43:6",
                "1 Corinthians 13:4",
                "Romans 8:28",
            ],
        )
        # Ensure original visible text is preserved when matched
        raws = [m.raw for m in matches]
        self.assertEqual(
            raws,
            ["Isa. 43:6", "Isa.43:6", "Is. 43.6", "Isa.43.6", "1 Cor. 13.4", "Rom 8:28"],
        )

    def test_html_tagging_preserves_visible_text_and_tags(self) -> None:
        original = (
            '<!DOCTYPE html><html><head><title>Study on Isa. 43:6</title>'
            '<meta name="description" content="Notes on Rom 8:28">'
            '<style>.note { content: "Gen. 1:1"; }</style></head>'
            '<body><article><p class="body" title="See 1 Cor. 13.4">'
            'Read Isa. 43:6, Isa.43:6, Is. 43.6, Isa.43.6, 1 Cor. 13.4, and Rom 8:28.'
            '</p></article></body></html>'
        )
        tagged = tag_html_references(original)

        # Must NOT touch <title>, <meta>, <style>, or existing attributes
        self.assertIn("<title>Study on Isa. 43:6</title>", tagged)
        self.assertIn('<meta name="description" content="Notes on Rom 8:28">', tagged)
        self.assertIn('<style>.note { content: "Gen. 1:1"; }</style>', tagged)
        self.assertIn('<p class="body" title="See 1 Cor. 13.4">', tagged)

        # Visible text wrapped with canonical data-ref spans
        self.assertIn('<span data-ref="Isaiah 43:6">Isa. 43:6</span>', tagged)
        self.assertIn('<span data-ref="Isaiah 43:6">Isa.43:6</span>', tagged)
        self.assertIn('<span data-ref="Isaiah 43:6">Is. 43.6</span>', tagged)
        self.assertIn('<span data-ref="Isaiah 43:6">Isa.43.6</span>', tagged)
        self.assertIn('<span data-ref="1 Corinthians 13:4">1 Cor. 13.4</span>', tagged)
        self.assertIn('<span data-ref="Romans 8:28">Rom 8:28</span>', tagged)

        # Idempotent: running again must produce identical output
        self.assertEqual(tag_html_references(tagged), tagged)

    def test_plain_text_tagging_escapes_html(self) -> None:
        out = tag_plain_text_as_html('Compare "Isa. 43:6" & Rom 8:28 <today>')
        self.assertIn('<span data-ref="Isaiah 43:6">Isa. 43:6</span>', out)
        self.assertIn('<span data-ref="Romans 8:28">Rom 8:28</span>', out)
        self.assertIn("&amp;", out)
        self.assertIn("&lt;today&gt;", out)

    def test_alias_map_is_lowercase_clean_dict(self) -> None:
        self.assertIsInstance(BOOK_ALIASES, dict)
        self.assertIn("is", BOOK_ALIASES)
        self.assertEqual(BOOK_ALIASES["is"], "Isaiah")
        self.assertEqual(BOOK_ALIASES["isa"], "Isaiah")
        self.assertEqual(BOOK_ALIASES["gn"], "Genesis")
        self.assertEqual(BOOK_ALIASES["mt"], "Matthew")
        self.assertEqual(BOOK_ALIASES["ro"], "Romans")
        self.assertEqual(BOOK_ALIASES["1cor"], "1 Corinthians")

    def test_false_positive_guards(self) -> None:
        text = "This is 12 years ago, and he am 5 times better, so 2 men went. See pp. 1-8."
        self.assertEqual(find_references(text), [])

    def test_verse_zero_rejected(self) -> None:
        self.assertEqual(find_references("Compare Heb.13:0 and Gen. 1.0 here."), [])

    def test_hymn_verse_line_break_preservation(self) -> None:
        from extract_archive import _build_article, render_html

        items = [
            (1, "SAMPLE ARTICLE."),
            (1, "Timeless and endless, th' eternal I AM,"),
            (1, "Infinite, holy; Jehovah Thy name;"),
            (1, "Glorious name of th' Ineffable Three,"),
            (1, "Changeless Jehovah we bow before Thee."),
        ]
        art = _build_article(items, "Prasher, George", 1930, "37", 1, False, {})
        self.assertIsNotNone(art)
        html_out = render_html(art)
        self.assertIn('<blockquote class="verse"><p>', html_out)
        self.assertIn("<br>", html_out)

    def test_scholarly_abbreviations_preserved(self) -> None:
        from extract_archive import clean_ocr_text

        anomalies: list[str] = []
        cleaned = clean_ocr_text("The word Gk. agnosto appears here.", anomalies)
        self.assertIn("Gk. agnosto", cleaned)

    def test_title_case_byline_and_mixed_case_signature(self) -> None:
        from extract_archive import is_author_signature, parse_byline_author

        self.assertEqual(
            parse_byline_author("By Geoffrey Hydon, North York, Ontario, Canada"),
            "Hydon, Geoffrey",
        )
        self.assertTrue(is_author_signature("W. Laing."))
        self.assertTrue(is_author_signature("J. A. Boswell."))

    def test_part2_continuation_numbered_without_trailing_note(self) -> None:
        from extract_archive import _build_article

        counters: dict[str, int] = {}
        p1 = _build_article([(1, "CHRISTENDOM."), (1, "First part text.")], "Brown, John", 1888, "1", 1, True, counters)
        p2 = _build_article([(17, "CHRISTENDOM."), (17, "Final part text.")], "Brown, John", 1888, "1", 2, False, counters)
        self.assertIsNotNone(p1)
        self.assertIsNotNone(p2)
        self.assertEqual(p1.display_title, "Christendom - Part 1")
        self.assertEqual(p2.display_title, "Christendom - Part 2")
        self.assertEqual(p1.group, p2.group)

    def test_known_section_header_splits_unsigned_article(self) -> None:
        from extract_archive import is_known_section_header

        self.assertTrue(is_known_section_header("PAGES FOR YOUNG BELIEVERS"))
        self.assertTrue(is_known_section_header("JOTTINGS."))
        self.assertFalse(is_known_section_header("THEOLOGICAL TRUTH."))

    def test_title_case_heading_strips_stray_quote_space(self) -> None:
        from extract_archive import title_case_heading

        self.assertEqual(title_case_heading('" THE TRUE GRACE OF GOD."'), '"The True Grace of God."')
        self.assertEqual(title_case_heading('"THE TRUE GRACE OF GOD."'), '"The True Grace of God."')

    def test_author_after_to_be_continued_not_used_as_title(self) -> None:
        from extract_archive import PageData, parse_month_articles

        p = PageData(
            pdf_page=1,
            issue_page=1,
            month=1,
            raw_text="",
            lines=[
                "THE HOLY SPIRIT.",
                "Body paragraph one.",
                "(To be continued.)",
                "G. PRASHER.",
                "THE CHURCH.",
                "Second article body.",
                "JOHN BROWN.",
            ],
        )
        arts = parse_month_articles([p], 1931, "38", 1, {}, [])
        self.assertEqual(len(arts), 2)
        self.assertEqual(arts[0].author, "Prasher, George")
        self.assertEqual(arts[1].title, "The Church")
        self.assertEqual(arts[1].author, "Brown, John")

    def test_invalid_titles_and_series_normalization(self) -> None:
        from extract_archive import is_invalid_title, normalize_series_name

        self.assertTrue(is_invalid_title("12"))
        self.assertTrue(is_invalid_title("Needed Truth 1903, Page 168"))
        self.assertTrue(is_invalid_title("460 Jared 162"))
        self.assertFalse(is_invalid_title("The Christian"))
        self.assertEqual(normalize_series_name("My Cup. -"), "My Cup")
        self.assertEqual(normalize_series_name("My Cup"), "My Cup")

    def test_editorial_and_standalone_poetry_excluded_while_quoted_hymns_kept(self) -> None:
        from extract_archive import _build_article, is_excluded_article

        for title in ("EDITORIAL.", "Editorial Notes", "Editor's Notes", "Notes by the Editor", "From the Editors'desk", "Poem", "Poetry"):
            art = _build_article([(1, title), (1, "Some editorial text.")], "Unknown", 1964, "71", 1, False, {})
            self.assertIsNotNone(art)
            self.assertIsNotNone(is_excluded_article(art), f"Expected {title} to be excluded")

        # Regular prose article with a quoted hymn stanza must NOT be excluded
        prose_with_hymn = _build_article(
            [
                (1, "THE LAMB OF GOD."),
                (1, "We consider the glory of Christ in His finished work upon the cross of Calvary."),
                (1, "Timeless and endless, th' eternal I AM,"),
                (1, "Infinite, holy; Jehovah Thy name;"),
                (1, "Glorious name of th' Ineffable Three,"),
                (1, "Changeless Jehovah we bow before Thee."),
            ],
            "Prasher, George",
            1930,
            "37",
            1,
            False,
            {},
        )
        self.assertIsNotNone(prose_with_hymn)
        self.assertIsNone(is_excluded_article(prose_with_hymn))


if __name__ == "__main__":
    unittest.main()
