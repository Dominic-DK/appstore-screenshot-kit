"""Headline fonts must really contain the glyphs they draw, in every script the kit ships."""

from __future__ import annotations

import unittest

from PIL import Image, ImageDraw

from screenshot_kit.fonts import NO_LINE_START, MissingGlyphError, draw_line, load_locale_font, wrap_text

SAMPLES = {
    "ko": "오늘의 기록",
    "en-US": "Your day",
    "ja": "今日の記録",
    "zh-Hans": "今天的记录",
    "ar-SA": "يومك كله",
    "he": "כל ההרגלים",
    "hi": "हर आदत",
    "th": "ทุกนิสัย",
}


def _draw() -> ImageDraw.ImageDraw:
    return ImageDraw.Draw(Image.new("RGB", (1200, 200), "white"))


class FontTests(unittest.TestCase):
    def test_each_script_draws_distinct_glyphs_instead_of_boxes(self) -> None:
        for locale, text in SAMPLES.items():
            with self.subTest(locale=locale):
                font, _ = load_locale_font(locale, 60, bold=True, text=text)
                letters = [c for c in dict.fromkeys(text) if c.isalpha()]
                shapes = {bytes(font.getmask(c)) for c in letters}
                self.assertGreater(len(shapes), len(letters) // 2)

    def test_text_no_font_can_draw_is_an_error(self) -> None:
        with self.assertRaises(MissingGlyphError):
            load_locale_font("ko", 60, bold=True, text="기록 \U0010fffd")

    def test_wrapped_japanese_never_starts_a_line_with_closing_punctuation(self) -> None:
        text = "水分補給から散歩まで、ワンタップで記録できます。「続ける」ことが、いちばん大切です。"
        font, _ = load_locale_font("ja", 40, bold=False, text=text)
        for width in range(160, 620, 20):
            lines = wrap_text(_draw(), text, font, width, "ja")
            self.assertEqual("".join(lines), text)
            self.assertFalse([ln for ln in lines if ln[0] in NO_LINE_START], width)

    def test_right_to_left_lines_hug_the_right_edge(self) -> None:
        for locale, side in (("ar-SA", "right"), ("en-US", "left")):
            im = Image.new("L", (1000, 120), 0)
            font, _ = load_locale_font(locale, 60, bold=True, text=SAMPLES[locale])
            draw_line(ImageDraw.Draw(im), 100, 10, 800, SAMPLES[locale], font=font, fill=255, locale=locale)
            x0, _, x1, _ = im.getbbox()
            self.assertEqual("right" if 900 - x1 < x0 - 100 else "left", side, locale)


if __name__ == "__main__":
    unittest.main()
