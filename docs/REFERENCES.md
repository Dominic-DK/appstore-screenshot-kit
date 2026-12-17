# Visual Reference Study — Dynamic App Store Screenshot Archetypes

This document distills structural composition rules observed from inspecting 18 Pinterest iOS App Store screenshot design pins (`kr.pinterest.com`) and 4 Apple Design Award / App Store Editor's Choice storefront sequences (`Structured`, `Flighty`, `Gentler Streak`, `Opal`).

> No competitor artwork, mascots, awards, or UI screenshots are bundled in this repository. Only structural composition principles — multi-card seam geometry, 3D hardware depth, typographic rhythm, and Z-layering — are implemented in `screenshot_kit`.

---

## Why Static Single-Card Templates Fail

Placing one upright 2D phone dead-center inside every card with identical top-left header text produces a flat, repetitive storefront shelf. High-craft App Store sequences break that monotony with five deliberate spatial mechanics:

| Mechanic | Observed Reference Pattern | Implementation in `appstore-screenshot-kit` |
| --- | --- | --- |
| **1. Real 3D Hardware Depth (`Y + Z` Euler)** | Angled Titanium/Aluminum chassis showing physical side thickness, machined buttons, glass rim reflection, and Dynamic Island (`Askew P2`, `Structured`, `Flighty`) | `screenshot_kit/blender_rig.py` (procedural Blender Cycles 3D iPhone 17 Pro rig in Silver & Space Black Titanium with studio softboxes & emissive 1:1 UV display) |
| **2. Cross-Seam Diptychs (`2W x H` Master)** | Two adjacent cards composed on one wide canvas where an oversized tilted 3D phone physically crosses the Card 1 to Card 2 gutter, then sliced into pixel-exact `1320 x 2868` upload cards | `3d-diptych`, `cinema-flightdeck`, `bento-popout`, and `fintech-duet` compose each pair of pages on a `2W x H` master (`2640 x 2868` on iPhone) before exact slicing |
| **3. Top / Bottom Alternating S-Curve** | Card 1 places headline at TOP with phone surging from bottom; Card 2 drops phone from TOP edge with headline anchored at BOTTOM, creating kinetic reading flow | `kinetic-scurve` (one `N·W x H` track across all cards, alternating on every card) and Cards 1-2 of `fintech-duet` |
| **4. Dual Top-Down + Bottom-Up Split Crop** | Zoomed-in top Dynamic Island / Live Activity hardware drops from top edge, crisp value copy sits in the center, and a second hardware viewport rises from bottom edge (`Flighty` Card 4) | Card 4 of `cinema-flightdeck` (and every second card after it): the lower half of a phone hangs from the top edge, the headline sits centered, and a second phone with the same capture rises below it |
| **5. Floating Pop-Out UI & Sticker Highlights** | Traceable magnified native UI crops, floating widgets, and tilted colored highlight pills break outside the device bezel with layered contact + ambient drop shadows (`Gentler Streak`, Pinterest Bento pins) | Magnified crops of the real capture, only where `preset_callouts` names a region: `3d-diptych`, `bento-popout`, and Cards 3+ of `fintech-duet`. Tilted pills with `preset_badges` text: `kinetic-scurve` and Card 1 of `cinema-flightdeck` draw none without it, while `bento-popout` falls back to `theme.brand_label` (the app name by default). No preset draws invented widgets |

---

## Five Built-In Dynamic Multi-Card Presets

Every preset takes 2-10 pages. Pages are laid out in pairs, except `kinetic-scurve`, which runs one track across all of them; a last odd page gets a single-card version of its pair layout.

1. **`3d-diptych`** — `2W x H` Silver Titanium spreads that alternate a Warm Gallery Stone pair and a Deep Espresso pair. Each pair holds two parallel phones, one stepped lower, with mixed-weight two-color headlines and an optional zoom-in-place callout.
2. **`kinetic-scurve`** — One electric cobalt-to-obsidian speed track across all cards. Odd cards put the headline at the top with a Black Titanium phone rising below it; even cards hang the phone from the top with the headline low. Tilted Volt-Lime pills appear only with `preset_badges`.
3. **`cinema-flightdeck`** — Midnight spreads with cyan rim light. Card 1 shows a framed, enlarged crop of the capture with no phone, and a cyan trajectory leads into Card 2's large Black Titanium hero, which crosses the seam. Later pairs show one phone on the first card and the top/bottom split on the second.
4. **`bento-popout`** — Diagonal pastel color blocks (cream/pink with coral, then mint/lavender with violet), a tilted pill above each headline (`preset_badges` text, otherwise `theme.brand_label`), two parallel Silver Titanium phones stepped apart, and optional zoom-in-place callouts over their own rows.
5. **`fintech-duet`** — Cards 1-2: a compact full-body phone under the headline on Indigo, and a phone hanging from the top of an Ice-Platinum diagonal with the headline low, its bezel just peeking across the seam. Later pairs: emerald dark mode with two parallel phones and optional callouts.

---

## Multi-Card Anti-Collision Geometry Rules

All multi-card presets and `compose_blender_3d_spread` enforce four deterministic layout invariants (`SpreadLayoutGuard` and `validate_pack`):

1. **Zero Device-on-Device Overlap (`0 px`)**: Paired 3D phones use parallel Euler angles (for example `[0, -12, -8]` for both phones of a `3d-diptych` pair) with a clean studio gap, or pair an editorial telemetry deck with a single cross-seam hero. Opposing V-angles that collide across a seam fail closed.
2. **Bezel-Only Seam Bleed (`<= 155 px`)**: Only the outer metallic chassis corner may cross `x = k * W` to create visual continuity between adjacent App Store cards; interior UI text columns and status bars stay strictly inside their primary card so words are never sliced by the shelf gutter.
3. **Zoom-in-Place Callouts (Zero Double-Vision)**: Magnified native UI callouts sit horizontally (`0 deg`) directly over the projected vertical center of their own source row and strictly inside single-card horizontal margins (`[slot * W + 40, (slot + 1) * W - 40]`).
4. **Full Visible Viewport on Top-Entering Phones**: Top-anchored phones show their full upper chassis (`y >= 0.03 * H`), so no header is sliced mid-glyph. The one exception is the top phone of the `cinema-flightdeck` split card, which deliberately shows only its lower half and is paired with a full phone below the headline.
