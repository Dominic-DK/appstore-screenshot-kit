# DESIGN: Deterministic App Store Screenshot Harness

## 1. Design Principles

1. **Single Source of Truth**: Every locale, page slug, route, target dimension, and localized copy pair lives exclusively in `fastlane/screenshot-copy.json` (v1 legacy and v2 universal schemas both supported). Agent prompts and scripts never hardcode locale counts or page lists.
2. **Fail-Closed Provenance Chain**: Every stage hashes its inputs and outputs (`source_sha256` -> `executable_sha256` -> `raw_sha256` -> `copy_sha256` -> `card sha256` -> `_visual-qa.json` seal). Modifying even a single pixel after visual review invalidates `--release`.
3. **Zero Side Effects on Host Simulators**: Each capture creates an ephemeral simulator UUID using dynamically resolved iOS `SimRuntime` and deletes only its own UUID inside `finally`. Host-wide `fcntl` locks serialize captures to prevent CoreSimulator / PosterBoard thrashing.
4. **Unpainted Native UI Guarantee**: The compositor never paints over or fakes internal app UI (`ui_pixels_repainted: false`). Marketing copy, brand headers, bezels, shadows, and 3D spreads surround genuine simulator pixels.
5. **Separated Review Artifacts**: Contact sheets and HTML galleries are written outside `fastlane/screenshots-combined` so Fastlane upload directories contain only verified RGB PNGs and provenance manifests.

## 2. Module Responsibilities

- `schema.py`: Dataclasses, 39-locale App Store Connect catalog, Apple dimension specs, backwards-compatible v1/v2 loader.
- `adapters.py`: Pluggable builders (`xcode`, `xcodegen`, `swiftpm`, `flutter`, `react-native`, `prebuilt`), source hashing, disk headroom guard, intermediate cleanup.
- `simulator.py`: Dynamic `simctl` runtime/device resolver, `fcntl` host lock, owned ephemeral simulator capture lifecycle.
- `runtime_guard.py`: Sanitized `.ips` crash coalition monitor with partial-file retry and opt-in known-system-fault allowlist.
- `backgrounds.py`: Portrait `2:3` cover-crop processor, top-zone luminance contrast booster, vertical RGB gradient fallback.
- `compositor.py`: Three deterministic layout engines (`classic`, `editorial`, `blender-3d`) with font provenance and automatic visual-QA invalidation on recomposition.
- `sheets.py`: Per-locale/per-family review contact sheets and offline HTML gallery.
- `validator.py`: Twelve fail-closed gates plus `seal_visual_approval` for `--release`.
- `screenshot_orchestrator.py`: Bounded stage-machine orchestrator with `max_steps`, `max_retries`, `timeout`, `fcntl` workspace lock, structured logging, and JSONL ledger.
