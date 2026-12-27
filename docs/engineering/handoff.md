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

Based on 0c82f8d plus selected v1.0.0 changes. Source target 1.1.1 build 15, iOS 26.0. Updated checkout, setup-python, cache and upload-artifact actions with exact stable revisions. CI targets Python 3.14 for wheel coverage. The generator and SDK remain pinned.

## Known issues and next work

The verified translation is reproducible with no upstream secret. Build 13 reached gameplay on A15, with missing menu elements and a later crash. Build 14 reached gameplay without a crash in the reported session. Labels, the pause map and introductory video were still faulty. Gameplay was too slow even at 800 × 448. Never publish proprietary inputs, keys, or device logs.

## Session handoff

Test build 15 on an A15 and an iPhone 15 Pro or newer with Automatic first. Confirm the title prompt, highlighted selections, button glyphs, pause menu, HUD and save/load labels. Try keyboard dismissal, background/resume and screen lock. Reproduce the same route twice, then compare Low, Balanced and Quality. Check the intro for green frames, verify visible map tiles and compare [apple-ui] mount and guest open events. Never select an unlabeled save action. Check logs for [prototype-graphics], [apple-textures], [apple-perf], [apple-pacing], [prototype-memory] and skip_counts. Reject persistent missing labels, crashes or new visual corruption. Keep crash reports and logs local.
