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

Windows python -m unittest discover -s tests -v passed 156 with nine skips across 165 tests. Fixed a packed red expectation and an incomplete synthetic mount fixture. Independent review identified a texture reuse risk, so compact mode is fixed at cache initialization. Tests cover alignment, translations, canaries, font metrics and the three movie planes. The local private RCF fixture exercised build_font with the download substituted. All 531 Latin glyph records round-tripped after scaling, wide encoding and filtering invalid kerning pairs. The digital face remains unchanged.

python tools/prepare_source_port.py --generated work/generated --offline --out work/fps15-final staged 157 units successfully. actionlint passed. The local build_source_ios.py attempt stopped at the macOS guard. No new IPA, UIKit rendering, GPU trace or device validation claimed. Keep the release gate blocked until signed tests cover the reported issues. Roll back to c892e2f for comparison.

## Build 16

Windows VS developer environment, python -m unittest discover -s tests -v passed 158 with nine skips of 167. Native read tests cover 1, 2048, 65536 and 131072 byte chunks, sentinels, truncated input and split size fields. A separate local C++ harness applied the exact helper to the original archive in 64 KiB reads. The result matched the independently constructed view and parsed 531 Latin glyph records and 16 digital-font records. The original archive hash matched its manifest. Temporary fixtures were removed.

python tools/prepare_source_port.py --generated work/generated --offline --out work/fps16-final staged 157 units. actionlint passed. The local build stopped at the Xcode platform guard. Independent review identified stale enabled state on retry. The read path now checks current enablement before using cached bytes. Actual guest rendering, GPU benefit, signed installation and the Apple build remain unverified. Compare against build 15 at 457cb4d.

## Build 16 retry

GitHub run 52244793237 passed Linux tests and stopped during launcher checkout. The job log was unavailable. The launcher now uses macos-26, a 25-minute limit and a second pinned checkout on failure. The larger Intel runner remains for compilation. actionlint passed.

The 16 records in PrototypeDigital were previously misidentified as button icons. The 17 symbol entries plus the embedded pause character use the body and title fonts. The new conversion reuses the body outlines at the subtitle controller positions. Both verified text tables have 2,951 entries and cover 130 distinct non-whitespace characters each. All three converted faces passed outline checks and all controller advances were positive. The 101,857-byte font passed the full local C++ archive readback in 64 KiB chunks. Non-font data matched the original. No new physical-device results.

Windows python -m unittest discover -s tests -v passed 159 with nine skips of 168. Offline staging to work/fps16-icons succeeded for 157 units. Independent review reproduced the conversion and coverage. The supplemental icon budget allows four uploads totaling at most 2 MiB per frame. Other eligible textures may consume the budget first.

## Build 16 runner recovery

GitHub check annotations showed a ten-minute timeout in run 52244793237 and no assigned ARM runner in run 52247830982. Consolidated launcher validation and the encrypted build on one Intel Mac with a 135-minute job budget. No game code changed. actionlint and all seven focused workflow/build tests passed. Windows python -m unittest discover -s tests -v passed 160 with nine skips of 169. Independent review found no workflow blocker. Hosted compilation and device testing remain pending.

## Build 17

python -m unittest discover -s tests -v with VS developer tools passed 162 with nine skips of 171. Offline preparation to work/fps17-final staged 157 units, 65 corrected cache-line clears and two ambient defaults. An additional Windows C++17 harness exercised the actual staged swizzles, sample scaling at raw pitches 920 and 1840, and conditional ambient stores. All passed. actionlint and git diff --check passed. Independent review identified a scaled-pitch ambiguity. Changed the area guard to use raw pitch, restaged and retested. The local iOS build stopped at the Xcode platform guard. Device visuals, performance and native BC regression checks remain open.

## Scene shader changes after build 17

Offline preparation with tools/prepare_source_port.py --generated work/generated --offline --out work/shader-final staged 157 units. The C++17 harness checks all 32 slots and 256 sign bytes, duplicated bindings, mixed slots, high bits, shader stage, LOD and state transitions. A local recording stub compiled the staged sampling branch with MSVC and checked the unsigned call, operands and generic fallback. This does not compile SPIR-V or run Metal. Independent review covered the initial specialization and identified an overbroad counter. Selection now checks the analyzed opcode and dimension. Follow-up review of view reuse was unavailable. The Windows suite excludes platform and missing fixture checks. No app build or device run was requested for these changes.

## Menu text investigation after build 17

Python offline preparation to work/menu-final staged 157 units. Using the original first resource part, both exported and Latin faces passed both 2,951-entry tables and 18 controller positions. The old export library lacked U+25CA and the subtitle face had different outlines. The C++ archive harness compared all 161,851,392 bytes with an independent reference at read sizes 2048, 65536, 100352 and 131071. The shader selector harness covers 4096 swizzles, 255 nonzero sign bytes, opt-out and coverage. An initial synthetic movie had one padding byte too many. Corrected its header and reran. Independent review identified a stale upload target copy and potential same-frame cache hits. The final overlay passes the original upload by reference and rechecks the atlas. Review of staged sources found no further blocker. No IPA was built. Device rendering, program hash at runtime, blend output and memory impact remain unverified.

## Performance work after the menu source changes

Offline staging with tools/prepare_source_port.py --generated work/generated --offline --out work/perf-final passed for 157 translation units. It applied 8,346 narrow and 1,107 replicated word rotates. Focused MSVC comparisons covered 546,816 rotate cases. Isolated Clang 22 arm64-apple-ios26.0 output at -O3 for 972 expression forms weighted by static occurrences fell from 171,554 to 170,275 instructions. The sample translator harness recorded 18 fewer builder operations for a neutral four-channel 2D fetch. These proxy counts do not measure device runtime or final Metal instructions.

VS developer shell python -m unittest discover -s tests -v passed 171 of 180, with nine platform, fixture and tool skips. Coverage includes all 16 descriptor masks, signedness and bias classes, staging allocation failures and reuse, thermal cooldown, submission splits and cache header checks. Independent review prompted explicit transfer barriers, shutdown notification, physical occlusion guards and retention of the busy-pass cap. Staged sources were reviewed again. No Xcode, app build, Metal capture or physical performance test was run. Release remains blocked pending build and device validation.

## Build 18 A15 candidate

Build 17 b76f4ec A15 Low baseline from 250 windows. Last 30 median reported FPS 10.77, median completed GPU time 89.56 ms, pipeline time zero in each. A sampled scene cost 65.79 of 91.4 ms. Separate compilation bursts reached 93.16 ms per frame averaged over 60 frames. One 14.5 s outlier coincided with ring idle and zero pipeline time. Three memory warnings. The private cache contained 264 keys including three glyph pipelines. The atlas had nonzero pixels and text draws reached submission. No proof of the actual c4, c5 or vertex values at runtime.

The system Python run lacked PyNaCl and Capstone. Repeated in the VS developer shell with .tools/deps-ci/Scripts/python.exe -m unittest discover -s tests -v. 182 tests ran, 173 passed, nine skipped for platform, tool or fixture constraints. The C++ harness checks 264 warm jobs, shutdown, failures and foreground claims, 128 math guard combinations, 256 export states and synthetic glyph rejection. python tools/prepare_source_port.py --generated work/generated --offline --out work/a15-18-final staged 157 units. Independent review identified delayed reclamation. Added another trim on the third frame. No Xcode or device test of build 18.

Build 18 preflight reran the pinned VS developer shell suite after the glyph sampler, UV range and worker queue updates. 173 passed, nine skipped. Offline b18check preparation staged 157 units and the plist identifies build 18. Local replay of the captured key order placed the three text pipelines first without losing any of the 264 keys. No device cache was bundled. A second replay with predicted neutral text variants retained all 264 originals and produced three extra worker-only keys. The focused frame harness covers variant generation and preset filtering.

## Build 19 candidate

The pinned renderer C++ test reproduced a stale shader after changing word 24 at a reused address, two runaway descriptor allocation paths and four fresh-pool leaks under simulated driver failures. Fixed paths passed. The pinned texture test failed before glyph memo isolation and passed afterward. The package check verified the previous IPA using the original build 18 template and rejected it against build 19 as expected. Offline staging with tools/prepare_source_port.py --generated work/generated --offline --out work/v19-final prepared 157 translation units. Windows cannot validate the final iOS Metal output.

VS developer shell .tools/deps-ci/Scripts/python.exe -m unittest discover -s tests -v passed 175 of 184 with nine platform or fixture skips. No local Xcode build. Device acceptance remains open.
