"""Deterministic portrait AI background post-processor and smooth gradient fallback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageStat

from .schema import ProjectConfig

DEFAULT_MIN_TEXT_LUMA = 188.0
DEFAULT_GRADIENT = ((247, 245, 240), (229, 236, 244))


def cover_crop(img: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """Center cover-crop an image to exact target_size without stretching."""
    tw, th = target_size
    scale = max(tw / img.width, th / img.height)
    resized = img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)
    left = (resized.width - tw) // 2
    top = (resized.height - th) // 2
    return resized.crop((left, top, left + tw, top + th))


def ensure_text_zone_contrast(
    img: Image.Image,
    *,
    min_luma: float = DEFAULT_MIN_TEXT_LUMA,
    dark_mode: bool = False,
) -> tuple[Image.Image, float]:
    """Boost top copy-zone luminance for dark ink (or darken slightly for light ink) deterministically."""
    zone = img.crop((0, 0, img.width, max(1, int(img.height * 0.34)))).convert("L")
    luma = float(ImageStat.Stat(zone).mean[0])
    if dark_mode:
        max_dark_luma = 64.0
        if luma <= max_dark_luma:
            return img, luma
        factor = max(0.35, max_dark_luma / max(1.0, luma))
        adjusted = ImageEnhance.Brightness(img).enhance(factor)
        return adjusted, luma

    if luma >= min_luma:
        return img, luma
    boost = min(1.7, min_luma / max(1.0, luma))
    adjusted = ImageEnhance.Color(ImageEnhance.Brightness(img).enhance(boost)).enhance(0.9)
    return adjusted, luma


def make_vertical_gradient(
    size: tuple[int, int],
    top_rgb: tuple[int, int, int],
    bottom_rgb: tuple[int, int, int],
) -> Image.Image:
    """Create a smooth vertical RGB gradient canvas."""
    w, h = size
    strip = Image.new("RGB", (1, h))
    denom = max(1, h - 1)
    pixels = [
        (
            round(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * y / denom),
            round(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * y / denom),
            round(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * y / denom),
        )
        for y in range(h)
    ]
    strip.putdata(pixels)
    return strip.resize((w, h), Image.Resampling.BILINEAR)


def process_backgrounds(
    root: Path,
    config: ProjectConfig,
    *,
    sources_dir: Path | None = None,
    output_dir: Path | None = None,
    min_text_luma: float = DEFAULT_MIN_TEXT_LUMA,
) -> dict[str, Any]:
    """Process portrait background PNGs for all configured targets; warns on landscape crop loss."""
    src_root = sources_dir or (root / config.background_sources_dir)
    out_root = output_dir or (root / config.backgrounds_dir)
    pngs = sorted(src_root.glob("*.png")) if src_root.is_dir() else []

    if not pngs:
        return {
            "status": "fallback_gradients",
            "sources": 0,
            "outputs": 0,
            "warnings": [f"No background PNGs in {src_root}; compositor will use deterministic gradients"],
            "records": [],
        }

    records: list[dict[str, Any]] = []
    warnings: list[str] = []
    page_dark_by_slug = {p.slug: p.dark for p in config.pages}

    for src_path in pngs:
        with Image.open(src_path) as raw:
            im = raw.convert("RGB")
            if im.width > im.height:
                warnings.append(
                    f"{src_path.name} is landscape ({im.width}x{im.height}); portrait 2:3 (e.g. 1024x1536) is recommended to avoid horizontal cover-crop loss"
                )
            slug = src_path.stem
            dark = page_dark_by_slug.get(slug, False)
            for family, size in config.targets.items():
                fitted = cover_crop(im, size)
                adjusted, raw_luma = ensure_text_zone_contrast(fitted, min_luma=min_text_luma, dark_mode=dark)
                dest = out_root / family / src_path.name
                dest.parent.mkdir(parents=True, exist_ok=True)
                adjusted.save(dest, "PNG", optimize=True)
                records.append(
                    {
                        "source": src_path.name,
                        "family": family,
                        "size": list(size),
                        "source_size": [im.width, im.height],
                        "text_zone_luma_before": round(raw_luma, 1),
                        "dark_mode": dark,
                        "output": str(dest.relative_to(root)) if dest.is_relative_to(root) else str(dest),
                    }
                )

    report = {
        "status": "passed",
        "sources": len(pngs),
        "outputs": len(records),
        "warnings": warnings,
        "records": records,
    }
    report_path = out_root / "_background_report.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report
