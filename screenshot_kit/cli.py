"""CLI for appstore-screenshot-kit."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import subprocess
import sys

from .adapters import check_disk_headroom, find_adapter_problems
from .backgrounds import process_backgrounds
from .blender_rig import DEFAULT_RENDER_DIR, render_project_devices
from .compositor import compose_family
from .presets import PRESET_NAMES
from .runtime_guard import capture_evidence
from .schema import ADAPTER_KINDS, load_project_config
from .screenshot_orchestrator import ScreenshotOrchestrator
from .sheets import generate_review_sheets
from .simulator import capture_family, resolve_simulator_target
from .validator import seal_visual_approval, validate_pack

STARTER_CONFIG = {
    "schema_version": 2,
    "app_name": "MyApp",
    "bundle_id": "com.example.myapp",
    "release_locales": ["en-US", "ko"],
    "targets": {
        "iphone": [1320, 2868],
        "ipad": [2064, 2752],
    },
    "adapter": {},
    "simulator": {
        "runtime": "auto",
        "device_types": {"iphone": "auto", "ipad": "auto"},
        "launch_args_mode": "-screenshotMode",
        "launch_args_route": "-screenshotRoute",
        "launch_args_locale": "-screenshotLocale",
        "settle_seconds": 3.0,
    },
    "theme": {
        "brand_label": "MyApp",
        "accent_hex": "#BF4506",
        "show_counter": True,
    },
    "pages": [
        {"slug": "01-home", "route": "home", "intent": "Core hero screen"},
        {"slug": "02-detail", "route": "detail", "intent": "Key interaction flow"},
    ],
    "copy": {
        "en-US": {
            "01-home": ["Work faster,\nwith calm focus.", "Organize daily tasks in one clean workspace."],
            "02-detail": ["Every detail,\nready offline.", "Review progress without leaving your current view."],
        },
        "ko": {
            "01-home": ["매일의 흐름을\n한 화면에서.", "복잡한 설정 없이 핵심 작업을 바로 정리하세요."],
            "02-detail": ["중요한 기록은\n언제든 바로 확인.", "오프라인에서도 끊김 없이 내용을 살펴보세요."],
        },
    },
}


def starter_adapter(kind: str, app: str) -> dict[str, object]:
    """Starter `adapter` block holding only the keys this kind of project uses."""
    specific: dict[str, dict[str, object]] = {
        "xcode": {"project": f"{app}.xcodeproj", "scheme": app, "watch_paths": [app]},
        "xcodegen": {
            "xcodegen_spec": "project.yml",
            "project": f"{app}.xcodeproj",
            "scheme": app,
            "watch_paths": ["Sources", "project.yml"],
        },
        "swiftpm": {"scheme": app, "watch_paths": ["Sources", "Package.swift"]},
        "flutter": {"app_name": "Runner", "watch_paths": ["lib", "pubspec.yaml"]},
        "react-native": {"workspace": f"ios/{app}.xcworkspace", "scheme": app, "watch_paths": ["src", "package.json"]},
        "prebuilt": {"prebuilt_app": f"build/{app}.app", "watch_paths": []},
    }
    return {"kind": kind, **specific[kind], "min_free_disk_gb": 15.0}


def _resolve_root(config_path: Path, explicit_root: str | None) -> Path:
    if explicit_root:
        return Path(explicit_root).resolve()
    cp = config_path.resolve()
    if cp.parent.name == "fastlane":
        return cp.parent.parent
    return cp.parent


def _parse_list(val: str | None) -> list[str] | None:
    if not val:
        return None
    return [x.strip() for x in val.replace(",", " ").split() if x.strip()]


def _add_observe_flag(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--observe-known-system-crashes",
        action="store_true",
        help="Record known iOS simulator service faults and keep capturing; every other crash still stops the run",
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="appstore-screenshot-kit",
        description="Deterministic App Store screenshot harness & multi-engine compositor.",
    )
    p.add_argument("--verbose", action="store_true", help="Enable structured debug logging")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a starter fastlane/screenshot-copy.json config")
    p_init.add_argument("--out", default="fastlane/screenshot-copy.json")
    p_init.add_argument("--app-name", default="MyApp")
    p_init.add_argument("--bundle-id", default="com.example.myapp")
    p_init.add_argument("--adapter", choices=list(ADAPTER_KINDS), default="xcode")
    p_init.add_argument("--force", action="store_true", help="Replace an existing config")

    p_pre = sub.add_parser("preflight", help="Check config schema, disk headroom, and available iOS SimRuntime")
    p_pre.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_pre.add_argument("--root")
    p_pre.add_argument(
        "--no-simctl", action="store_true", help="Check only the config and disk, not the build inputs or simulators"
    )

    p_cap = sub.add_parser("capture", help="Capture untouched raw simulator PNGs using an owned ephemeral simulator")
    p_cap.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_cap.add_argument("--root")
    p_cap.add_argument("--device-family", choices=["iphone", "ipad"], required=True)
    p_cap.add_argument("--locales")
    p_cap.add_argument("--skip-build", action="store_true")
    p_cap.add_argument("--build-only", action="store_true")
    p_cap.add_argument("--clean-intermediates", action="store_true")
    _add_observe_flag(p_cap)

    p_bg = sub.add_parser("backgrounds", help="Post-process portrait AI background PNGs with luma contrast guard")
    p_bg.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_bg.add_argument("--root")

    p_comp = sub.add_parser("compose", help="Compose final App Store screenshot cards")
    p_comp.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_comp.add_argument("--root")
    p_comp.add_argument("--device-family", choices=["iphone", "ipad"], required=True)
    p_comp.add_argument("--design", choices=["classic", "editorial", "blender-3d"], default="classic")
    p_comp.add_argument("--preset", choices=list(PRESET_NAMES), help="Optional built-in dynamic multi-card spread preset")
    p_comp.add_argument("--locales")
    p_comp.add_argument(
        "--render-dir", "--pose-dir", dest="render_dir", default=DEFAULT_RENDER_DIR, help="Where render-3d wrote its output"
    )
    p_comp.add_argument(
        "--flat-devices", action="store_true", help="Draw a preset with flat 2D phones and ignore any 3D renders"
    )

    p_r3d = sub.add_parser("render-3d", help="Render procedural Cycles 3D Titanium iPhone hardware poses via headless Blender")
    p_r3d.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_r3d.add_argument("--root")
    p_r3d.add_argument("--preset", choices=list(PRESET_NAMES), help="Use the poses and finish this preset is built on")
    p_r3d.add_argument("--locales", "--locale", dest="locales", help="Default: every release locale")
    p_r3d.add_argument(
        "--finish", choices=["silver-titanium", "black-titanium", "warm-titanium"], help="Override the finish"
    )
    p_r3d.add_argument("--samples", type=int, default=20)
    p_r3d.add_argument("--render-dir", "--out-dir", dest="render_dir", default=DEFAULT_RENDER_DIR)
    p_r3d.add_argument("--blender-bin")

    p_sh = sub.add_parser("sheets", help="Generate review contact sheets and offline HTML gallery")
    p_sh.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_sh.add_argument("--root")
    p_sh.add_argument("--device-family", choices=["iphone", "ipad"])

    p_val = sub.add_parser("validate", help="Run 12 fail-closed deterministic checks")
    p_val.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_val.add_argument("--root")
    p_val.add_argument("--release", action="store_true")
    p_val.add_argument("--families", help="Narrow a working check; --release always needs the full pack")
    p_val.add_argument("--locales", help="Narrow a working check; --release always needs the full pack")
    p_val.add_argument("--no-apple-size-check", action="store_true")

    p_app = sub.add_parser("approve", help="Seal SHA-256 visual QA approval after inspecting contact sheets")
    p_app.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_app.add_argument("--root")
    p_app.add_argument("--reviewer", required=True)
    p_app.add_argument("--sheets", required=True, nargs="+", help="Every contact sheet you opened and inspected")
    p_app.add_argument("--notes", default="")

    p_orch = sub.add_parser("orchestrate", help="Run the bounded deterministic screenshot pipeline orchestrator")
    p_orch.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_orch.add_argument("--root")
    p_orch.add_argument("--design", choices=["classic", "editorial", "blender-3d"], default="classic")
    p_orch.add_argument("--preset", choices=list(PRESET_NAMES), help="iPhone spread preset; iPad keeps --design")
    p_orch.add_argument("--render-dir", default=DEFAULT_RENDER_DIR)
    p_orch.add_argument("--flat-devices", action="store_true", help="Skip Blender and draw flat 2D phones")
    p_orch.add_argument("--families")
    p_orch.add_argument("--locales")
    p_orch.add_argument("--skip-capture", action="store_true")
    p_orch.add_argument("--skip-build", action="store_true")
    _add_observe_flag(p_orch)
    p_orch.add_argument("--dry-run", action="store_true")
    p_orch.add_argument("--max-steps", type=int, default=16)
    p_orch.add_argument("--max-retries", type=int, default=1)
    p_orch.add_argument("--timeout", type=int, default=1800)

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        return _run_command(args)
    except (ValueError, KeyError, OSError, RuntimeError, subprocess.TimeoutExpired) as exc:
        if args.verbose:
            raise
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), file=sys.stderr)
        return 1


def _run_command(args: argparse.Namespace) -> int:
    if args.command == "init":
        doc = json.loads(json.dumps(STARTER_CONFIG))
        doc["app_name"] = args.app_name
        doc["bundle_id"] = args.bundle_id
        doc["theme"]["brand_label"] = args.app_name
        doc["adapter"] = starter_adapter(args.adapter, args.app_name)
        out = Path(args.out)
        if out.exists() and not args.force:
            raise FileExistsError(f"{out} already exists. Pass --force to replace it.")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps({"status": "created", "path": str(out)}, ensure_ascii=False))
        return 0

    cfg_path = Path(args.config)
    config = load_project_config(cfg_path)
    root = _resolve_root(cfg_path, args.root)

    if args.command == "preflight":
        disk = check_disk_headroom(root, config.adapter.min_free_disk_gb)
        sim_targets = {}
        problems = [] if args.no_simctl else find_adapter_problems(root, config.adapter)
        if not args.no_simctl:
            for fam in config.targets:
                t = resolve_simulator_target(
                    fam,
                    requested_runtime=config.simulator.runtime,
                    requested_device_type=config.simulator.device_types.get(fam, "auto"),
                    cwd=root,
                )
                sim_targets[fam] = {
                    "runtime_id": t.runtime_id,
                    "runtime_version": t.runtime_version,
                    "device_type_id": t.device_type_id,
                    "device_type_name": t.device_type_name,
                }
        print(
            json.dumps(
                {
                    "status": "failed" if problems else "passed",
                    "problems": problems,
                    "app": config.app_name,
                    "locales": config.release_locales,
                    "pages": len(config.pages),
                    "disk": disk,
                    "simulators": sim_targets,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1 if problems else 0

    if args.command == "capture":
        rep = capture_family(
            root,
            config,
            args.device_family,
            locales=_parse_list(args.locales),
            skip_build=args.skip_build,
            build_only=args.build_only,
            clean_intermediates=args.clean_intermediates,
            observe_known_system_crashes=args.observe_known_system_crashes,
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if args.build_only or capture_evidence(rep) != "unusable" else 1

    if args.command == "backgrounds":
        rep = process_backgrounds(root, config)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    if args.command == "render-3d":
        rep = render_project_devices(
            root,
            config,
            preset=args.preset,
            locales=_parse_list(args.locales),
            render_root=root / args.render_dir,
            finish=args.finish,
            samples=args.samples,
            blender_bin=args.blender_bin,
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    if args.command == "compose":
        m = compose_family(
            root,
            config,
            args.device_family,
            design=args.design,
            preset=args.preset,
            locales=_parse_list(args.locales),
            pose_manifest_dir=root / args.render_dir,
            allow_flat_devices=args.flat_devices,
            device_renders_by_locale={} if args.flat_devices else None,
        )
        engines = sorted({c["device_engine"] for c in m["cards"] if "device_engine" in c})
        rep = {"status": "passed", "family": args.device_family, "design": m["design"], "cards": len(m["cards"])}
        print(json.dumps({**rep, **({"device_engines": engines} if engines else {})}, ensure_ascii=False))
        return 0

    if args.command == "sheets":
        rep = generate_review_sheets(
            root, config, families=[args.device_family] if args.device_family else None
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    if args.command == "validate":
        rep = validate_pack(
            root,
            config,
            release=args.release,
            check_apple_sizes=not args.no_apple_size_check,
            families=_parse_list(args.families),
            locales=_parse_list(args.locales),
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["passed"] else 1

    if args.command == "approve":
        sheets = [part.strip() for given in args.sheets for part in given.split(",") if part.strip()]
        seal = seal_visual_approval(root, config, reviewer=args.reviewer, inspected_sheets=sheets, notes=args.notes)
        print(json.dumps(seal, ensure_ascii=False, indent=2))
        return 0

    if args.command == "orchestrate":
        orch = ScreenshotOrchestrator(
            root,
            config,
            design=args.design,
            preset=args.preset,
            render_dir=root / args.render_dir,
            flat_devices=args.flat_devices,
            families=_parse_list(args.families),
            locales=_parse_list(args.locales),
            skip_capture=args.skip_capture,
            skip_build=args.skip_build,
            observe_known_system_crashes=args.observe_known_system_crashes,
            dry_run=args.dry_run,
            max_steps=args.max_steps,
            max_retries=args.max_retries,
            timeout=args.timeout,
        )
        state = orch.run()
        print(json.dumps(state.to_dict(), ensure_ascii=False, indent=2))
        return 0 if state.status in ("passed", "dry_run") else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
