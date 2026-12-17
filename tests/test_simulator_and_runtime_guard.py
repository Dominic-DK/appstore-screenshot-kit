"""Simulator-free unit tests for dynamic SimRuntime resolution and RuntimeMonitor crash guard."""

from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import plistlib
import tempfile
import unittest

from screenshot_kit.runtime_guard import (
    RuntimeMonitor,
    capture_evidence,
    capture_timestamp,
    is_known_system_crash,
    scan_runtime_reports,
)
from screenshot_kit.simulator import (
    finish_capture,
    select_device_type,
    select_ios_runtime,
    use_full_screen_apps,
    wait_for_receipt,
)

OWNED = "881CF947-F2E9-4E8C-B026-0DFBE1C428DF"
OTHER = "B1B76D26-2300-4B2B-A301-7D4B804DA658"
PREFIX = "com.apple.CoreSimulator.SimDevice."


def _stamp(val: float) -> str:
    return datetime.datetime.fromtimestamp(val, datetime.timezone.utc).isoformat()


POSTER_SYMBOLS = (
    "+[NSURL(PosterFoundation) pf_posterPathInstanceURLForVersionsURL:version:].cold.1",
    "-[PBFPosterModelStoreCoordinator _accessQueue_configureFileSystemForNewContents:atPath:error:]",
)


def _body(
    udid: str = OWNED, at: float = 900.0, signal_name: str = "SIGTRAP", symbols: tuple[str, ...] = POSTER_SYMBOLS
) -> dict:
    return {
        "faultingThread": 0,
        "threads": [{"frames": [{"symbol": s} for s in symbols]}],
        "coalitionName": PREFIX + udid,
        "procName": "PosterBoard",
        "captureTime": _stamp(at),
        "exception": {"type": "EXC_BREAKPOINT", "signal": signal_name},
        "private": "must-not-leak",
    }


def _write_ips(path: Path, body: dict) -> None:
    path.write_text(json.dumps({"meta": True}) + "\n" + json.dumps(body), encoding="utf-8")


class SimulatorAndRuntimeGuardTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)

    def test_select_ios_runtime_picks_highest_available_and_rejects_missing_pin(self) -> None:
        runtimes = [
            {"identifier": "com.apple.CoreSimulator.SimRuntime.iOS-26-4", "version": "26.4", "isAvailable": True},
            {"identifier": "com.apple.CoreSimulator.SimRuntime.iOS-27-2", "version": "27.2", "isAvailable": True},
            {"identifier": "com.apple.CoreSimulator.SimRuntime.iOS-28-0", "version": "28.0", "isAvailable": False},
            {"identifier": "com.apple.CoreSimulator.SimRuntime.watchOS-12-0", "version": "12.0", "isAvailable": True},
        ]
        rid, ver = select_ios_runtime(runtimes, "auto")
        self.assertEqual(rid, "com.apple.CoreSimulator.SimRuntime.iOS-27-2")
        self.assertEqual(ver, "27.2")

        rid2, _ = select_ios_runtime(runtimes, "iOS-26")
        self.assertEqual(rid2, "com.apple.CoreSimulator.SimRuntime.iOS-26-4")

        with self.assertRaises(RuntimeError):
            select_ios_runtime(runtimes, "com.apple.CoreSimulator.SimRuntime.iOS-27-0")

    def test_select_device_type_enforces_family_match(self) -> None:
        dts = [
            {"identifier": "com.apple.CoreSimulator.SimDeviceType.iPhone-17-Pro-Max", "name": "iPhone 17 Pro Max"},
            {"identifier": "com.apple.CoreSimulator.SimDeviceType.iPad-Pro-13-inch-M5-12GB", "name": "iPad Pro 13-inch (M5)"},
        ]
        did, _ = select_device_type(dts, "iphone", "auto")
        self.assertIn("iPhone-17-Pro-Max", did)
        did_pad, _ = select_device_type(dts, "ipad", "auto")
        self.assertIn("iPad-Pro-13-inch", did_pad)
        with self.assertRaises(ValueError):
            select_device_type(dts, "iphone", "com.apple.CoreSimulator.SimDeviceType.iPad-Pro-13-inch-M5-12GB")

    def test_runtime_monitor_coalition_isolation_and_apple_timestamp(self) -> None:
        _write_ips(self.path / "owned.ips", _body())
        _write_ips(self.path / "other.ips", _body(OTHER))
        res = scan_runtime_reports(OWNED, 0, self.path)
        self.assertEqual(len(res["crashes"]), 1)
        self.assertNotIn("private", res["crashes"][0])
        self.assertTrue(is_known_system_crash(res["crashes"][0]))

        ts = capture_timestamp("2026-09-22 12:36:41.9217 +0900")
        self.assertIsNotNone(ts)
        self.assertIsNone(capture_timestamp("2026-09-22 12:36:41"))

    def test_finish_capture_always_deletes_owned_device_and_fails_on_crash(self) -> None:
        logs = self.path / "logs"
        logs.mkdir()
        _write_ips(logs / "owned.ips", _body())
        manifest = self.path / "manifest.json"
        report = {"lifecycle": [], "captures": [], "capture_finished": True, "runtime_status": "not_yet_checked"}
        monitor = RuntimeMonitor(OWNED, 0, logs)
        cmds: list[list[str]] = []

        def fake_runner(cmd, **kwargs):
            cmds.append(cmd)
            return ""

        finish_capture(
            report,
            OWNED,
            monitor,
            manifest,
            cwd=self.path,
            runner=fake_runner,
            sleep=lambda _: None,
            clock=lambda: 1000.0,
            report_wait=1,
            pending_wait=1,
        )
        self.assertEqual(report["status"], "failed")
        self.assertEqual(report["cleanup"]["deleted_owned_device"], OWNED)
        self.assertIn(["xcrun", "simctl", "delete", OWNED], cmds)

    def test_unfamiliar_fault_in_a_known_process_is_not_waved_through(self) -> None:
        _write_ips(self.path / "owned.ips", _body(symbols=("someNewAssertion()",)))
        self.assertFalse(is_known_system_crash(scan_runtime_reports(OWNED, 0, self.path)["crashes"][0]))

        usage = {
            "process": "UsageTrackingAgent",
            "exception": "EXC_BREAKPOINT",
            "signal": "SIGTRAP",
            "capture_time": _stamp(900.0),
            "symbols": [
                "_assertionFailure(_:_:file:line:flags:)",
                "_dispatch_client_callout",
                "_dispatch_once_callout",
            ],
        }
        self.assertTrue(is_known_system_crash(usage))
        self.assertFalse(is_known_system_crash({**usage, "symbols": usage["symbols"][::-1]}))

    def test_known_faults_count_as_evidence_only_with_the_explicit_opt_in(self) -> None:
        _write_ips(self.path / "owned.ips", _body())
        crash = scan_runtime_reports(OWNED, 0, self.path)["crashes"][0]
        doc = {
            "status": "failed",
            "runtime_status": "crash_detected",
            "capture_finished": True,
            "known_system_probe": True,
            "runtime_crashes": [crash],
        }
        self.assertEqual(capture_evidence(doc), "known_system_faults")
        self.assertEqual(capture_evidence({**doc, "known_system_probe": False}), "unusable")
        self.assertEqual(capture_evidence({**doc, "cleanup_errors": ["delete"]}), "unusable")
        app_crash = {**crash, "process": "MyApp"}
        self.assertEqual(capture_evidence({**doc, "runtime_crashes": [crash, app_crash]}), "unusable")

    def test_full_screen_setting_touches_only_the_owned_ipad(self) -> None:
        devices = {"iOS": [{"udid": u, "dataPath": str(self.path / u)} for u in (OTHER, OWNED)]}
        use_full_screen_apps(OWNED, cwd=self.path, runner=lambda *a, **k: json.dumps({"devices": devices}))
        prefs = self.path / OWNED / "Library/Preferences/com.apple.springboard.plist"
        self.assertIs(plistlib.loads(prefs.read_bytes())["SBChamoisWindowingEnabled"], False)
        self.assertFalse((self.path / OTHER).exists())

    def test_receipt_wait_needs_the_requested_route_to_be_ready(self) -> None:
        receipt = self.path / "receipt.json"
        ticks = iter(range(100))

        def clock() -> float:
            return float(next(ticks))

        receipt.write_text(json.dumps({"ready": True, "page": "other"}), encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "never reported route 'home'"):
            wait_for_receipt(receipt, "home", 3, sleep=lambda _: None, clock=clock)
        receipt.write_text(json.dumps({"ready": True, "page": "home"}), encoding="utf-8")
        self.assertTrue(wait_for_receipt(receipt, "home", 3, sleep=lambda _: None, clock=clock)["ready"])


if __name__ == "__main__":
    unittest.main()
