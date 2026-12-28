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

## Release build 13

[Run 52085673919](https://github.com/mftfm/Prototype-X-iOS/actions/runs/52085673919) at 1c46df6 passed Linux tests (148 passed, 5 skipped), native launcher checks and iOS compilation. Windows passed 144 with 9 skips. The first Apple Silicon runner was unavailable. The Intel runner spent its two-hour limit compiling Homebrew dependencies for ccache including LLVM. Preinstalled CMake 4.4.3, Ninja and Xcode 26.6 with iOS SDK 26.5 built successfully. macOS uses only the required PyNaCl wheels. Intel macOS lacks a binary wheel for cryptography 51.0.1, used by legacy encrypted inputs. Independent review caught a log handle shadowing the output path. The corrected build reports only Ninja output counts during compilation.

The downloaded encrypted archive matched GitHub's SHA-256. After local decryption the unsigned IPA was 27,096,557 bytes with SHA-256 `22da32fdc3ffb86619aba0d129c01cf1db867537aa097663af25891508f14c86`. Verified ZIP CRC, executable hash, iOS device platform, bundle metadata, three launcher languages, credit and unchanged config and resource manifest. CI checked all 53,211 translated functions. No device performance or visual acceptance results yet.

## Earlier release history and recovery

python tools/build_source_ios.py --generated work/generated --output out/source-ios exited 1 on Windows because Xcode on macOS is required. Hosted Linux tests passed at 8bbff17. UIKit rendering and hardware measurements remain open. Revert the fork change to restore baseline source. Preserve separate saves before removing test installations.

## Build 15

Windows python -m unittest discover -s tests -v passed 156 with nine skips across 165 tests. Fixed a packed red expectation and an incomplete synthetic mount fixture. Independent review identified a texture reuse risk, so compact mode is fixed at cache initialization. Tests cover alignment, translations, canaries, font metrics and the three movie planes. The local private RCF fixture exercised build_font with the download substituted. All 531 Latin glyph records round-tripped after scaling, wide encoding and filtering invalid kerning pairs. The icon face remains unchanged.

python tools/prepare_source_port.py --generated work/generated --offline --out work/fps15-final staged 157 units successfully. actionlint passed. The local build_source_ios.py attempt stopped at the macOS guard. No new IPA, UIKit rendering, GPU trace or device validation claimed. Keep the release gate blocked until signed tests cover the reported issues. Roll back to c892e2f for comparison.

## Build 16

Windows VS developer environment, python -m unittest discover -s tests -v passed 158 with nine skips of 167. Native read tests cover 1, 2048, 65536 and 131072 byte chunks, sentinels, truncated input and split size fields. A separate local C++ harness applied the exact helper to the original archive in 64 KiB reads. The result matched the independently constructed view and parsed 531 Latin glyph records and 16 original icons. The original archive hash matched its manifest. Temporary fixtures were removed.

python tools/prepare_source_port.py --generated work/generated --offline --out work/fps16-final staged 157 units. actionlint passed. The local build stopped at the Xcode platform guard. Independent review identified stale enabled state on retry. The read path now checks current enablement before using cached bytes. Actual guest rendering, GPU benefit, signed installation and the Apple build remain unverified. Compare against build 15 at 457cb4d.
