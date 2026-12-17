"""12-gate fail-closed deterministic validator and SHA-256 visual QA seal manager."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageStat

from .adapters import compute_source_hashes
from .runtime_guard import capture_evidence, utc_now
from .schema import APPLE_ACCEPTED_SIZES, ProjectConfig, resolve_locale_spec, sha256_file
from .sheets import SHEET_INDEX_NAME

GATES: dict[int, str] = {
    1: "coverage",
    2: "apple_spec",
    3: "blank_card",
    4: "duplicate_screen",
    5: "copy_match",
    6: "provenance",
    7: "source_drift",
    8: "app_receipt",
    9: "simulator_cleanup",
    10: "layout",
    11: "spread_slice",
    12: "release_seal",
}

UPLOADABLE_SUFFIXES = {".png", ".jpg", ".jpeg"}


class _GateLog:
    """Collects issues per gate and remembers which gates had evidence to check."""

    def __init__(self) -> None:
        self.issues: list[str] = []
        self.failed: set[int] = set()
        self.skipped: dict[int, str] = {}

    def fail(self, gate: int, message: str) -> None:
        self.issues.append(message)
        self.failed.add(gate)

    def skip(self, reason: str, *gates: int) -> None:
        """Record that a gate had nothing, or not everything, to look at. It can still fail, but never pass."""
        for gate in gates:
            self.skipped.setdefault(gate, reason)

    def summary(self) -> list[dict[str, Any]]:
        rows = []
        for gate, name in GATES.items():
            row: dict[str, Any] = {"gate": gate, "name": name}
            if gate in self.failed:
                row["status"] = "failed"
            elif gate in self.skipped:
                row.update(status="not_checked", reason=self.skipped[gate])
            else:
                row["status"] = "passed"
            rows.append(row)
        return rows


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


def _require(condition: Any, message: str) -> None:
    if not condition:
        raise ValueError(message)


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
        _require([card["title"], card["subtitle"]] == list(config.copy[card["locale"]][card["slug"]]), "copy differs")
        _require(not card.get("ui_pixels_repainted"), "UI pixels repainted")
        _require(card.get("font", {}).get("path") is not None, "font provenance missing")
        _require(card["master_crop"] == [slot * w, 0, (slot + 1) * w, h], "wrong master/card crop")

        sp_path = root / card["spread_manifest"]
        _require(sha256_file(sp_path) == card["spread_sha256"], "spread manifest hash changed")
        sm = json.loads(sp_path.read_text(encoding="utf-8"))
        _require(sm["locale"] == card["locale"] and sm["pair"] == index // 2 + 1, "wrong spread locale/pair")
        _require(sm.get("draft_render") is False, "draft render used")

        master_path = root / sm["master"]
        _require(sha256_file(master_path) == sm["master_sha256"], "master image hash changed")
        master_im = Image.open(master_path).convert("RGB")
        _require(master_im.size == (w * 2, h), "invalid master dimensions")
        card_im = Image.open(root / card["path"]).convert("RGB")
        _require(
            ImageChops.difference(master_im.crop(tuple(card["master_crop"])), card_im).getbbox() is None,
            "card is not an exact slice of master",
        )

        t = sm["copy_layout"][slot]
        b = t["bbox"]
        _require(card["text_bbox"] == [b[0] - slot * w, b[1], b[2] - slot * w, b[3]], "text geometry differs")
        x0, y0, x1, y1 = card["text_bbox"]
        _require(0 <= x0 < x1 <= w and 0 <= y0 < y1 < h, "text out of bounds")

        pose_path = root / sm["source_of_pose"]
        _require(sha256_file(pose_path) == sm["pose_sha256"], "pose manifest hash changed")
        poses = json.loads(pose_path.read_text(encoding="utf-8"))["records"]
        _require(len({r["camera_lens"] for r in poses}) == 1, "camera lens changed across poses")
        _require(sm.get("occluded_first_device_fraction", 0.0) <= 0.03, "3D devices collide across seam")

        for slot_i, p in enumerate(sm["placements"]):
            slug = config.pages[index // 2 * 2 + slot_i].slug
            if captures:
                _require(p["raw_sha256"] == captures[(card["locale"], slug)]["sha256"], "wrong localized raw screen")
            _require(sha256_file(root / p["raw_path"]) == p["raw_sha256"], "raw screen hash changed")
            _require(sha256_file(root / p["asset"]) == p["asset_sha256"], "3D device render hash changed")
            s = p["scale"]
            x, y = p["xy"]
            _require(s > 0 and math.isfinite(s), "invalid scale")
            _require(y > max(item["bbox"][3] for item in sm["copy_layout"]) + 24, "3D device overlaps copy")
            _require(all(math.isfinite(v) for pt in p["quad"] for v in pt), "non-finite screen quad")

        for co in sm.get("callouts", []):
            if co["card"] != slot:
                continue
            _require(not co.get("ui_pixels_repainted"), "callout repainted")
            bx0, by0, bx1, by1 = co["box"]
            _require(slot * w <= bx0 < bx1 <= (slot + 1) * w and 0 <= by0 < by1 <= h, "callout out of card bounds")
            _require(by0 > t["bbox"][3] + 24, "callout overlaps copy")
    except (KeyError, ValueError, StopIteration, OSError, TypeError) as exc:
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
    families: list[str] | None = None,
    locales: list[str] | None = None,
) -> dict[str, Any]:
    """Run the 12 deterministic fail-closed gates on the composed screenshot pack.

    The report lists every gate as passed, failed, or not_checked with the reason, so a missing input never
    reads as a pass. `families` and `locales` narrow a working check; `--release` always needs the full pack.
    """
    raw_root = raw_dir or (root / config.raw_dir)
    out_root = combined_dir or (root / config.combined_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    scope_families, scope_locales = config.select_scope(families, locales)
    partial = len(scope_families) < len(config.targets) or len(scope_locales) < len(config.release_locales)

    expected = {(loc, fam, p.slug) for loc in scope_locales for fam in scope_families for p in config.pages}
    log = _GateLog()
    warnings: list[str] = []
    seen: set[tuple[str, str, str]] = set()
    composition_hashes: dict[str, str] = {}
    final_hashes: dict[str, str] = {}
    current_sources = compute_source_hashes(root, config.adapter.watch_paths) if config.adapter.watch_paths else {}
    has_receipts = False
    has_spreads = False

    if release and partial:
        log.fail(1, "--release validates the full pack; drop the family/locale filter")
    if not release:
        log.skip("checked with --release", 9, 12)
    if not config.adapter.watch_paths:
        log.skip("adapter.watch_paths is empty", 7)
    if not check_apple_sizes:
        log.skip("turned off with --no-apple-size-check", 2)

    for family in scope_families:
        target_size = config.targets[family]
        if check_apple_sizes and target_size not in APPLE_ACCEPTED_SIZES.get(family, set()):
            log.fail(2, f"Target size {target_size} is not in Apple accepted specs for {family}")

        manifest_path = out_root / f"{config.manifest_prefix}_manifest_{family}.json"
        if not manifest_path.is_file():
            log.fail(6, f"Missing composition manifest: {manifest_path}")
            log.skip(f"no composed cards for {family}", 2, 3, 4, 5, 7, 8, 9, 10, 11)
            continue
        composition_hashes[family] = sha256_file(manifest_path)
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        if manifest.get("copy_sha256") != config.copy_sha256():
            log.fail(5, f"Copy JSON changed after composition: {family}")

        raw_manifest_path = raw_root / f"{config.manifest_prefix}_raw_capture_manifest_{family}.json"
        captures: dict[tuple[str, str], dict[str, Any]] = {}
        if raw_manifest_path.is_file():
            if manifest.get("raw_manifest_sha256") and manifest["raw_manifest_sha256"] != sha256_file(raw_manifest_path):
                log.fail(6, f"Raw capture manifest provenance changed: {family}")
            raw_doc = json.loads(raw_manifest_path.read_text(encoding="utf-8"))
            captures = {(c["locale"], c["slug"]): c for c in raw_doc.get("captures", [])}

            if release:
                if capture_evidence(raw_doc) == "unusable":
                    log.fail(12, f"Clean runtime evidence missing or crash recorded: {family}")
                if not raw_doc.get("cleanup", {}).get("deleted_owned_device"):
                    log.fail(9, f"Owned simulator deletion proof missing: {family}")

            if capture_evidence(raw_doc) == "known_system_faults":
                names = sorted({str(c["process"]) for c in raw_doc["runtime_crashes"] if c.get("invalidates_capture", True)})
                warnings.append(f"Captured while known iOS simulator services crashed ({family}): {', '.join(names)}")

            build_sources = (raw_doc.get("build") or {}).get("source_sha256") or {}
            if current_sources and build_sources:
                if set(build_sources) != set(current_sources):
                    log.fail(7, f"Native source file set changed after capture: {family}")
                for rel_p, digest in build_sources.items():
                    if current_sources.get(rel_p) != digest:
                        log.fail(7, f"Native source changed after capture: {rel_p}")
            elif config.adapter.watch_paths:
                log.fail(7, f"No source hashes to compare although adapter.watch_paths is set: {family}")

            for locale in scope_locales:
                loc_caps = [c for c in raw_doc.get("captures", []) if c["locale"] == locale]
                if len({c["sha256"] for c in loc_caps}) != len(config.pages):
                    log.fail(4, f"Repeated or missing distinct native screen in {locale}/{family}")

            for cap in raw_doc.get("captures", []):
                receipt = cap.get("app_receipt")
                name = f"{cap['locale']}/{cap['slug']}"
                if receipt is None:
                    if config.simulator.receipt_filename:
                        log.fail(8, f"App receipt missing although simulator.receipt_filename is set: {name}")
                    continue
                has_receipts = True
                prefs = receipt.get("preferredLocalizations") or []
                if prefs and resolve_locale_spec(cap["locale"]).apple_language not in prefs:
                    log.fail(8, f"Native bundle localization mismatch for {name}")
                if receipt.get("locale") != cap["locale"] or receipt.get("page") != cap["route"] or not receipt.get("ready"):
                    log.fail(8, f"App receipt route/locale/ready mismatch for {name}")
                if any(q.get("outcome") != "fixture" or q.get("method") != "GET" for q in receipt.get("requests", [])):
                    log.fail(8, f"Disallowed external network request recorded in {name}")
        elif release:
            log.fail(6, f"Missing raw capture manifest for --release gate: {raw_manifest_path}")
            log.skip(f"no raw capture manifest for {family}", 7, 8, 9)
        else:
            log.skip(f"no raw capture manifest for {family}, so cards are not tied to a simulator run", 6, 7, 8)

        if not any(card["locale"] in scope_locales for card in manifest.get("cards", [])):
            log.skip(f"no composed cards for {family}", 2, 3, 4, 5, 10, 11)

        raw_shas_by_locale: dict[str, list[str]] = {}
        for card in manifest.get("cards", []):
            if card["locale"] not in scope_locales and partial:
                continue
            key = (card["locale"], family, card["slug"])
            if key in seen:
                log.fail(1, f"Duplicate card entry: {key}")
            seen.add(key)
            if key not in expected:
                continue  # the coverage gate reports it; the config no longer has copy to compare

            card_path = Path(card["path"])
            card_path = card_path if card_path.is_absolute() else (root / card_path)
            raw_path = Path(card["raw_path"])
            raw_path = raw_path if raw_path.is_absolute() else (root / raw_path)

            if not raw_path.is_file():
                log.fail(6, f"Missing raw source image: {raw_path}")
                log.skip(f"raw image missing: {raw_path.name}", 2, 3, 4, 5, 10, 11)
                continue
            actual_raw_sha = sha256_file(raw_path)
            if actual_raw_sha != card["raw_sha256"]:
                log.fail(6, f"Raw image SHA-256 drifted after composition: {raw_path}")
            raw_shas_by_locale.setdefault(card["locale"], []).append(actual_raw_sha)
            if not card_path.is_file():
                log.fail(1, f"Missing final card image: {card_path}")
                log.skip(f"card image missing: {card['locale']}/{card_path.name}", 2, 3, 5, 10, 11)
                continue

            with Image.open(card_path) as im:
                if im.size != target_size:
                    log.fail(2, f"Dimension mismatch {card_path}: got {im.size}, expected {target_size}")
                if im.mode != "RGB":
                    log.fail(2, f"Color mode mismatch {card_path}: got {im.mode}, expected RGB")
                stat = ImageStat.Stat(im.convert("L"))
                if stat.extrema[0][0] == stat.extrema[0][1]:
                    log.fail(3, f"Blank/solid card detected: {card_path}")

            rel_card = str(card_path.relative_to(root)) if card_path.is_relative_to(root) else str(card_path)
            final_hashes[rel_card] = sha256_file(card_path)
            if final_hashes[rel_card] != card["sha256"]:
                log.fail(6, f"Final image SHA-256 drifted after composition: {card_path}")
            if captures and captures.get((card["locale"], card["slug"]), {}).get("sha256") != card["raw_sha256"]:
                log.fail(6, f"Raw-to-composition SHA-256 linkage mismatch: {card['locale']}/{card['slug']}")
            if card.get("device_engine") == "pillow-flat":
                warnings.append(f"Flat 2D stand-in used instead of a 3D render: {rel_card}")

            if card.get("design") == "p2-device-v3":
                has_spreads = True
                # The 3D proof covers copy and layout too, so those gates pass only when it does.
                for issue in _validate_3d_card(card, captures, config, root):
                    log.fail(11, issue)
                    log.skip("the 3D proof failed, see spread_slice", 5, 10)
                continue

            if card.get("ui_pixels_repainted"):
                log.fail(10, f"Interior app UI pixels repainted: {card_path}")
            if [card["title"], card["subtitle"]] != list(config.copy[card["locale"]][card["slug"]]):
                log.fail(5, f"Card copy mismatch: {card_path}")
            if card.get("cross_seam_spread"):
                if card.get("device_overlap_pixels", 0) > 0:
                    log.fail(10, f"Multi-card device-on-device collision: {card_path}")
                if card.get("text_overlap_pixels", 0) > 0:
                    log.fail(10, f"Copy overlaps device or callout: {card_path}")
                if card.get("callout_seam_straddle", False):
                    log.fail(10, f"Callout sliced across card seam: {card_path}")
            else:
                if card["text_bbox"][3] + 24 >= card["device_bbox"][1]:
                    log.fail(10, f"Copy overlaps device frame: {card_path}")
                if card["device_bbox"][3] > target_size[1]:
                    log.fail(10, f"Device frame clipped below canvas: {card_path}")
            nw, nh = card["native_size"]
            crop = card["crop"]
            if len(crop) != 4 or not (0 <= crop[0] < crop[2] <= nw and 0 <= crop[1] < crop[3] <= nh):
                log.fail(10, f"Invalid native viewport crop: {card_path}")

        for loc, shas in raw_shas_by_locale.items():
            if len(set(shas)) != len(shas):
                log.fail(4, f"Duplicate raw screen pixels across pages in {loc}/{family} ({len(set(shas))}/{len(shas)} distinct)")

    if not has_receipts:
        log.skip("the app writes no receipt (simulator.receipt_filename is not set)", 8)
    if not has_spreads:
        log.skip("only applies to --design blender-3d", 11)

    if seen != expected:
        log.fail(1, f"Coverage mismatch (missing/excess): {sorted(expected ^ seen)}")

    wanted = {f"{loc}/{fam}-{slug}.png" for loc, fam, slug in expected}
    found = {str(p.relative_to(out_root)) for p in out_root.rglob("*") if p.suffix.lower() in UPLOADABLE_SUFFIXES}
    if partial:
        prefixes = tuple(f"{loc}/{fam}-" for loc in scope_locales for fam in scope_families)
        found = {name for name in found if name.startswith(prefixes)}
    if found - wanted:
        log.fail(1, f"Unexpected images in upload folders: {sorted(found - wanted)}")

    qa_path = out_root / "_visual-qa.json"
    qa = json.loads(qa_path.read_text(encoding="utf-8")) if qa_path.is_file() else {}
    if release:
        if not visual_approval_matches(qa, composition_hashes, final_hashes):
            log.fail(12, "Visual QA approval hashes do not match final artifacts")
        if qa.get("status") != "release_ready":
            log.fail(12, "Visual QA status is not 'release_ready'")
        if not qa.get("sheet_hashes"):
            log.fail(12, "Visual QA seal does not name the contact sheets it was based on; run `approve` again")
        if qa.get("known_issues") or qa.get("runtime_crashes"):
            log.fail(12, "Unresolved visual or runtime issues block --release")

    report = {
        "passed": not log.issues,
        "release_mode": release,
        "candidate_status": qa.get("status", "visual_qa_pending"),
        "images": len(seen),
        "expected_images": len(expected),
        "locales": scope_locales,
        "targets": {k: list(config.targets[k]) for k in scope_families},
        "partial_scope": partial,
        "gates": log.summary(),
        "issues": log.issues,
        "warnings": warnings,
        "upload_performed": False,
        "checked_at": utc_now(),
    }
    report_file = out_root / ("_release-validation.json" if release else "_validation.json")
    report_file.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def _check_inspected_sheets(
    root: Path, config: ProjectConfig, sheets: list[str], review_root: Path, out_root: Path
) -> dict[str, str]:
    """Return `{sheet name: sha256}` once every sheet exists, is current, and together they cover the pack."""
    index_path = review_root / SHEET_INDEX_NAME
    if not index_path.is_file():
        raise FileNotFoundError(f"No contact sheet index at {index_path}. Run `sheets` first.")
    index = json.loads(index_path.read_text(encoding="utf-8"))
    hashes: dict[str, str] = {}
    covered: set[tuple[str, str]] = set()
    pages = {page.slug for page in config.pages}
    for given in sheets:
        path = Path(given)
        path = path if path.is_absolute() else root / path
        if not path.is_file():
            raise FileNotFoundError(f"Contact sheet does not exist: {given}")
        entry = index.get(path.name)
        if entry is None or sha256_file(path) != entry["sha256"]:
            raise ValueError(f"Not a contact sheet written by `sheets`: {given}")
        if set(entry["cards"]) != pages:
            changed = ", ".join(sorted(set(entry["cards"]) ^ pages))
            raise ValueError(f"{given} does not show the current pages ({changed}). Run `sheets` and inspect it again.")
        for slug, digest in entry["cards"].items():
            card = out_root / entry["locale"] / f"{entry['family']}-{slug}.png"
            if not card.is_file() or sha256_file(card) != digest:
                raise ValueError(f"{given} shows an older version of {card.name}. Run `sheets` and inspect it again.")
        hashes[path.name] = entry["sha256"]
        covered.add((entry["locale"], entry["family"]))
    needed = {(loc, fam) for loc in config.release_locales for fam in config.targets}
    if needed - covered:
        missing = ", ".join(f"{loc}-{fam}.jpg" for loc, fam in sorted(needed - covered))
        raise ValueError(f"Every contact sheet must be inspected before approval. Not listed: {missing}")
    return hashes


def seal_visual_approval(
    root: Path,
    config: ProjectConfig,
    *,
    reviewer: str,
    inspected_sheets: list[str],
    notes: str = "",
    combined_dir: Path | None = None,
    review_dir: Path | None = None,
) -> dict[str, Any]:
    """Record human/agent visual inspection and seal current composition & final card SHA-256 hashes.

    Refuses to seal a pack that fails `validate`, or sheets that are missing, stale, or leave a locale unseen.
    """
    if not inspected_sheets:
        raise ValueError("At least one inspected contact sheet path is required to seal visual approval")
    out_root = combined_dir or (root / config.combined_dir)
    sheet_hashes = _check_inspected_sheets(
        root, config, inspected_sheets, review_dir or (root / config.review_dir), out_root
    )
    check = validate_pack(root, config, combined_dir=out_root)
    if not check["passed"]:
        raise ValueError(f"Cannot approve a pack that fails validation: {check['issues'][:3]}")

    composition_hashes: dict[str, str] = {}
    final_hashes: dict[str, str] = {}
    for family in config.targets:
        mpath = out_root / f"{config.manifest_prefix}_manifest_{family}.json"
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
        "sheet_hashes": sheet_hashes,
        "notes": notes,
        "known_issues": [],
        "runtime_crashes": [],
        "composition_hashes": composition_hashes,
        "final_hashes": final_hashes,
    }
    qa_path = out_root / "_visual-qa.json"
    qa_path.write_text(json.dumps(seal, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return seal
