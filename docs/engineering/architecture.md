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

## Entry points and code map

tools/ci_regenerate.py verifies the SDK and the resource part containing default.xex. tools/regenerate.py checks both configuration files, runs the translator in temporary storage and admits only the reviewed output hashes. The source workflow then calls tools/build_source_ios.py. It authenticates 157 generated source units and verifies a 53,211-function inventory. tools/prepare_source_port.py stages the SDK and Prototype sources and records the overlay hashes. CMake builds Release for arm64. PrototypeSDLMain.mm sets up Documents, UIKit import, SDL and the runtime.

## Dependencies and contracts

Prototype Switch 292de4b and the patched masseffect-nx SDK a85b0b4 are source contracts. Keep their patch hashes aligned. MoltenVK 1.4.2 matched the latest stable GitHub release checked during this change. The profile tag uses different generated-code transforms. They have not been qualified against this configuration.

## Data flow and trust boundaries

The game directory and saves remain in the app container. Only the original resource manifest and config enter the source build alongside required runtime notices and the icon. Translation inputs stay private. The launcher persists a language choice independently of game files. The optional donor utility is outside the build and import paths. tools/ipa_artifact.py seals build output to a public recipient key.

## Design system and compatibility

The texture cache probes compression support and optimal tiling flags at initialization. tools/apple_textures.py selects storage before staging allocation. Both workers use the existing guest layout, byte swapping and padded mip copies. Signed BC4/5 data has distinct keys. DXT3A expands to R8 with red replicated. The texture budget is a retention target, not a hard cap.
