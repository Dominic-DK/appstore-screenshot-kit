"""Multi-engine deterministic App Store screenshot compositor (classic, editorial, blender-3d)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .backgrounds import make_vertical_gradient
from .blender_rig import DEFAULT_RENDER_DIR, load_device_renders, pages_needing_devices, pose_manifest_path
from .fonts import draw_line, fit_headline, load_locale_font, wrap_text
from .presets import compose_preset_sequence
from .schema import CalloutSpec, PageSpec, ProjectConfig, resolve_locale_spec, sha256_file


def _load_background(
    size: tuple[int, int],
    page: PageSpec,
    index: int,
    family: str,
    config: ProjectConfig,
    bg_root: Path,
) -> tuple[Image.Image, str]:
    custom = bg_root / family / f"{page.slug}.png"
    if custom.is_file():
        with Image.open(custom) as im:
            rgb = im.convert("RGB")
            if rgb.size != size:
                rgb = rgb.resize(size, Image.Resampling.LANCZOS)
            return rgb.convert("RGBA"), str(custom)
    if page.background_colors:
        grad = make_vertical_gradient(size, page.background_colors[0], page.background_colors[1])
        return grad.convert("RGBA"), "gradient"
    palette = config.theme.light_bg_palette
    bg_hex = config.theme.dark_bg_hex if page.dark else palette[index % len(palette)]
    return Image.new("RGBA", size, bg_hex), bg_hex


def compose_classic_card(
    raw_path: Path,
    locale: str,
    page: PageSpec,
    index: int,
    family: str,
    config: ProjectConfig,
    out_path: Path,
    *,
    root: Path,
    backgrounds_dir: Path,
) -> dict[str, Any]:
    """Compose a clean framed portrait card without repainting any interior app pixels."""
    w, h = config.targets[family]
    ipad = family == "ipad"
    margin = 120 if ipad else 85

    canvas, bg_desc = _load_background((w, h), page, index, family, config, backgrounds_dir)
    draw = ImageDraw.Draw(canvas)

    ink = config.theme.dark_ink_hex if page.dark else config.theme.ink_hex
    muted = config.theme.dark_muted_hex if page.dark else config.theme.muted_hex
    accent = config.theme.accent_hex

    rtl = resolve_locale_spec(locale).rtl
    if config.theme.brand_label:
        brand_fnt, _ = load_locale_font(locale, 48 if ipad else 40, bold=True, text=config.theme.brand_label)
        mark_x = w - margin - 15 if rtl else margin
        draw.rounded_rectangle((mark_x, 95, mark_x + 15, 138), radius=7, fill=accent)
        brand_x = margin if rtl else margin + 33
        draw_line(draw, brand_x, 89, w - margin * 2 - 33, config.theme.brand_label, font=brand_fnt, fill=ink, locale=locale)
    if config.theme.show_counter:
        cnt_fnt, _ = load_locale_font("en-US", 29 if ipad else 25, bold=False)
        cnt_x = margin if rtl else w - margin - 135
        draw.text((cnt_x, 99), f"{index + 1:02} / {len(config.pages):02}", font=cnt_fnt, fill=muted)

    title, sub = config.copy[locale][page.slug]
    max_w = w - margin * 2
    title_fnt, font_meta, title_size, title_lines = fit_headline(
        draw, title, locale, max_w, start_size=122 if ipad else 98, min_size=64, max_lines=3
    )

    y = 202 if ipad else 192
    for line in title_lines:
        draw_line(draw, margin, y, max_w, line, font=title_fnt, fill=ink, locale=locale)
        y += int(title_size * 1.24)
    y += 28

    sub_fnt, _ = load_locale_font(locale, 44 if ipad else 38, bold=False, text=sub)
    sub_lines = wrap_text(draw, sub, sub_fnt, max_w, locale)
    if len(sub_lines) > 3:
        raise ValueError(f"Subtitle overflow for {locale}/{page.slug}: {len(sub_lines)} lines")
    for line in sub_lines:
        draw_line(draw, margin, y, max_w, line, font=sub_fnt, fill=muted, locale=locale)
        y += 56 if ipad else 49
    text_bottom = y

    top = max(700 if ipad else 710, text_bottom + 70)
    with Image.open(raw_path) as raw_img:
        pixels = raw_img.convert("RGB")
    original_size = list(pixels.size)

    strip = int(config.theme.status_strip_crop.get(family, 52 if ipad else 180))
    crop = list(page.viewport_crop.get(family) or [0, min(strip, pixels.height - 1), pixels.width, pixels.height])
    pixels = pixels.crop(tuple(crop))

    max_dev_w = w - 2 * (160 if ipad else 135)
    max_dev_h = h - top - 100
    if max_dev_h <= 200:
        raise ValueError(f"Insufficient vertical space for device frame on {locale}/{page.slug}")
    scale = min(max_dev_w / pixels.width, max_dev_h / pixels.height)
    resized_size = (round(pixels.width * scale), round(pixels.height * scale))
    pixels = pixels.resize(resized_size, Image.Resampling.LANCZOS)

    pad = 14 if ipad else 16
    fw = resized_size[0] + pad * 2
    fh = resized_size[1] + pad * 2
    x = (w - fw) // 2

    shadow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    sd.rounded_rectangle((x - 6, top + 14, x + fw + 6, top + fh + 20), radius=52, fill=(32, 24, 16, 56))
    canvas.alpha_composite(shadow_layer.filter(ImageFilter.GaussianBlur(24)))

    draw = ImageDraw.Draw(canvas)
    bezel_color = (52, 54, 50, 255) if page.dark else (238, 232, 224, 255)
    draw.rounded_rectangle((x, top, x + fw, top + fh), radius=45, fill=bezel_color)

    mask = Image.new("L", resized_size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, resized_size[0] - 1, resized_size[1] - 1), radius=31, fill=255)
    canvas.paste(pixels, (x + pad, top + pad), mask)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, optimize=True)

    return {
        "locale": locale,
        "slug": page.slug,
        "family": family,
        "design": "classic-v2",
        "path": str(out_path.relative_to(root)) if out_path.is_relative_to(root) else str(out_path),
        "sha256": sha256_file(out_path),
        "raw_path": str(raw_path.relative_to(root)) if raw_path.is_relative_to(root) else str(raw_path),
        "raw_sha256": sha256_file(raw_path),
        "target": [w, h],
        "native_size": original_size,
        "crop": crop,
        "screen_bbox": [x + pad, top + pad, x + pad + resized_size[0], top + pad + resized_size[1]],
        "text_bbox": [margin, 89, w - margin, text_bottom],
        "device_bbox": [x, top, x + fw, top + fh],
        "title": title,
        "subtitle": sub,
        "title_lines": title_lines,
        "subtitle_lines": sub_lines,
        "font": font_meta,
        "background": bg_desc,
        "ui_pixels_repainted": False,
    }


def compose_editorial_card(
    raw_path: Path,
    locale: str,
    page: PageSpec,
    index: int,
    family: str,
    config: ProjectConfig,
    out_path: Path,
    *,
    root: Path,
) -> dict[str, Any]:
    """Compose a typography-led editorial card with intentional alignment and unpainted native UI."""
    w, h = config.targets[family]
    ipad = family == "ipad"
    margin = 110 if ipad else 80
    dark = page.dark or (index == len(config.pages) - 1)

    bg_hex = config.theme.dark_bg_hex if dark else config.theme.light_bg_palette[0]
    ink = config.theme.dark_ink_hex if dark else config.theme.ink_hex
    muted = config.theme.dark_muted_hex if dark else config.theme.muted_hex

    canvas = Image.new("RGBA", (w, h), bg_hex)
    draw = ImageDraw.Draw(canvas)

    if config.theme.brand_label:
        brand_fnt, _ = load_locale_font(
            locale, 43 if ipad else 35, bold=True, editorial=True, text=config.theme.brand_label
        )
        brand_fill = ink if dark else config.theme.accent_hex
        draw_line(draw, margin, 75, w - 2 * margin, config.theme.brand_label, font=brand_fnt, fill=brand_fill, locale=locale)
    if config.theme.show_counter:
        cnt_fnt, _ = load_locale_font("en-US", 26, bold=False, editorial=True)
        cnt_x = margin if resolve_locale_spec(locale).rtl else w - margin - 150
        draw.text((cnt_x, 82), f"{index + 1:02} — {len(config.pages):02}", font=cnt_fnt, fill=muted)

    title, sub = config.copy[locale][page.slug]
    max_w = w - 2 * margin
    title_fnt, font_meta, title_size, title_lines = fit_headline(
        draw,
        title,
        locale,
        max_w,
        start_size=152 if ipad else 118,
        min_size=74,
        max_lines=2 if locale == "ja" else 3,
        editorial=True,
    )

    y = 180
    for line_idx, line in enumerate(title_lines):
        line_fnt, _ = load_locale_font(
            locale, title_size, bold=(line_idx > 0 or dark), editorial=True, text=title
        )
        draw_line(draw, margin, y, max_w, line, font=line_fnt, fill=ink, locale=locale)
        y += round(title_size * 1.18)
    y += 28

    sub_fnt, _ = load_locale_font(locale, 43 if ipad else 35, bold=False, editorial=True, text=sub)
    sub_lines = wrap_text(draw, sub, sub_fnt, max_w, locale)
    if len(sub_lines) > 3:
        raise ValueError(f"Subtitle overflow for {locale}/{page.slug}: {len(sub_lines)} lines")
    for line in sub_lines:
        draw_line(draw, margin, y, max_w, line, font=sub_fnt, fill=muted, locale=locale)
        y += 56 if ipad else 46
    text_bottom = y

    top = max(610 if ipad else 600, text_bottom + 84)
    with Image.open(raw_path) as raw_img:
        pixels = raw_img.convert("RGB")
    native = list(pixels.size)

    strip = int(config.theme.status_strip_crop.get(family, 52 if ipad else 180))
    crop = list(page.viewport_crop.get(family) or [0, min(strip, pixels.height - 1), pixels.width, pixels.height])
    pixels = pixels.crop(tuple(crop))

    max_dev_w = w - 2 * (85 if ipad else 105)
    max_dev_h = h - top - 90
    scale = min(max_dev_w / pixels.width, max_dev_h / pixels.height)
    resized_size = (round(pixels.width * scale), round(pixels.height * scale))
    pixels = pixels.resize(resized_size, Image.Resampling.LANCZOS)

    pad = 4
    fw = resized_size[0] + 2 * pad
    fh = resized_size[1] + 2 * pad
    ratios = [0.22, 0.78, 0.50, 0.25] if not ipad else [0.30, 0.70, 0.50, 0.30]
    x = round((w - fw) * ratios[index % len(ratios)])

    shadow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).rounded_rectangle((x - 5, top + 22, x + fw + 5, top + fh + 22), radius=45, fill=(0, 0, 0, 32))
    canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(22)))

    draw = ImageDraw.Draw(canvas)
    draw.rounded_rectangle((x, top, x + fw, top + fh), radius=40, fill="#353734" if dark else "#FBF8F0")
    mask = Image.new("L", resized_size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, resized_size[0] - 1, resized_size[1] - 1), radius=26, fill=255)
    canvas.paste(pixels, (x + pad, top + pad), mask)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, optimize=True)

    return {
        "locale": locale,
        "slug": page.slug,
        "family": family,
        "design": "editorial-v2",
        "path": str(out_path.relative_to(root)) if out_path.is_relative_to(root) else str(out_path),
        "sha256": sha256_file(out_path),
        "raw_path": str(raw_path.relative_to(root)) if raw_path.is_relative_to(root) else str(raw_path),
        "raw_sha256": sha256_file(raw_path),
        "target": [w, h],
        "native_size": native,
        "crop": crop,
        "screen_bbox": [x + pad, top + pad, x + pad + resized_size[0], top + pad + resized_size[1]],
        "text_bbox": [margin, 75, w - margin, text_bottom],
        "device_bbox": [x, top, x + fw, top + fh],
        "title": title,
        "subtitle": sub,
        "title_lines": title_lines,
        "subtitle_lines": sub_lines,
        "font": font_meta,
        "background": "plain; no decorative assets",
        "ui_pixels_repainted": False,
    }


def design_problems(config: ProjectConfig, design: str, preset: str | None) -> list[str]:
    """What stops a design from laying out this config. `orchestrate` asks before it builds or captures anything."""
    problems = []
    if design == "blender-3d" and preset:
        problems.append("Choose either --design blender-3d or --preset, not both")
    if design == "blender-3d" and len(config.pages) % 2:
        problems.append(f"--design blender-3d lays pages out in pairs, so it needs an even number of pages, not {len(config.pages)}")
    if preset and len(config.pages) < 2:
        problems.append(f"Preset {preset!r} needs at least 2 pages")
    return problems


def compose_blender_3d_spread(
    pose_manifest_path: Path,
    locale: str,
    pair_index: int,
    family: str,
    config: ProjectConfig,
    review_dir: Path,
    output_dir: Path,
    *,
    root: Path,
    callouts: dict[int, CalloutSpec] | None = None,
    raw_root: Path | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Compose a 2-card opposing 3D spread master (2W x H) and slice pixel-exact W x H upload cards."""
    w, h = config.targets[family]
    pose_doc = json.loads(pose_manifest_path.read_text(encoding="utf-8"))
    if pose_doc.get("family", family) != family:
        raise ValueError(f"{pose_manifest_path} holds {pose_doc['family']} hardware, not {family}")
    page_indices = [pair_index * 2, pair_index * 2 + 1]
    dark = pair_index % 2 == 1

    bg_hex = config.theme.dark_bg_hex if dark else "#F5F1E9"
    ink = config.theme.dark_ink_hex if dark else config.theme.ink_hex
    muted = config.theme.dark_muted_hex if dark else config.theme.muted_hex
    master = Image.new("RGBA", (w * 2, h), bg_hex)
    draw = ImageDraw.Draw(master)

    copy_layout: list[dict[str, Any]] = []
    margin = 110 if family == "ipad" else 80
    for slot, page_idx in enumerate(page_indices):
        page = config.pages[page_idx]
        title, sub = config.copy[locale][page.slug]
        x0 = slot * w + margin
        max_w = w - 2 * margin
        title_fnt, font_meta, title_size, title_lines = fit_headline(
            draw, title, locale, max_w, start_size=138 if family == "ipad" else 112, min_size=70, editorial=True
        )
        y = 140
        for line in title_lines:
            draw_line(draw, x0, y, max_w, line, font=title_fnt, fill=ink, locale=locale)
            y += round(title_size * 1.18)
        y += 22
        sub_fnt, _ = load_locale_font(locale, 42 if family == "ipad" else 34, bold=False, editorial=True, text=sub)
        sub_lines = wrap_text(draw, sub, sub_fnt, max_w, locale)
        if len(sub_lines) > 3:
            raise ValueError(f"Subtitle overflow for {locale}/{page.slug}: {len(sub_lines)} lines")
        for line in sub_lines:
            draw_line(draw, x0, y, max_w, line, font=sub_fnt, fill=muted, locale=locale)
            y += 52 if family == "ipad" else 44
        copy_layout.append(
            {
                "slot": slot,
                "page_index": page_idx,
                "title": title,
                "subtitle": sub,
                "title_lines": title_lines,
                "subtitle_lines": sub_lines,
                "bbox": [x0, 140, slot * w + w - margin, y],
                "font": font_meta,
            }
        )

    base_y = max(t["bbox"][3] for t in copy_layout) + 120
    centers = [round(w * 0.56), round(w * 1.44)]
    offsets = [0, round(h * 0.06)]
    target_heights = [round(h * 0.80), round(h * 0.80)]

    placements: list[dict[str, Any]] = []
    alphas: list[Image.Image] = []
    for slot, page_idx in enumerate(page_indices):
        slug = config.pages[page_idx].slug
        rec = next((r for r in pose_doc["records"] if int(r["index"]) == page_idx), None)
        if rec is None:
            raise ValueError(f"No 3D render of {locale}/{slug} in {pose_manifest_path}. Run `render-3d` again.")
        asset_path = Path(rec["asset"])
        asset_path = asset_path if asset_path.is_absolute() else (root / asset_path)
        if sha256_file(asset_path) != rec["asset_sha256"]:
            raise ValueError(f"3D device render SHA-256 mismatch: {asset_path}")
        # The render must show this page's capture: after the pages are reordered, index N is another screen.
        raw_path = Path(rec["raw_path"])
        raw_path = raw_path if raw_path.is_absolute() else (root / raw_path)
        current_raw = (raw_root or root / config.raw_dir) / locale / "raw" / family / f"{slug}-raw.png"
        if rec.get("slug", slug) != slug or raw_path.resolve() != current_raw.resolve():
            raise ValueError(f"3D renders no longer match the page order for {locale}. Run `render-3d` again.")
        if sha256_file(raw_path) != rec["raw_sha256"]:
            raise ValueError(f"3D render of {locale}/{slug} shows an older capture. Run `render-3d` again.")
        device = Image.open(asset_path).convert("RGBA")
        alpha_box = device.getchannel("A").getbbox()
        if alpha_box is None:
            raise ValueError(f"3D render has empty alpha channel: {asset_path}")
        q = rec["quad"]
        edge = (math.dist(q[0], q[3]) + math.dist(q[1], q[2])) / 2.0
        scale = target_heights[slot] / max(1.0, edge)
        device = device.crop(alpha_box)
        device = device.resize((round(device.width * scale), round(device.height * scale)), Image.Resampling.LANCZOS)
        x = round(centers[slot] - device.width / 2)
        y = base_y + offsets[slot]

        dev_mask = Image.new("L", master.size, 0)
        dev_mask.paste(device.getchannel("A").point(lambda v: 255 if v >= 32 else 0), (x, y))
        alphas.append(dev_mask)

        shadow = Image.new("RGBA", device.size, (0, 0, 0, 0))
        shadow.putalpha(device.getchannel("A").point(lambda v: round(v * 0.12)))
        padded = Image.new("RGBA", (device.width + 120, device.height + 120), (0, 0, 0, 0))
        padded.alpha_composite(shadow, (60, 60))
        master.alpha_composite(padded.filter(ImageFilter.GaussianBlur(24)), (x - 50, y - 40))
        master.alpha_composite(device, (x, y))

        transformed_quad = [[x + (u - alpha_box[0]) * scale, y + (v - alpha_box[1]) * scale] for u, v in q]
        placements.append(
            {
                "asset": rec["asset"],
                "asset_sha256": rec["asset_sha256"],
                "raw_path": rec["raw_path"],
                "raw_sha256": rec["raw_sha256"],
                "xyz": rec["xyz"],
                "render_crop": list(alpha_box),
                "scale": scale,
                "xy": [x, y],
                "quad": transformed_quad,
                "camera_lens": rec["camera_lens"],
                "device_bbox": [x, y, x + device.width, y + device.height],
            }
        )

    overlap_px = 0
    occluded_fraction = 0.0
    if len(alphas) == 2:
        overlap_mask = ImageChops.multiply(alphas[0], alphas[1]).point(lambda v: 255 if v >= 32 else 0)
        overlap_px = int(overlap_mask.histogram()[255])
        first_area = max(1, int(alphas[0].histogram()[255]))
        occluded_fraction = overlap_px / first_area
        if occluded_fraction > 0.03:
            raise ValueError(
                f"3D devices collide across seam in pair {pair_index + 1}: "
                f"overlap_px={overlap_px}, occluded_fraction={occluded_fraction:.4f} > 0.03"
            )

    callout_records: list[dict[str, Any]] = []
    if callouts:
        for slot, page_idx in enumerate(page_indices):
            cspec = callouts.get(page_idx)
            if not cspec:
                continue
            raw_rel = placements[slot]["raw_path"]
            raw_file = Path(raw_rel) if Path(raw_rel).is_absolute() else (root / raw_rel)
            with Image.open(raw_file) as raw_im:
                src = raw_im.convert("RGB")
            x0, y0, x1, y1 = cspec.crop_by_locale.get(locale, cspec.crop)
            part = src.crop((x0, y0, x1, y1))
            cw = round(w * cspec.width_ratio)
            ch = round(part.height * cw / max(1, part.width))
            part = part.resize((cw, ch), Image.Resampling.LANCZOS)
            cx = slot * w + round((w - cw) / 2 + w * cspec.dx_ratio)
            cy = base_y + round(h * cspec.dy_ratio)
            rad = round(w * 0.03)
            mask = Image.new("L", (cw, ch), 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, cw - 1, ch - 1), rad, fill=255)
            tile = part.convert("RGBA")
            tile.putalpha(mask)
            master.alpha_composite(tile, (cx, cy))
            callout_records.append(
                {
                    "card": slot,
                    "index": page_idx,
                    "raw_path": raw_rel,
                    "raw_sha256": placements[slot]["raw_sha256"],
                    "source_crop": [x0, y0, x1, y1],
                    "box": [cx, cy, cx + cw, cy + ch],
                    "scale": cw / max(1, x1 - x0),
                    "ui_pixels_repainted": False,
                }
            )

    spread_dir = review_dir / locale
    spread_dir.mkdir(parents=True, exist_ok=True)
    master_path = spread_dir / f"pair-{pair_index + 1}.png"
    master.convert("RGB").save(master_path, optimize=True)

    spread_cards: list[dict[str, Any]] = []
    manifest_cards: list[dict[str, Any]] = []
    spread_manifest_path = spread_dir / f"pair-{pair_index + 1}.json"

    for slot, page_idx in enumerate(page_indices):
        page = config.pages[page_idx]
        crop_box = [slot * w, 0, (slot + 1) * w, h]
        card_img = master.crop(tuple(crop_box)).convert("RGB")
        dest_card = output_dir / locale / f"{family}-{page.slug}.png"
        dest_card.parent.mkdir(parents=True, exist_ok=True)
        card_img.save(dest_card, optimize=True)
        card_sha = sha256_file(dest_card)
        spread_cards.append(
            {
                "path": str(dest_card.relative_to(root)) if dest_card.is_relative_to(root) else str(dest_card),
                "sha256": card_sha,
                "master_crop": crop_box,
            }
        )

    spread_manifest = {
        "locale": locale,
        "pair": pair_index + 1,
        "draft_render": False,
        "master": str(master_path.relative_to(root)) if master_path.is_relative_to(root) else str(master_path),
        "master_sha256": sha256_file(master_path),
        "source_of_pose": str(pose_manifest_path.relative_to(root)) if pose_manifest_path.is_relative_to(root) else str(pose_manifest_path),
        "pose_sha256": sha256_file(pose_manifest_path),
        "copy_layout": copy_layout,
        "placements": placements,
        "callouts": callout_records,
        "cards": spread_cards,
        "device_overlap_pixels": overlap_px,
        "occluded_first_device_fraction": round(occluded_fraction, 6),
        "release_ready": False,
    }
    spread_manifest_path.write_text(json.dumps(spread_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    spread_sha = sha256_file(spread_manifest_path)

    for slot, page_idx in enumerate(page_indices):
        page = config.pages[page_idx]
        t = copy_layout[slot]
        b = t["bbox"]
        local_box = [b[0] - slot * w, b[1], b[2] - slot * w, b[3]]
        raw_rel = placements[slot]["raw_path"]
        raw_file = Path(raw_rel) if Path(raw_rel).is_absolute() else (root / raw_rel)
        with Image.open(raw_file) as raw_im:
            nw, nh = raw_im.size
        manifest_cards.append(
            {
                "locale": locale,
                "family": family,
                "slug": page.slug,
                "design": "p2-device-v3",
                "path": spread_cards[slot]["path"],
                "sha256": spread_cards[slot]["sha256"],
                "raw_path": raw_rel,
                "raw_sha256": placements[slot]["raw_sha256"],
                "target": [w, h],
                "native_size": [nw, nh],
                "crop": [0, 0, nw, nh],
                "title": t["title"],
                "subtitle": t["subtitle"],
                "title_lines": t["title_lines"],
                "subtitle_lines": t["subtitle_lines"],
                "text_bbox": local_box,
                "font": t["font"],
                "spread_manifest": str(spread_manifest_path.relative_to(root)) if spread_manifest_path.is_relative_to(root) else str(spread_manifest_path),
                "spread_sha256": spread_sha,
                "master_crop": spread_cards[slot]["master_crop"],
                "ui_pixels_repainted": False,
                "intentional_bottom_bleed": True,
                "device_overlap_pixels": overlap_px,
                "occluded_first_device_fraction": round(occluded_fraction, 6),
            }
        )

    return spread_manifest, manifest_cards


def compose_family(
    root: Path,
    config: ProjectConfig,
    family: str,
    *,
    design: str = "classic",
    preset: str | None = None,
    device_renders_by_locale: dict[str, dict[int, Path]] | None = None,
    allow_flat_devices: bool = True,
    locales: list[str] | None = None,
    raw_dir: Path | None = None,
    output_dir: Path | None = None,
    backgrounds_dir: Path | None = None,
    pose_manifest_dir: Path | None = None,
) -> dict[str, Any]:
    """Compose all release locales for one device family and invalidate stale visual QA seals.

    `pose_manifest_dir` is the `render-3d` output directory. Every preset card records whether its device is a
    real Blender render or the flat Pillow stand-in; pass `allow_flat_devices=False` to reject the stand-in.
    """
    _, selected_locales = config.select_scope([family], locales)
    raw_root = raw_dir or (root / config.raw_dir)
    out_root = output_dir or (root / config.combined_dir)
    render_root = pose_manifest_dir or (root / DEFAULT_RENDER_DIR)
    bg_root = backgrounds_dir or (root / config.backgrounds_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    qa_path = out_root / "_visual-qa.json"
    if qa_path.is_file():
        old_qa = json.loads(qa_path.read_text(encoding="utf-8"))
        old_qa["status"] = "review_required_after_recomposition"
        old_qa.pop("composition_hashes", None)
        old_qa.pop("final_hashes", None)
        qa_path.write_text(json.dumps(old_qa, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    raw_manifest_path = raw_root / f"{config.manifest_prefix}_raw_capture_manifest_{family}.json"
    raw_proof: dict[tuple[str, str], str] = {}
    raw_manifest_sha: str | None = None
    if raw_manifest_path.is_file():
        raw_manifest_sha = sha256_file(raw_manifest_path)
        raw_doc = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
        raw_proof = {(c["locale"], c["slug"]): c["sha256"] for c in raw_doc.get("captures", [])}

    cards: list[dict[str, Any]] = []
    problems = design_problems(config, design, preset)
    if problems:
        raise ValueError("; ".join(problems))
    if design == "blender-3d":
        review_root = root / config.review_dir / f"blender-3d-{family}"
        for locale in selected_locales:
            pose_file = pose_manifest_path(render_root, locale)
            if not pose_file.is_file():
                pose_file = render_root / "final-poses.json"
            if not pose_file.is_file():
                raise FileNotFoundError(f"No 3D renders for {locale} in {render_root}. Run `render-3d` first.")
            for pair_idx in range(len(config.pages) // 2):
                _, pair_cards = compose_blender_3d_spread(
                    pose_file,
                    locale,
                    pair_idx,
                    family,
                    config,
                    review_root,
                    out_root,
                    root=root,
                    callouts=config.callouts,
                    raw_root=raw_root,
                )
                cards.extend(pair_cards)
        schema_ver = 3
    elif preset:
        for locale in selected_locales:
            raw_paths = []
            for page in config.pages:
                rp = raw_root / locale / "raw" / family / f"{page.slug}-raw.png"
                if not rp.is_file():
                    raise FileNotFoundError(f"Missing raw capture: {rp}")
                if raw_proof and sha256_file(rp) != raw_proof.get((locale, page.slug)):
                    raise ValueError(f"Raw capture SHA-256 provenance mismatch: {rp}")
                raw_paths.append(rp)
            if device_renders_by_locale is not None:
                renders = device_renders_by_locale.get(locale) or {}
            else:
                renders = load_device_renders(root, config, locale, render_root, raw_root=raw_root, preset=preset)
            with_device = pages_needing_devices(config, preset)
            flat = [config.pages[i].slug for i in with_device if i not in renders]
            if flat and not allow_flat_devices:
                raise FileNotFoundError(
                    f"No 3D renders for {locale} pages {flat}. Run `render-3d --preset {preset}` first, "
                    "or pass --flat-devices to accept the flat 2D stand-in."
                )
            preset_cards = compose_preset_sequence(
                preset, raw_paths, locale, family, config, out_root, root=root, device_renders=renders
            )
            for idx, card in enumerate(preset_cards):
                if idx not in with_device:
                    card["device_engine"] = "none"
                elif idx in renders:
                    card["device_engine"] = "blender-cycles"
                    card["device_render_sha256"] = sha256_file(renders[idx])
                else:
                    card["device_engine"] = "pillow-flat"
            cards.extend(preset_cards)
        schema_ver = 2
    else:
        for locale in selected_locales:
            for idx, page in enumerate(config.pages):
                raw_path = raw_root / locale / "raw" / family / f"{page.slug}-raw.png"
                if not raw_path.is_file():
                    raise FileNotFoundError(f"Missing raw capture: {raw_path}")
                if raw_proof and sha256_file(raw_path) != raw_proof.get((locale, page.slug)):
                    raise ValueError(f"Raw capture SHA-256 provenance mismatch: {raw_path}")
                out_card = out_root / locale / f"{family}-{page.slug}.png"
                if design == "editorial":
                    card = compose_editorial_card(raw_path, locale, page, idx, family, config, out_card, root=root)
                elif design == "classic":
                    card = compose_classic_card(
                        raw_path, locale, page, idx, family, config, out_card, root=root, backgrounds_dir=bg_root
                    )
                else:
                    raise ValueError(f"Unsupported composition design: {design!r}")
                cards.append(card)
        schema_ver = 2

    manifest = {
        "schema_version": schema_ver,
        "app": config.app_name,
        "device_family": family,
        "design": f"preset-{preset}" if preset else design,
        "target_size": list(config.targets[family]),
        "copy_sha256": config.copy_sha256(),
        "raw_manifest_sha256": raw_manifest_sha,
        "cards": cards,
        "upload_performed": False,
    }
    manifest_path = out_root / f"{config.manifest_prefix}_manifest_{family}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest
