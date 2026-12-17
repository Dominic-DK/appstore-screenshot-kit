"""The path a user follows through the CLI: renders reach the cards, and approval only seals what was seen."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from screenshot_kit import presets
from screenshot_kit.blender_rig import pages_needing_devices, pose_manifest_path
from screenshot_kit.compositor import compose_family
from screenshot_kit.cli import main
from screenshot_kit.schema import ADAPTER_KINDS, load_project_config, sha256_file

SLUGS = ("01-home", "02-week", "03-total", "04-settings")
PRESET = "kinetic-scurve"


class PackFlowTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.cfg_path = self.root / "fastlane/screenshot-copy.json"
        self.cfg_path.parent.mkdir(parents=True)
        doc = {
            "schema_version": 2,
            "app_name": "FlowApp",
            "bundle_id": "com.example.flow",
            "release_locales": ["ko", "en-US"],
            "targets": {"iphone": [1320, 2868]},
            "pages": [{"slug": s, "route": s[3:]} for s in SLUGS],
            "copy": {
                "ko": {s: [f"화면 {i}\n제목", "짧은 설명입니다."] for i, s in enumerate(SLUGS)},
                "en-US": {s: [f"Screen {i}\ntitle", "A short line."] for i, s in enumerate(SLUGS)},
            },
        }
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        self.config = load_project_config(self.cfg_path)
        for locale in ("ko", "en-US"):
            for i, slug in enumerate(SLUGS):
                self._raw(locale, slug, i)
        self.combined = self.root / "fastlane/screenshots-combined"

    def _raw(self, locale: str, slug: str, seed: int) -> Path:
        path = self.root / f"fastlane/screenshots/{locale}/raw/iphone/{slug}-raw.png"
        path.parent.mkdir(parents=True, exist_ok=True)
        im = Image.new("RGB", (1320, 2868), (240, 235 - seed * 12, 225))
        ImageDraw.Draw(im).rectangle((100, 300, 1200, 600 + seed * 90), fill=(40, 60, 120))
        im.save(path)
        return path

    def _run(self, *argv: str) -> tuple[int, str]:
        out, err = io.StringIO(), io.StringIO()
        command, *rest = argv
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([command, "--config", str(self.cfg_path), "--root", str(self.root), *rest])
        return code, out.getvalue() + err.getvalue()

    def _fake_blender(self, jobs, manifest_path, **_) -> dict:
        """Stand in for Blender: one magenta slab per job, so a test can tell it reached the card."""
        records = []
        for job in jobs:
            out = Path(job["out_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            im = Image.new("RGBA", (900, 1400), (0, 0, 0, 0))
            ImageDraw.Draw(im).rounded_rectangle((150, 50, 750, 1350), 80, fill=(255, 0, 200, 255))
            im.save(out)
            keep = {k: job[k] for k in ("id", "locale", "index", "slug", "raw_path")}
            records.append(
                {**keep, "asset": str(out), "asset_sha256": sha256_file(out), "raw_sha256": sha256_file(Path(job["raw_path"]))}
            )
        return {"records": records}

    def _render(self, *extra: str) -> tuple[int, str]:
        with mock.patch("screenshot_kit.blender_rig.render_3d_device_batch", side_effect=self._fake_blender):
            return self._run("render-3d", "--preset", PRESET, *extra)

    def test_rendered_hardware_reaches_the_preset_cards(self) -> None:
        self.assertEqual(self._render()[0], 0)
        code, out = self._run("compose", "--device-family", "iphone", "--preset", PRESET)
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["device_engines"], ["blender-cycles"])
        with Image.open(self.combined / "ko/iphone-01-home.png") as card:
            colors = {c for _, c in card.convert("RGB").resize((132, 286), Image.NEAREST).getcolors(40000)}
        self.assertIn((255, 0, 200), colors)

    def test_preset_without_renders_stops_unless_flat_phones_are_requested(self) -> None:
        code, out = self._run("compose", "--device-family", "iphone", "--preset", PRESET)
        self.assertEqual(code, 1)
        self.assertIn("render-3d --preset kinetic-scurve", out)
        code, out = self._run("compose", "--device-family", "iphone", "--preset", PRESET, "--flat-devices")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["device_engines"], ["pillow-flat"])

    def test_renders_of_an_older_capture_are_rejected(self) -> None:
        self._render()
        self._raw("ko", "02-week", 9)
        compose = ("compose", "--device-family", "iphone", "--preset", PRESET)
        code, out = self._run(*compose)
        self.assertEqual(code, 1)
        self.assertIn("older capture", out)
        # Asking for flat phones must not trip over, or quietly use, renders left from before.
        code, out = self._run(*compose, "--flat-devices")
        self.assertEqual(code, 0, out)
        self.assertEqual(json.loads(out)["device_engines"], ["pillow-flat"])
        code, out = self._run("orchestrate", "--skip-capture", "--preset", PRESET, "--flat-devices")
        self.assertEqual(code, 0, out)

    def test_preset_and_blender_3d_design_cannot_be_combined(self) -> None:
        for command in (("compose", "--device-family", "iphone"), ("orchestrate", "--dry-run")):
            code, out = self._run(*command, "--preset", PRESET, "--design", "blender-3d")
            self.assertEqual(code, 1, out)
            self.assertIn("not both", out)

    def test_blender_3d_rejects_renders_made_before_the_pages_were_reordered(self) -> None:
        with mock.patch("screenshot_kit.blender_rig.render_3d_device_batch", side_effect=self._fake_blender):
            self.assertEqual(self._run("render-3d")[0], 0)
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["pages"][0], doc["pages"][1] = doc["pages"][1], doc["pages"][0]
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        code, out = self._run("compose", "--device-family", "iphone", "--design", "blender-3d")
        self.assertEqual(code, 1, out)
        self.assertIn("page order", out)

    def test_blender_3d_reads_captures_from_the_raw_folder_it_was_given(self) -> None:
        moved = self.root / "elsewhere"
        (self.root / "fastlane/screenshots").rename(moved)
        jobs = [
            {"id": f"{loc}-{i}", "locale": loc, "index": i, "slug": slug,
             "raw_path": str(moved / loc / "raw/iphone" / f"{slug}-raw.png"),
             "out_path": str(self.root / "renders" / loc / f"{slug}.png")}
            for loc in ("ko", "en-US") for i, slug in enumerate(SLUGS)
        ]
        doc = self._fake_blender(jobs, None)
        for rec in doc["records"]:
            rec.update(quad=[[150, 50], [750, 50], [750, 1350], [150, 1350]], xyz=[0, -12, -8], camera_lens=85.0)
        for loc in ("ko", "en-US"):
            path = pose_manifest_path(self.root / "renders", loc)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"records": [r for r in doc["records"] if r["locale"] == loc]}), encoding="utf-8")
        report = compose_family(
            self.root, self.config, "iphone", design="blender-3d",
            raw_dir=moved, pose_manifest_dir=self.root / "renders",
        )
        self.assertEqual(len(report["cards"]), len(SLUGS) * 2)

    def test_an_odd_page_count_stops_blender_3d_before_any_capture_or_render(self) -> None:
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["pages"] = doc["pages"][:3]
        for locale in doc["copy"]:
            doc["copy"][locale].pop(SLUGS[3])
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        blender = mock.Mock(side_effect=AssertionError("Blender must not start"))
        with mock.patch("screenshot_kit.blender_rig.render_3d_device_batch", blender):
            code, out = self._run("orchestrate", "--design", "blender-3d", "--skip-capture")
        self.assertEqual(code, 1, out)
        self.assertIn("even number of pages", out)
        report, _ = json.JSONDecoder().raw_decode(out)  # log lines follow the report
        self.assertEqual([(s["stage"], s["status"]) for s in report["stages"]], [("preflight", "failed")])
        blender.assert_not_called()

    def test_every_design_rejects_a_subtitle_longer_than_three_lines(self) -> None:
        with mock.patch("screenshot_kit.blender_rig.render_3d_device_batch", side_effect=self._fake_blender):
            self._run("render-3d")
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["copy"]["ko"]["01-home"][1] = "한 줄에 담기지 않는 아주 긴 설명입니다. " * 12
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        looks = [("--design", d) for d in ("classic", "editorial", "blender-3d")]
        for look in [*looks, ("--preset", PRESET, "--flat-devices")]:
            code, out = self._run("compose", "--device-family", "iphone", *look)
            self.assertEqual(code, 1, look)
            self.assertIn("lines", out, look)

    def test_cards_never_carry_copy_the_project_did_not_write(self) -> None:
        self.assertEqual(self.config.copy["ko"]["01-home"][0], "화면 0\n제목")
        with mock.patch.object(presets, "_draw_tilted_pill", wraps=presets._draw_tilted_pill) as pill:
            for preset in presets.PRESET_NAMES:
                code, out = self._run("compose", "--device-family", "iphone", "--preset", preset, "--flat-devices")
                self.assertEqual(code, 0, out)
        allowed = {self.config.theme.brand_label, self.config.app_name}
        self.assertFalse([c.args[1] for c in pill.call_args_list if c.args[1] not in allowed])

    def test_speed_track_stays_above_every_low_headline(self) -> None:
        thin_line = 44 / 2868 + 0.01
        for card in range(1, 10, 2):
            for edge in (card, card + 1):
                self.assertLess(presets.kinetic_track_height(edge) + thin_line, presets.KINETIC_LOW_HEADLINE_Y)

    def test_deviceless_pages_are_neither_rendered_nor_reported_as_flat(self) -> None:
        self.assertEqual(pages_needing_devices(self.config, "cinema-flightdeck"), [1, 2, 3])

    def test_approval_requires_every_current_contact_sheet(self) -> None:
        self._render()
        self._run("compose", "--device-family", "iphone", "--preset", PRESET)
        review = self.root / self.config.review_dir
        both = [str(review / "ko-iphone.jpg"), str(review / "en-US-iphone.jpg")]
        approve = ("approve", "--reviewer", "qa", "--sheets")
        seal = self.combined / "_visual-qa.json"

        self.assertIn("Run `sheets` first", self._run(*approve, *both)[1])
        self.assertEqual(self._run("sheets")[0], 0)
        self.assertIn("does not exist", self._run(*approve, "nope.jpg")[1])
        self.assertIn("en-US-iphone.jpg", self._run(*approve, both[0])[1])

        stray = review / "stray.jpg"
        Image.new("RGB", (10, 10)).save(stray)
        self.assertIn("Not a contact sheet", self._run(*approve, *both, str(stray))[1])
        self.assertFalse(seal.exists())

        code, out = self._run(*approve, *both)
        self.assertEqual(code, 0, out)
        self.assertEqual(set(json.loads(seal.read_text(encoding="utf-8"))["sheet_hashes"]), {"ko-iphone.jpg", "en-US-iphone.jpg"})

        # New copy means new cards, so sheets inspected before the change no longer count.
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["copy"]["ko"]["01-home"][0] = "바뀐\n제목"
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self._run("compose", "--device-family", "iphone", "--preset", PRESET)[0], 0)
        self.assertIn("older version", self._run(*approve, *both)[1])
        self.assertEqual(self._run("validate", "--release")[0], 1)

    def test_approval_rejects_sheets_made_before_a_page_was_added(self) -> None:
        compose = ("compose", "--device-family", "iphone", "--preset", "3d-diptych", "--flat-devices")
        self._run(*compose)
        self._run("sheets")
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["pages"].append({"slug": "05-extra", "route": "extra"})
        for i, locale in enumerate(("ko", "en-US")):
            doc["copy"][locale]["05-extra"] = ["New\npage", "Nobody has seen this card."]
            self._raw(locale, "05-extra", 7 + i)
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self._run(*compose)[0], 0)
        review = self.root / self.config.review_dir
        code, out = self._run(
            "approve", "--reviewer", "qa", "--sheets", str(review / "ko-iphone.jpg"), str(review / "en-US-iphone.jpg")
        )
        self.assertEqual(code, 1, out)
        self.assertIn("05-extra", out)
        self.assertFalse((self.combined / "_visual-qa.json").exists())

    def test_nothing_composed_means_no_gate_passes(self) -> None:
        for release in ([], ["--release"]):
            code, out = self._run("validate", *release)
            self.assertEqual(code, 1)
            passed = [g["name"] for g in json.loads(out)["gates"] if g["status"] == "passed"]
            self.assertEqual(passed, [], release)

    def test_a_missing_card_is_not_reported_as_a_clean_layout(self) -> None:
        self._run("compose", "--device-family", "iphone")
        (self.combined / "ko/iphone-01-home.png").unlink()
        status = {g["name"]: g["status"] for g in json.loads(self._run("validate")[1])["gates"]}
        self.assertEqual(status["coverage"], "failed")
        for name in ("apple_spec", "blank_card", "layout"):
            self.assertEqual(status[name], "not_checked", name)

    def test_a_mistyped_scope_is_an_error_not_an_empty_pass(self) -> None:
        self._run("compose", "--device-family", "iphone")
        for flag, value in (("--families", "iphnoe"), ("--locales", "kr")):
            code, out = self._run("validate", flag, value)
            self.assertEqual(code, 1, out)
            self.assertIn(value, out)

    def test_validate_reports_what_it_could_not_check(self) -> None:
        self._run("compose", "--device-family", "iphone")
        code, out = self._run("validate")
        self.assertEqual(code, 0, out)
        status = {g["name"]: g["status"] for g in json.loads(out)["gates"]}
        self.assertEqual(status["copy_match"], "passed")
        for name in ("provenance", "source_drift", "app_receipt", "release_seal"):
            self.assertEqual(status[name], "not_checked", name)

    def test_init_keeps_an_existing_config_and_writes_only_the_chosen_adapter(self) -> None:
        for kind in ADAPTER_KINDS:
            out = self.root / f"{kind}.json"
            argv = ["init", "--app-name", "Demo", "--bundle-id", "a.b", "--adapter", kind, "--out", str(out)]
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(argv), 0)
                self.assertEqual(load_project_config(out).adapter.kind, kind)
                out.write_text("mine", encoding="utf-8")
                self.assertEqual(main(argv), 1)
                self.assertEqual(out.read_text(encoding="utf-8"), "mine")
                self.assertEqual(main([*argv, "--force"]), 0)
        self.assertNotIn("project", json.loads((self.root / "flutter.json").read_text(encoding="utf-8"))["adapter"])


if __name__ == "__main__":
    unittest.main()
