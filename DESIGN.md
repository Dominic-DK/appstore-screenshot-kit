# DESIGN: Deterministic App Store Screenshot Harness

## 1. Design Principles

1. **Single Source of Truth**: Every locale, page slug, route, target dimension, and localized copy pair lives exclusively in `fastlane/screenshot-copy.json` (v1 and v2 schemas both load). Agent prompts and scripts never hardcode locale counts or page lists.
2. **Fail-Closed Provenance Chain**: Every stage hashes its inputs and outputs (`source_sha256` -> `executable_sha256` -> `raw_sha256` -> `device_render_sha256` -> card `sha256` -> contact sheet index -> `_visual-qa.json` seal). Modifying even a single pixel after visual review invalidates `--release`.
3. **Zero Side Effects on Host Simulators**: Each capture creates an ephemeral simulator UUID using dynamically resolved iOS `SimRuntime` and deletes only its own UUID inside `finally`. Host-wide `fcntl` locks serialize captures to prevent CoreSimulator / PosterBoard thrashing.
4. **Unpainted Native UI Guarantee**: The compositor never paints over or fakes internal app UI (`ui_pixels_repainted: false`). Marketing copy, brand headers, bezels, shadows, and 3D spreads surround genuine simulator pixels.
5. **No Invented Copy**: A card shows only text from the config. Presets ship no default badges, and a character no installed font can draw stops the run instead of printing a box.
6. **Unchecked Is Not Passed**: The validator reports every gate as `passed`, `failed`, or `not_checked` with a reason. Skipped orchestrator stages are logged with `gate_passed: null`.
7. **Separated Review Artifacts**: Contact sheets and HTML galleries are written outside `fastlane/screenshots-combined` so Fastlane upload directories contain only verified RGB PNGs and provenance manifests.

## 2. Module Responsibilities

- `schema.py`: Dataclasses, 39-locale App Store Connect catalog, Apple dimension specs, backwards-compatible v1/v2 loader.
- `adapters.py`: Pluggable builders (`xcode`, `xcodegen`, `swiftpm`, `flutter`, `react-native`, `prebuilt`), ad-hoc signed so App Groups keep working, build input checks, source hashing, disk headroom guard, intermediate cleanup.
- `simulator.py`: Dynamic `simctl` runtime/device resolver, `fcntl` host lock, owned ephemeral simulator capture lifecycle, offline fixtures, and waiting for the app's ready receipt.
- `runtime_guard.py`: Sanitized `.ips` crash coalition monitor with partial-file retry. Known simulator faults match on exact symbols and need `--observe-known-system-crashes`. `capture_evidence` is the one place that decides whether a capture is usable.
- `backgrounds.py`: Portrait `2:3` cover-crop processor, top-zone luminance contrast booster, vertical RGB gradient fallback.
- `fonts.py`: Per-locale font choice by glyph coverage, line breaking rules, and right-to-left alignment.
- `blender_rig.py`: Headless Blender iPhone renderer. Writes one pose manifest per locale and refuses renders whose capture has changed.
- `presets.py`: Five multi-card iPhone spreads. `PRESET_RENDER_SPECS` holds the poses and finish shared by `render-3d` and the showcase.
- `compositor.py`: Layout engines (`classic`, `editorial`, `blender-3d`), the preset entry point, and automatic visual-QA invalidation on recomposition.
- `sheets.py`: Per-locale/per-family review contact sheets, offline HTML gallery, and `_sheets.json`, which records the card hashes each sheet shows.
- `validator.py`: Twelve fail-closed gates plus `seal_visual_approval`, which needs every current sheet before it writes the release seal.
- `screenshot_orchestrator.py`: Bounded stage-machine orchestrator with `max_steps`, `max_retries`, `timeout`, `fcntl` workspace lock, structured logging, and JSONL ledger. Only `capture` and `render_3d` are retried, and a simulator crash never is.
- `kit.py` (repo root): Runs the CLI from any app folder without installing the package.
