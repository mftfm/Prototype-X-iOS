+++
{
  "schema": 1,
  "commit": null,
  "verified": null,
  "version": null,
  "paths": [
    "."
  ]
}
+++

## Goals and scope

Enable gameplay on devices missing BC compression while preserving native rendering where supported. Verify English startup, persisted language selection and Persian right-to-left layout without modifying game text.

## Current state and versions

Based on 0c82f8d plus selected v1.0.0 changes. Source target 1.2.0 build 17, iOS 26.0. Updated checkout, setup-python, cache and upload-artifact actions with exact stable revisions. CI targets Python 3.14 for wheel coverage. The generator and SDK remain pinned.

## Known issues and next work

The verified translation is reproducible with no upstream secret. Build 13 reached gameplay on A15, with missing menu elements and a later crash. Build 14 reached gameplay without a crash in the reported session. Labels, the pause map and introductory video were still faulty. Gameplay was too slow even at 800 × 448. Build 15 on Low mounted the loose font without a recorded guest open. Missing labels persisted and the GPU dominated frame time. Never publish proprietary inputs, keys, or device logs.

## Session handoff

Build 17 on A15 Low reached the final packed font byte but still had no menu labels. The shader changes are source only. On the next authorized device run compare the same scene twice with a warm pipeline cache, inspect [apple-shader] coverage and compare main pass GPU time, frame p95 and memory warnings. Check [apple-overlay] for shader, format, swizzle, mask and scissor changes as title, save and pause screens open. These signatures describe submitted draw inputs only. They cannot establish glyph rasterization. Verify native BC separately. Compare the same route twice. Check [apple-ui] for original_font, index, glyph_bytes, last_byte and mask expansion. Compare Low with Balanced and check [apple-scene] for reduced_sample_draws and narrowed_passes. A byte read alone cannot establish glyph visibility. The build 16 retry validates controller symbols in both tables. Check the selection, pause, save and tutorial prompts separately. Run 52244793237 exceeded the ten-minute launcher timeout during checkout. Run 52247830982 passed Linux tests but GitHub could not assign a macOS ARM runner. Build 16 now runs the same launcher checks and compilation on one Intel Mac after Linux passes. The IPA job still requires manual dispatch or a marked push for packaging. Check [apple-gpu] and GPU by pass for active modes and expensive passes. Use Balanced to check for Low-only HDR or fragment-copy regressions. Confirm the title prompt, highlighted selections, button glyphs, pause menu, HUD and save/load labels. Try keyboard dismissal, background/resume and screen lock. Reproduce the same route twice, then compare Low, Balanced and Quality. Check the intro for green frames, verify visible map tiles and compare [apple-ui] mount and guest open events. Never select an unlabeled save action. Check logs for [prototype-graphics], [apple-textures], [apple-perf], [apple-pacing], [prototype-memory] and skip_counts. Reject persistent missing labels, crashes or new visual corruption. Keep crash reports and logs local.

## Menu text investigation after build 17

On the next authorized device test, check readable title, main, save, pause and HUD labels and button symbols on A15 and the native BC path. Do not select an unlabeled save action. Check [apple-ui] export_bytes and export_end for access to the second library. Look for [apple-glyph] draw, skipped, missing view, nonzero coverage and alpha values. No matching program may mean a different runtime shader or no text geometry. A matching draw with nonzero coverage does not prove compositing. Compare [apple-overlay] and a Metal capture if labels are still absent. Frequent changes can raise transient texture memory. Keep the release blocked until verified.

## Performance work after the menu source changes

The source-only performance candidate follows 05113b7. Keep the menu regression checks. At the next authorized build, run identical cold and warm routes on A15 Low and native BC Automatic with the same saves, camera path and preset. Inspect labels, shadow cascades, reflective surfaces, post effects, video color, frame pacing, suspension and memory warnings. Compare [apple-work], [apple-stream], [apple-cache], [apple-thermal], [apple-shader] and [apple-perf]. Compare median and p95 frame time, GPU pass times, submissions, fence waits, resident memory and sustained thermal state. Confirm query and draw ordering with Vulkan validation or a Metal capture. Revert the performance commit as one unit if compatibility regresses. No build or device result exists for this revision.

## Build 18 A15 candidate

Install build 18 only after successful iOS compilation. Keep the cache. Verify visible title, highlighted labels, save and pause text, map, icons and prompts before selecting any save operation. Check [apple-glyph] geometry, rejection, recovery, UV and maximum alpha alongside [apple-ui]. If labels remain absent, capture the glyph draw with vertex constants, sampled alpha and destination attachment before and after compositing. Compare the same cold and warm A15 Low route and a native BC device. Check [apple-warm], [apple-export], [apple-trim], GPU pass times, p95, memory and thermal state over sustained gameplay. Identify long ring-idle stalls separately using guest thread and I/O timelines. No live performance claim. Revert this source commit to restore the previous policy.

The encrypted build 18 workflow uses the marked push. No automatic job tracking. Check [apple-glyph] bounded and in_bounds on the first six atlas updates. A positive count establishes nonzero alpha inside the UV bounding rectangle only. It cannot prove triangle coverage or final blending. Unknown keys may still compile on first use.

## Build 19 candidate

Build 18 was downloaded and the owner confirmed it had not been tested. Keep it as the comparison build. Verify build 19 title, menus, save labels, pause map, prompts and overlays before using any save option. Check for [apple-pool] errors and compare paired warm and cold timings with the same preset and route. Review GPU lifetime and allocation behavior with Metal validation. An encrypted artifact is a test candidate. Do not claim final release or FPS gains before device evidence.
