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

## Acceptance criteria

Require a signed install, English text and controls, correct images on both GPU paths, successful retry and resume, persistent saves, and measured sustained performance before release.

## Commands, results, skips and review

Windows Python 3.11.9 with VS 2026 developer tools. python -m unittest discover -s tests -v initially failed when a subprocess mock intercepted Windows platform detection. Mocked platform fields explicitly. Final run exited 0 with 135 passes and 8 skips across 143 tests. Skips cover glslang, POSIX, private or missing reference fixtures, case sensitivity and symlink privileges. Native decoder vectors and pinned renderer staging passed. The patched SDK device source matched its expected normalized hash and accepted the lifecycle transform. actionlint and pip check exited 0. Independent review identified stale device state, renderer checkout timing and memory pressure. Added teardown, moved checkout ahead of tests and shortened fallback idle retention. Runtime behavior remains untested.

## Release history and recovery

python tools/build_source_ios.py --generated work/generated --output out/source-ios exited 1 on Windows because Xcode on macOS is required. No hosted execution, IPA, UIKit rendering or hardware measurements. Revert the fork change to restore baseline source. Preserve separate saves before removing test installations.
