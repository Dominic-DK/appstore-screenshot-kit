"""CLI for appstore-screenshot-kit."""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
import sys

from .adapters import check_disk_headroom
from .backgrounds import process_backgrounds
from .blender_rig import render_3d_device_batch
from .compositor import compose_family
from .presets import PRESET_NAMES
from .schema import load_project_config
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
    "adapter": {
        "kind": "xcode",
        "project": "MyApp.xcodeproj",
        "scheme": "MyApp",
        "configuration": "Debug",
        "watch_paths": ["Sources"],
        "min_free_disk_gb": 15.0,
    },
    "simulator": {
        "runtime": "auto",
        "device_types": {"iphone": "auto", "ipad": "auto"},
        "launch_args_mode": "-screenshotMode",
        "launch_args_route": "-screenshotRoute",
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


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="appstore-screenshot-kit",
        description="Deterministic App Store screenshot harness & multi-engine compositor.",
    )
    p.add_argument("--verbose", action="store_true", help="Enable structured debug logging")
    sub = p.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create a starter appstore-screenshots.json config")
    p_init.add_argument("--out", default="fastlane/screenshot-copy.json")
    p_init.add_argument("--app-name", default="MyApp")
    p_init.add_argument("--bundle-id", default="com.example.myapp")
    p_init.add_argument("--adapter", choices=["xcode", "xcodegen", "swiftpm", "flutter", "react-native", "prebuilt"], default="xcode")

    p_pre = sub.add_parser("preflight", help="Check config schema, disk headroom, and available iOS SimRuntime")
    p_pre.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_pre.add_argument("--root")
    p_pre.add_argument("--no-simctl", action="store_true")

    p_cap = sub.add_parser("capture", help="Capture untouched raw simulator PNGs using an owned ephemeral simulator")
    p_cap.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_cap.add_argument("--root")
    p_cap.add_argument("--device-family", choices=["iphone", "ipad"], required=True)
    p_cap.add_argument("--locales")
    p_cap.add_argument("--skip-build", action="store_true")
    p_cap.add_argument("--build-only", action="store_true")
    p_cap.add_argument("--clean-intermediates", action="store_true")
    p_cap.add_argument("--observe-known-system-crashes", action="store_true")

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
    p_comp.add_argument("--pose-dir", help="Pose manifest directory for design=blender-3d")

    p_r3d = sub.add_parser("render-3d", help="Render procedural Cycles 3D Titanium iPhone hardware poses via headless Blender")
    p_r3d.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_r3d.add_argument("--root")
    p_r3d.add_argument("--locale", required=True)
    p_r3d.add_argument("--finish", choices=["silver-titanium", "black-titanium", "warm-titanium"], default="silver-titanium")
    p_r3d.add_argument("--samples", type=int, default=20)
    p_r3d.add_argument("--out-dir", default="review/blender-3d-renders")
    p_r3d.add_argument("--blender-bin")

    p_sh = sub.add_parser("sheets", help="Generate review contact sheets and offline HTML gallery")
    p_sh.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_sh.add_argument("--root")
    p_sh.add_argument("--device-family", choices=["iphone", "ipad"])

    p_val = sub.add_parser("validate", help="Run 12 fail-closed deterministic checks")
    p_val.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_val.add_argument("--root")
    p_val.add_argument("--release", action="store_true")
    p_val.add_argument("--no-apple-size-check", action="store_true")

    p_app = sub.add_parser("approve", help="Seal SHA-256 visual QA approval after inspecting contact sheets")
    p_app.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_app.add_argument("--root")
    p_app.add_argument("--reviewer", required=True)
    p_app.add_argument("--sheets", required=True, help="Comma-separated inspected contact sheet paths")
    p_app.add_argument("--notes", default="")

    p_orch = sub.add_parser("orchestrate", help="Run the bounded deterministic screenshot pipeline orchestrator")
    p_orch.add_argument("--config", default="fastlane/screenshot-copy.json")
    p_orch.add_argument("--root")
    p_orch.add_argument("--design", choices=["classic", "editorial", "blender-3d"], default="classic")
    p_orch.add_argument("--families")
    p_orch.add_argument("--locales")
    p_orch.add_argument("--skip-capture", action="store_true")
    p_orch.add_argument("--skip-build", action="store_true")
    p_orch.add_argument("--dry-run", action="store_true")
    p_orch.add_argument("--release", action="store_true")
    p_orch.add_argument("--max-steps", type=int, default=16)
    p_orch.add_argument("--max-retries", type=int, default=1)
    p_orch.add_argument("--timeout", type=int, default=1800)

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )

    if args.command == "init":
        doc = json.loads(json.dumps(STARTER_CONFIG))
        doc["app_name"] = args.app_name
        doc["bundle_id"] = args.bundle_id
        doc["theme"]["brand_label"] = args.app_name
        doc["adapter"]["kind"] = args.adapter
        out = Path(args.out)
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
                    "status": "passed",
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
        return 0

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
        return 0 if rep.get("status") == "passed" else 1

    if args.command == "backgrounds":
        rep = process_backgrounds(root, config)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    if args.command == "render-3d":
        out_dir = Path(args.out_dir)
        out_dir = out_dir if out_dir.is_absolute() else (root / out_dir)
        raw_dir = root / config.raw_dir / args.locale / "raw/iphone"
        default_angles = [[-4, -14, -9], [-4, -12, -6], [-4, 14, 9], [-4, 12, 6]]
        jobs = []
        for idx, page in enumerate(config.pages):
            rp = raw_dir / f"{page.slug}-raw.png"
            jobs.append(
                {
                    "id": f"{args.locale}-{idx:02d}-{page.slug}",
                    "finish": args.finish,
                    "xyz": default_angles[idx % len(default_angles)],
                    "raw_path": str(rp.resolve()),
                    "out_path": str((out_dir / args.locale / f"{idx:02d}-{page.slug}.png").resolve()),
                }
            )
        res = render_3d_device_batch(
            jobs,
            out_dir / args.locale / "final-poses.json",
            samples=args.samples,
            blender_bin=args.blender_bin,
        )
        print(json.dumps({"status": "passed", "renders": len(res.get("records", []))}, ensure_ascii=False))
        return 0

    if args.command == "compose":
        pose_dir = Path(args.pose_dir) if args.pose_dir else None
        m = compose_family(
            root,
            config,
            args.device_family,
            design=args.design,
            preset=args.preset,
            locales=_parse_list(args.locales),
            pose_manifest_dir=pose_dir,
        )
        print(json.dumps({"status": "passed", "family": args.device_family, "design": m["design"], "cards": len(m["cards"])}, ensure_ascii=False))
        return 0

    if args.command == "sheets":
        rep = generate_review_sheets(root, config, device_family=args.device_family)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0

    if args.command == "validate":
        rep = validate_pack(
            root,
            config,
            release=args.release,
            check_apple_sizes=not args.no_apple_size_check,
        )
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["passed"] else 1

    if args.command == "approve":
        sheets = _parse_list(args.sheets) or []
        seal = seal_visual_approval(root, config, reviewer=args.reviewer, inspected_sheets=sheets, notes=args.notes)
        print(json.dumps(seal, ensure_ascii=False, indent=2))
        return 0

    if args.command == "orchestrate":
        orch = ScreenshotOrchestrator(
            root,
            config,
            design=args.design,
            families=_parse_list(args.families),
            locales=_parse_list(args.locales),
            skip_capture=args.skip_capture,
            skip_build=args.skip_build,
            dry_run=args.dry_run,
            release=args.release,
            max_steps=args.max_steps,
            max_retries=args.max_retries,
            timeout=args.timeout,
        )
        state = orch.run()
        print(json.dumps(state.to_dict(), ensure_ascii=False, indent=2))
        return 0 if state.status == "passed" else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
