"""Generate review-only contact sheets and offline HTML gallery outside upload directories."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .compositor import load_locale_font
from .schema import ProjectConfig


def generate_review_sheets(
    root: Path,
    config: ProjectConfig,
    *,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
    device_family: str | None = None,
    thumb_width: int = 360,
) -> dict[str, Any]:
    """Build per-locale contact sheets and an offline index.html for visual QA."""
    in_root = input_dir or (root / config.combined_dir)
    out_root = output_dir or (root / config.review_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    families = [device_family] if device_family else list(config.targets.keys())
    font, _ = load_locale_font("en-US", 18, bold=False)
    created: list[str] = []

    for family in families:
        w, h = config.targets[family]
        thumb_h = round(h * thumb_width / w)
        for locale in config.release_locales:
            sheet = Image.new("RGB", (thumb_width * len(config.pages), thumb_h + 54), "white")
            draw = ImageDraw.Draw(sheet)
            for idx, page in enumerate(config.pages):
                card_path = in_root / locale / f"{family}-{page.slug}.png"
                if not card_path.is_file():
                    raise FileNotFoundError(f"Card missing for contact sheet: {card_path}")
                with Image.open(card_path) as im:
                    thumb = im.convert("RGB")
                    thumb.thumbnail((thumb_width, thumb_h), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (idx * thumb_width, 54))
                draw.text((idx * thumb_width + 12, 16), f"{locale} / {family} / {page.slug}", font=font, fill="black")
            sheet_path = out_root / f"{locale}-{family}.jpg"
            sheet.save(sheet_path, quality=94)
            created.append(str(sheet_path.relative_to(root)) if sheet_path.is_relative_to(root) else str(sheet_path))

    sections: list[str] = []
    for family in families:
        for locale in config.release_locales:
            img_name = f"{locale}-{family}.jpg"
            sections.append(
                f"<section><h2>{html.escape(locale)} · {html.escape(family)}</h2>"
                f"<a href='{html.escape(img_name)}'><img src='{html.escape(img_name)}' alt='{html.escape(img_name)}'></a></section>"
            )

    gallery_html = (
        "<!doctype html><html lang='en'><meta charset='utf-8'>"
        f"<title>{html.escape(config.app_name)} Screenshot Review Gallery</title>"
        "<style>body{font:15px system-ui,sans-serif;background:#f4f2ec;color:#1f1f1d;margin:28px}"
        "main{max-width:1440px;margin:auto}img{width:100%;height:auto;border-radius:10px;box-shadow:0 4px 18px rgba(0,0,0,.08)}"
        "section{margin:28px 0}</style><main>"
        f"<h1>{html.escape(config.app_name)} · Contact Sheets ({len(created)})</h1>"
        + "".join(sections)
        + "</main></html>\n"
    )
    gallery_path = out_root / "index.html"
    gallery_path.write_text(gallery_html, encoding="utf-8")

    return {
        "sheets_created": len(created),
        "paths": created,
        "gallery_html": str(gallery_path.relative_to(root)) if gallery_path.is_relative_to(root) else str(gallery_path),
    }
