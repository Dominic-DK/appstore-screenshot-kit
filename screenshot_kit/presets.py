"""5 Pinterest & Apple Design Award-grade dynamic multi-card spread presets (Blender 3D + Pillow fallback).

All presets enforce deterministic zero-overlap geometry via `SpreadLayoutGuard`:
- 0 px device-on-device alpha overlap across shared multi-card masters
- 0 px headline/subtitle/badge overlap with placed devices or callouts
- Bezel-only seam bleed (<= 155 px) so UI text columns are never sliced by card gaps
- Zoom-in-place horizontal callouts strictly inside single-card horizontal safe zones
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from .backgrounds import make_vertical_gradient
from .fonts import draw_line, fit_headline, load_locale_font, wrap_text
from .schema import ProjectConfig, sha256_file

PRESET_NAMES: tuple[str, ...] = (
    "3d-diptych",
    "kinetic-scurve",
    "cinema-flightdeck",
    "bento-popout",
    "fintech-duet",
)

# Hardware finish, rim light, and Euler pose per page. `render-3d --preset` and the showcase both read this
# table, so the devices a preset was designed around are the ones it is composed with.
# Pages 1-2 use poses 0-1; later pages repeat poses 2-3, matching how every preset lays out its later pairs.
PRESET_RENDER_SPECS: dict[str, dict[str, Any]] = {
    "3d-diptych": {
        "finish": "silver-titanium",
        "rim_color": [1.0, 0.94, 0.88],
        "rim_energy": 1600,
        "poses": [[0, -12, -8], [0, -12, -8], [0, 12, 8], [0, 12, 8]],
        "repeat_from": 0,
    },
    "kinetic-scurve": {
        "finish": "black-titanium",
        "rim_color": [0.72, 0.96, 0.35],
        "rim_energy": 2100,
        "poses": [[-4, -11, -6], [4, 11, 6], [-4, -11, -6], [4, 11, 6]],
        "repeat_from": 0,
    },
    "cinema-flightdeck": {
        "finish": "black-titanium",
        "rim_color": [0.35, 0.84, 1.0],
        "rim_energy": 2100,
        "poses": [[0, 0, 0], [-5, 14, 7], [-4, -10, -5], [0, 0, 0]],
        "repeat_from": 2,
    },
    "bento-popout": {
        "finish": "silver-titanium",
        "rim_color": [1.0, 0.88, 0.85],
        "rim_energy": 1600,
        "poses": [[-3, -10, -6], [-3, -10, -6], [-3, 10, 6], [-3, 10, 6]],
        "repeat_from": 2,
    },
    "fintech-duet": {
        "finish": "silver-titanium",
        "rim_color": [0.80, 0.85, 1.0],
        "rim_energy": 1600,
        "poses": [[-4, -12, -7], [-4, -12, -7], [-3, -9, -5], [-3, -9, -5]],
        "repeat_from": 2,
    },
}

# Pages a preset shows as a flat native viewport, so no hardware render is needed for them.
PRESET_DEVICELESS_PAGES: dict[str, frozenset[int]] = {"cinema-flightdeck": frozenset({0})}


# Where `kinetic-scurve` starts the headline on cards whose phone hangs from the top.
KINETIC_LOW_HEADLINE_Y = 0.735


def kinetic_track_height(boundary: int) -> float:
    """Height of the speed track where it crosses a card edge, as a fraction of the card.

    Both edges of a card with a low headline stay above that headline, so the track never runs through its text.
    """
    if boundary == 0:
        return 0.76
    return (0.68, 0.48, 0.68, 0.36)[boundary % 4]


def preset_pose(preset: str, page_index: int) -> list[int]:
    """Return the Euler pose a preset was designed around for this page, repeating for longer sequences."""
    spec = PRESET_RENDER_SPECS[preset]
    poses, start = spec["poses"], spec["repeat_from"]
    if page_index < len(poses):
        return poses[page_index]
    return poses[start + (page_index - start) % (len(poses) - start)]


def _for_locale(meta: dict[str, Any], locale: str) -> dict[str, Any]:
    """Read `{slug: value}` settings, letting a `{locale: {slug: value}}` block override them per language."""
    shared = {k: v for k, v in meta.items() if not isinstance(v, dict)}
    localized = meta.get(locale)
    return {**shared, **localized} if isinstance(localized, dict) else shared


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


def _draw_tilted_pill(
    canvas: Image.Image,
    text: str,
    locale: str,
    size: int,
    xy: tuple[int, int],
    *,
    bg_hex: str,
    fg_hex: str,
    angle: float = -2.4,
    pad_x: int = 34,
    pad_y: int = 16,
) -> list[int]:
    """Draw a vibrant tilted sticker/pill badge and return its bounding box on master."""
    font = load_locale_font(locale, size, bold=True, text=text)[0]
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
    return [xy[0], xy[1], xy[0] + rot.width, xy[1] + rot.height]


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
    start_size: int = 118,
    sub_size: int = 36,
    align: str = "start",
    accent_last_line: bool = True,
) -> list[int]:
    """Render mixed-weight, dual-color high-impact display typography without repetitive template counters."""
    _, _, t_size, t_lines = fit_headline(
        draw, title, locale, max_w, start_size=start_size, min_size=68, max_lines=3, editorial=True
    )
    cur_y = y
    for i, line in enumerate(t_lines):
        use_bold = (i > 0) or (len(t_lines) == 1)
        f = load_locale_font(locale, t_size, bold=use_bold, editorial=True, text=title)[0]
        col = accent if (accent_last_line and i == len(t_lines) - 1 and len(t_lines) > 1) else ink
        draw_line(draw, x, cur_y, max_w, line, font=f, fill=col, locale=locale, align=align)
        cur_y += round(t_size * 1.16)

    cur_y += 24
    sub_fnt = load_locale_font(locale, sub_size, bold=False, text=sub)[0]
    s_lines = wrap_text(draw, sub, sub_fnt, max_w, locale)
    if len(s_lines) > 3:
        raise ValueError(f"Subtitle overflow for {locale}: {sub!r} needs {len(s_lines)} lines (max 3)")
    for line in s_lines:
        draw_line(draw, x, cur_y, max_w, line, font=sub_fnt, fill=muted, locale=locale, align=align)
        cur_y += round(sub_size * 1.38)
    return [x, y, x + max_w, cur_y]


class SpreadLayoutGuard:
    """Deterministic pixel-level collision and seam-safety guard for multi-card spread canvases."""

    def __init__(self, master_size: tuple[int, int], card_w: int) -> None:
        self.master_size = master_size
        self.card_w = card_w
        self.n_cards = max(1, master_size[0] // card_w)
        self.occupied_devices = Image.new("L", master_size, 0)
        self.text_boxes_global: list[tuple[int, int, int, int]] = []
        self.device_boxes_per_slot: dict[int, list[int]] = {}
        self.device_overlap_pixels: int = 0
        self.text_overlap_pixels: int = 0
        self.callout_seam_straddle: bool = False

    def register_text(self, bbox: list[int] | tuple[int, int, int, int], *, pad: int = 18) -> None:
        mw, mh = self.master_size
        x0 = max(0, int(bbox[0]) - pad)
        y0 = max(0, int(bbox[1]) - pad)
        x1 = min(mw, int(bbox[2]) + pad)
        y1 = min(mh, int(bbox[3]) + pad)
        if x1 > x0 and y1 > y0:
            self.text_boxes_global.append((x0, y0, x1, y1))

    def _build_text_mask(self) -> Image.Image:
        mask = Image.new("L", self.master_size, 0)
        if not self.text_boxes_global:
            return mask
        draw = ImageDraw.Draw(mask)
        for box in self.text_boxes_global:
            draw.rectangle(box, fill=255)
        return mask

    def _sprite_mask_on_canvas(self, sprite: Image.Image, xy: tuple[int, int]) -> Image.Image:
        mask = Image.new("L", self.master_size, 0)
        alpha_bin = sprite.getchannel("A").point(lambda a: 255 if a >= 24 else 0)
        mask.paste(alpha_bin, xy)
        return mask

    def place_device(
        self,
        canvas: Image.Image,
        sprite: Image.Image,
        xy: tuple[int, int],
        *,
        slot_hint: int,
        max_seam_bleed_px: int | None = 155,
        shadow_alpha: float = 0.32,
        blur: int = 40,
        offset: tuple[int, int] = (24, 46),
        shadow_rgb: tuple[int, int, int] = (8, 10, 16),
    ) -> tuple[int, int, int, int]:
        """Validate 0 px device-on-device & text-on-device overlap and bezel-only seam bleed, then composite."""
        mask = self._sprite_mask_on_canvas(sprite, xy)
        dev_overlap = int(ImageChops.multiply(self.occupied_devices, mask).histogram()[255])
        if dev_overlap > 0:
            self.device_overlap_pixels += dev_overlap
            raise ValueError(
                f"Multi-card 3D device collision detected at slot {slot_hint}: overlap_px={dev_overlap} at xy={xy}"
            )

        text_mask = self._build_text_mask()
        txt_overlap = int(ImageChops.multiply(text_mask, mask).histogram()[255])
        if txt_overlap > 0:
            self.text_overlap_pixels += txt_overlap
            raise ValueError(
                f"3D device overlaps headline/subtitle/badge at slot {slot_hint}: overlap_px={txt_overlap} at xy={xy}"
            )

        bbox = mask.getbbox() or (xy[0], xy[1], xy[0] + sprite.width, xy[1] + sprite.height)
        if max_seam_bleed_px is not None:
            for k in range(1, self.n_cards):
                sx = k * self.card_w
                if bbox[0] < sx < bbox[2]:
                    bleed = min(sx - bbox[0], bbox[2] - sx)
                    if bleed > max_seam_bleed_px:
                        raise ValueError(
                            f"Device straddles card seam x={sx} by {bleed}px (> {max_seam_bleed_px}px) at slot {slot_hint}"
                        )

        _paste_with_studio_shadow(
            canvas, sprite, xy, shadow_alpha=shadow_alpha, blur=blur, offset=offset, shadow_rgb=shadow_rgb
        )
        self.occupied_devices = ImageChops.lighter(self.occupied_devices, mask)

        mw, mh = self.master_size
        slot_x0 = slot_hint * self.card_w
        local_box = [
            max(0, min(self.card_w, bbox[0] - slot_x0)),
            max(0, min(mh, bbox[1])),
            max(0, min(self.card_w, bbox[2] - slot_x0)),
            max(0, min(mh, bbox[3])),
        ]
        prev = self.device_boxes_per_slot.get(slot_hint)
        if prev is None:
            self.device_boxes_per_slot[slot_hint] = local_box
        else:
            self.device_boxes_per_slot[slot_hint] = [
                min(prev[0], local_box[0]),
                min(prev[1], local_box[1]),
                max(prev[2], local_box[2]),
                max(prev[3], local_box[3]),
            ]
        return bbox

    def place_zoom_in_place_callout(
        self,
        canvas: Image.Image,
        raw_path: Path,
        crop_box: tuple[int, int, int, int],
        *,
        slot: int,
        dev_xy: tuple[int, int],
        dev_size: tuple[int, int],
        border_rgba: tuple[int, int, int, int] = (255, 255, 255, 248),
        shadow_alpha: float = 0.28,
        width_ratio: float = 0.84,
        radius: int = 34,
    ) -> list[int]:
        """Float a horizontal 0-deg zoom-in-place native card directly over its projected row inside one card."""
        with Image.open(raw_path) as im:
            raw_w, raw_h = im.size
            part = im.convert("RGB").crop(crop_box)
        cw = round(self.card_w * width_ratio)
        ch = round(part.height * cw / max(1, part.width))
        part = part.resize((cw, ch), Image.Resampling.LANCZOS)

        b = 8
        tile = Image.new("RGBA", (cw + b * 2, ch + b * 2), (0, 0, 0, 0))
        ImageDraw.Draw(tile).rounded_rectangle(
            (0, 0, tile.width - 1, tile.height - 1), radius=radius + 4, fill=border_rgba
        )
        rmask = Image.new("L", (cw, ch), 0)
        ImageDraw.Draw(rmask).rounded_rectangle((0, 0, cw - 1, ch - 1), radius=radius, fill=255)
        tile.paste(part, (b, b), rmask)

        raw_yc = ((crop_box[1] + crop_box[3]) / 2.0) / max(1, raw_h)
        proj_yc = dev_xy[1] + round(dev_size[1] * raw_yc)
        cx = slot * self.card_w + (self.card_w - tile.width) // 2
        cy = round(proj_yc - tile.height / 2.0)

        min_x = slot * self.card_w + 40
        max_x = (slot + 1) * self.card_w - 40
        if cx < min_x or cx + tile.width > max_x:
            self.callout_seam_straddle = True
            raise ValueError(f"Zoom-in-place callout exceeds card safe bounds at slot {slot}: [{cx}, {cx + tile.width}]")

        text_mask = self._build_text_mask()
        call_mask = self._sprite_mask_on_canvas(tile, (cx, cy))
        txt_overlap = int(ImageChops.multiply(text_mask, call_mask).histogram()[255])
        if txt_overlap > 0:
            self.text_overlap_pixels += txt_overlap
            raise ValueError(f"Zoom-in-place callout overlaps copy at slot {slot}: overlap_px={txt_overlap}")

        _paste_with_studio_shadow(canvas, tile, (cx, cy), shadow_alpha=shadow_alpha, blur=30, offset=(0, 26))
        return [cx, cy, cx + tile.width, cy + tile.height]

    def verify_all_text_clear(self) -> None:
        """Re-check every registered text box against final occupied device masks (covers bottom-headline order)."""
        text_mask = self._build_text_mask()
        txt_overlap = int(ImageChops.multiply(text_mask, self.occupied_devices).histogram()[255])
        if txt_overlap > 0:
            self.text_overlap_pixels += txt_overlap
            raise ValueError(f"Registered headline/subtitle overlaps placed device: overlap_px={txt_overlap}")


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
    guard: SpreadLayoutGuard,
) -> list[dict[str, Any]]:
    """Slice wide master canvas (N*W x H) into pixel-exact App Store upload cards."""
    guard.verify_all_text_clear()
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
        db = guard.device_boxes_per_slot.get(slot, [0, min(h - 10, tb[3] + 40), w, h])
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
                "device_bbox": db,
                "title": title,
                "subtitle": sub,
                "ui_pixels_repainted": False,
                "cross_seam_spread": True,
                "device_overlap_pixels": guard.device_overlap_pixels,
                "text_overlap_pixels": guard.text_overlap_pixels,
                "callout_seam_straddle": guard.callout_seam_straddle,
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
    device_renders: dict[int, Path] | None = None,
) -> list[dict[str, Any]]:
    """Compose a full multi-card dynamic spread sequence (2+2 diptychs or 4-card panorama) and slice."""
    if preset not in PRESET_NAMES:
        raise ValueError(f"Unknown preset {preset!r}. Valid: {PRESET_NAMES}")
    if family != "iphone":
        raise ValueError(
            f"Preset {preset!r} draws iPhone hardware, so it cannot frame {family} screens. "
            "Use --design classic or --design editorial for this family."
        )
    w, h = config.targets[family]
    renders = device_renders or {}
    n = len(config.pages)
    if n < 2:
        raise ValueError(f"Dynamic spread preset {preset!r} requires at least 2 pages")

    callouts_meta = _for_locale(config.extra.get("preset_callouts") or {}, locale)
    # Badges are marketing claims, so only text the project wrote itself is ever printed.
    badges_meta = _for_locale(config.extra.get("preset_badges") or {}, locale)
    all_cards: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 1. 3D DIPTYCH (Askew P2 Authentic Parallel Stepped 2+2 Spread)
    # ------------------------------------------------------------------
    if preset == "3d-diptych":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        for pair_idx, idxs in enumerate(pairs):
            dark = pair_idx % 2 == 1
            mw = w * len(idxs)
            bg = "#1C1E1B" if dark else "#F4EFE6"
            master = Image.new("RGBA", (mw, h), bg)
            pool = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            pd = ImageDraw.Draw(pool)
            pd.ellipse(
                (int(mw * 0.20), int(h * 0.25), int(mw * 0.84), int(h * 0.94)),
                fill=(255, 224, 190, 22 if dark else 60),
            )
            master.alpha_composite(pool.filter(ImageFilter.GaussianBlur(150)))

            guard = SpreadLayoutGuard((mw, h), w)
            draw = ImageDraw.Draw(master)
            ink = "#FAF7F0" if dark else "#1E1C1A"
            accent = "#F29D6B" if dark else "#C84B24"
            muted = "#A8ACA3" if dark else "#6A6158"
            tboxes: dict[int, list[int]] = {}
            for slot, pidx in enumerate(idxs):
                page = config.pages[pidx]
                title, sub = config.copy[locale][page.slug]
                x0 = slot * w + 92
                if config.theme.brand_label:
                    bf = load_locale_font(locale, 34, bold=True, editorial=True, text=config.theme.brand_label)[0]
                    draw_line(draw, x0, 96, w - 184, config.theme.brand_label, font=bf, fill=accent, locale=locale)
                tb = _draw_dual_headline(
                    draw, x0, round(h * 0.058), title, sub, locale, w - 184,
                    ink=ink, accent=accent, muted=muted,
                    start_size=118, sub_size=36,
                )
                guard.register_text([x0, 96, tb[2], tb[3]], pad=20)
                tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

            base_y = max(tb[3] for tb in tboxes.values()) + round(h * 0.032)
            step_y = round(h * 0.062)
            placed_meta: dict[int, tuple[tuple[int, int], tuple[int, int]]] = {}
            for slot, pidx in enumerate(idxs):
                dev = _load_device_asset(
                    raw_paths[pidx], renders.get(pidx),
                    target_height=round(h * 0.76),
                    fallback_angle=-7 if not dark else 7,
                    dark_bezel=dark,
                )
                if len(idxs) == 2:
                    if not dark:
                        cx = round(w * (0.515 if slot == 0 else 1.515))
                        cy = base_y + (0 if slot == 0 else step_y)
                    else:
                        cx = round(w * (0.485 if slot == 0 else 1.485))
                        cy = base_y + (step_y if slot == 0 else 0)
                else:
                    cx, cy = w // 2, base_y
                dx = cx - dev.width // 2
                guard.place_device(
                    master, dev, (dx, cy), slot_hint=slot, max_seam_bleed_px=155,
                    shadow_alpha=0.34 if dark else 0.20, blur=40,
                )
                placed_meta[slot] = ((dx, cy), dev.size)

            for slot, pidx in enumerate(idxs):
                slug = config.pages[pidx].slug
                if slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[slug]
                    dxy, dsz = placed_meta[slot]
                    guard.place_zoom_in_place_callout(
                        master, raw_paths[pidx], (cx0, cy0, cx1, cy1),
                        slot=slot, dev_xy=dxy, dev_size=dsz,
                        border_rgba=(60, 62, 58, 255) if dark else (255, 255, 255, 250),
                        width_ratio=0.84,
                    )

            all_cards.extend(
                _slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes, guard)
            )
        return all_cards

    # ------------------------------------------------------------------
    # 2. KINETIC S-CURVE (4W x H Continuous Speed Track + Clean Down/Up Wave)
    # ------------------------------------------------------------------
    if preset == "kinetic-scurve":
        mw = w * n
        master = make_vertical_gradient((mw, h), (15, 23, 54), (9, 13, 22)).convert("RGBA")
        track = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
        td = ImageDraw.Draw(track)
        td.ellipse((-260, -200, round(w * 1.4), round(h * 0.70)), fill=(29, 78, 216, 175))
        if n >= 3:
            td.ellipse((round(w * 1.85), round(h * 0.30), round(w * 3.55), round(h * 1.10)), fill=(29, 78, 216, 140))
        master.alpha_composite(track.filter(ImageFilter.GaussianBlur(130)))

        vec = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
        vd = ImageDraw.Draw(vec)
        pts = [(w * i, round(h * kinetic_track_height(i))) for i in range(n + 1)]
        vd.line(pts, fill=(190, 242, 100, 190), width=22)
        vd.line([(px, py + 44) for px, py in pts], fill=(56, 189, 248, 125), width=9)
        master.alpha_composite(vec.filter(ImageFilter.GaussianBlur(1.2)))  # ImageDraw lines have jagged edges

        guard = SpreadLayoutGuard((mw, h), w)
        draw = ImageDraw.Draw(master)
        tboxes = {}
        for idx in range(n):
            page = config.pages[idx]
            title, sub = config.copy[locale][page.slug]
            x0 = idx * w + 88

            if idx % 2 == 0:
                # Cards 1 & 3: Top badge + Top headline + Bottom-rising 3D phone
                if page.slug in badges_meta:
                    pbox = _draw_tilted_pill(
                        master, badges_meta[page.slug], locale, 28,
                        (x0, round(h * 0.038)), bg_hex="#BEF264" if idx == 0 else "#38BDF8",
                        fg_hex="#0F172A", angle=-2.2,
                    )
                    guard.register_text(pbox, pad=16)
                tb = _draw_dual_headline(
                    draw, x0, round(h * 0.072), title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#BEF264", muted="#CBD5E1",
                    start_size=120, sub_size=36,
                )
                guard.register_text(tb, pad=20)
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]
                dev = _load_device_asset(
                    raw_paths[idx], renders.get(idx),
                    target_height=round(h * 0.75), fallback_angle=-6, dark_bezel=True,
                )
                dx = idx * w + round(w * 0.50) - dev.width // 2
                dy = tb[3] + round(h * 0.028)
                guard.place_device(master, dev, (dx, dy), slot_hint=idx, max_seam_bleed_px=120, shadow_alpha=0.45, blur=42)
            else:
                # Cards 2 & 4 (FLIPPED!): Clean Full-Top 3D phone (no chopped header!) + Badge + Bottom headline
                dev = _load_device_asset(
                    raw_paths[idx], renders.get(idx),
                    target_height=round(h * 0.62), fallback_angle=6, dark_bezel=True,
                )
                dx = idx * w + round(w * 0.52) - dev.width // 2
                dy = round(h * 0.034)
                guard.place_device(master, dev, (dx, dy), slot_hint=idx, max_seam_bleed_px=90, shadow_alpha=0.45, blur=42)
                if page.slug in badges_meta:
                    pbox = _draw_tilted_pill(
                        master, badges_meta[page.slug], locale, 30,
                        (x0, dy + dev.height + round(h * 0.018)), bg_hex="#38BDF8" if idx == 1 else "#BEF264",
                        fg_hex="#090D16", angle=2.2,
                    )
                    guard.register_text(pbox, pad=14)
                tb = _draw_dual_headline(
                    draw, x0, round(h * KINETIC_LOW_HEADLINE_Y), title, sub, locale, w - 176,
                    ink="#FFFFFF", accent="#38BDF8" if idx == 1 else "#BEF264", muted="#CBD5E1",
                    start_size=116, sub_size=36,
                )
                guard.register_text(tb, pad=18)
                tboxes[idx] = [tb[0] - idx * w, tb[1], tb[2] - idx * w, tb[3]]

        return _slice_master_to_cards(
            master, list(range(n)), w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes, guard
        )

    # ------------------------------------------------------------------
    # 3. CINEMA FLIGHTDECK (Flighty Panoramic Telemetry Lead + Cross-Seam 3D Hero + True Lock-Screen Split)
    # ------------------------------------------------------------------
    if preset == "cinema-flightdeck":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        for pair_idx, idxs in enumerate(pairs):
            mw = w * len(idxs)
            master = make_vertical_gradient((mw, h), (7, 10, 18), (15, 22, 38)).convert("RGBA")
            glow = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            gd = ImageDraw.Draw(glow)
            if pair_idx == 0:
                gd.ellipse((int(mw * 0.16), int(h * 0.22), int(mw * 0.88), int(h * 0.86)), fill=(14, 165, 233, 62))
                gd.ellipse((int(mw * 0.48), int(h * 0.40), int(mw * 1.02), int(h * 1.02)), fill=(52, 211, 153, 44))
            else:
                gd.ellipse((int(mw * 0.06), int(h * 0.22), int(mw * 0.72), int(h * 0.88)), fill=(99, 102, 241, 62))
                gd.ellipse((int(mw * 0.52), int(h * 0.28), int(mw * 1.02), int(h * 0.90)), fill=(56, 189, 248, 52))
            master.alpha_composite(glow.filter(ImageFilter.GaussianBlur(150)))

            guard = SpreadLayoutGuard((mw, h), w)
            draw = ImageDraw.Draw(master)
            tboxes = {}

            if pair_idx == 0:
                # Glowing cyan telemetry trajectory sweeping from Card 1 across x=w into Card 2's 3D Hero
                if len(idxs) == 2:
                    arc_layer = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
                    ad = ImageDraw.Draw(arc_layer)
                    arc_pts = [(110, round(h * 0.72)), (round(w * 0.58), round(h * 0.65)), (w + 180, round(h * 0.52))]
                    ad.line(arc_pts, fill=(56, 189, 248, 170), width=10)
                    ad.line([(px, py + 28) for px, py in arc_pts], fill=(52, 211, 153, 100), width=5)
                    for wx, wy in arc_pts[:2]:
                        ad.ellipse((wx - 16, wy - 16, wx + 16, wy + 16), fill=(56, 189, 248, 255))
                    master.alpha_composite(arc_layer)

                # Slot 0 (Card 1): Telemetry Lead + untouched native KPI glass viewport (no second colliding phone!)
                p0 = idxs[0]
                page0 = config.pages[p0]
                t0, s0 = config.copy[locale][page0.slug]
                if page0.slug in badges_meta:
                    pbox = _draw_tilted_pill(
                        master, badges_meta[page0.slug], locale, 26, (88, 104),
                        bg_hex="#0EA5E9", fg_hex="#04101B", angle=0.0,
                    )
                    guard.register_text(pbox, pad=16)
                tb0 = _draw_dual_headline(
                    draw, 88, 192, t0, s0, locale, w - 176,
                    ink="#F8FAFC", accent="#38BDF8", muted="#94A3B8",
                    start_size=122, sub_size=36,
                )
                guard.register_text(tb0, pad=20)
                tboxes[p0] = tb0

                with Image.open(raw_paths[p0]) as rim:
                    rw, rh = rim.size
                    crop_mod = rim.convert("RGB").crop((56, 160, rw - 56, round(rh * 0.57)))
                mod_w = round(w * 0.80)
                mod_h = round(crop_mod.height * mod_w / max(1, crop_mod.width))
                crop_mod = crop_mod.resize((mod_w, mod_h), Image.Resampling.LANCZOS)
                b = 6
                mod_tile = Image.new("RGBA", (mod_w + b * 2, mod_h + b * 2), (0, 0, 0, 0))
                ImageDraw.Draw(mod_tile).rounded_rectangle(
                    (0, 0, mod_tile.width - 1, mod_tile.height - 1), radius=42, fill=(56, 189, 248, 180)
                )
                mmask = Image.new("L", (mod_w, mod_h), 0)
                ImageDraw.Draw(mmask).rounded_rectangle((0, 0, mod_w - 1, mod_h - 1), radius=36, fill=255)
                mod_tile.paste(crop_mod, (b, b), mmask)
                guard.place_device(
                    master, mod_tile, (88, tb0[3] + 84), slot_hint=0, max_seam_bleed_px=0,
                    shadow_alpha=0.50, blur=44,
                )

                # Slot 1 (Card 2): Single Massive Cross-Seam 3D Black Titanium Hero
                if len(idxs) > 1:
                    p1 = idxs[1]
                    page1 = config.pages[p1]
                    t1, s1 = config.copy[locale][page1.slug]
                    tb1 = _draw_dual_headline(
                        draw, w + 88, 132, t1, s1, locale, w - 176,
                        ink="#F8FAFC", accent="#38BDF8", muted="#94A3B8",
                        start_size=114, sub_size=36,
                    )
                    guard.register_text(tb1, pad=20)
                    tboxes[p1] = [tb1[0] - w, tb1[1], tb1[2] - w, tb1[3]]
                    dev1 = _load_device_asset(
                        raw_paths[p1], renders.get(p1),
                        target_height=round(h * 0.80), fallback_angle=7, dark_bezel=True,
                    )
                    dx1 = w + round(w * 0.49) - dev1.width // 2
                    dy1 = max(tb1[3] + 64, round(h * 0.24))
                    guard.place_device(
                        master, dev1, (dx1, dy1), slot_hint=1, max_seam_bleed_px=145,
                        shadow_alpha=0.54, blur=48,
                    )
            else:
                # Pair 2: Card 3 clean 3D Incident Guard, Card 4 Flighty-style Lock-Screen Top / In-App Bottom Split
                p0 = idxs[0]
                page0 = config.pages[p0]
                t0, s0 = config.copy[locale][page0.slug]
                tb0 = _draw_dual_headline(
                    draw, 88, 132, t0, s0, locale, w - 176,
                    ink="#F8FAFC", accent="#34D399", muted="#94A3B8",
                    start_size=116, sub_size=36,
                )
                guard.register_text(tb0, pad=20)
                tboxes[p0] = tb0
                dev0 = _load_device_asset(
                    raw_paths[p0], renders.get(p0),
                    target_height=round(h * 0.76), fallback_angle=-5, dark_bezel=True,
                )
                guard.place_device(
                    master, dev0, (round(w * 0.50) - dev0.width // 2, tb0[3] + 68),
                    slot_hint=0, max_seam_bleed_px=100, shadow_alpha=0.52, blur=46,
                )

                if len(idxs) > 1:
                    p1 = idxs[1]
                    page1 = config.pages[p1]
                    t1, s1 = config.copy[locale][page1.slug]
                    dev_t = _load_device_asset(
                        raw_paths[p1], renders.get(p1),
                        target_height=round(h * 0.70), fallback_angle=0, dark_bezel=True,
                    )
                    guard.place_device(
                        master, dev_t, (w + (w - dev_t.width) // 2, -round(dev_t.height * 0.52)),
                        slot_hint=1, max_seam_bleed_px=0, shadow_alpha=0.45, blur=38,
                    )
                    tb1 = _draw_dual_headline(
                        draw, w + 88, round(h * 0.365), t1, s1, locale, w - 176,
                        ink="#F8FAFC", accent="#38BDF8", muted="#94A3B8",
                        start_size=110, sub_size=35, align="center",
                    )
                    guard.register_text(tb1, pad=18)
                    tboxes[p1] = [tb1[0] - w, tb1[1], tb1[2] - w, tb1[3]]
                    dev_b = _load_device_asset(
                        raw_paths[p1], renders.get(p1),
                        target_height=round(h * 0.74), fallback_angle=0, dark_bezel=True,
                    )
                    guard.place_device(
                        master, dev_b, (w + (w - dev_b.width) // 2, tb1[3] + 62),
                        slot_hint=1, max_seam_bleed_px=0, shadow_alpha=0.45, blur=38,
                    )

            all_cards.extend(
                _slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes, guard)
            )
        return all_cards

    # ------------------------------------------------------------------
    # 4. BENTO POP-OUT (Diagonal Color-Blocked 2+2 Pastel Spread + Parallel 3D + Zoom-in-Place)
    # ------------------------------------------------------------------
    if preset == "bento-popout":
        pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
        pair_colors = [("#FFF4D9", "#FFE6E2", "#F04E2C"), ("#E3F9ED", "#EAE8FF", "#6D28D9")]
        for pair_idx, idxs in enumerate(pairs):
            mw = w * len(idxs)
            c_left, c_right, acc = pair_colors[pair_idx % len(pair_colors)]
            master = Image.new("RGBA", (mw, h), c_left)
            if len(idxs) == 2:
                poly = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
                ImageDraw.Draw(poly).polygon(
                    [(round(w * 1.06), 0), (mw, 0), (mw, h), (round(w * 0.94), h)], fill=c_right
                )
                master.alpha_composite(poly)
            splash = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            ImageDraw.Draw(splash).ellipse(
                (int(w * 0.56), int(h * 0.34), int(w * 1.44), int(h * 0.90)), fill=(255, 255, 255, 130)
            )
            master.alpha_composite(splash.filter(ImageFilter.GaussianBlur(95)))

            guard = SpreadLayoutGuard((mw, h), w)
            draw = ImageDraw.Draw(master)
            tboxes = {}
            for slot, pidx in enumerate(idxs):
                page = config.pages[pidx]
                title, sub = config.copy[locale][page.slug]
                x0 = slot * w + 88
                badge_txt = badges_meta.get(page.slug) or config.theme.brand_label
                if badge_txt:
                    pbox = _draw_tilted_pill(
                        master, badge_txt, locale, 28,
                        (x0, 102), bg_hex=acc, fg_hex="#FFFFFF", angle=-2.4 if slot == 0 else 2.0,
                    )
                    guard.register_text(pbox, pad=16)
                tb = _draw_dual_headline(
                    draw, x0, 196, title, sub, locale, w - 176,
                    ink="#1E1B2E", accent=acc, muted="#57516B",
                    start_size=118, sub_size=36,
                )
                guard.register_text(tb, pad=20)
                tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

            base_y = max(tb[3] for tb in tboxes.values()) + 66
            placed_meta = {}
            for slot, pidx in enumerate(idxs):
                dev = _load_device_asset(
                    raw_paths[pidx], renders.get(pidx),
                    target_height=round(h * 0.75),
                    fallback_angle=-6 if pair_idx == 0 else 6,
                    dark_bezel=False,
                )
                if len(idxs) == 2:
                    if pair_idx == 0:
                        cx = round(w * (0.51 if slot == 0 else 1.51))
                        cy = base_y + (0 if slot == 0 else 150)
                    else:
                        cx = round(w * (0.49 if slot == 0 else 1.49))
                        cy = base_y + (150 if slot == 0 else 0)
                else:
                    cx, cy = w // 2, base_y
                dx = cx - dev.width // 2
                guard.place_device(
                    master, dev, (dx, cy), slot_hint=slot, max_seam_bleed_px=145,
                    shadow_alpha=0.20, blur=36, shadow_rgb=(45, 30, 70),
                )
                placed_meta[slot] = ((dx, cy), dev.size)

            for slot, pidx in enumerate(idxs):
                slug = config.pages[pidx].slug
                if slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[slug]
                    dxy, dsz = placed_meta[slot]
                    guard.place_zoom_in_place_callout(
                        master, raw_paths[pidx], (cx0, cy0, cx1, cy1),
                        slot=slot, dev_xy=dxy, dev_size=dsz,
                        border_rgba=(255, 255, 255, 255), width_ratio=0.85,
                    )

            all_cards.extend(
                _slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes, guard)
            )
        return all_cards

    # ------------------------------------------------------------------
    # 5. FINTECH DUET (Compact Full-Body Counter-Balanced 3D Duet + Sleek Dark Pair)
    # ------------------------------------------------------------------
    pairs = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)]
    for pair_idx, idxs in enumerate(pairs):
        mw = w * len(idxs)
        guard = SpreadLayoutGuard((mw, h), w)
        tboxes = {}

        if pair_idx == 0:
            master = make_vertical_gradient((mw, h), (37, 33, 97), (24, 21, 66)).convert("RGBA")
            if len(idxs) == 2:
                poly = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
                ImageDraw.Draw(poly).polygon(
                    [(round(w * 0.96), 0), (mw, 0), (mw, h), (round(w * 0.74), h)], fill=(238, 242, 255, 255)
                )
                master.alpha_composite(poly)
            draw = ImageDraw.Draw(master)

            # Card 1: Top-left headline (leaves upper-right open!) + Compact Full-Body 3D Phone
            p0 = idxs[0]
            t0, s0 = config.copy[locale][config.pages[p0].slug]
            tb0 = _draw_dual_headline(
                draw, 88, 128, t0, s0, locale, w - 260,
                ink="#FFFFFF", accent="#A5B4FC", muted="#C7D2FE",
                start_size=118, sub_size=35,
            )
            guard.register_text(tb0, pad=20)
            tboxes[p0] = tb0

            dev0 = _load_device_asset(
                raw_paths[p0], renders.get(p0),
                target_height=round(h * 0.58), fallback_angle=-7, dark_bezel=False,
            )
            dx0 = round(w * 0.43) - dev0.width // 2
            dy0 = max(tb0[3] + 78, round(h * 0.355))
            guard.place_device(
                master, dev0, (dx0, dy0), slot_hint=0, max_seam_bleed_px=0, shadow_alpha=0.38, blur=42
            )

            if len(idxs) > 1:
                p1 = idxs[1]
                t1, s1 = config.copy[locale][config.pages[p1].slug]
                dev1 = _load_device_asset(
                    raw_paths[p1], renders.get(p1),
                    target_height=round(h * 0.58), fallback_angle=-7, dark_bezel=False,
                )
                # Only ~60px of left titanium bezel peeks into Card 1's open upper-right; 100% of text stays in Card 2
                dx1 = w + round(w * 0.36) - dev1.width // 2
                dy1 = round(h * 0.048)
                guard.place_device(
                    master, dev1, (dx1, dy1), slot_hint=1, max_seam_bleed_px=125, shadow_alpha=0.30, blur=40
                )
                tb1 = _draw_dual_headline(
                    draw, w + 88, round(h * 0.725), t1, s1, locale, w - 176,
                    ink="#0F172A", accent="#4F46E5", muted="#475569",
                    start_size=116, sub_size=36,
                )
                guard.register_text(tb1, pad=18)
                tboxes[p1] = [tb1[0] - w, tb1[1], tb1[2] - w, tb1[3]]
        else:
            # Pair 2: Deep Emerald-Slate calm authority parallel 3D pair
            master = make_vertical_gradient((mw, h), (6, 78, 59), (15, 23, 42)).convert("RGBA")
            glow = Image.new("RGBA", (mw, h), (0, 0, 0, 0))
            ImageDraw.Draw(glow).ellipse(
                (int(mw * 0.24), int(h * 0.24), int(mw * 0.84), int(h * 0.86)), fill=(16, 185, 129, 72)
            )
            master.alpha_composite(glow.filter(ImageFilter.GaussianBlur(140)))
            draw = ImageDraw.Draw(master)

            for slot, pidx in enumerate(idxs):
                page = config.pages[pidx]
                t_i, s_i = config.copy[locale][page.slug]
                x0 = slot * w + 88
                tb = _draw_dual_headline(
                    draw, x0, 128, t_i, s_i, locale, w - 176,
                    ink="#FFFFFF", accent="#34D399" if slot == 0 else "#6EE7B7", muted="#CBD5E1",
                    start_size=118, sub_size=36,
                )
                guard.register_text(tb, pad=20)
                tboxes[pidx] = [tb[0] - slot * w, tb[1], tb[2] - slot * w, tb[3]]

            base_y = max(tb[3] for tb in tboxes.values()) + 68
            placed_meta = {}
            for slot, pidx in enumerate(idxs):
                dev = _load_device_asset(
                    raw_paths[pidx], renders.get(pidx),
                    target_height=round(h * 0.74), fallback_angle=-5, dark_bezel=True,
                )
                cx = round(w * (0.51 if slot == 0 else 1.51))
                cy = base_y + (0 if slot == 0 else 130)
                dx = cx - dev.width // 2
                guard.place_device(
                    master, dev, (dx, cy), slot_hint=slot, max_seam_bleed_px=135, shadow_alpha=0.42, blur=42
                )
                placed_meta[slot] = ((dx, cy), dev.size)

            for slot, pidx in enumerate(idxs):
                slug = config.pages[pidx].slug
                if slug in callouts_meta:
                    cx0, cy0, cx1, cy1 = callouts_meta[slug]
                    dxy, dsz = placed_meta[slot]
                    guard.place_zoom_in_place_callout(
                        master, raw_paths[pidx], (cx0, cy0, cx1, cy1),
                        slot=slot, dev_xy=dxy, dev_size=dsz,
                        border_rgba=(52, 211, 153, 255), width_ratio=0.84,
                    )

        all_cards.extend(
            _slice_master_to_cards(master, idxs, w, h, locale, family, config, raw_paths, out_root, root, preset, tboxes, guard)
        )

    return all_cards
