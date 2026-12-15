"""Built-in App Store screenshot style presets (5 distinct visual directions, pure Pillow + stdlib)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter

from .backgrounds import make_vertical_gradient
from .schema import PageSpec, ProjectConfig, sha256_file

PRESET_NAMES: tuple[str, ...] = (
    "warm-editorial",
    "obsidian-pro",
    "panoramic-3d",
    "pastel-aurora",
    "swiss-bold",
)


def _solve_perspective_coeffs(
    src_pts: list[tuple[float, float]],
    dst_pts: list[tuple[float, float]],
) -> tuple[float, ...]:
    """Solve 8-coefficient projective transform mapping dst -> src using pure-Python Gaussian elimination."""
    matrix: list[list[float]] = []
    for (sx, sy), (dx, dy) in zip(src_pts, dst_pts):
        matrix.append([dx, dy, 1.0, 0.0, 0.0, 0.0, -sx * dx, -sx * dy, sx])
        matrix.append([0.0, 0.0, 0.0, dx, dy, 1.0, -sy * dx, -sy * dy, sy])

    n = 8
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(matrix[r][col]))
        matrix[col], matrix[pivot] = matrix[pivot], matrix[col]
        div = matrix[col][col]
        if abs(div) < 1e-12:
            raise ValueError("Singular perspective transform matrix")
        for j in range(col, n + 1):
            matrix[col][j] /= div
        for r in range(n):
            if r == col:
                continue
            factor = matrix[r][col]
            for j in range(col, n + 1):
                matrix[r][j] -= factor * matrix[col][j]

    return tuple(matrix[i][n] for i in range(n))


def _make_aurora_canvas(size: tuple[int, int], index: int) -> Image.Image:
    """Create a bright pastel aurora mesh background with guaranteed high top-zone contrast."""
    w, h = size
    palettes = [
        ((248, 245, 255), (233, 244, 255), (255, 214, 224), (199, 218, 255)),
        ((244, 252, 248), (242, 244, 255), (195, 242, 223), (221, 214, 254)),
        ((255, 248, 241), (245, 240, 255), (254, 226, 200), (209, 232, 255)),
    ]
    top_c, bot_c, blob1, blob2 = palettes[index % len(palettes)]
    base = make_vertical_gradient(size, top_c, bot_c).convert("RGBA")

    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((-int(w * 0.2), int(h * 0.42), int(w * 0.78), int(h * 0.96)), fill=(*blob1, 145))
    gd.ellipse((int(w * 0.32), int(h * 0.50), int(w * 1.22), int(h * 1.05)), fill=(*blob2, 145))
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    base.alpha_composite(glow)
    return base


def _render_framed_device(
    raw_pixels: Image.Image,
    target_w: int,
    *,
    bezel_rgb: tuple[int, int, int],
    inner_border_rgb: tuple[int, int, int],
    corner_radius: int = 58,
    bezel_pad: int = 20,
    include_notch: bool = True,
) -> Image.Image:
    """Wrap untouched simulator pixels inside a clean hardware bezel without altering interior UI."""
    scale = target_w / raw_pixels.width
    sw = round(raw_pixels.width * scale)
    sh = round(raw_pixels.height * scale)
    resized = raw_pixels.resize((sw, sh), Image.Resampling.LANCZOS)

    fw = sw + bezel_pad * 2
    fh = sh + bezel_pad * 2
    dev = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
    dd = ImageDraw.Draw(dev)
    dd.rounded_rectangle((0, 0, fw - 1, fh - 1), radius=corner_radius + 14, fill=(*bezel_rgb, 255))
    dd.rounded_rectangle(
        (4, 4, fw - 5, fh - 5),
        radius=corner_radius + 10,
        outline=(*inner_border_rgb, 255),
        width=3,
    )

    mask = Image.new("L", (sw, sh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, sw - 1, sh - 1), radius=corner_radius, fill=255)
    dev.paste(resized, (bezel_pad, bezel_pad), mask)

    if include_notch:
        nw = round(sw * 0.28)
        nh = round(sw * 0.062)
        nx = (fw - nw) // 2
        ny = bezel_pad + round(sw * 0.025)
        dd.rounded_rectangle((nx, ny, nx + nw, ny + nh), radius=nh // 2, fill=(14, 15, 18, 255))
    return dev


def _tilt_device_perspective(device_rgba: Image.Image, direction: str) -> Image.Image:
    """Apply a crisp 3D-like projective perspective tilt to a device render using pure Pillow."""
    w, h = device_rgba.size
    margin_x = round(w * 0.12)
    margin_y = round(h * 0.08)
    out_w = w + margin_x * 2
    out_h = h + margin_y * 2

    src = [(0.0, 0.0), (float(w), 0.0), (float(w), float(h)), (0.0, float(h))]
    if direction == "left":
        dst = [
            (margin_x + w * 0.06, margin_y + h * 0.03),
            (margin_x + w * 0.96, margin_y - h * 0.01),
            (margin_x + w * 0.90, margin_y + h * 0.98),
            (margin_x + w * 0.02, margin_y + h * 0.92),
        ]
    elif direction == "right":
        dst = [
            (margin_x + w * 0.04, margin_y - h * 0.01),
            (margin_x + w * 0.94, margin_y + h * 0.03),
            (margin_x + w * 0.98, margin_y + h * 0.92),
            (margin_x + w * 0.10, margin_y + h * 0.98),
        ]
    else:
        dst = [
            (margin_x + w * 0.03, margin_y + h * 0.01),
            (margin_x + w * 0.97, margin_y + h * 0.01),
            (margin_x + w * 0.99, margin_y + h * 0.99),
            (margin_x + w * 0.01, margin_y + h * 0.99),
        ]

    coeffs = _solve_perspective_coeffs(src, dst)
    warped = device_rgba.transform(
        (out_w, out_h),
        Image.Transform.PERSPECTIVE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )
    bbox = warped.getchannel("A").getbbox()
    return warped.crop(bbox) if bbox else warped


def compose_preset_card(
    preset: str,
    raw_path: Path,
    locale: str,
    page: PageSpec,
    index: int,
    family: str,
    config: ProjectConfig,
    out_path: Path,
    *,
    root: Path,
    load_font_fn,
    fit_headline_fn,
    wrap_fn,
) -> dict[str, Any]:
    """Compose one card using any of the 5 built-in visual presets."""
    if preset not in PRESET_NAMES:
        raise ValueError(f"Unknown preset {preset!r}. Valid presets: {PRESET_NAMES}")

    w, h = config.targets[family]
    ipad = family == "ipad"
    margin = 112 if ipad else 84
    title, sub = config.copy[locale][page.slug]

    with Image.open(raw_path) as raw_im:
        raw_rgb = raw_im.convert("RGB")
    native_size = list(raw_rgb.size)

    # Preset palette & surface setup
    if preset == "warm-editorial":
        is_dark = page.dark or (index == len(config.pages) - 1)
        bg_hex = "#1F211E" if is_dark else ["#FAF7F1", "#F5EFE6", "#F2F5F0"][index % 3]
        canvas = Image.new("RGBA", (w, h), bg_hex)
        ink = "#FAF8F2" if is_dark else "#231F1C"
        muted = "#BFC2BA" if is_dark else "#665E55"
        accent = "#C4552D"
        bezel = (44, 46, 42) if is_dark else (32, 30, 28)
        border = (78, 80, 74) if is_dark else (76, 70, 64)
        shadow_rgba = (0, 0, 0, 90 if is_dark else 52)
    elif preset == "obsidian-pro":
        top_c, bot_c = [(10, 14, 22), (14, 18, 28), (11, 16, 24)][index % 3], [(22, 30, 46), (26, 22, 42), (16, 34, 40)][index % 3]
        canvas = make_vertical_gradient((w, h), top_c, bot_c).convert("RGBA")
        glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse((int(w * 0.1), int(h * 0.36), int(w * 0.9), int(h * 0.88)), fill=(34, 211, 238, 42))
        canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(130)))
        ink, muted, accent = "#F8FAFC", "#94A3B8", "#34D399"
        bezel, border, shadow_rgba = (28, 33, 44), (66, 78, 98), (0, 0, 0, 130)
    elif preset == "panoramic-3d":
        top_c, bot_c = [(242, 245, 252), (238, 244, 255), (240, 247, 244)][index % 3], [(222, 231, 248), (224, 230, 249), (218, 238, 230)][index % 3]
        canvas = make_vertical_gradient((w, h), top_c, bot_c).convert("RGBA")
        # Continuous diagonal ribbon accent across cards
        ribbon = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        rd = ImageDraw.Draw(ribbon)
        y_shift = (index % 3) * 120
        rd.polygon(
            [(-80, int(h * 0.58) - y_shift), (w + 80, int(h * 0.44) - y_shift), (w + 80, int(h * 0.66) - y_shift), (-80, int(h * 0.80) - y_shift)],
            fill=(79, 70, 229, 28),
        )
        canvas.alpha_composite(ribbon.filter(ImageFilter.GaussianBlur(18)))
        ink, muted, accent = "#0F172A", "#475569", "#4F46E5"
        bezel, border, shadow_rgba = (24, 27, 36), (72, 78, 96), (15, 23, 42, 78)
    elif preset == "pastel-aurora":
        canvas = _make_aurora_canvas((w, h), index)
        ink, muted, accent = "#1E1B2E", "#5A5470", "#7C3AED"
        bezel, border, shadow_rgba = (255, 255, 255), (226, 222, 238), (88, 70, 140, 44)
    else:  # swiss-bold
        themes = [
            ("#1D4ED8", "#FFFFFF", "#DBEAFE", "#FACC15", (15, 23, 42), (51, 65, 85)),
            ("#111827", "#FFFFFF", "#9CA3AF", "#A3E635", (31, 41, 55), (75, 85, 99)),
            ("#F8FAFC", "#0F172A", "#475569", "#1D4ED8", (15, 23, 42), (71, 85, 105)),
        ]
        bg_hex, ink, muted, accent, bezel, border = themes[index % len(themes)]
        canvas = Image.new("RGBA", (w, h), bg_hex)
        shadow_rgba = (0, 0, 0, 88)

    draw = ImageDraw.Draw(canvas)
    max_w = w - margin * 2

    # Header band per preset
    if preset == "swiss-bold":
        num_fnt, _ = load_font_fn(locale, 42 if ipad else 36, bold=True, editorial=True)
        draw.text((margin, 78), f"{index + 1:02}", font=num_fnt, fill=accent)
        brand_fnt, _ = load_font_fn(locale, 36 if ipad else 32, bold=True, editorial=True)
        draw.text((margin + 78, 82), config.theme.brand_label.upper(), font=brand_fnt, fill=ink)
        draw.line((margin, 144, w - margin, 144), fill=accent, width=4)
        y = 182
    elif preset in ("obsidian-pro", "pastel-aurora"):
        pill_fnt, _ = load_font_fn(locale, 30 if ipad else 26, bold=True)
        label = f"{config.theme.brand_label}  ·  {index + 1:02} / {len(config.pages):02}"
        pw = round(draw.textlength(label, font=pill_fnt)) + 48
        pill_bg = (30, 41, 59, 230) if preset == "obsidian-pro" else (255, 255, 255, 220)
        draw.rounded_rectangle((margin, 84, margin + pw, 142), radius=29, fill=pill_bg)
        draw.text((margin + 24, 96), label, font=pill_fnt, fill=accent)
        y = 184
    else:
        brand_fnt, _ = load_font_fn(locale, 42 if ipad else 34, bold=True, editorial=True)
        draw.text((margin, 84), config.theme.brand_label, font=brand_fnt, fill=accent)
        cnt_fnt, _ = load_font_fn(locale, 28 if ipad else 24, bold=False, editorial=True)
        draw.text((w - margin - 120, 90), f"{index + 1:02} / {len(config.pages):02}", font=cnt_fnt, fill=muted)
        y = 178

    title_fnt, font_meta, title_size, title_lines = fit_headline_fn(
        draw,
        title,
        locale,
        max_w,
        start_size=132 if ipad else 104,
        min_size=64,
        max_lines=3,
        editorial=(preset in ("warm-editorial", "swiss-bold")),
    )
    for line in title_lines:
        draw.text((margin, y), line, font=title_fnt, fill=ink)
        y += round(title_size * 1.2)
    y += 22

    sub_fnt, _ = load_font_fn(locale, 42 if ipad else 36, bold=False)
    sub_lines = wrap_fn(draw, sub, sub_fnt, max_w, locale)
    if len(sub_lines) > 3:
        raise ValueError(f"Subtitle overflow for {locale}/{page.slug}")
    for line in sub_lines:
        draw.text((margin, y), line, font=sub_fnt, fill=muted)
        y += 54 if ipad else 46
    text_bottom = y

    top = max(650 if ipad else 660, text_bottom + 64)
    crop = [0, 0, raw_rgb.width, raw_rgb.height]
    target_dev_w = round(w * (0.74 if preset == "panoramic-3d" else 0.78))
    dev_img = _render_framed_device(
        raw_rgb,
        target_dev_w,
        bezel_rgb=bezel,
        inner_border_rgb=border,
        corner_radius=54 if not ipad else 44,
        bezel_pad=22 if not ipad else 24,
        include_notch=(not ipad),
    )

    if preset == "panoramic-3d":
        direction = ["left", "center", "right"][index % 3]
        dev_img = _tilt_device_perspective(dev_img, direction)

    # Fit inside available lower viewport without overlapping text
    max_dev_w = w - 2 * 70
    max_dev_h = h - top - 40
    scale = min(max_dev_w / dev_img.width, max_dev_h / dev_img.height, 1.0)
    if scale < 1.0:
        dev_img = dev_img.resize((round(dev_img.width * scale), round(dev_img.height * scale)), Image.Resampling.LANCZOS)

    x = (w - dev_img.width) // 2
    # Shadow from device alpha
    sh = Image.new("RGBA", (dev_img.width + 120, dev_img.height + 120), (0, 0, 0, 0))
    sh_alpha = dev_img.getchannel("A").point(lambda a: round(a * (shadow_rgba[3] / 255.0)))
    sh_color = Image.new("RGBA", dev_img.size, (*shadow_rgba[:3], 255))
    sh_color.putalpha(sh_alpha)
    sh.paste(sh_color, (60, 74))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(28)), (x - 60, top - 48))
    canvas.alpha_composite(dev_img, (x, top))

    # Optional magnified native callout on panoramic-3d cards
    if preset == "panoramic-3d" and page.slug in (config.extra.get("preset_callouts") or {}):
        cx0, cy0, cx1, cy1 = config.extra["preset_callouts"][page.slug]
        tile = raw_rgb.crop((cx0, cy0, cx1, cy1))
        cw = round(w * 0.76)
        ch = round(tile.height * cw / max(1, tile.width))
        tile = tile.resize((cw, ch), Image.Resampling.LANCZOS)
        tx = (w - cw) // 2
        ty = min(h - ch - 84, top + round(dev_img.height * 0.44))
        cmask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(cmask).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=34, fill=255)
        csh = Image.new("RGBA", (cw + 120, ch + 120), (0, 0, 0, 0))
        csh.paste(Image.new("RGBA", (cw, ch), (15, 23, 42, 90)), (60, 72), cmask)
        canvas.alpha_composite(csh.filter(ImageFilter.GaussianBlur(26)), (tx - 60, ty - 56))
        cframe = Image.new("RGBA", (cw + 10, ch + 10), (0, 0, 0, 0))
        ImageDraw.Draw(cframe).rounded_rectangle((0, 0, cw + 9, ch + 9), radius=38, fill=(255, 255, 255, 255))
        canvas.alpha_composite(cframe, (tx - 5, ty - 5))
        tile_rgba = tile.convert("RGBA")
        tile_rgba.putalpha(cmask)
        canvas.alpha_composite(tile_rgba, (tx, ty))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path, optimize=True)

    return {
        "locale": locale,
        "slug": page.slug,
        "family": family,
        "design": f"preset-{preset}",
        "path": str(out_path.relative_to(root)) if out_path.is_relative_to(root) else str(out_path),
        "sha256": sha256_file(out_path),
        "raw_path": str(raw_path.relative_to(root)) if raw_path.is_relative_to(root) else str(raw_path),
        "raw_sha256": sha256_file(raw_path),
        "target": [w, h],
        "native_size": native_size,
        "crop": crop,
        "screen_bbox": [x + 20, top + 20, x + dev_img.width - 20, top + dev_img.height - 20],
        "text_bbox": [margin, 78, w - margin, text_bottom],
        "device_bbox": [x, top, x + dev_img.width, top + dev_img.height],
        "title": title,
        "subtitle": sub,
        "title_lines": title_lines,
        "subtitle_lines": sub_lines,
        "font": font_meta,
        "background": f"preset:{preset}",
        "ui_pixels_repainted": False,
    }
