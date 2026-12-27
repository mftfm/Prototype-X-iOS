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

Based on 0c82f8d plus selected v1.0.0 changes. Source target 1.0.0 build 13, iOS 26.0. Updated checkout, setup-python, cache and upload-artifact actions with exact stable revisions. CI targets Python 3.14 for wheel coverage. The generator and SDK remain pinned.

## Known issues and next work

The verified translation is reproducible with no upstream secret. No signed device test. Never publish proprietary inputs, keys, or device logs.

## Session handoff

Run 52085673919 passed all three jobs. The locally decrypted build 13 matches its report. Sign it before installing. Validate on A15 and a BC-capable device at matched settings. Test startup retries, import recovery, cutouts, signed normal maps, tail mips, scene transitions, controls, audio, background resume and save reload. Record memory warnings, frame-time percentiles and thermal state over sustained play.
