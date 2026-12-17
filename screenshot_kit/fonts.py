"""Locale-aware font selection, glyph-coverage guard, line breaking, and RTL-safe line drawing."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any
import unicodedata

from PIL import ImageDraw, ImageFont, features

from .schema import resolve_locale_spec

SYSTEM_FONTS = "/System/Library/Fonts"

# Scripts whose glyphs must be joined or reordered; drawing them without libraqm yields broken text.
COMPLEX_SCRIPTS = {"ar", "he", "hi", "th"}

# Characters that may not start a line, and characters that may not end one (CJK kinsoku + Thai lead vowels).
NO_LINE_START = set("、。，．・：；？！）］｝」』】〉》〕ー…‥々ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮ,.:;?!)]}%”’")
NO_LINE_END = set("（［｛「『【〈《〔([{“‘" + "เแโใไ")

# A private-use code point no shipping font maps, so its bitmap is the font's "missing glyph" box.
_MISSING_PROBE = "\U0010fffd"
_PROBE_SIZE = 40


class MissingGlyphError(ValueError):
    """Raised when no installed font can draw every character of a marketing string."""


def _candidates(locale: str, *, bold: bool, editorial: bool) -> list[tuple[str, int, str | None]]:
    lang = locale.split("-")[0]
    variation = "Bold" if bold else None
    out: list[tuple[str, int, str | None]] = []
    if lang == "ko":
        out.append((f"{SYSTEM_FONTS}/AppleSDGothicNeo.ttc", 6 if bold else 0, None))
    elif lang == "ja":
        if editorial:
            out.append((f"{SYSTEM_FONTS}/ヒラギノ角ゴシック {'W6' if bold else 'W3'}.ttc", 0, None))
        out.append((f"{SYSTEM_FONTS}/Hiragino Sans GB.ttc", 2 if bold else 0, None))
    elif lang == "zh":
        out.append((f"{SYSTEM_FONTS}/Hiragino Sans GB.ttc", 2 if bold else 0, None))
        out.append((f"{SYSTEM_FONTS}/PingFang.ttc", 2 if bold else 0, None))
    elif lang == "ar":
        out.append((f"{SYSTEM_FONTS}/SFArabicRounded.ttf", 0, variation))
        out.append((f"{SYSTEM_FONTS}/SFArabic.ttf", 0, variation))
        out.append((f"{SYSTEM_FONTS}/GeezaPro.ttc", 1 if bold else 0, None))
    elif lang == "he":
        out.append((f"{SYSTEM_FONTS}/SFHebrewRounded.ttf", 0, variation))
        out.append((f"{SYSTEM_FONTS}/SFHebrew.ttf", 0, variation))
    elif lang == "hi":
        out.append((f"{SYSTEM_FONTS}/Kohinoor.ttc", 3 if bold else 0, None))
        out.append((f"{SYSTEM_FONTS}/Supplemental/ITFDevanagari.ttc", 1 if bold else 0, None))
    elif lang == "th":
        out.append((f"{SYSTEM_FONTS}/Supplemental/Thonburi.ttc", 1 if bold else 0, None))
        out.append((f"{SYSTEM_FONTS}/ThonburiUI.ttc", 0, variation))

    if editorial:
        out.append((f"{SYSTEM_FONTS}/Avenir Next.ttc", 0 if bold else 7, None))
    out.append((f"{SYSTEM_FONTS}/SFNSRounded.ttf", 0, variation))
    out.append((f"{SYSTEM_FONTS}/SFNS.ttf", 0, variation))
    out.append((f"{SYSTEM_FONTS}/Supplemental/Arial{' Bold' if bold else ''}.ttf", 0, None))
    out.append((f"{SYSTEM_FONTS}/Supplemental/Arial Unicode.ttf", 0, None))
    return out


def _open(path: str, index: int, variation: str | None, size: int) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(path, size=size, index=index)
    if variation:
        try:
            font.set_variation_by_name(variation)
        except (OSError, ValueError, AttributeError):
            pass
    return font


@lru_cache(maxsize=None)
def _probe(path: str, index: int) -> tuple[ImageFont.FreeTypeFont, bytes]:
    font = ImageFont.truetype(path, size=_PROBE_SIZE, index=index)
    return font, bytes(font.getmask(_MISSING_PROBE))


@lru_cache(maxsize=None)
def _has_glyph(path: str, index: int, char: str) -> bool:
    font, missing = _probe(path, index)
    return not missing or bytes(font.getmask(char)) != missing


def missing_glyphs(path: str, index: int, text: str) -> str:
    """Return the characters of `text` this font would draw as an empty box."""
    wanted = {c for c in text if not c.isspace() and unicodedata.category(c) not in ("Cf", "Cc")}
    return "".join(sorted(c for c in wanted if not _has_glyph(path, index, c)))


def load_locale_font(
    locale: str,
    size: int,
    *,
    bold: bool = False,
    editorial: bool = False,
    text: str | None = None,
) -> tuple[ImageFont.FreeTypeFont, dict[str, Any]]:
    """Load the first locale-appropriate font that can draw every character of `text`, with provenance.

    Fails closed with `MissingGlyphError` instead of shipping empty boxes when no installed font covers the copy.
    """
    if text and locale.split("-")[0] in COMPLEX_SCRIPTS and not features.check("raqm"):
        raise RuntimeError(
            f"Pillow was built without working libraqm, so {locale} letters would be unjoined or reversed. "
            "Install FriBidi (macOS: `brew install fribidi`) and retry."
        )
    closest: tuple[str, str] | None = None
    installed = False
    for path, index, variation in _candidates(locale, bold=bold, editorial=editorial):
        if not Path(path).is_file():
            continue
        try:
            font = _open(path, index, variation, size)
        except OSError:
            continue
        installed = True
        lacking = missing_glyphs(path, index, text) if text else ""
        if not lacking:
            return font, {"path": path, "index": index, "name": list(font.getname())}
        if closest is None or len(lacking) < len(closest[0]):
            closest = (lacking, path)

    if installed and closest:
        raise MissingGlyphError(
            f"No installed font can draw {closest[0]!r} in {locale} copy {text!r}. "
            "Remove those characters (emoji are not supported) or rewrite the line."
        )
    fallback = ImageFont.load_default(size=size)
    return fallback, {"path": "PIL.default", "index": 0, "name": ["default", "Regular"]}


def _breakable_units(paragraph: str) -> list[str]:
    """Split text without word spaces into units that may be separated by a line break."""
    units: list[str] = []
    for char in paragraph:
        prev = units[-1] if units else ""
        glued = bool(prev) and (
            unicodedata.category(char).startswith("M")
            or char in NO_LINE_START
            or prev[-1] in NO_LINE_END
            or (char.isascii() and char.isalnum() and prev[-1].isascii() and prev[-1].isalnum())
        )
        if glued:
            units[-1] += char
        else:
            units.append(char)
    return units


def wrap_text(draw: ImageDraw.ImageDraw, text: str, fnt: ImageFont.ImageFont, max_width: int, locale: str) -> list[str]:
    """Wrap copy at word boundaries, or at legal character boundaries for scripts without spaces."""
    charwise = resolve_locale_spec(locale).char_wrap
    sep = "" if charwise else " "
    lines: list[str] = []
    for paragraph in text.split("\n"):
        cur = ""
        for unit in _breakable_units(paragraph) if charwise else paragraph.split(" "):
            cand = f"{cur}{sep}{unit}" if cur else unit
            if cur and draw.textlength(cand, font=fnt) > max_width:
                lines.append(cur.rstrip())
                cur = unit.lstrip()
            else:
                cur = cand
        if cur:
            lines.append(cur)
    return lines


def fit_headline(
    draw: ImageDraw.ImageDraw,
    title: str,
    locale: str,
    max_width: int,
    *,
    start_size: int,
    min_size: int,
    max_lines: int = 3,
    editorial: bool = False,
) -> tuple[ImageFont.FreeTypeFont, dict[str, Any], int, list[str]]:
    """Shrink a headline until it fits `max_lines`; raise instead of going below `min_size`."""
    for size in range(start_size, min_size - 1, -2):
        fnt, meta = load_locale_font(locale, size, bold=True, editorial=editorial, text=title)
        lines = wrap_text(draw, title, fnt, max_width, locale)
        if len(lines) <= max_lines and all(draw.textlength(t, font=fnt) <= max_width for t in lines):
            return fnt, meta, size, lines
    raise ValueError(f"Headline overflow for {locale}: {title!r} (exceeds {max_lines} lines at min_size={min_size})")


def draw_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    max_width: int,
    line: str,
    *,
    font: ImageFont.ImageFont,
    fill: Any,
    locale: str,
    align: str = "start",
) -> None:
    """Draw one line inside `[x, x + max_width]`, starting from the right edge for RTL locales."""
    rtl = resolve_locale_spec(locale).rtl
    direction = {"direction": "rtl"} if rtl and features.check("raqm") else {}
    width = draw.textlength(line, font=font, **direction)
    if align == "center":
        x += round((max_width - width) / 2)
    elif rtl:
        x += round(max_width - width)
    draw.text((x, y), line, font=font, fill=fill, **direction)
