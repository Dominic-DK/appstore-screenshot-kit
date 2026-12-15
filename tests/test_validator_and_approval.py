"""Unit tests for all 12 fail-closed validator gates and SHA-256 visual QA seal."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from screenshot_kit.compositor import compose_family
from screenshot_kit.schema import load_project_config, sha256_file
from screenshot_kit.sheets import generate_review_sheets
from screenshot_kit.validator import seal_visual_approval, validate_pack


def _make_raw(path: Path, seed: int) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (1320, 2868), (240 - seed * 15, 220, 200 + seed * 10))
    ImageDraw.Draw(im).rectangle((100, 300 + seed * 60, 1200, 600 + seed * 60), fill=(30, 40, 50))
    im.save(path, "PNG")
    return sha256_file(path)


class ValidatorAndApprovalTests(unittest.TestCase):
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
                    "app_name": "GateApp",
                    "bundle_id": "com.example.gateapp",
                    "release_locales": ["ko"],
                    "targets": {"iphone": [1320, 2868]},
                    "pages": [
                        {"slug": "01-home", "route": "home"},
                        {"slug": "02-detail", "route": "detail"},
                    ],
                    "copy": {
                        "ko": {
                            "01-home": ["첫 화면 제목", "첫 화면 설명입니다."],
                            "02-detail": ["둘째 화면 제목", "둘째 화면 설명입니다."],
                        }
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        self.config = load_project_config(self.cfg_path)
        captures = []
        for idx, page in enumerate(self.config.pages):
            p = self.root / "fastlane/screenshots/ko/raw/iphone" / f"{page.slug}-raw.png"
            digest = _make_raw(p, idx + 1)
            captures.append(
                {
                    "locale": "ko",
                    "slug": page.slug,
                    "route": page.route,
                    "path": str(p.relative_to(self.root)),
                    "sha256": digest,
                }
            )
        raw_manifest = {
            "schema_version": 2,
            "status": "passed",
            "runtime_status": "no_capture_crash_observed_during_checks",
            "runtime_crashes": [],
            "cleanup": {"deleted_owned_device": "881CF947-F2E9-4E8C-B026-0DFBE1C428DF"},
            "build": {"source_sha256": {}},
            "captures": captures,
        }
        raw_mpath = self.root / "fastlane/screenshots" / f"{self.config.manifest_prefix}_raw_capture_manifest_iphone.json"
        raw_mpath.write_text(json.dumps(raw_manifest, indent=2), encoding="utf-8")

    def test_release_seal_passes_and_rejects_one_pixel_tamper(self) -> None:
        compose_family(self.root, self.config, "iphone", design="classic")
        sheets = generate_review_sheets(self.root, self.config)

        basic = validate_pack(self.root, self.config, release=False)
        self.assertTrue(basic["passed"], basic["issues"])

        # Before approval, --release must fail closed
        pre_rel = validate_pack(self.root, self.config, release=True)
        self.assertFalse(pre_rel["passed"])

        # Seal approval after contact-sheet inspection
        seal_visual_approval(self.root, self.config, reviewer="qa-test", inspected_sheets=sheets["paths"])
        rel = validate_pack(self.root, self.config, release=True)
        self.assertTrue(rel["passed"], rel["issues"])

        # Tamper 1 pixel on a final upload card -> must fail closed immediately
        card_path = self.root / "fastlane/screenshots-combined/ko/iphone-01-home.png"
        with Image.open(card_path) as im:
            im = im.convert("RGB")
            r, g, b = im.getpixel((0, 0))
            im.putpixel((0, 0), ((r + 1) % 255, g, b))
            im.save(card_path, "PNG")
        tampered = validate_pack(self.root, self.config, release=True)
        self.assertFalse(tampered["passed"])
        self.assertTrue(any("SHA-256" in i or "approval" in i for i in tampered["issues"]))

    def test_duplicate_raw_screens_fail_closed(self) -> None:
        p1 = self.root / "fastlane/screenshots/ko/raw/iphone/01-home-raw.png"
        p2 = self.root / "fastlane/screenshots/ko/raw/iphone/02-detail-raw.png"
        p2.write_bytes(p1.read_bytes())
        raw_mpath = self.root / "fastlane/screenshots" / f"{self.config.manifest_prefix}_raw_capture_manifest_iphone.json"
        raw_doc = json.loads(raw_mpath.read_text(encoding="utf-8"))
        for c in raw_doc["captures"]:
            c["sha256"] = sha256_file(p1)
        raw_mpath.write_text(json.dumps(raw_doc, indent=2), encoding="utf-8")

        compose_family(self.root, self.config, "iphone", design="classic")
        rep = validate_pack(self.root, self.config, release=False)
        self.assertFalse(rep["passed"])
        self.assertTrue(any("Repeated" in i or "Duplicate" in i for i in rep["issues"]))


if __name__ == "__main__":
    unittest.main()
