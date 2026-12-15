# Visual Reference Study — Dynamic App Store Screenshot Archetypes

This document distills structural composition rules observed from inspecting 18 Pinterest iOS App Store screenshot design pins (`kr.pinterest.com`) and 4 Apple Design Award / App Store Editor's Choice storefront sequences (`Structured`, `Flighty`, `Gentler Streak`, `Opal`).

> No competitor artwork, mascots, awards, or UI screenshots are bundled in this repository. Only structural composition principles — multi-card seam geometry, 3D hardware depth, typographic rhythm, and Z-layering — are implemented in `screenshot_kit`.

---

## Why Static Single-Card Templates Fail

Placing one upright 2D phone dead-center inside every card with identical top-left header text produces a flat, repetitive storefront shelf. High-craft App Store sequences break that monotony with five deliberate spatial mechanics:

| Mechanic | Observed Reference Pattern | Implementation in `appstore-screenshot-kit` |
| --- | --- | --- |
| **1. Real 3D Hardware Depth (`Y + Z` Euler)** | Angled Titanium/Aluminum chassis showing physical side thickness, machined buttons, glass rim reflection, and Dynamic Island (`Askew P2`, `Structured`, `Flighty`) | `screenshot_kit/blender_rig.py` (procedural Blender Cycles 3D iPhone 17 Pro rig in Silver & Space Black Titanium with studio softboxes & emissive 1:1 UV display) |
| **2. Cross-Seam Diptychs (`2W x H` Master)** | Two adjacent cards composed on one wide canvas where an oversized tilted 3D phone physically crosses the Card 1 to Card 2 gutter, then sliced into pixel-exact `1320 x 2868` upload cards | `3d-diptych` and `fintech-duet` presets compose on `2640 x 2868` masters before exact slicing |
| **3. Top / Bottom Alternating S-Curve** | Card 1 places headline at TOP with phone surging from bottom; Card 2 drops phone from TOP edge with headline anchored at BOTTOM, creating kinetic reading flow | `kinetic-scurve` (`4W x H` continuous track ribbon) and `fintech-duet` |
| **4. Dual Top-Down + Bottom-Up Split Crop** | Zoomed-in top Dynamic Island / Live Activity hardware drops from top edge, crisp value copy sits in the center, and a second hardware viewport rises from bottom edge (`Flighty` Card 4) | Card 4 of `kinetic-scurve` and `cinema-flightdeck` |
| **5. Floating Pop-Out UI & Sticker Highlights** | Traceable magnified native UI crops, floating widgets, and tilted colored highlight pills break outside the device bezel with layered contact + ambient drop shadows (`Gentler Streak`, Pinterest Bento pins) | `bento-popout`, `3d-diptych`, `fintech-duet`, and `cinema-flightdeck` |

---

## Five Built-In Dynamic Multi-Card Presets

1. **`3d-diptych`** — Two `2W x H` cross-seam Blender Silver Titanium spreads (Warm Gallery Stone pair + Deep Espresso contrast pair) with mixed-weight dual-color display typography and floating native quote/export callout tiles.
2. **`kinetic-scurve`** — Continuous `4W x H` electric cobalt-to-obsidian speed-track panorama with alternating Top/Bottom 3D Black Titanium poses, tilted Volt-Lime highlight pills, floating pace/HR widgets, and a dual top/bottom split hero on Card 4.
3. **`cinema-flightdeck`** — Atmospheric midnight telemetry spreads with cyan-rim-lit 3D Black Titanium hero crossing Cards 1-2, an exploded 3D Bento stack on Card 3, and a dual top/bottom Live-Activity hardware split on Card 4.
4. **`bento-popout`** — Vibrant diagonal color-blocked `2+2` spreads with tilted coral/violet sticker pills in headlines, parallel non-colliding 3D Silver Titanium phones, and zoom-in-place Bento cards cleanly aligned over their own rows.
5. **`fintech-duet`** — Compact full-body counter-balanced 3D duet across a diagonal Indigo/Ice-Platinum Card 1-2 split (zero device overlap, bezel-only seam peek), transitioning to an emerald dark-mode parallel 3D pair on Cards 3-4.

---

## Multi-Card Anti-Collision Geometry Rules

All multi-card presets and `compose_blender_3d_spread` enforce four deterministic layout invariants (`SpreadLayoutGuard` and `validate_pack`):

1. **Zero Device-on-Device Overlap (`0 px`)**: Paired 3D phones use parallel Euler angles (`[0, -12, -8]` or `[0, 12, 8]`) with a clean studio gap, or pair an editorial telemetry deck with a single cross-seam hero. Opposing V-angles that collide across a seam fail closed.
2. **Bezel-Only Seam Bleed (`<= 145 px`)**: Only the outer metallic chassis corner may cross `x = k * W` to create visual continuity between adjacent App Store cards; interior UI text columns and status bars stay strictly inside their primary card so words are never sliced by the shelf gutter.
3. **Zoom-in-Place Callouts (Zero Double-Vision)**: Magnified native UI callouts sit horizontally (`0 deg`) directly over the projected vertical center of their own source row and strictly inside single-card horizontal margins (`[slot * W + 40, (slot + 1) * W - 40]`).
4. **Full Visible Viewport on Top-Entering Phones**: Top-anchored phones either show their full upper chassis (`y >= 0.03 * H`) or place dedicated Lock Screen Live Activity widgets in their visible lower half so no header is sliced mid-glyph and no blank tab bar dangles from the top edge.
