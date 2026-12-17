"""Read-only, sanitized crash coalition inspection for one explicitly owned iOS simulator."""

from __future__ import annotations

from dataclasses import dataclass
import datetime
import json
from pathlib import Path
from typing import Any
import uuid


def utc_now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def capture_timestamp(value: Any) -> float | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.datetime.fromisoformat(value)
        return parsed.timestamp() if parsed.tzinfo is not None else None
    except ValueError:
        for pattern in ("%Y-%m-%d %H:%M:%S.%f %z", "%Y-%m-%d %H:%M:%S %z"):
            try:
                return datetime.datetime.strptime(value, pattern).timestamp()
            except ValueError:
                pass
        return None


def scan_runtime_reports(
    udid: str,
    since: float,
    directory: Path | None = None,
) -> dict[str, list[Any]]:
    """Inspect DiagnosticReports for crashes strictly scoped to one owned simulator UUID."""
    owned = "com.apple.CoreSimulator.SimDevice." + str(uuid.UUID(udid)).upper()
    target_dir = directory or Path.home() / "Library/Logs/DiagnosticReports"
    result: dict[str, list[Any]] = {
        "crashes": [],
        "pending_reports": [],
        "scan_errors": [],
        "resolved_reports": [],
    }
    decoder = json.JSONDecoder()
    try:
        paths = [p for p in target_dir.iterdir() if p.suffix == ".ips"]
    except FileNotFoundError:
        return result
    except OSError as error:
        result["scan_errors"].append(type(error).__name__)
        return result

    for path in sorted(paths):
        try:
            if path.stat().st_mtime < since:
                continue
            text = path.read_text(encoding="utf-8")
            stripped = text.lstrip()
            _, end = decoder.raw_decode(stripped)
            remainder = stripped[end:].lstrip()
            body, end = decoder.raw_decode(remainder)
            if remainder[end:].strip() or not isinstance(body, dict):
                raise ValueError("Invalid IPS crash body")
        except (OSError, ValueError, UnicodeError) as error:
            result["pending_reports"].append({"report": path.name, "reason": type(error).__name__})
            continue

        result["resolved_reports"].append(path.name)
        coalition = body.get("coalitionName")
        if not isinstance(coalition, str) or coalition.upper() != owned.upper():
            continue

        threads = body.get("threads")
        threads = threads if isinstance(threads, list) else []
        idx = body.get("faultingThread", 0)
        thread = threads[idx] if isinstance(idx, int) and 0 <= idx < len(threads) else {}
        frames = thread.get("frames", []) if isinstance(thread, dict) else []
        frames = frames if isinstance(frames, list) else []
        exception = body.get("exception")
        exception = exception if isinstance(exception, dict) else {}

        result["crashes"].append(
            {
                "process": body.get("procName"),
                "capture_time": body.get("captureTime"),
                "owned_simulator_uuid": str(uuid.UUID(udid)).upper(),
                "exception": exception.get("type"),
                "signal": exception.get("signal"),
                "symbols": [
                    f["symbol"]
                    for f in frames
                    if isinstance(f, dict) and isinstance(f.get("symbol"), str)
                ][:8],
            }
        )
    return result


class RuntimeMonitor:
    """Retry incomplete IPS reports; never treat a disappeared partial file as clean."""

    def __init__(self, udid: str, since: float, directory: Path | None = None) -> None:
        self.udid = udid
        self.since = since
        self.directory = directory
        self.unresolved: dict[str, dict[str, Any]] = {}
        self.crashes: list[dict[str, Any]] = []
        self.capture_end: float | None = None

    def end_capture(self, timestamp: float) -> None:
        self.capture_end = timestamp

    def scan(self) -> dict[str, list[Any]]:
        result = scan_runtime_reports(self.udid, self.since, self.directory)
        for name in result["resolved_reports"]:
            self.unresolved.pop(name, None)
        for pending in result["pending_reports"]:
            self.unresolved[pending["report"]] = pending
        for crash in result["crashes"]:
            if crash not in self.crashes:
                self.crashes.append(crash)
        classified = []
        for crash in self.crashes:
            stamp = capture_timestamp(crash.get("capture_time"))
            after = self.capture_end is not None and stamp is not None and stamp >= self.capture_end
            classified.append(
                dict(
                    crash,
                    phase="after_shutdown_started" if after else "capture_or_unknown_time",
                    invalidates_capture=not (after and crash.get("signal") == "SIGKILL"),
                )
            )
        return {
            "crashes": classified,
            "pending_reports": list(self.unresolved.values()),
            "scan_errors": result["scan_errors"],
        }


class SimulatorCrashError(RuntimeError):
    """A crash report was written for the owned simulator during capture. Never retried automatically."""


@dataclass(frozen=True)
class KnownCrashSignature:
    process: str
    exception: str
    signal: str
    required_symbols: tuple[str, ...] = ()
    leading_symbols: tuple[str, ...] = ()

    def matches(self, crash: dict[str, Any]) -> bool:
        if crash.get("process") != self.process:
            return False
        if crash.get("exception") != self.exception or crash.get("signal") != self.signal:
            return False
        if capture_timestamp(crash.get("capture_time")) is None:
            return False
        symbols = list(crash.get("symbols") or [])
        if tuple(symbols[: len(self.leading_symbols)]) != self.leading_symbols:
            return False
        return all(sym in symbols for sym in self.required_symbols)


# iOS 27 simulators drop these system services on their own, before the app under test runs.
# Each entry names exact symbols, so a new fault in the same process still stops the capture.
DEFAULT_KNOWN_SYSTEM_SIGNATURES: tuple[KnownCrashSignature, ...] = (
    KnownCrashSignature(
        process="SettingsSearchReindexService",
        exception="EXC_BREAKPOINT",
        signal="SIGTRAP",
        required_symbols=(
            "static XPCPeerRequirement.hasEntitlement(_:)",
            "__XPC_API_MISUSE__(_:file:line:)",
        ),
    ),
    KnownCrashSignature(
        process="AppIntentsLiveEntityService",
        exception="EXC_BREAKPOINT",
        signal="SIGTRAP",
        required_symbols=(
            "static XPCPeerRequirement.hasEntitlement(_:)",
            "__XPC_API_MISUSE__(_:file:line:)",
        ),
    ),
    KnownCrashSignature(
        process="PosterBoard",
        exception="EXC_BREAKPOINT",
        signal="SIGTRAP",
        required_symbols=(
            "+[NSURL(PosterFoundation) pf_posterPathInstanceURLForVersionsURL:version:].cold.1",
            "-[PBFPosterModelStoreCoordinator _accessQueue_configureFileSystemForNewContents:atPath:error:]",
        ),
    ),
    KnownCrashSignature(
        process="UsageTrackingAgent",
        exception="EXC_BREAKPOINT",
        signal="SIGTRAP",
        leading_symbols=(
            "_assertionFailure(_:_:file:line:flags:)",
            "_dispatch_client_callout",
            "_dispatch_once_callout",
        ),
    ),
)


def is_known_system_crash(
    crash: dict[str, Any],
    signatures: tuple[KnownCrashSignature, ...] = DEFAULT_KNOWN_SYSTEM_SIGNATURES,
) -> bool:
    return any(sig.matches(crash) for sig in signatures)


def capture_evidence(manifest: dict[str, Any]) -> str:
    """Classify a raw capture manifest: `clean`, `known_system_faults`, or `unusable`.

    `known_system_faults` needs the explicit opt-in, a finished capture, and exact signatures for every crash.
    """
    blocking = [c for c in manifest.get("runtime_crashes", []) if c.get("invalidates_capture", True)]
    if (
        manifest.get("status") == "passed"
        and manifest.get("runtime_status") == "no_capture_crash_observed_during_checks"
        and not blocking
    ):
        return "clean"
    if (
        blocking
        and manifest.get("known_system_probe") is True
        and manifest.get("capture_finished") is True
        and not manifest.get("capture_error")
        and not manifest.get("cleanup_errors")
        and not manifest.get("manifest_errors")
        and not manifest.get("runtime_pending_reports")
        and not manifest.get("runtime_scan_errors")
        and all(is_known_system_crash(c) for c in blocking)
    ):
        return "known_system_faults"
    return "unusable"
