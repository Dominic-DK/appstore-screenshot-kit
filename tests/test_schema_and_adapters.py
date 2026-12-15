"""Unit tests for universal v2/legacy v1 schema loading and 6 iOS build adapters."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from screenshot_kit.adapters import (
    build_commands_for_adapter,
    build_or_verify_app,
    check_disk_headroom,
    clean_derived_intermediates,
    compute_source_hashes,
)
from screenshot_kit.schema import (
    BuildAdapterConfig,
    load_project_config,
    resolve_locale_spec,
)


class SchemaAndAdapterTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def test_loads_legacy_v1_string_target_sizes(self) -> None:
        cfg_path = self.root / "fastlane/screenshot-copy.json"
        cfg_path.parent.mkdir(parents=True)
        cfg_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "app": "LegacyApp",
                    "target_sizes": {"iphone": "1284x2778", "ipad": "2064x2752"},
                    "release_locales": ["ko", "en-US", "it", "ru"],
                    "pages": [{"slug": "01-home", "route": "home"}],
                    "copy": {
                        "ko": {"01-home": ["제목", "설명"]},
                        "en-US": {"01-home": ["Title", "Sub"]},
                        "it": {"01-home": ["Titolo", "Sotto"]},
                        "ru": {"01-home": ["Заголовок", "Описание"]},
                    },
                }
            ),
            encoding="utf-8",
        )
        cfg = load_project_config(cfg_path)
        self.assertEqual(cfg.targets["iphone"], (1284, 2778))
        self.assertEqual(cfg.targets["ipad"], (2064, 2752))
        self.assertEqual(resolve_locale_spec("it").apple_locale, "it_IT")
        self.assertEqual(resolve_locale_spec("pt-BR").apple_language, "pt-BR")
        self.assertTrue(resolve_locale_spec("ja").char_wrap)

    def test_build_commands_for_all_six_adapters(self) -> None:
        dd = self.root / ".derived"
        xcode_cmds = build_commands_for_adapter(
            self.root, BuildAdapterConfig(kind="xcode", project="App.xcodeproj", scheme="App"), dd
        )
        self.assertEqual(xcode_cmds[0][0], "xcodebuild")
        self.assertIn("-project", xcode_cmds[0])

        xg_cmds = build_commands_for_adapter(
            self.root,
            BuildAdapterConfig(kind="xcodegen", xcodegen_spec="ios/project.yml", project="ios/App.xcodeproj", scheme="App"),
            dd,
        )
        self.assertEqual(xg_cmds[0][:2], ["xcodegen", "generate"])
        self.assertEqual(xg_cmds[1][0], "xcodebuild")

        spm_cmds = build_commands_for_adapter(self.root, BuildAdapterConfig(kind="swiftpm", scheme="App"), dd)
        self.assertEqual(spm_cmds[0][0], "xcodebuild")

        fl_cmds = build_commands_for_adapter(self.root, BuildAdapterConfig(kind="flutter"), dd)
        self.assertEqual(fl_cmds[0][:3], ["flutter", "build", "ios"])

        rn_cmds = build_commands_for_adapter(
            self.root, BuildAdapterConfig(kind="react-native", workspace="ios/App.xcworkspace", scheme="App"), dd
        )
        self.assertIn("FORCE_BUNDLING=1", rn_cmds[0])

        pre_cmds = build_commands_for_adapter(self.root, BuildAdapterConfig(kind="prebuilt", prebuilt_app="App.app"), dd)
        self.assertEqual(pre_cmds, [])

    def test_prebuilt_adapter_detects_source_and_binary_drift(self) -> None:
        src_dir = self.root / "Sources"
        src_dir.mkdir()
        src_file = src_dir / "Main.swift"
        src_file.write_text("struct Main {}\n", encoding="utf-8")

        app_dir = self.root / "Demo.app"
        app_dir.mkdir()
        exe = app_dir / "Demo"
        exe.write_bytes(b"binary-v1")

        adapter = BuildAdapterConfig(
            kind="prebuilt",
            prebuilt_app=str(app_dir),
            watch_paths=["Sources"],
            derived_data=str(self.root / ".dd"),
            min_free_disk_gb=0.01,
        )
        receipt = build_or_verify_app(self.root, adapter, skip_build=False)
        self.assertIn("Sources/Main.swift", receipt.source_sha256)

        # Unchanged skip_build succeeds
        reused = build_or_verify_app(self.root, adapter, skip_build=True)
        self.assertEqual(reused.executable_sha256, receipt.executable_sha256)

        # Mutate source -> skip_build fails closed
        src_file.write_text("struct Main { let x = 1 }\n", encoding="utf-8")
        with self.assertRaises(RuntimeError):
            build_or_verify_app(self.root, adapter, skip_build=True)

        # Restore source, mutate binary -> skip_build fails closed
        src_file.write_text("struct Main {}\n", encoding="utf-8")
        exe.write_bytes(b"binary-v2")
        with self.assertRaises(RuntimeError):
            build_or_verify_app(self.root, adapter, skip_build=True)

    def test_disk_headroom_and_intermediate_cleanup(self) -> None:
        info = check_disk_headroom(self.root, min_free_gb=0.001)
        self.assertGreater(info["free_gb"], 0.0)
        with self.assertRaises(RuntimeError):
            check_disk_headroom(self.root, min_free_gb=999_999.0)

        dd = self.root / ".dd"
        inter = dd / "Build/Intermediates.noindex"
        inter.mkdir(parents=True)
        (inter / "dummy.o").write_bytes(b"123")
        self.assertTrue(clean_derived_intermediates(dd))
        self.assertFalse(inter.exists())
        self.assertEqual(compute_source_hashes(self.root, []), {})


if __name__ == "__main__":
    unittest.main()
