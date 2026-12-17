"""Unit tests for the bounded ScreenshotOrchestrator agent and JSONL execution ledger."""

from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from screenshot_kit.runtime_guard import SimulatorCrashError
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

    def _ledger(self) -> list[dict]:
        text = (self.root / "_workspace/screenshot_ledger.jsonl").read_text(encoding="utf-8")
        return [json.loads(line) for line in text.splitlines() if line.strip()]

    def test_dry_run_never_claims_a_stage_it_did_not_run(self) -> None:
        (self.root / "Built.app").mkdir()
        self._set_adapter(prebuilt_app="Built.app")
        state = ScreenshotOrchestrator(self.root, load_project_config(self.cfg_path), dry_run=True).run()
        self.assertEqual(state.status, "dry_run")
        self.assertEqual([s.stage for s in state.stages], list(STAGES))
        gates = {r["stage"]: (r["status"], r["gate_passed"]) for r in self._ledger()}
        self.assertEqual(gates["preflight"], ("completed", True))
        self.assertEqual(gates["copy_lock"], ("completed", True))
        for stage in STAGES[2:]:
            self.assertEqual(gates[stage], ("skipped", None), stage)

    def test_preflight_stops_on_a_missing_build_input_and_saves_the_failed_state(self) -> None:
        state = ScreenshotOrchestrator(self.root, load_project_config(self.cfg_path), dry_run=True).run()
        self.assertEqual(state.status, "failed")
        self.assertEqual([s.stage for s in state.stages], ["preflight"])
        self.assertIn("prebuilt_app", state.stages[0].error)
        saved = json.loads((self.root / "_workspace/orchestrator_state.json").read_text(encoding="utf-8"))
        self.assertEqual((saved["status"], saved["run_id"]), ("failed", state.run_id))

    def test_simulator_crash_is_never_retried_but_a_flaky_capture_is(self) -> None:
        (self.root / "Built.app").mkdir()
        self._set_adapter(prebuilt_app="Built.app")
        cfg = load_project_config(self.cfg_path)
        for error, attempts in ((SimulatorCrashError("PosterBoard"), 1), (RuntimeError("boot timed out"), 2)):
            with mock.patch("screenshot_kit.screenshot_orchestrator.capture_family", side_effect=error) as capture:
                state = ScreenshotOrchestrator(self.root, cfg, max_retries=1).run()
            self.assertEqual(state.status, "failed")
            self.assertEqual(capture.call_count, attempts)
            self.assertEqual(self._ledger()[-1]["attempts"], attempts)

    def test_unknown_scope_is_rejected(self) -> None:
        with self.assertRaisesRegex(ValueError, "fr-FR"):
            ScreenshotOrchestrator(self.root, load_project_config(self.cfg_path), locales=["fr-FR"])

    def _set_adapter(self, **values: object) -> None:
        doc = json.loads(self.cfg_path.read_text(encoding="utf-8"))
        doc["adapter"].update(values)
        self.cfg_path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    unittest.main()
