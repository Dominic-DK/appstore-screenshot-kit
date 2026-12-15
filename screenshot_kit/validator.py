"""12-gate fail-closed deterministic validator and SHA-256 visual QA seal manager."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from .adapters import compute_source_hashes
from .runtime_guard import is_known_system_crash, utc_now
from .schema import APPLE_ACCEPTED_SIZES, ProjectConfig, resolve_locale_spec, sha256_file


def visual_approval_matches(
    qa: dict[str, Any],
    composition_hashes: dict[str, str],
    final_hashes: dict[str, str],
) -> bool:
    return (
        bool(composition_hashes and final_hashes)
        and qa.get("composition_hashes") == composition_hashes
        and qa.get("final_hashes") == final_hashes
    )


def _validate_3d_card(
    card: dict[str, Any],
    captures: dict[tuple[str, str], dict[str, Any]],
    config: ProjectConfig,
    root: Path,
) -> list[str]:
    issues: list[str] = []
    try:
        w, h = config.targets[card["family"]]
        index = next(i for i, p in enumerate(config.pages) if p.slug == card["slug"])
        slot = index % 2
        assert [card["title"], card["subtitle"]] == list(config.copy[card["locale"]][card["slug"]]), "copy differs"
        assert not card.get("ui_pixels_repainted"), "UI pixels repainted"
        assert card.get("font", {}).get("path") is not None, "font provenance missing"
        assert card["master_crop"] == [slot * w, 0, (slot + 1) * w, h], "wrong master/card crop"

        sp_path = root / card["spread_manifest"]
        assert sha256_file(sp_path) == card["spread_sha256"], "spread manifest hash changed"
        sm = json.loads(sp_path.read_text(encoding="utf-8"))
        assert sm["locale"] == card["locale"] and sm["pair"] == index // 2 + 1, "wrong spread locale/pair"
        assert sm.get("draft_render") is False, "draft render used"

        master_path = root / sm["master"]
        assert sha256_file(master_path) == sm["master_sha256"], "master image hash changed"
        master_im = Image.open(master_path).convert("RGB")
        assert master_im.size == (w * 2, h), "invalid master dimensions"
        card_im = Image.open(root / card["path"]).convert("RGB")
        assert ImageChops.difference(master_im.crop(tuple(card["master_crop"])), card_im).getbbox() is None, (
            "card is not an exact slice of master"
        )

        t = sm["copy_layout"][slot]
        b = t["bbox"]
        assert card["text_bbox"] == [b[0] - slot * w, b[1], b[2] - slot * w, b[3]], "text geometry differs"
        x0, y0, x1, y1 = card["text_bbox"]
        assert 0 <= x0 < x1 <= w and 0 <= y0 < y1 < h, "text out of bounds"

        pose_path = root / sm["source_of_pose"]
        assert sha256_file(pose_path) == sm["pose_sha256"], "pose manifest hash changed"
        poses = json.loads(pose_path.read_text(encoding="utf-8"))["records"]
        assert len({r["camera_lens"] for r in poses}) == 1, "camera lens changed across poses"
        assert sm.get("occluded_first_device_fraction", 0.0) <= 0.03, "3D devices collide across seam"

        for slot_i, p in enumerate(sm["placements"]):
            slug = config.pages[index // 2 * 2 + slot_i].slug
            if captures:
                assert p["raw_sha256"] == captures[(card["locale"], slug)]["sha256"], "wrong localized raw screen"
            assert sha256_file(root / p["raw_path"]) == p["raw_sha256"], "raw screen hash changed"
            assert sha256_file(root / p["asset"]) == p["asset_sha256"], "3D device render hash changed"
            s = p["scale"]
            x, y = p["xy"]
            assert s > 0 and math.isfinite(s), "invalid scale"
            assert y > max(item["bbox"][3] for item in sm["copy_layout"]) + 24, "3D device overlaps copy"
            assert all(math.isfinite(v) for pt in p["quad"] for v in pt), "non-finite screen quad"

        for co in sm.get("callouts", []):
            if co["card"] != slot:
                continue
            assert not co.get("ui_pixels_repainted"), "callout repainted"
            bx0, by0, bx1, by1 = co["box"]
            assert slot * w <= bx0 < bx1 <= (slot + 1) * w and 0 <= by0 < by1 <= h, "callout out of card bounds"
            assert by0 > t["bbox"][3] + 24, "callout overlaps copy"
    except (AssertionError, KeyError, ValueError, StopIteration, OSError, TypeError) as exc:
        issues.append(f"3D proof invalid {card.get('path')}: {exc}")
    return issues


def validate_pack(
    root: Path,
    config: ProjectConfig,
    *,
    release: bool = False,
    raw_dir: Path | None = None,
    combined_dir: Path | None = None,
    check_apple_sizes: bool = True,
) -> dict[str, Any]:
    """Run all 12 deterministic fail-closed checks on the composed screenshot pack."""
    raw_root = raw_dir or (root / config.raw_dir)
    out_root = combined_dir or (root / config.combined_dir)
    issues: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    composition_hashes: dict[str, str] = {}
    final_hashes: dict[str, str] = {}
    current_sources = compute_source_hashes(root, config.adapter.watch_paths) if config.adapter.watch_paths else {}

    for family, target_size in config.targets.items():
        if check_apple_sizes and target_size not in APPLE_ACCEPTED_SIZES.get(family, set()):
            issues.append(f"Target size {target_size} is not in Apple accepted specs for {family}")

        manifest_path = out_root / f"{config.manifest_prefix}_manifest_{family}.json"
        if not manifest_path.is_file():
            issues.append(f"Missing composition manifest: {manifest_path}")
            continue
        composition_hashes[family] = sha256_file(manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        if manifest.get("copy_sha256") != config.copy_sha256():
            issues.append(f"Copy JSON changed after composition: {family}")

        raw_manifest_path = raw_root / f"{config.manifest_prefix}_raw_capture_manifest_{family}.json"
        captures: dict[tuple[str, str], dict[str, Any]] = {}
        if raw_manifest_path.is_file():
            if manifest.get("raw_manifest_sha256") and manifest["raw_manifest_sha256"] != sha256_file(raw_manifest_path):
                issues.append(f"Raw capture manifest provenance changed: {family}")
            raw_doc = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
            captures = {(c["locale"], c["slug"]): c for c in raw_doc.get("captures", [])}

            if release:
                clean = (
                    raw_doc.get("status") == "passed"
                    and raw_doc.get("runtime_status") == "no_capture_crash_observed_during_checks"
                    and not any(r.get("invalidates_capture", True) for r in raw_doc.get("runtime_crashes", []))
                )
                known_only = (
                    raw_doc.get("known_system_probe") is True
                    and raw_doc.get("capture_finished") is True
                    and not raw_doc.get("cleanup_errors")
                    and not raw_doc.get("runtime_pending_reports")
                    and not raw_doc.get("runtime_scan_errors")
                    and all(
                        is_known_system_crash(r)
                        for r in raw_doc.get("runtime_crashes", [])
                        if r.get("invalidates_capture", True)
                    )
                )
                if not (clean or known_only):
                    issues.append(f"Clean runtime evidence missing or crash recorded: {family}")
                if not raw_doc.get("cleanup", {}).get("deleted_owned_device"):
                    issues.append(f"Owned simulator deletion proof missing: {family}")

            build_sources = (raw_doc.get("build") or {}).get("source_sha256") or {}
            if current_sources and build_sources:
                if set(build_sources.keys()) != set(current_sources.keys()):
                    issues.append(f"Native source file set changed after capture: {family}")
                for rel_p, digest in build_sources.items():
                    if current_sources.get(rel_p) != digest:
                        issues.append(f"Native source changed after capture: {rel_p}")

            for locale in config.release_locales:
                loc_caps = [c for c in raw_doc.get("captures", []) if c["locale"] == locale]
                if len(set(c["sha256"] for c in loc_caps)) != len(config.pages):
                    issues.append(f"Repeated or missing distinct native screen in {locale}/{family}")

            for cap in raw_doc.get("captures", []):
                receipt = cap.get("app_receipt")
                if receipt is not None:
                    loc_spec = resolve_locale_spec(cap["locale"])
                    prefs = receipt.get("preferredLocalizations") or []
                    if prefs and loc_spec.apple_language not in prefs:
                        issues.append(f"Native bundle localization mismatch for {cap['locale']}/{cap['slug']}")
                    if receipt.get("locale") != cap["locale"] or receipt.get("page") != cap["route"] or not receipt.get("ready"):
                        issues.append(f"App receipt route/locale/ready mismatch for {cap['locale']}/{cap['slug']}")
                    if any(q.get("outcome") != "fixture" or q.get("method") != "GET" for q in receipt.get("requests", [])):
                        issues.append(f"Disallowed external network request recorded in {cap['locale']}/{cap['slug']}")
        elif release:
            issues.append(f"Missing raw capture manifest for --release gate: {raw_manifest_path}")

        raw_shas_by_locale: dict[str, set[str]] = {}
        for card in manifest.get("cards", []):
            key = (card["locale"], family, card["slug"])
            if key in seen:
                issues.append(f"Duplicate card entry: {key}")
            seen.add(key)

            card_path = Path(card["path"])
            card_path = card_path if card_path.is_absolute() else (root / card_path)
            raw_path = Path(card["raw_path"])
            raw_path = raw_path if raw_path.is_absolute() else (root / raw_path)

            if not card_path.is_file():
                issues.append(f"Missing final card image: {card_path}")
                continue
            if not raw_path.is_file():
                issues.append(f"Missing raw source image: {raw_path}")
                continue

            with Image.open(card_path) as im:
                if im.size != target_size:
                    issues.append(f"Dimension mismatch {card_path}: got {im.size}, expected {target_size}")
                if im.mode != "RGB":
                    issues.append(f"Color mode mismatch {card_path}: got {im.mode}, expected RGB")
                stat = ImageStat.Stat(im.convert("L"))
                if stat.extrema[0][0] == stat.extrema[0][1]:
                    issues.append(f"Blank/solid card detected: {card_path}")

            rel_card = str(card_path.relative_to(root)) if card_path.is_relative_to(root) else str(card_path)
            final_hashes[rel_card] = sha256_file(card_path)
            if final_hashes[rel_card] != card["sha256"]:
                issues.append(f"Final image SHA-256 drifted after composition: {card_path}")
            actual_raw_sha = sha256_file(raw_path)
            if actual_raw_sha != card["raw_sha256"]:
                issues.append(f"Raw image SHA-256 drifted after composition: {raw_path}")
            raw_shas_by_locale.setdefault(card["locale"], set()).add(actual_raw_sha)

            if captures and captures.get((card["locale"], card["slug"]), {}).get("sha256") != card["raw_sha256"]:
                issues.append(f"Raw-to-composition SHA-256 linkage mismatch: {card['locale']}/{card['slug']}")

            if card.get("design") == "p2-device-v3":
                issues.extend(_validate_3d_card(card, captures, config, root))
                continue

            if card.get("ui_pixels_repainted"):
                issues.append(f"Interior app UI pixels repainted: {card_path}")
            if [card["title"], card["subtitle"]] != list(config.copy[card["locale"]][card["slug"]]):
                issues.append(f"Card copy mismatch: {card_path}")
            if card.get("cross_seam_spread"):
                if card.get("device_overlap_pixels", 0) > 0:
                    issues.append(f"Multi-card device-on-device collision: {card_path}")
                if card.get("text_overlap_pixels", 0) > 0:
                    issues.append(f"Copy overlaps device or callout: {card_path}")
                if card.get("callout_seam_straddle", False):
                    issues.append(f"Callout sliced across card seam: {card_path}")
            else:
                if card["text_bbox"][3] + 24 >= card["device_bbox"][1]:
                    issues.append(f"Copy overlaps device frame: {card_path}")
                if card["device_bbox"][3] > target_size[1]:
                    issues.append(f"Device frame clipped below canvas: {card_path}")
            nw, nh = card["native_size"]
            crop = card["crop"]
            if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= nw and 0 <= crop[1] < crop[3] <= nh):
                issues.append(f"Invalid native viewport crop: {card_path}")

        for loc, shas in raw_shas_by_locale.items():
            if len(shas) != len(config.pages):
                issues.append(f"Duplicate raw screen pixels across pages in {loc}/{family} ({len(shas)}/{len(config.pages)} distinct)")

    expected = {(loc, fam, p.slug) for loc in config.release_locales for fam in config.targets for p in config.pages}
    if seen != expected:
        issues.append(f"Coverage mismatch (missing/excess): {sorted(expected ^ seen)}")

    pngs = list(out_root.glob("*/*.png"))
    if len(pngs) != len(expected):
        issues.append(f"Unexpected PNG count in upload folders: found {len(pngs)}, expected {len(expected)}")

    qa_path = out_root / "_visual-qa.json"
    qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.is_file() else {}
    if release:
        if not visual_approval_matches(qa, composition_hashes, final_hashes):
            issues.append("Visual QA approval hashes do not match final artifacts")
        if qa.get("status") != "release_ready":
            issues.append("Visual QA status is not 'release_ready'")
        if qa.get("known_issues") or qa.get("runtime_crashes"):
            issues.append("Unresolved visual or runtime issues block --release")

    report = {
        "passed": not issues,
        "release_mode": release,
        "candidate_status": qa.get("status", "visual_qa_pending"),
        "images": len(seen),
        "expected_images": len(expected),
        "locales": config.release_locales,
        "targets": {k: list(v) for k, v in config.targets.items()},
        "issues": issues,
        "upload_performed": False,
        "checked_at": utc_now(),
    }
    report_file = out_root / ("_release-validation.json" if release else "_validation.json")
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def seal_visual_approval(
    root: Path,
    config: ProjectConfig,
    *,
    reviewer: str,
    inspected_sheets: list[str],
    notes: str = "",
    combined_dir: Path | None = None,
) -> dict[str, Any]:
    """Record human/agent visual inspection and seal current composition & final card SHA-256 hashes."""
    if not inspected_sheets:
        raise ValueError("At least one inspected contact sheet path is required to seal visual approval")
    out_root = combined_dir or (root / config.combined_dir)
    composition_hashes: dict[str, str] = {}
    final_hashes: dict[str, str] = {}

    for family in config.targets:
        mpath = out_root / f"{config.manifest_prefix}_manifest_{family}.json"
        if not mpath.is_file():
            raise FileNotFoundError(f"Cannot approve without composition manifest: {mpath}")
        composition_hashes[family] = sha256_file(mpath)
        manifest = json.loads(mpath.read_text(encoding="utf-8"))
        for card in manifest.get("cards", []):
            p = Path(card["path"])
            p = p if p.is_absolute() else (root / p)
            rel = str(p.relative_to(root)) if p.is_relative_to(root) else str(p)
            final_hashes[rel] = sha256_file(p)

    seal = {
        "status": "release_ready",
        "reviewer": reviewer,
        "approved_at": utc_now(),
        "inspected_sheets": inspected_sheets,
        "notes": notes,
        "known_issues": [],
        "runtime_crashes": [],
        "composition_hashes": composition_hashes,
        "final_hashes": final_hashes,
    }
    qa_path = out_root / "_visual-qa.json"
    qa_path.write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return seal
