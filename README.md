# Prototype X iOS

Prototype X is a fork maintained by MftFM of [hyc1743/prototype-ios](https://github.com/hyc1743/prototype-ios) for iPhone and iPad. It targets iOS 26 or later. Prototype X 1.2.0 build 17 targets missing text and slow gameplay. **Device validation is pending.**

The project builds translated PowerPC game code for ARM64, uses ReXGlue for runtime services, routes controls through SDL3 and UIKit, and renders through Vulkan and MoltenVK. The [engineering notes](docs/engineering/architecture.md) map the build and runtime paths.

## Graphics settings

Choose Graphics before Start Game. The selection applies immediately on launch and persists. Internal resolution controls the scene workload. The launcher stays at the device display scale.

| Preset | Internal resolution | Suggested use |
| --- | --- | --- |
| Automatic | 800 × 448 without Metal BC support, otherwise 960 × 544 | First test |
| Low | 640 × 352 | Lowest GPU pixel workload, softer image |
| Performance | 800 × 448 | Reduce pixel work |
| Balanced | 960 × 544 | Match the FPS Profile baseline |
| Quality | 1280 × 720 | Compare sharpness and UI at the original size |

The [upstream FPS Profile](https://github.com/hyc1743/prototype-ios/releases/tag/v1.1.0-fps-profile.1) contributes register dispatch, guest atomic and vector optimizations, texture pooling and GPU timing. Expect results to vary by scene and device. An update from build 13 keeps its bundle ID. Before upgrading, back up saves and use the same signing identity. If settings need migration, the previous configuration is backed up as prototype.pre-x14.toml.

Low and Performance use bilinear scaling and allow larger batches during heavy render passes. Automatic applies the same changes when it picks Performance. Large mipmapped BC1 textures can use 16-bit fallback storage on supported devices without BC compression. This reduces color precision. Balanced and Quality retain the previous scaling and storage settings.

## What changed

- Build 17 fixes the guest cache-line clear size and corrects channel selection for one- and two-channel render targets. Block-compressed textures now bypass stale resolved images at reused addresses.
- Low and Performance target the measured 1,840-pitch scene with single-sample rendering and a smaller render area when the scissor permits. Ambient pedestrian and vehicle defaults are 25% and 50% respectively. The game still controls scripted settings. These presets may show more jagged edges or quieter streets.
- Native BC devices retain the original game font in all presets. On devices without BC compression, Balanced and Quality also use the original font. Low and Performance use the verified controller glyph conversion and preserve custom loose HUD files. No resolution preset changed in this build.

- Build 16 also handles requests for the font inside the original archive. It verifies the archive index and font bytes and applies the replacement only to returned read buffers. Custom loose HUD directories disable this change.
- Low tests a smaller HDR target on compatible devices and records sampled per-pass timings. Low and Performance prefer fragment-based color copies. Use Balanced to compare against the earlier copy and HDR behavior.
- Build 15 mounts a read-only Latin font derived during the private build from verified resource part 1. It leaves the game archive, text, controls and save locations unchanged. The mount and the first guest font open produce separate log entries.
- Movie planes and single-channel atlases get separate first-use upload budgets. Pipeline cache checkpoints can run during busy scenes.

- Devices without the required BC formats decode blocks in the texture upload workers. Capable devices retain compressed BC1–BC5 textures. The fallback needs more memory and still requires device testing.
- The launcher starts in English. Select Persian or Simplified Chinese before starting the game. Your choice persists across launches and affects the launcher only.
- The new app uses `io.github.mftfm.prototypex`. Its files and saves are separate from upstream. Back up saves before testing.
- Includes the upstream collision correction, lifecycle handling with device teardown, and scene frame timing diagnostics.

## Use your existing files

Keep the original [resource release](https://github.com/hyc1743/prototype-ios/releases/tag/resources-v1) and [14-part manifest](ios/resources/PrototypeData.manifest.json). Copy all parts into Prototype X in Files or its ResourcePacks folder. Allow another 7.3 GB to unpack. Keep the app open during import. Once verification finishes, choose Start Game. No replacement translations or fonts are installed into game data. In-game dialogue and text depend on your original resources.

## Reproduce the translation locally

The [original build script](https://github.com/fungalspores/prototype-switch/blob/292de4b382dbe335011d8b4f56ec4212df5ef74c/prototype/build.sh) runs ReXGlue against a configuration and a matching Xbox 360 executable. You need your own game/default.xex, [ReXGlue 0.10.0](https://github.com/rexglue/rexglue-sdk/releases/tag/v0.10.0), and the pinned prototype_manifest.toml and overrides.toml from the checkout below. The source workflow has no dependency on the upstream archive key.

```sh
python -m pip install -r requirements.txt
git init references/prototype-switch
git -C references/prototype-switch fetch --depth 1 https://github.com/fungalspores/prototype-switch.git 292de4b382dbe335011d8b4f56ec4212df5ef74c
git -C references/prototype-switch checkout --detach FETCH_HEAD
python tools/regenerate.py --game /path/to/game --rexglue /path/to/bin/rexglue --output work/generated
python -m unittest discover -s tests -v
```

Use a fresh output directory. The generator verifies inputs and checks every output against ci-inputs/codegen.json. The matching executable has SHA-256 `fda520ae3721eaddede1fd773af3ad2f6099a5ae2981849fb07ed4c7a8b53afe`. The optional [0.16.1](https://github.com/rexglue/rexglue-sdk/releases/tag/v0.16.1) comparison uses --compare-latest with a separate output. It requires a runtime migration before iOS use.

## Build the unsigned IPA

On macOS with Xcode 26, CMake and Ninja, run `python tools/build_source_ios.py --generated work/generated --output out/source-ios`. Sign the resulting IPA before installing. Keep private keys, game files and translation output out of source control.

On GitHub Actions use [Build Prototype from original translated source](.github/workflows/build-source-ios.yml). Dispatch manually or include [build-ios] in a main branch commit on this repository. It verifies the matching resource part, extracts the executable on the runner and regenerates the sources. The public workflow uploads a build report and a sealed IPA for MftFM. Fork maintainers must set IPA_RECIPIENT to their own public key before building. Keep the matching 32-byte private key offline. After extracting the artifact locally, run the following command.

```sh
python tools/ipa_artifact.py --private-key /secure/path/ipa.key Prototype-X.ipa.sealed Prototype-X.ipa
```

See [verification](docs/engineering/verification.md), [handoff](docs/engineering/handoff.md), [upstream credits](THIRD_PARTY.md) and [license](LICENSE). Older upstream documents describe the original build and account.
