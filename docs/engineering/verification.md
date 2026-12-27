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

Require a signed install, English launcher, Persian and Chinese persistence, unchanged game resources and working controls, correct images on both GPU paths, successful retry and resume, persistent saves, and measured sustained performance before release.

## Commands, results, skips and review

Windows Python 3.11.9 with VS 2026 developer tools. python -m unittest discover -s tests -v initially failed when a subprocess mock intercepted Windows platform detection. Mocked platform fields explicitly. Final run exited 0 with 135 passes and 8 skips across 143 tests. Skips cover glslang, POSIX, private or missing reference fixtures, case sensitivity and symlink privileges. Native decoder vectors and pinned renderer staging passed. The patched SDK device source matched its expected normalized hash and accepted the lifecycle transform. actionlint and pip check exited 0. Independent review identified stale device state, renderer checkout timing and memory pressure. Added teardown, moved checkout ahead of tests and shortened fallback idle retention. Runtime behavior remains untested.

## Regeneration and launcher checks

The full local suite after localization passed 142 tests with 9 skips. Review found stale verification state after backgrounding and language switching. Recheck before launch and preserve retry behavior. The Windows 0.10.0 download was blocked by antivirus. Used the verified Linux release in WSL. python3 tools/regenerate.py with the matching executable passed twice including a clean run of the wrapper. tools/ci_codegen.py pack reproduced 316 files with archive SHA-256 ccd3b9cf9a1c7c6b7cbef291252e9f65c18acf061c6eec676df8f40ea665a2e0. The final resource part yielded identical executable bytes. tools/prepare_source_port.py --offline staged the translation with the renderer and SDK overlays without populating third-party dependencies. Artifact encryption and decryption passed a local round trip.

## Release history and recovery

python tools/build_source_ios.py --generated work/generated --output out/source-ios exited 1 on Windows because Xcode on macOS is required. Hosted Linux tests passed at 8bbff17. UIKit rendering and hardware measurements remain open. Revert the fork change to restore baseline source. Preserve separate saves before removing test installations.
