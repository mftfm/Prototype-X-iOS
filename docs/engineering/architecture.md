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

The FPS Profile combines Prototype Switch ea65b2e for the application, register lookup and speed transforms with 292de4b for the renderer core and SDK patch. Fetch both pinned commits. The masseffect-nx SDK stays at a85b0b4. The SDL overlay checks the two upstream UIKit files at 8bf3b72 and unregisters keyboard observers before freeing each SDL window. Pinned dependencies include MoltenVK 1.4.2.

## Data flow and trust boundaries

The game directory and saves remain in the app container. Only the original resource manifest and config enter the source build alongside required runtime notices and the icon. Translation inputs stay private. The launcher persists a language choice independently of game files. The optional donor utility is outside the build and import paths. tools/ipa_artifact.py seals build output to a public recipient key.

## Design system and compatibility

The texture cache probes compression support and optimal tiling flags at initialization. tools/apple_textures.py selects storage before staging allocation. Both workers use the existing guest layout, byte swapping and padded mip copies. Signed BC4/5 data has distinct keys. DXT3A expands to R8 with red replicated. The texture budget is a retention target, not a hard cap.

Build 14 applies the selected GPU preset via ReXGlue command-line flags after launcher completion. The graphics menu stores only a validated preset. The texture layer probes actual Vulkan format support independently. It uses 16 MiB pool blocks on the decoded path and 64 MiB on the native BC path. Both paths use the FPS Profile default 64 MiB idle retention target. A separate first-draw budget allows up to two eligible single-mip alpha textures totalling at most 4 MiB per frame. Finished uploads with no subsequent use are eligible for cleanup after 60 frames.

## Build 15

The build verifies resource part 1 and the embedded Latin font, converts the three Latin faces to DefineFont2 and preserves the digital face. The SDK mounts dm/art/hud under the read-only game device after disk indexing when no loose hud directory exists. A successful mount alone cannot prove guest use.

Low and Performance select bilinear presentation. Active passes may extend from 128 to 256 draws after 1,200 scene draws. Explicit submissions remain intact. The optional packed BC1 path requires non-native decoding, 1555 support and a single 2D layer at least 256 by 256 with at least four levels. Driver support is checked at cache initialization. Single-channel textures with one level have exact per-frame hashing and separate bounded upload budgets for movie planes and other masks.

## Build 16

The launcher verifies the table and Latin font ranges in game/00art.rcf and the converted bundle font. The read-only game device substitutes the big-endian size and the new font in returned spans after read-ahead, preload and direct reads. Offset and all other entries stay fixed. A disabled or mismatched view returns original bytes. Memory-mapped reads bypass this hook.

Full attachment clears use a render-pass load action. Partial clears retain the original explicit clear. Low and Performance use the existing fragment color-copy path with compute fallback. Low requests R11G11B10 with attachment, filtering, blend and transfer checks. It also samples render passes once in 16 frames. Timing on translated Metal command buffers is approximate.

## Build 17

tools/apple_scene.py operates on the isolated generated copy after identity verification. It corrects 65 dcbz operations, hooks the ambient manager constructor and reset defaults, and leaves explicit scripted requests intact. Apple scene rendering keeps the guest address and memory geometry. Low and Performance change raster and resolve sample scaling together on the observed 1840-pitch surface. A narrower render area is used only for a contained scissor with depth attached. A wider draw forces a new pass. Resolve swizzle changes invalidate dependent bindings. Block formats bypass resolve lookup. Fallback unsigned 111W mask uploads use a distinct RGBA cache key. The native BC path keeps its original font and compressed texture sampling.

## Scene shader changes after build 17

The native renderer tags unsigned pixel fetch slots 0 through 10 in modification bits 53 through 63 for depth or stencil scenes at guest pitch 1840 with sign specialization enabled. Classification uses the same post-swizzle sign byte as the draw setup key. The prewarm version advances to 2. Both descriptor creation and refresh reuse unsigned views in the marked pixel slots. The descriptor cache key includes the slot mask. Descriptor order remains unchanged. The translator emits a direct sample for ordinary non-stacked fetches in these slots and retains coordinate, gradient, swizzle and exponent operations. Vertex sampling, computed LOD, stacked filtering and nonzero sign bytes retain the generic shader code.

## Menu text investigation after build 17

The HUD loads fonts_latin.gfx. The start, save, pause, controls, list and frame movies also import symbols from gfxfontlib.swf. The main menu imports the controls movie. The packed gfxfontlib.gfx exports TitleFont as 1, SubtitleFont as 2 and BodyFont as 3, different from the HUD font IDs. Convert both while preserving exports and extra library characters. The launcher checks both source and replacement hashes on every non-BC preset. Custom loose HUD data and native BC remain untouched. Only the two payload spans and big-endian size fields in read buffers can change.

The frontend text fragment program uses vertex alpha times slot 0 texture alpha followed by a multiply and add. tools/apple_glyphs.py targets this program and bounded unsigned single-channel masks. It checks content on each matching draw, isolates memo and image keys, bypasses stale resolve aliases and stages glyph coverage as RGBA before returning. Both declared views use the same validated mask. Other programs retain normal cache and streaming behavior. No text is translated.

## Performance work after the menu source changes

The staged source applies tools/apple_frame.py after renderer and glyph overlays. The shader setup key distinguishes neutral samples from dynamic exponent or LOD bias, and prewarm layout version 3 invalidates prior keys. Plain unsigned samples retain explicit register and instruction bias behavior. The setup caches the used slot mask. Each draw still hashes the live fetch register words. Consecutive dirty descriptor sets share one Vulkan bind call, with dynamic offsets only for a range containing set 1.

Draw elimination is confined to empty scissors and adjacent depth-only repeats with unchanged state, element count and index mode. Changing pass, stencil, queries, capture, sampling, pixel material or descriptor state prevents reuse. Matching depth-only clears can stay on tile. Reflection and post-process resolves can transfer same-format single-sample RGBA8 without a fullscreen shader when scale, bounds and clamp are compatible. Conversion, scaling, depth and HDR retain their generic paths. Tile batching allows a continuous lighter pass to reach 256 draws. Texture upload staging retains up to eight completed allocations totaling at most 4 MiB. Persistent shader caching validates the physical device header, retries failed writes and replaces the file atomically.

The virtual vblank counter and guest simulation frequency stay unchanged. A UIKit notification updates an atomic thermal state. At a virtual 60 Hz, serious requests at least two vblanks per presented frame and critical requests at least three. A slower user limit wins. Recovery requires 180 consecutive cooler frame updates. The wait is signaled by vblank and interrupted by shutdown. Thermal limits cannot accelerate late frames.

## Build 18 A15 candidate

The shader cache, the pipeline key list and the game archives have independent lifetimes. Two workers can compile known pipeline keys after translation, using compatible temporary layouts until both finish. Foreground misses take priority over queued work and share a compilation already in flight. Failed prewarm jobs still fall back to normal creation. The joined save thread snapshots the internally synchronized driver cache. UIKit sends a pressure bit to the texture cache. Only idle, completed entries are eligible for pressure eviction. The reaper releases whole free blocks without moving live allocations.

The native scene uses modification bits 49 and 50 only outside FSI for the pitch-1840 single-sample color path with coverage disabled. Bit 49 specializes RT0 and bit 50 identifies gamma. Early-Z variants with neutral texture slots allow contraction. The glyph path uses the recorded shader pair and vertex layout to refresh dynamic geometry and can repair a collapsed draw in private vertex constants.

## Build 19 candidate

The renderer selects shaders by a full microcode hash on every load. The two descriptor allocators advance through existing pools only for pool exhaustion or fragmentation. They destroy any fresh pool that fails its first allocation. Both stages reserve capacity before acquiring a cached set. Glyph textures bypass the material memo and revalidate their live image views on each draw.
