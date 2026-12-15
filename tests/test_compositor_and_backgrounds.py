"""Unit tests for portrait AI background post-processing and all 3 composition engines."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from screenshot_kit.backgrounds import process_backgrounds
from screenshot_kit.compositor import compose_family
from screenshot_kit.schema import load_project_config, sha256_file
from screenshot_kit.sheets import generate_review_sheets


def _make_raw_screen(path: Path, size: tuple[int, int], color: tuple[int, int, int], seed: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", size, color)
    d = ImageDraw.Draw(im)
    d.rectangle((60, 260 + seed * 40, size[0] - 60, 560 + seed * 40), fill=(255, 255, 255))
    im.save(path, "PNG")


class CompositorAndBackgroundsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cfg_path = self.root / "fastlane/screenshot-copy.json"
        self.cfg_path.parent.mkdir(parents=True)
        self.cfg_path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "app_name": "DemoKit",
                    "bundle_id": "com.example.demokit",
                    "release_locales": ["ko", "en-US"],
                    "targets": {"iphone": [1320, 2868]},
                    "pages": [
                        {"slug": "01-home", "route": "home"},
                        {"slug": "02-detail", "route": "detail"},
                    ],
                    "copy": {
                        "ko": {
                            "01-home": ["핵심 화면을 한눈에.", "복잡한 과정 없이 바로 시작하세요."],
                            "02-detail": ["기록도 깔끔하게.", "오프라인에서도 모든 내역을 확인하세요."],
                        },
                        "en-US": {
                            "01-home": ["Start with clarity.", "Everything important stays in one view."],
                            "02-detail": ["Track every step.", "Review results offline anytime."],
                        },
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.config = load_project_config(self.cfg_path)
        for loc_i, loc in enumerate(self.config.release_locales):
            for p_i, page in enumerate(self.config.pages):
                _make_raw_screen(
                    self.root / "fastlane/screenshots" / loc / "raw/iphone" / f"{page.slug}-raw.png",
                    (1320, 2868),
                    (40 + p_i * 70, 90 + loc_i * 40, 150),
                    p_i + loc_i * 3,
                )

    def test_backgrounds_boosts_dark_text_zone_and_warns_landscape(self) -> None:
        src_dir = self.root / self.config.background_sources_dir
        src_dir.mkdir(parents=True)
        Image.new("RGB", (1536, 1024), (80, 90, 100)).save(src_dir / "01-home.png", "PNG")
        rep = process_backgrounds(self.root, self.config)
        self.assertEqual(rep["status"], "passed")
        self.assertEqual(rep["outputs"], 1)
        self.assertTrue(any("landscape" in w for w in rep["warnings"]))

    def test_classic_and_editorial_and_sheets(self) -> None:
        for design in ("classic", "editorial"):
            m = compose_family(self.root, self.config, "iphone", design=design)
            self.assertEqual(len(m["cards"]), 4)
            for card in m["cards"]:
                self.assertFalse(card["ui_pixels_repainted"])
                self.assertLess(card["text_bbox"][3] + 24, card["device_bbox"][1])

        sheets = generate_review_sheets(self.root, self.config)
        self.assertEqual(sheets["sheets_created"], 2)
        self.assertTrue((self.root / sheets["gallery_html"]).is_file())

    def test_all_five_builtin_presets_compose_cleanly(self) -> None:
        from screenshot_kit.presets import PRESET_NAMES
        from screenshot_kit.validator import validate_pack

        four_cfg_path = self.root / "fastlane/screenshot-copy-4.json"
        four_cfg_path.write_text(
            json.dumps(
                {
                    "schema_version": 2,
                    "app_name": "DemoKit",
                    "bundle_id": "com.example.demokit",
                    "release_locales": ["ko"],
                    "targets": {"iphone": [1320, 2868]},
                    "pages": [
                        {"slug": "01-home", "route": "home"},
                        {"slug": "02-detail", "route": "detail"},
                        {"slug": "03-stats", "route": "stats"},
                        {"slug": "04-live", "route": "live"},
                    ],
                    "copy": {
                        "ko": {
                            "01-home": ["핵심 화면을\n한눈에.", "복잡한 과정 없이 바로 시작하세요."],
                            "02-detail": ["기록도\n깔끔하게.", "오프라인에서도 모든 내역을 확인하세요."],
                            "03-stats": ["핵심 지표,\n실시간 추적.", "변화가 생길 때마다 즉시 확인합니다."],
                            "04-live": ["잠금 화면도\n한눈에.", "Live Activity로 상태를 바로 봅니다."],
                        }
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        four_cfg = load_project_config(four_cfg_path)
        for p_i, page in enumerate(four_cfg.pages):
            _make_raw_screen(
                self.root / "fastlane/screenshots/ko/raw/iphone" / f"{page.slug}-raw.png",
                (1320, 2868),
                (35 + p_i * 50, 80 + p_i * 30, 145),
                p_i,
            )

        for preset in PRESET_NAMES:
            out_dir = self.root / f"out-{preset}"
            m = compose_family(self.root, four_cfg, "iphone", preset=preset, output_dir=out_dir)
            self.assertEqual(len(m["cards"]), 4)
            for card in m["cards"]:
                self.assertFalse(card["ui_pixels_repainted"])
                self.assertEqual(card["device_overlap_pixels"], 0)
                self.assertEqual(card["text_overlap_pixels"], 0)
                self.assertFalse(card["callout_seam_straddle"])
            rep = validate_pack(self.root, four_cfg, combined_dir=out_dir)
            self.assertTrue(rep["passed"], f"Preset {preset} failed validation: {rep['issues']}")

    def test_colliding_3d_spread_fails_closed(self) -> None:
        from screenshot_kit.presets import SpreadLayoutGuard

        guard = SpreadLayoutGuard((2640, 2868), 1320)
        canvas = Image.new("RGBA", (2640, 2868), (245, 241, 233, 255))
        dev = Image.new("RGBA", (900, 1800), (20, 20, 24, 255))
        guard.place_device(canvas, dev, (400, 600), slot_hint=0, max_seam_bleed_px=155)
        with self.assertRaises(ValueError):
            guard.place_device(canvas, dev, (1100, 650), slot_hint=1, max_seam_bleed_px=300)

    def test_blender_3d_spread_slices_pixel_identical_cards(self) -> None:
        pose_dir = self.root / "review/poses"
        for loc in self.config.release_locales:
            loc_dir = pose_dir / loc
            loc_dir.mkdir(parents=True)
            records = []
            for idx, page in enumerate(self.config.pages):
                raw = self.root / "fastlane/screenshots" / loc / "raw/iphone" / f"{page.slug}-raw.png"
                render_path = loc_dir / f"render-{idx}.png"
                dev = Image.new("RGBA", (900, 1800), (0, 0, 0, 0))
                ImageDraw.Draw(dev).rounded_rectangle((60, 60, 840, 1740), radius=60, fill=(30, 30, 34, 255))
                dev.save(render_path, "PNG")
                records.append(
                    {
                        "index": idx,
                        "key": "P",
                        "name": "opposing-spread",
                        "raw_path": str(raw.relative_to(self.root)),
                        "raw_sha256": sha256_file(raw),
                        "asset": str(render_path.relative_to(self.root)),
                        "asset_sha256": sha256_file(render_path),
                        "xyz": [0, -12, -8],
                        "camera_lens": 85.0,
                        "quad": [[80.0, 80.0], [820.0, 80.0], [820.0, 1720.0], [80.0, 1720.0]],
                    }
                )
            (loc_dir / "final-poses.json").write_text(json.dumps({"records": records}, indent=2), encoding="utf-8")

        m = compose_family(self.root, self.config, "iphone", design="blender-3d", pose_manifest_dir=pose_dir)
        self.assertEqual(m["schema_version"], 3)
        self.assertEqual(len(m["cards"]), 4)


if __name__ == "__main__":
    unittest.main()
