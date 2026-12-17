"""Generate review-only contact sheets and offline HTML gallery outside upload directories."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from .fonts import load_locale_font
from .schema import ProjectConfig, sha256_file

SHEET_INDEX_NAME = "_sheets.json"


def generate_review_sheets(
    root: Path,
    config: ProjectConfig,
    *,
    input_dir: Path | None = None,
    output_dir: Path | None = None,
    families: list[str] | None = None,
    locales: list[str] | None = None,
    thumb_width: int = 360,
) -> dict[str, Any]:
    """Build per-locale contact sheets and an offline index.html for visual QA.

    Also records which card hashes each sheet shows, so `approve` can tell a current sheet from a stale one.
    """
    in_root = input_dir or (root / config.combined_dir)
    out_root = output_dir or (root / config.review_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    families, locales = config.select_scope(families, locales)
    index_path = out_root / SHEET_INDEX_NAME
    index: dict[str, Any] = json.loads(index_path.read_text(encoding="utf-8")) if index_path.is_file() else {}
    font, _ = load_locale_font("en-US", 18, bold=False)
    created: list[str] = []

    for family in families:
        w, h = config.targets[family]
        thumb_h = round(h * thumb_width / w)
        for locale in locales:
            shown: dict[str, str] = {}
            sheet = Image.new("RGB", (thumb_width * len(config.pages), thumb_h + 54), "white")
            draw = ImageDraw.Draw(sheet)
            for idx, page in enumerate(config.pages):
                card_path = in_root / locale / f"{family}-{page.slug}.png"
                if not card_path.is_file():
                    raise FileNotFoundError(f"Card missing for contact sheet: {card_path}")
                with Image.open(card_path) as im:
                    thumb = im.convert("RGB")
                    thumb.thumbnail((thumb_width, thumb_h), Image.Resampling.LANCZOS)
                shown[page.slug] = sha256_file(card_path)
                sheet.paste(thumb, (idx * thumb_width, 54))
                draw.text((idx * thumb_width + 12, 16), f"{locale} / {family} / {page.slug}", font=font, fill="black")
            sheet_path = out_root / f"{locale}-{family}.jpg"
            sheet.save(sheet_path, quality=94)
            index[sheet_path.name] = {
                "locale": locale,
                "family": family,
                "sha256": sha256_file(sheet_path),
                "cards": shown,
            }
            created.append(str(sheet_path.relative_to(root)) if sheet_path.is_relative_to(root) else str(sheet_path))

    # Sheets of a locale or device the config no longer lists would otherwise block `approve` as stale.
    for name, entry in list(index.items()):
        if entry["locale"] not in config.release_locales or entry["family"] not in config.targets:
            (out_root / name).unlink(missing_ok=True)
            del index[name]
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    sections: list[str] = []
    for family in families:
        for locale in locales:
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
