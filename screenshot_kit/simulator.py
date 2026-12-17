"""Dynamic iOS SimRuntime/device resolver and owned ephemeral simulator capture runner."""

from __future__ import annotations

from dataclasses import dataclass
import fcntl
from functools import partial
import json
import os
from pathlib import Path
import plistlib
import re
import signal
import time
from typing import Any

from .adapters import BuildReceipt, build_or_verify_app, clean_derived_intermediates, run_bounded
from .runtime_guard import RuntimeMonitor, SimulatorCrashError, is_known_system_crash, utc_now
from .schema import PageSpec, ProjectConfig, resolve_locale_spec, sha256_file, sha256_json

PREFERRED_DEVICE_PATTERNS: dict[str, tuple[str, ...]] = {
    "iphone": (
        r"iPhone-17-Pro-Max$",
        r"iPhone-16-Pro-Max$",
        r"iPhone-15-Pro-Max$",
        r"iPhone-\d+-Pro-Max$",
        r"iPhone-\d+-Plus$",
        r"iPhone-",
    ),
    "ipad": (
        r"iPad-Pro-13-inch-M5",
        r"iPad-Pro-13-inch-M4",
        r"iPad-Pro-13-inch",
        r"iPad-Pro-12-9-inch",
        r"iPad-Pro",
        r"iPad-",
    ),
}


@dataclass(frozen=True)
class ResolvedSimTarget:
    runtime_id: str
    runtime_version: str
    device_type_id: str
    device_type_name: str
    family: str


def _parse_version_tuple(version_str: str) -> tuple[int, ...]:
    nums = re.findall(r"\d+", version_str)
    return tuple(int(n) for n in nums) if nums else (0,)


def select_ios_runtime(
    runtimes: list[dict[str, Any]],
    requested: str = "auto",
) -> tuple[str, str]:
    """Select an available iOS SimRuntime deterministically (auto = highest available iOS version)."""
    available = [
        r
        for r in runtimes
        if r.get("isAvailable", True)
        and "iOS" in str(r.get("identifier", ""))
        and str(r.get("platform", "iOS")).lower() in ("ios", "")
    ]
    if not available:
        raise RuntimeError("No available iOS simulator runtimes found via xcrun simctl")

    if requested and requested != "auto":
        for r in available:
            if r.get("identifier") == requested:
                return str(r["identifier"]), str(r.get("version", ""))
        prefix_matches = [
            r for r in available if requested in str(r.get("identifier", "")) or str(r.get("version", "")).startswith(requested)
        ]
        if not prefix_matches:
            ids = [str(r.get("identifier")) for r in available]
            raise RuntimeError(f"Requested iOS runtime {requested!r} is not installed. Available: {ids}")
        available = prefix_matches

    best = max(available, key=lambda r: _parse_version_tuple(str(r.get("version", ""))))
    return str(best["identifier"]), str(best.get("version", ""))


def select_device_type(
    devicetypes: list[dict[str, Any]],
    family: str,
    requested: str = "auto",
) -> tuple[str, str]:
    """Select a CoreSimulator device type matching family ('iphone' or 'ipad')."""
    fam = family.lower()
    if fam not in PREFERRED_DEVICE_PATTERNS:
        raise ValueError(f"Unsupported device family: {family!r}")

    if requested and requested != "auto":
        for dt in devicetypes:
            if dt.get("identifier") == requested or dt.get("name") == requested:
                ident = str(dt["identifier"])
                is_ipad = "ipad" in ident.lower()
                if is_ipad != (fam == "ipad"):
                    raise ValueError(f"Device type {ident!r} does not match family {fam!r}")
                return ident, str(dt.get("name", ident))
        raise RuntimeError(f"Requested simulator device type not found: {requested!r}")

    for pattern in PREFERRED_DEVICE_PATTERNS[fam]:
        matches = [dt for dt in devicetypes if re.search(pattern, str(dt.get("identifier", "")))]
        if matches:
            chosen = matches[-1]
            return str(chosen["identifier"]), str(chosen.get("name", chosen["identifier"]))
    raise RuntimeError(f"No available CoreSimulator device type matched family {fam!r}")


def resolve_simulator_target(
    family: str,
    *,
    requested_runtime: str = "auto",
    requested_device_type: str = "auto",
    cwd: Path | None = None,
    runner=run_bounded,
) -> ResolvedSimTarget:
    work_dir = cwd or Path.cwd()
    rt_raw = runner(["xcrun", "simctl", "list", "runtimes", "--json"], cwd=work_dir, timeout=30)
    dt_raw = runner(["xcrun", "simctl", "list", "devicetypes", "--json"], cwd=work_dir, timeout=30)
    rt_doc = json.loads(rt_raw[rt_raw.find("{") : rt_raw.rfind("}") + 1])
    dt_doc = json.loads(dt_raw[dt_raw.find("{") : dt_raw.rfind("}") + 1])
    runtime_id, runtime_ver = select_ios_runtime(rt_doc.get("runtimes", []), requested_runtime)
    device_type_id, device_type_name = select_device_type(
        dt_doc.get("devicetypes", []), family, requested_device_type
    )
    return ResolvedSimTarget(
        runtime_id=runtime_id,
        runtime_version=runtime_ver,
        device_type_id=device_type_id,
        device_type_name=device_type_name,
        family=family,
    )


def _write_manifest(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _record_scan(report: dict[str, Any], monitor: RuntimeMonitor) -> dict[str, list[Any]]:
    scan = monitor.scan()
    report["runtime_crashes"] = scan["crashes"]
    report["runtime_pending_reports"] = scan["pending_reports"]
    report["runtime_scan_errors"] = scan["scan_errors"]
    if any(c["invalidates_capture"] for c in scan["crashes"]):
        report["runtime_status"] = "crash_detected"
    elif scan["pending_reports"] or scan["scan_errors"]:
        report["runtime_status"] = "inspection_incomplete"
    else:
        report["runtime_status"] = "no_capture_crash_observed_during_checks"
    return scan


def finish_capture(
    report: dict[str, Any],
    device: str | None,
    monitor: RuntimeMonitor | None,
    manifest: Path,
    *,
    cwd: Path,
    runner=run_bounded,
    sleep=time.sleep,
    clock=time.time,
    report_wait: int = 5,
    pending_wait: int = 20,
) -> None:
    """Always shut down and delete ONLY the owned simulator UUID and persist evidence."""
    report["status"] = "finalizing"
    report["cleanup_errors"] = []
    try:
        _write_manifest(manifest, report)
    except OSError as error:
        report["manifest_errors"] = [type(error).__name__]

    if device and monitor is not None:
        ended = clock()
        report["shutdown_started_at_epoch"] = ended
        monitor.end_capture(ended)
        report["lifecycle"].append({"event": "shutdown_started", "at": utc_now()})
        for op in ("shutdown", "delete"):
            try:
                runner(["xcrun", "simctl", op, device], cwd=cwd, timeout=60, check=True)
                if op == "delete":
                    report["cleanup"] = {"deleted_owned_device": device}
            except BaseException as error:
                report["cleanup_errors"].append({"operation": op, "type": type(error).__name__})
        report["lifecycle"].append({"event": "cleanup_attempts_finished", "at": utc_now()})
        try:
            for _ in range(report_wait):
                _record_scan(report, monitor)
                sleep(1)
            scan = _record_scan(report, monitor)
            for _ in range(pending_wait):
                if not scan["pending_reports"]:
                    break
                sleep(1)
                scan = _record_scan(report, monitor)
        except BaseException as error:
            report["runtime_status"] = "inspection_incomplete"
            report["runtime_scan_errors"] = [type(error).__name__]

    failed = bool(
        report.get("capture_error")
        or report["cleanup_errors"]
        or report.get("manifest_errors")
        or not report.get("capture_finished")
        or report.get("runtime_status") != "no_capture_crash_observed_during_checks"
    )
    report["status"] = "failed" if failed else "passed"
    report["finished_at"] = utc_now()
    _write_manifest(manifest, report)


def use_full_screen_apps(device: str, *, cwd: Path, runner) -> None:
    """Turn off iPadOS windowed apps, which draw a resize handle over the corner of every screenshot.

    Written into the new simulator before its first boot: changing it later needs a reboot, and the services that
    reboot kills leave crash reports behind.
    """
    raw = runner(["xcrun", "simctl", "list", "devices", "--json"], cwd=cwd, timeout=30)
    groups = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])["devices"].values()
    data = next((Path(d["dataPath"]) for group in groups for d in group if d.get("udid") == device), None)
    if data is None:
        raise RuntimeError(f"simctl does not list the simulator it just created: {device}")
    prefs = data / "Library/Preferences/com.apple.springboard.plist"
    prefs.parent.mkdir(parents=True, exist_ok=True)
    current = plistlib.loads(prefs.read_bytes()) if prefs.is_file() else {}
    current.update(SBChamoisWindowingEnabled=False, SBMedusaMultitaskingEnabled=False)
    prefs.write_bytes(plistlib.dumps(current))


def load_page_fixture(root: Path, config: ProjectConfig, locale: str, page: PageSpec) -> Any:
    """Read the offline responses for one screen: `<locale>/<slug>.json`, else the shared `<slug>.json`."""
    base = root / str(config.simulator.fixture_dir)
    for path in (base / locale / f"{page.slug}.json", base / f"{page.slug}.json"):
        if path.is_file():
            return json.loads(path.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"No fixture for {locale}/{page.slug} in {base}")


def wait_for_receipt(path: Path, route: str, timeout: float, *, sleep=time.sleep, clock=time.monotonic) -> dict[str, Any]:
    """Wait until the app reports that the requested route has finished rendering."""
    deadline = clock() + timeout
    last = "no receipt was written"
    while True:
        try:
            receipt = json.loads(path.read_text(encoding="utf-8"))
            if receipt.get("ready") and receipt.get("page") == route:
                return receipt
            last = f"ready={receipt.get('ready')} page={receipt.get('page')!r}"
        except (OSError, ValueError):
            pass
        if clock() >= deadline:
            raise RuntimeError(f"App never reported route {route!r} as ready within {timeout:.0f}s ({last}): {path}")
        sleep(0.25)


def capture_family(
    root: Path,
    config: ProjectConfig,
    family: str,
    *,
    locales: list[str] | None = None,
    skip_build: bool = False,
    build_only: bool = False,
    clean_intermediates: bool = False,
    observe_known_system_crashes: bool = False,
    output_dir: Path | None = None,
    fixture_builder=None,
    runner=run_bounded,
) -> dict[str, Any]:
    """Build (or verify) app, spin up an owned ephemeral simulator, capture raw PNGs, and tear down."""
    _, selected_locales = config.select_scope([family], locales)

    out_root = output_dir or (root / config.raw_dir)
    out_root.mkdir(parents=True, exist_ok=True)

    lock_file = None
    if not build_only:
        lock_file = open(f"/tmp/appstore-screenshot-kit-{os.getuid()}.lock", "a+", encoding="utf-8")
        try:
            fcntl.flock(lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            lock_file.close()
            raise RuntimeError(
                "Another appstore-screenshot-kit capture is active. Run device families sequentially."
            ) from exc
        lock_file.seek(0)
        lock_file.truncate()
        lock_file.write(json.dumps({"pid": os.getpid(), "family": family, "root": str(root)}))
        lock_file.flush()

    try:
        receipt: BuildReceipt = build_or_verify_app(
            root,
            config.adapter,
            skip_build=skip_build,
            log_dir=out_root,
            runner=runner,
        )
        if build_only:
            return {"status": "passed", "build_only": True, "build": receipt.to_dict()}

        if not config.bundle_id:
            raise ValueError("config.bundle_id is required to launch the app on simulator")

        target = resolve_simulator_target(
            family,
            requested_runtime=config.simulator.runtime,
            requested_device_type=config.simulator.device_types.get(family, "auto"),
            cwd=root,
            runner=runner,
        )

        started = time.time()
        manifest_path = out_root / f"{config.manifest_prefix}_raw_capture_manifest_{family}.json"
        report: dict[str, Any] = {
            "schema_version": 2,
            "app": config.app_name,
            "bundle_id": config.bundle_id,
            "device_family": family,
            "runtime": target.runtime_id,
            "runtime_version": target.runtime_version,
            "device_type": target.device_type_id,
            "locales": selected_locales,
            "build": receipt.to_dict(),
            "captures": [],
            "real_native_views": True,
            "upload_performed": False,
            "started_at": utc_now(),
            "lifecycle": [],
            "runtime_crashes": [],
            "runtime_status": "not_yet_checked",
            "known_system_probe": observe_known_system_crashes,
            "release_ready": False,
        }

        device: str | None = None
        monitor: RuntimeMonitor | None = None

        def check_runtime() -> None:
            if monitor is None:
                return
            scan = _record_scan(report, monitor)
            fatal = [
                c
                for c in scan["crashes"]
                if c["invalidates_capture"]
                and not (observe_known_system_crashes and is_known_system_crash(c))
            ]
            if fatal:
                names = ", ".join(sorted({str(c.get("process")) for c in fatal}))
                hint = (
                    " Every one is a known iOS simulator fault outside the app. To record it and keep capturing, "
                    "run again with --observe-known-system-crashes."
                    if all(is_known_system_crash(c) for c in fatal)
                    else " Look at the report in ~/Library/Logs/DiagnosticReports before running again."
                )
                raise SimulatorCrashError(f"Simulator runtime crash detected: {names}.{hint}")

        def _handle_sigterm(signum, frame):
            raise KeyboardInterrupt("Screenshot capture interrupted by SIGTERM")

        prev_handler = signal.signal(signal.SIGTERM, _handle_sigterm)
        try:
            sim_name = f"screenshot-kit-{family}-{os.getpid()}"
            device = runner(
                ["xcrun", "simctl", "create", sim_name, target.device_type_id, target.runtime_id],
                cwd=root,
                timeout=60,
            ).strip()
            report["owned_device_uuid"] = device
            monitor = RuntimeMonitor(device, started)
            report["lifecycle"].append({"event": "created", "at": utc_now()})

            if family == "ipad" and config.simulator.ipad_full_screen:
                use_full_screen_apps(device, cwd=root, runner=runner)
                report["lifecycle"].append({"event": "full_screen_apps_set", "at": utc_now()})
            runner(["xcrun", "simctl", "boot", device], cwd=root, timeout=60, check=False)
            runner(["xcrun", "simctl", "bootstatus", device, "-b"], cwd=root, timeout=180)
            report["lifecycle"].append({"event": "booted", "at": utc_now()})

            if config.simulator.boot_quiet_seconds > 0:
                time.sleep(config.simulator.boot_quiet_seconds)
            check_runtime()

            if config.simulator.override_status_bar:
                runner(
                    [
                        "xcrun",
                        "simctl",
                        "status_bar",
                        device,
                        "override",
                        "--time",
                        config.simulator.status_bar_time,
                        "--batteryLevel",
                        "100",
                        "--batteryState",
                        "discharging",  # the default draws a green charging bolt
                        "--wifiBars",
                        "3",
                        "--cellularBars",
                        "4",
                    ],
                    cwd=root,
                    timeout=30,
                    check=False,
                )

            runner(["xcrun", "simctl", "install", device, receipt.app_bundle_path], cwd=root, timeout=120)
            report["lifecycle"].append({"event": "installed", "at": utc_now()})

            if fixture_builder is None and config.simulator.fixture_dir:
                fixture_builder = partial(load_page_fixture, root)

            # Fixtures and receipts live in the App Group when there is one, else in the app's own tmp folder,
            # which is where ScreenshotFixtureTemplate.swift looks in each case.
            container_dir: Path | None = None
            if fixture_builder or config.simulator.receipt_filename:
                container = config.simulator.app_group or "data"
                found = runner(
                    ["xcrun", "simctl", "get_app_container", device, config.bundle_id, container], cwd=root, timeout=30
                ).strip()
                container_dir = Path(found) if config.simulator.app_group else Path(found) / "tmp"
                container_dir.mkdir(parents=True, exist_ok=True)

            for locale in selected_locales:
                spec = resolve_locale_spec(locale)
                for page in config.pages:
                    runner(["xcrun", "simctl", "terminate", device, config.bundle_id], cwd=root, timeout=30, check=False)
                    receipt_path: Path | None = None
                    if config.simulator.receipt_filename and container_dir is not None:
                        # Never let the previous screen's receipt vouch for this one.
                        receipt_path = container_dir / config.simulator.receipt_filename
                        receipt_path.unlink(missing_ok=True)
                    fixture_digest = None
                    if fixture_builder and container_dir is not None:
                        payload = fixture_builder(config, locale, page)
                        fixture_digest = sha256_json(payload)
                        (container_dir / config.simulator.fixture_filename).write_text(
                            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                        )

                    launch_cmd = [
                        "xcrun",
                        "simctl",
                        "launch",
                        device,
                        config.bundle_id,
                        "-AppleLanguages",
                        f"({spec.apple_language})",
                        "-AppleLocale",
                        spec.apple_locale,
                    ]
                    if config.simulator.launch_args_mode:
                        launch_cmd.append(config.simulator.launch_args_mode)
                    if config.simulator.launch_args_route:
                        launch_cmd.extend([config.simulator.launch_args_route, page.route])
                    if config.simulator.launch_args_locale:
                        launch_cmd.extend([config.simulator.launch_args_locale, locale])

                    runner(launch_cmd, cwd=root, timeout=60)
                    if receipt_path is not None:
                        wait_for_receipt(receipt_path, page.route, config.simulator.ready_timeout_seconds)
                    time.sleep(config.simulator.settle_seconds)
                    check_runtime()

                    raw_path = out_root / locale / "raw" / family / f"{page.slug}-raw.png"
                    raw_path.parent.mkdir(parents=True, exist_ok=True)
                    runner(["xcrun", "simctl", "io", device, "screenshot", str(raw_path)], cwd=root, timeout=60)

                    # Read again after the screenshot so late network requests are on record too.
                    app_receipt = json.loads(receipt_path.read_text(encoding="utf-8")) if receipt_path else None

                    entry: dict[str, Any] = {
                        "locale": locale,
                        "slug": page.slug,
                        "route": page.route,
                        "path": str(raw_path.relative_to(root)) if raw_path.is_relative_to(root) else str(raw_path),
                        "sha256": sha256_file(raw_path),
                    }
                    if fixture_digest is not None:
                        entry["fixture_sha256"] = fixture_digest
                    if app_receipt is not None:
                        entry["app_receipt"] = app_receipt
                    report["captures"].append(entry)

            report["capture_finished"] = True
        except BaseException as error:
            report["capture_error"] = f"{type(error).__name__}: {error}"
            raise
        finally:
            signal.signal(signal.SIGTERM, prev_handler)
            finish_capture(report, device, monitor, manifest_path, cwd=root, runner=runner)
            if clean_intermediates:
                derived = Path(config.adapter.derived_data)
                derived = derived if derived.is_absolute() else (root / derived)
                clean_derived_intermediates(derived)
        return report
    finally:
        if lock_file is not None:
            fcntl.flock(lock_file, fcntl.LOCK_UN)
            lock_file.close()
