"""5 Pinterest & Apple Design Award-grade dynamic multi-card spread presets (Blender 3D + Pillow fallback)."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .backgrounds import make_vertical_gradient
from .schema import PageSpec, ProjectConfig, sha256_file

PRESET_NAMES: tuple[str, ...] = (
    "3d-diptych",
    "kinetic-scurve",
    "cinema-flightdeck",
    "bento-popout",
    "fintech-duet",
)


def _solve_perspective_coeffs(
    src_pts: list[tuple[float, float]],
    dst_pts: list[tuple[float, float]],
) -> tuple[float, ...]:
    matrix: list[list[float]] = []
    for (sx, sy), (dx, dy) in zip(src_pts, dst_pts):
        matrix.append([dx, dy, 1.0, 0.0, 0.0, 0.0, -sx * dx, -sx * dy, sx])
        matrix.append([0.0, 0.0, 0.0, dx, dy, 1.0, -sy * dx, -sy * dy, sy])
    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(matrix[r][col]))
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        div = matrix[col][col]
        for j in range(col, n + 1):
            matrix[col][j] /= div
        for r in range(n):
            if r != col:
                factor = matrix[r][col]
                for j in range(col, n + 1):
                    matrix[r][j] -= factor * matrix[col][j]
    return tuple(matrix[i][n] for i in range(n))


def _fallback_3d_phone(raw_path: Path, angle_z: float = 0.0, dark_bezel: bool = False) -> Image.Image:
    """Pure-Pillow 3D-like hardware fallback when Blender renders are not supplied."""
    with Image.open(raw_path) as im:
        rgb = im.convert("RGB")
    sw = 760
    sh = round(rgb.height * sw / rgb.width)
    resized = rgb.resize((sw, sh), Image.Resampling.LANCZOS)
    pad = 26
    fw, fh = sw + pad * 2, sh + pad * 2
    dev = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dev)
    bezel = (26, 30, 38, 255) if dark_bezel else (178, 182, 188, 255)
    inner = (12, 14, 18, 255)
    dd.rounded_rectangle((0, 0, fw - 1, fh - 1), radius=82, fill=bezel)
    dd.rounded_rectangle((7, 7, fw - 8, fh - 8), radius=76, fill=inner)
    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, sw - 1, sh - 1), radius=64, fill=255)
    dev.paste(resized, (pad, pad), mask)
    nw, nh = round(sw * 0.27), round(sw * 0.062)
    dd.rounded_rectangle(((fw - nw) // 2, pad + 20, (fw + nw) // 2, pad + 20 + nh), radius=nh // 2, fill=(8, 8, 10, 255))
    if abs(angle_z) > 0.5:
        dev = dev.rotate(angle_z, resample=Image.Resampling.BICUBIC, expand=True)
    bbox = dev.getchannel("A").getbbox()
    return dev.crop(bbox) if bbox else dev


def _load_device_asset(
    raw_path: Path,
    render_path: Path | None,
    *,
    target_height: int,
    fallback_angle: float = 0.0,
    dark_bezel: bool = False,
) -> Image.Image:
    """Load real Blender Cycles RGBA render (cropped to alpha) or Pillow fallback, scaled cleanly."""
    if render_path is not None and render_path.is_file():
        with Image.open(render_path) as im:
            rgba = im.convert("RGBA")
        bbox = rgba.getchannel("A").getbbox()
        if bbox:
            rgba = rgba.crop(bbox)
    else:
        rgba = _fallback_3d_phone(raw_path, angle_z=fallback_angle, dark_bezel=dark_bezel)

    scale = target_height / max(1, rgba.height)
    new_size = (round(rgba.width * scale), round(rgba.height * scale))
    return rgba.resize(new_size, Image.Resampling.LANCZOS)


def _paste_with_studio_shadow(
    canvas: Image.Image,
    sprite: Image.Image,
    xy: tuple[int, int],
    *,
    shadow_alpha: float = 0.28,
    blur: int = 38,
    offset: tuple[int, int] = (24, 46),
    shadow_rgb: tuple[int, int, int] = (8, 10, 16),
) -> None:
    x, y = xy
    pad = blur * 3
    sh_layer = Image.new("RGBA", (sprite.width + pad * 2, sprite.height + pad * 2), (0, 0, 0, 0))
    alpha_mask = sprite.getchannel("A").point(lambda a: round(a * shadow_alpha))
    sil = Image.new("RGBA", sprite.size, (*shadow_rgb, 255))
    sil.putalpha(alpha_mask)
    sh_layer.paste(sil, (pad + offset[0], pad + offset[1]))
    canvas.alpha_composite(sh_layer.filter(ImageFilter.GaussianBlur(blur)), (x - pad, y - pad))
    canvas.alpha_composite(sprite, (x, y))


def _paste_native_callout(
    canvas: Image.Image,
    raw_path: Path,
    crop_box: tuple[int, int, int, int],
    xy: tuple[int, int],
    width: int,
    *,
    border_rgba: tuple[int, int, int, int] = (255, 255, 255, 245),
    shadow_alpha: float = 0.34,
    radius: int = 34,
    angle: float = 0.0,
) -> list[int]:
    """Crop an untouched region from raw simulator PNG and float it as a crisp elevated pop-out card."""
    with Image.open(raw_path) as im:
        part = im.convert("RGB").crop(crop_box)
    ch = round(part.height * width / max(1, part.width))
    part = part.resize((width, ch), Image.Resampling.LANCZOS)

    b = 8
    tile = Image.new("RGBA", (width + b * 2, ch + b * 2), (0, 0, 0, 0))
    ImageDraw.Draw(tile).rounded_rectangle((0, 0, tile.width - 1, tile.height - 1), radius=radius + 4, fill=border_rgba)
    mask = Image.new("L", (width, ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, ch - 1), radius=radius, fill=255)
    tile.paste(part, (b, b), mask)
    if abs(angle) > 0.2:
        tile = tile.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)

    _paste_with_studio_shadow(canvas, tile, xy, shadow_alpha=shadow_alpha, blur=30, offset=(12, 28))
    return [xy[0], xy[1], xy[0] + tile.width, xy[1] + tile.height]


def _draw_tilted_pill(
    canvas: Image.Image,
    text: str,
    font,
    xy: tuple[int, int],
    *,
    bg_hex: str,
    fg_hex: str,
    angle: float = -2.8,
    pad_x: int = 34,
    pad_y: int = 16,
) -> tuple[int, int]:
    """Draw a vibrant tilted sticker/pill badge (Pinterest / Gentler Streak editorial pop)."""
    probe = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    bbox = probe.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pw, ph = tw + pad_x * 2, th + pad_y * 2
    pill = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
    pd = ImageDraw.Draw(pill)
    pd.rounded_rectangle((0, 0, pw - 1, ph - 1), radius=ph // 2, fill=bg_hex)
    pd.text((pad_x - bbox[0], pad_y - bbox[1]), text, font=font, fill=fg_hex)
    rot = pill.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    _paste_with_studio_shadow(canvas, rot, xy, shadow_alpha=0.18, blur=16, offset=(6, 12))
    return rot.width, rot.height


def _draw_dual_headline(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    title: str,
    sub: str,
    locale: str,
    max_w: int,
    *,
    ink: str,
    accent: str,
    muted: str,
    load_font_fn,
    fit_headline_fn,
    wrap_fn,
    start_size: int = 120,
    sub_size: int = 38,
    align: str = "left",
    accent_last_line: bool = True,
) -> list[int]:
    """Render mixed-weight, dual-color high-impact display typography without repetitive template counters."""
    title_fnt, _, t_size, t_lines = fit_headline_fn(
        draw, title, locale, max_w, start_size=start_size, min_size=68, max_lines=3, editorial=True
    )
    cur_y = y
    for i, line in enumerate(t_lines):
        use_bold = (i > 0) or (len(t_lines) == 1)
        f = load_font_fn(locale, t_size, bold=use_bold, editorial=True)[0]
        lw = draw.textlength(line, font=f)
        lx = x + (max_w - lw) / 2 if align == "center" else x
        col = accent if (accent_last_line and i == len(t_lines) - 1 and len(t_lines) > 1) else ink
        draw.text((round(lx), cur_y), line, font=f, fill=col)
        cur_y += round(t_size * 1.16)

    cur_y += 26
    sub_fnt = load_font_fn(locale, sub_size, bold=False)[0]
    s_lines = wrap_fn(draw, sub, sub_fnt, max_w, locale)
    for line in s_lines[:3]:
        lw = draw.textlength(line, font=sub_fnt)
        lx = x + (max_w - lw) / 2 if align == "center" else x
        draw.text((round(lx), cur_y), line, font=sub_fnt, fill=muted)
        cur_y += round(sub_size * 1.38)
    return [x, y, x + max_w, cur_y]


def _slice_master_to_cards(
    master: Image.Image,
    indices: list[int],
    w: int,
    h: int,
    locale: str,
    family: str,
    config: ProjectConfig,
    raw_paths: list[Path],
    out_root: Path,
    root: Path,
    design_tag: str,
    text_boxes: dict[int, list[int]],
) -> list[dict[str, Any]]:
    """Slice wide master canvas (N*W x H) into pixel-exact App Store upload cards."""
    cards: list[dict[str, Any]] = []
    for slot, page_idx in enumerate(indices):
        page = config.pages[page_idx]
        crop_box = (slot * w, 0, (slot + 1) * w, h)
        card_im = master.crop(crop_box).convert("RGB")
        out_path = out_root / locale / f"{family}-{page.slug}.png"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        card_im.save(out_path, optimize=True)
        raw_p = raw_paths[page_idx]
        with Image.open(raw_p) as rim:
            nsize = list(rim.size)
        title, sub = config.copy[locale][page.slug]
        tb = text_boxes.get(page_idx, [84, 120, w - 84, 520])
        cards.append(
            {
                "locale": locale,
                "slug": page.slug,
                "family": family,
                "design": f"preset-{design_tag}",
                "path": str(out_path.relative_to(root)) if out_path.is_relative_to(root) else str(out_path),
                "sha256": sha256_file(out_path),
                "raw_path": str(raw_p.relative_to(root)) if raw_p.is_relative_to(root) else str(raw_p),
                "raw_sha256": sha256_file(raw_p),
                "target": [w, h],
                "native_size": nsize,
                "crop": [0, 0, nsize[0], nsize[1]],
                "text_bbox": tb,
                "device_bbox": [0, min(h - 10, tb[3] + 40), w, h],
                "title": title,
                "subtitle": sub,
                "ui_pixels_repainted": False,
                "cross_seam_spread": True,
            }
        )
    return cards


def compose_preset_sequence(
    preset: str,
    raw_paths: list[Path],
    locale: str,
    family: str,
    config: ProjectConfig,
    out_root: Path,
    *,
    root: Path,
    load_font_fn,
    fit_headline_fn,
    wrap_fn,
    device_renders: dict[int, Path] | None = None,
) -> list[dict[str, Any]]:
    """Compose a full multi-card dynamic spread sequence (2+2 diptychs or 4-card panorama) and slice."""
    if preset not in PRESET_NAMES:
        raise ValueError(f"Unknown preset {preset!r}. Valid: {PRESET_NAMES}")
    w, h = config.targets[family]
    renders = device_renders or {}
    n = len(config.pages)
    if n < 2:
        raise ValueError(f"Dynamic spread preset {preset!r} requires at least 2 pages")

    callouts_meta: dict[str, Any] = config.extra.get("preset_callouts") or {}
    badges_meta: dict[str, str] = config.extra.get("preset_badges") or {}
    all_cards: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 1. 3D DIPTYCH (2+2 Cross-Seam Blender Silver Titanium Spreads)
    # ------------------------------------------------------------------
    if preset == "3d-diptych":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        for pair_idx, idxs in enumerate(pairs):
            dark = pair_idx % 2 == 1
            mw = w * len(idxs)
            bg = "#171816" if dark else "#F3EDE2"
            master = Image.new("RGBA", (mw, h), bg)
            # Subtle studio radial light pool across the seam
            pool = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pool)
            pd.ellipse((int(mw * 0.18), int(h * 0.25), int(mw * 0.85), int(h * 0.95)), fill=(255, 224, 190, 26 if dark else 65))
            master.alpha_composite(pool.filter(ImageFilter.GaussianBlur(150)))

            draw = ImageDraw.Draw(master)
            ink = "#FAF7F0" if dark else "#1E1C1A"
            accent = "#F29D6B" if dark else "#C84B24"
            muted = "#B5B8B0" if dark else "#6A6158"
            tboxes: dict[int, list[int]] = {}
            for slot, pidx in enumerate(idxs):
                page = config.pages[pidx]
                title, sub = config.copy[locale][page.slug]
                x0 = slot * w + 92
                bf = load_font_fn(locale, 34, bold=True, editorial=True)[0]
                draw.text((x0, 96), config.theme.brand_label, font=bf, fill=accent)
                tb = _draw_dual_headline(
                    draw, x0, 166, title, sub, locale, w - 184,
                    ink=ink, accent=accent, muted=muted,
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=118, sub_size=36,
                )
                tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

            base_y = max(tb[3] for tb in tboxes.values()) + 76
            for slot, pidx in enumerate(idxs):
                dev = _load_device_asset(
                    raw_paths[pidx], renders.get(pidx),
                    target_height=round(h * 0.86),
                    fallback_angle=-12 if not dark else 12,
                    dark_bezel=dark,
                )
                # Oversized seam-crossing placement (Card 1 crosses right into Card 2!)
                if len(idxs) == 2:
                    cx = round(w * (0.64 if slot == 0 else 1.48))
                    cy = base_y + (0 if slot == 0 else 185)
                else:
                    cx, cy = w // 2, base_y
                _paste_with_studio_shadow(master, dev, (cx - dev.width // 2, cy), shadow_alpha=0.34 if dark else 0.22, blur=42)

            # Floating native UI highlight callout crossing front of bezel
            for slot, pidx in enumerate(idxs):
                slug = config.pages[pidx].slug
                if slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[slug]
                    card_cx = slot * w + 120
                    card_cy = base_y + round(h * (0.42 if slot == 0 else 0.48))
                    _paste_native_callout(
                        master, raw_paths[pidx], (cx0, cy0, cx1, cy1), (card_cx, card_cy),
                        width=round(w * 0.80),
                        border_rgba=(60, 62, 58, 255) if dark else (255, 255, 255, 250),
                        angle=-1.5 if slot == 0 else 1.5,
                    )

            all_cards.extend(_slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes))
        return all_cards

    # ------------------------------------------------------------------
    # 2. KINETIC S-CURVE (4W x H Continuous Speed Track + Top/Bottom Flip)
    # ------------------------------------------------------------------
    if preset == "kinetic-scurve":
        mw = w * n
        master = make_vertical_gradient((mw, h), (15, 23, 54), (9, 13, 22)).convert("RGBA")
        # Continuous sweeping cobalt + volt-lime kinetic ribbon crossing all 4 cards
        track = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
        td = ImageDraw.Draw(track)
        td.ellipse((-300, -240, round(w * 1.45), round(h * 0.72)), fill=(29, 78, 216, 175))
        td.ellipse((round(w * 1.9), round(h * 0.35), round(w * 3.5), round(h * 1.15)), fill=(29, 78, 216, 135))
        track = track.filter(ImageFilter.GaussianBlur(130))
        master.alpha_composite(track)

        # Crisp vector speed diagonal crossing all 4 seams
        vec = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vec)
        pts = [(0, round(h * 0.78)), (round(w * 1.15), round(h * 0.42)), (round(w * 2.35), round(h * 0.62)), (mw, round(h * 0.28))]
        vd.line(pts, fill=(163, 230, 53, 185), width=26)
        vd.line([(x, y + 48) for x, y in pts], fill=(56, 189, 248, 120), width=10)
        master.alpha_composite(vec)

        draw = ImageDraw.Draw(master)
        tboxes = {}
        for idx in range(n):
            page = config.pages[idx]
            title, sub = config.copy[locale][page.slug]
            x0 = idx * w + 88

            if idx == 0:
                # Card 1: Top headline + rising 3D phone crossing seam into Card 2
                _draw_tilted_pill(master, badges_meta.get(page.slug, "LIVE GPS TRACK"), load_font_fn(locale, 28, bold=True)[0], (x0, 108), bg_hex="#BEF264", fg_hex="#0F172A", angle=-2.5)
                tb = _draw_dual_headline(
                    draw, x0, 206, title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#BEF264", muted="#CBD5E1",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=122, sub_size=36,
                )
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]
                dev = _load_device_asset(raw_paths[idx], renders.get(idx), target_height=round(h * 0.84), fallback_angle=-14, dark_bezel=True)
                _paste_with_studio_shadow(master, dev, (idx * w + round(w * 0.22), tb[3] + 54), shadow_alpha=0.45, blur=44)

            elif idx == 1:
                # Card 2 (FLIPPED!): 3D phone enters from TOP edge + floating PB badge + BOTTOM headline!
                dev = _load_device_asset(raw_paths[idx], renders.get(idx), target_height=round(h * 0.76), fallback_angle=12, dark_bezel=True)
                _paste_with_studio_shadow(master, dev, (idx * w + round(w * 0.08), -310), shadow_alpha=0.45, blur=44)
                _draw_tilted_pill(master, badges_meta.get(page.slug, "3'58\" /km · NEW PB"), load_font_fn(locale, 34, bold=True)[0], (idx * w + 130, round(h * 0.56)), bg_hex="#38BDF8", fg_hex="#090D16", angle=3.0)
                tb = _draw_dual_headline(
                    draw, x0, round(h * 0.72), title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#38BDF8", muted="#CBD5E1",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=118, sub_size=36,
                )
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]

            elif idx == 2:
                # Card 3: Top headline + tilted 3D phone crossing right seam + floating HR callout
                _draw_tilted_pill(master, badges_meta.get(page.slug, "ZONE 4 · 164 BPM"), load_font_fn(locale, 28, bold=True)[0], (x0, 108), bg_hex="#38BDF8", fg_hex="#090D16", angle=-2.0)
                tb = _draw_dual_headline(
                    draw, x0, 206, title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#BEF264", muted="#CBD5E1",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=118, sub_size=36,
                )
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]
                dev = _load_device_asset(raw_paths[idx], renders.get(idx), target_height=round(h * 0.84), fallback_angle=-10, dark_bezel=True)
                _paste_with_studio_shadow(master, dev, (idx * w + round(w * 0.14), tb[3] + 58), shadow_alpha=0.45, blur=44)
                if page.slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[page.slug]
                    _paste_native_callout(master, raw_paths[idx], (cx0, cy0, cx1, cy1), (idx * w + 94, round(h * 0.64)), width=round(w * 0.78), border_rgba=(163, 230, 53, 255), angle=2.0)

            else:
                # Card 4 (Flighty-style Dual Top/Bottom Split Hero!)
                dev_top = _load_device_asset(raw_paths[0], renders.get(0), target_height=round(h * 0.74), fallback_angle=0, dark_bezel=True)
                _paste_with_studio_shadow(master, dev_top, (idx * w + (w - dev_top.width) // 2, -round(dev_top.height * 0.56)), shadow_alpha=0.42, blur=36)
                tb = _draw_dual_headline(
                    draw, x0, round(h * 0.36), title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#BEF264", muted="#CBD5E1",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=112, sub_size=35, align="center",
                )
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]
                dev_bot = _load_device_asset(raw_paths[idx], renders.get(idx), target_height=round(h * 0.78), fallback_angle=0, dark_bezel=True)
                _paste_with_studio_shadow(master, dev_bot, (idx * w + (w - dev_bot.width) // 2, tb[3] + 64), shadow_alpha=0.42, blur=36)

        return _slice_master_to_cards(master, list(range(n)), w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes)

    # ------------------------------------------------------------------
    # 3. CINEMA FLIGHTDECK (Flighty + Opal Dark Atmospheric 2+2 Spread)
    # ------------------------------------------------------------------
    if preset == "cinema-flightdeck":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        for pair_idx, idxs in enumerate(pairs):
            mw = w * len(idxs)
            master = make_vertical_gradient((mw, h), (7, 10, 18), (15, 22, 38)).convert("RGBA")
            glow = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            if pair_idx == 0:
                gd.ellipse((int(mw * 0.20), int(h * 0.20), int(mw * 0.90), int(h * 0.85)), fill=(14, 165, 233, 62))
                gd.ellipse((int(mw * 0.45), int(h * 0.42), int(mw * 1.05), int(h * 1.05)), fill=(52, 211, 153, 44))
            else:
                gd.ellipse((int(mw * 0.05), int(h * 0.22), int(mw * 0.75), int(h * 0.88)), fill=(99, 102, 241, 64))
                gd.ellipse((int(mw * 0.50), int(h * 0.30), int(mw * 1.02), int(h * 0.90)), fill=(56, 189, 248, 52))
            master.alpha_composite(glow.filter(ImageFilter.GaussianBlur(150)))

            draw = ImageDraw.Draw(master)
            tboxes = {}
            if pair_idx == 0:
                # Pair 1: Card 1 left editorial hero + huge 3D phone sweeping across seam into Card 2
                for slot, pidx in enumerate(idxs):
                    page = config.pages[pidx]
                    title, sub = config.copy[locale][page.slug]
                    x0 = slot * w + 88
                    if slot == 0:
                        _draw_tilted_pill(master, badges_meta.get(page.slug, "LIVE TELEMETRY"), load_font_fn(locale, 26, bold=True)[0], (x0, 106), bg_hex="#0EA5E9", fg_hex="#04101B", angle=0.0)
                    tb = _draw_dual_headline(
                        draw, x0, 198 if slot == 0 else 120, title, sub, locale, w - 176,
                        ink="#F8FAFC", accent="#38BDF8", muted="#94A3B8",
                        load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                        start_size=122 if slot == 0 else 112, sub_size=36,
                    )
                    tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

                base_y = max(tb[3] for tb in tboxes.values()) + 70
                dev0 = _load_device_asset(raw_paths[idxs[0]], renders.get(idxs[0]), target_height=round(h * 0.88), fallback_angle=-16, dark_bezel=True)
                _paste_with_studio_shadow(master, dev0, (round(w * 0.16), base_y), shadow_alpha=0.52, blur=48)
                if len(idxs) > 1:
                    dev1 = _load_device_asset(raw_paths[idxs[1]], renders.get(idxs[1]), target_height=round(h * 0.84), fallback_angle=-12, dark_bezel=True)
                    _paste_with_studio_shadow(master, dev1, (w + round(w * 0.08), base_y + 130), shadow_alpha=0.52, blur=48)
            else:
                # Pair 2: Card 3 exploded Bento stack, Card 4 Flighty-style dual top/bottom 3D split
                p0 = idxs[0]
                page0 = config.pages[p0]
                t0, s0 = config.copy[locale][page0.slug]
                tb0 = _draw_dual_headline(
                    draw, 88, 128, t0, s0, locale, w - 176,
                    ink="#F8FAFC", accent="#34D399", muted="#94A3B8",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=116, sub_size=36,
                )
                tboxes[p0] = tb0
                dev0 = _load_device_asset(raw_paths[p0], renders.get(p0), target_height=round(h * 0.82), fallback_angle=12, dark_bezel=True)
                _paste_with_studio_shadow(master, dev0, (round(w * 0.16), tb0[3] + 64), shadow_alpha=0.52, blur=46)
                if page0.slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[page0.slug]
                    _paste_native_callout(master, raw_paths[p0], (cx0, cy0, cx1, cy1), (78, round(h * 0.56)), width=round(w * 0.84), border_rgba=(52, 211, 153, 255), angle=-2.2)

                if len(idxs) > 1:
                    p1 = idxs[1]
                    page1 = config.pages[p1]
                    t1, s1 = config.copy[locale][page1.slug]
                    dev_t = _load_device_asset(raw_paths[p1], renders.get(p1), target_height=round(h * 0.72), fallback_angle=0, dark_bezel=True)
                    _paste_with_studio_shadow(master, dev_t, (w + (w - dev_t.width) // 2, -round(dev_t.height * 0.55)), shadow_alpha=0.45, blur=38)
                    tb1 = _draw_dual_headline(
                        draw, w + 88, round(h * 0.35), t1, s1, locale, w - 176,
                        ink="#F8FAFC", accent="#38BDF8", muted="#94A3B8",
                        load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                        start_size=110, sub_size=35, align="center",
                    )
                    tboxes[p1] = [tb1[0] - w, tb1[1], tb1[2] - w, tb1[3]]
                    dev_b = _load_device_asset(raw_paths[p1], renders.get(p1), target_height=round(h * 0.78), fallback_angle=0, dark_bezel=True)
                    _paste_with_studio_shadow(master, dev_b, (w + (w - dev_b.width) // 2, tb1[3] + 66), shadow_alpha=0.45, blur=38)

            all_cards.extend(_slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes))
        return all_cards

    # ------------------------------------------------------------------
    # 4. BENTO POP-OUT (Vibrant Color-Blocked 2+2 + Tilted Stickers + Floating Widgets)
    # ------------------------------------------------------------------
    if preset == "bento-popout":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        pair_colors = [("#FFF3D4", "#FFE4E1", "#FF5A36"), ("#E1F8EB", "#E6E8FF", "#6D28D9")]
        for pair_idx, idxs in enumerate(pairs):
            mw = w * len(idxs)
            c_left, c_right, acc = pair_colors[pair_idx % len(pair_colors)]
            master = Image.new("RGBA", (mw, h), c_left)
            if len(idxs) == 2:
                ImageDraw.Draw(master).rectangle((w, 0, mw, h), fill=c_right)
            # Soft diagonal organic color splash bridging the seam
            splash = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            sd = ImageDraw.Draw(splash)
            sd.ellipse((int(w * 0.55), int(h * 0.36), int(w * 1.48), int(h * 0.92)), fill=(255, 255, 255, 130))
            master.alpha_composite(splash.filter(ImageFilter.GaussianBlur(95)))

            draw = ImageDraw.Draw(master)
            tboxes = {}
            for slot, pidx in enumerate(idxs):
                page = config.pages[pidx]
                title, sub = config.copy[locale][page.slug]
                x0 = slot * w + 88
                badge_txt = badges_meta.get(page.slug, f"{config.theme.brand_label} · 0{pidx + 1}")
                _draw_tilted_pill(master, badge_txt, load_font_fn(locale, 28, bold=True)[0], (x0, 102), bg_hex=acc, fg_hex="#FFFFFF", angle=-2.6 if slot == 0 else 2.2)
                tb = _draw_dual_headline(
                    draw, x0, 198, title, sub, locale, w - 176,
                    ink="#1E1B2E", accent=acc, muted="#57516B",
                    load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                    start_size=118, sub_size=36,
                )
                tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

            base_y = max(tb[3] for tb in tboxes.values()) + 68
            for slot, pidx in enumerate(idxs):
                dev = _load_device_asset(raw_paths[pidx], renders.get(pidx), target_height=round(h * 0.84), fallback_angle=-10 if slot == 0 else 10, dark_bezel=False)
                cx = round(w * (0.56 if slot == 0 else 1.48))
                cy = base_y + (0 if slot == 0 else 130)
                _paste_with_studio_shadow(master, dev, (cx - dev.width // 2, cy), shadow_alpha=0.20, blur=36, shadow_rgb=(45, 30, 70))

            # Floating Bento widget bridging across the seam!
            for slot, pidx in enumerate(idxs):
                slug = config.pages[pidx].slug
                if slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[slug]
                    bx = round(w * 0.60) if slot == 0 else (w + 130)
                    by = base_y + round(h * (0.46 if slot == 0 else 0.50))
                    _paste_native_callout(master, raw_paths[pidx], (cx0, cy0, cx1, cy1), (bx, by), width=round(w * 0.78), border_rgba=(255, 255, 255, 255), angle=-2.4 if slot == 0 else 2.2)

            all_cards.extend(_slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes))
        return all_cards

    # ------------------------------------------------------------------
    # 5. FINTECH DUET (Overlapping Dual-3D-Phone Seam Duet + Top/Bottom Counter-Balance)
    # ------------------------------------------------------------------
    pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
    for pair_idx, idxs in enumerate(pairs):
        mw = w * len(idxs)
        if pair_idx == 0:
            master = make_vertical_gradient((mw, h), (49, 46, 129), (30, 27, 75)).convert("RGBA")
            # Bright ice-platinum diagonal half on Card 2
            poly = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            ImageDraw.Draw(poly).polygon([(round(w * 0.92), 0), (mw, 0), (mw, h), (round(w * 0.72), h)], fill=(238, 242, 255, 255))
            master.alpha_composite(poly)
            ink0, acc0, mut0 = "#FFFFFF", "#A5B4FC", "#C7D2FE"
            ink1, acc1, mut1 = "#0F172A", "#4F46E5", "#475569"
        else:
            master = make_vertical_gradient((mw, h), (6, 78, 59), (15, 23, 42)).convert("RGBA")
            glow = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse((int(mw * 0.25), int(h * 0.25), int(mw * 0.85), int(h * 0.85)), fill=(16, 185, 129, 75))
            master.alpha_composite(glow.filter(ImageFilter.GaussianBlur(140)))
            ink0, acc0, mut0 = "#FFFFFF", "#34D399", "#A7F3D0"
            ink1, acc1, mut1 = "#FFFFFF", "#6EE7B7", "#CBD5E1"

        draw = ImageDraw.Draw(master)
        tboxes = {}
        # Card 1: TOP-LEFT headline + rising angled 3D phone from bottom-left
        p0 = idxs[0]
        t0, s0 = config.copy[locale][config.pages[p0].slug]
        tb0 = _draw_dual_headline(
            draw, 88, 124, t0, s0, locale, w - 176,
            ink=ink0, accent=acc0, muted=mut0,
            load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
            start_size=120, sub_size=36,
        )
        tboxes[p0] = tb0

        dev0 = _load_device_asset(raw_paths[p0], renders.get(p0), target_height=round(h * 0.80), fallback_angle=-16, dark_bezel=(pair_idx == 1))
        _paste_with_studio_shadow(master, dev0, (round(w * 0.04), tb0[3] + 120), shadow_alpha=0.40, blur=44)

        if len(idxs) > 1:
            p1 = idxs[1]
            t1, s1 = config.copy[locale][config.pages[p1].slug]
            # Card 2: Upper seam-crossing 3D phone (elevated!) + BOTTOM-LEFT headline (PIN #07 counter-balance!)
            dev1 = _load_device_asset(raw_paths[p1], renders.get(p1), target_height=round(h * 0.72), fallback_angle=12, dark_bezel=(pair_idx == 1))
            _paste_with_studio_shadow(master, dev1, (round(w * 0.82), -170), shadow_alpha=0.38, blur=44)

            # Floating metallic card / widget pop-out across the seam
            slug0 = config.pages[p0].slug
            if slug0 in callouts_meta:
                cx0, cy0, cx1, cy1 = callouts_meta[slug0]
                _paste_native_callout(master, raw_paths[p0], (cx0, cy0, cx1, cy1), (round(w * 0.62), round(h * 0.48)), width=round(w * 0.72), border_rgba=(255, 255, 255, 245), angle=-3.0)

            tb1 = _draw_dual_headline(
                draw, w + 88, round(h * 0.73), t1, s1, locale, w - 176,
                ink=ink1, accent=acc1, muted=mut1,
                load_font_fn=load_font_fn, fit_headline_fn=fit_headline_fn, wrap_fn=wrap_fn,
                start_size=116, sub_size=36,
            )
            tboxes[p1] = [tb1[0] - w, tb1[1], tb1[2] - w, tb1[3]]

        all_cards.extend(_slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes))

    return all_cards
