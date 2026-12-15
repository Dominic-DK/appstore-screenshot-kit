"""Unit tests for the bounded ScreenshotOrchestrator agent and JSONL execution ledger."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from screenshot_kit.schema import load_project_config
from screenshot_kit.screenshot_orchestrator import STAGES, ScreenshotOrchestrator


class ScreenshotOrchestratorTests(unittest.TestCase):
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
                    "app_name": "OrchApp",
                    "bundle_id": "com.example.orch",
                    "release_locales": ["ko"],
                    "targets": {"iphone": [1320, 2868]},
                    "adapter": {"kind": "prebuilt", "min_free_disk_gb": 0.01},
                    "pages": [{"slug": "01-home", "route": "home"}],
                    "copy": {"ko": {"01-home": ["제목", "설명"]}},
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

    def test_dry_run_executes_all_stages_and_writes_ledger(self) -> None:
        cfg = load_project_config(self.cfg_path)
        orch = ScreenshotOrchestrator(self.root, cfg, dry_run=True, max_steps=10, max_retries=1, timeout=120)
        state = orch.run()
        self.assertEqual(state.status, "passed")
        self.assertEqual([s.stage for s in state.stages], list(STAGES))
        ledger = self.root / "_workspace/screenshot_ledger.jsonl"
        self.assertTrue(ledger.is_file())
        records = [json.loads(ln) for ln in ledger.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(records), len(STAGES))
        self.assertTrue(all(r["status"] == "completed" and r["cli_returncode"] == 0 for r in records))


if __name__ == "__main__":
    unittest.main()
