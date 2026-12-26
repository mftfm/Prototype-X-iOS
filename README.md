# Prototype X iOS

Prototype X is an English-interface fork of [hyc1743/prototype-ios](https://github.com/hyc1743/prototype-ios) for iPhone and iPad. It targets iOS 26 or later. **Source only. No verified IPA or device performance results yet.**

The project builds translated PowerPC game code for ARM64, uses ReXGlue for runtime services, routes controls through SDL3 and UIKit, and renders through Vulkan and MoltenVK. The [engineering notes](docs/engineering/architecture.md) map the build and runtime paths.

## What changed

- Devices without the required BC formats decode blocks in the texture upload workers. Capable devices retain compressed BC1–BC5 textures. The fallback needs more memory and still requires device testing.
- English import, progress, retry and controller messages. No automatic Chinese text or font installation.
- The new app uses `io.github.mftfm.prototypex`. Its files and saves are separate from upstream. Back up saves before testing.
- Includes the upstream collision correction, lifecycle handling with device teardown, and scene frame timing diagnostics.

## Game files and English text

Use your own compatible resource files. The app expects the 14 parts described by the [manifest](ios/resources/PrototypeData.manifest.json). Copy them to Prototype X in Files or its ResourcePacks folder. Allow another 7.3 GB to unpack. Keep the app open during import.

The matching resource set has Brazilian Portuguese in the English slot. An English locale setting alone cannot restore the text. On a computer with a copy of the imported game directory, inspect it and generate replacement tables using an original English copy you own.

```sh
python tools/game_localization.py --game-root game
python tools/game_localization.py --game-root game --donor original/00art.rcf --output work/english
```

The donor may also be an original textbible_english.p3d or .p3d.rz file. The tool checks keys and formatting tokens. Copy the two generated files from work/english/game/art/hud into the corresponding game/art/hud folder after import. Back up any existing loose files first. The tool leaves original archives intact. Loose-file priority on iOS and separate dialogue/subtitle resources still need verification.

## Build and verification

Install requirements.txt and run `python -m unittest discover -s tests -v`. The source workflow fetches the pinned renderer before testing. On a fork with Actions enabled, pushes to main run tests. Use the manual **Build Prototype from original translated source** workflow for the Release configuration. It requires the authorized PROTOTYPE_CODEGEN_KEY Actions secret for the exact encrypted translation. Forking does not supply that input. Never commit keys, generated sources or game data.

For a local macOS build with an already authenticated generated tree, use the renderer checkout from [.github/workflows/build-source-ios.yml](.github/workflows/build-source-ios.yml) and run `python tools/build_source_ios.py --generated /path/to/generated --output out/source-ios` with Xcode 26, CMake and Ninja. The output is unsigned and needs signing before device testing. The other IPA workflow is the legacy guest experiment.

See [verification](docs/engineering/verification.md), [handoff](docs/engineering/handoff.md), [upstream credits](THIRD_PARTY.md) and [license](LICENSE). Older upstream documents describe the original build and account.
