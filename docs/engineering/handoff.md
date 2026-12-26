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

Enable gameplay on devices missing BC compression while preserving native rendering where supported. Verify the app interface and the contents of both English text tables separately.

## Current state and versions

Based on 0c82f8d plus selected v1.0.0 changes. Source target 1.0.0 build 13, iOS 26.0. Updated checkout, setup-python, cache and upload-artifact actions with exact stable revisions. CI targets Python 3.14 for wheel coverage. The generator and SDK remain pinned.

## Known issues and next work

No authorized generated tree or key available during validation. No Apple build or signed device test. The matching resource archives need an original English donor. Never publish proprietary inputs, keys, or device logs.

## Session handoff

Next run the manual workflow with authorized input. Validate on A15 and a BC-capable device at matched settings. Test startup retries, import recovery, cutouts, signed normal maps, tail mips, scene transitions, controls, audio, background resume and save reload. Record memory warnings, frame-time percentiles and thermal state over sustained play.
