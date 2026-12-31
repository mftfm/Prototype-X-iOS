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

## Decisions, alternatives and rationale

Use a separate bundle ID and the original game tree. Bring forward selected v1.0.0 fixes without the Chinese installer. Build 13 established a reproducible baseline. Build 14 applies the FPS Profile on a separate staged copy after input verification.

## Translation compatibility

ReXGlue 0.10.0 reproduced the approved translation. Version 0.16.1 with the renamed shim table emitted 53,319 function names and different headers and physical offset requirements. Keep this experiment isolated until the Apple SDK and overlays support it. Use English by default and make Chinese explicitly selectable alongside Persian. Keep all 14 original packs unchanged.

## Validated solutions

An unsupported BC1 request preceded invalid Metal pixel format zero on A15. Format selection must occur before creating either VkImage. The SDK now enables the BC feature when supported. The fallback retains original swizzles and uses single or dual channel output when appropriate.

## Research and open hypotheses

See [Apple BC support](https://developer.apple.com/documentation/metal/mtldevice/supportsbctexturecompression), [Vulkan format properties](https://docs.vulkan.org/refpages/latest/refpages/source/vkGetPhysicalDeviceFormatProperties.html) and [block encoding](https://learn.microsoft.com/en-us/windows/win32/direct3d10/d3d10-graphics-programming-guide-resources-block-compression). BC1 to RGBA8 expands eightfold before staging overhead. The fallback allows over-budget idle textures to retire after 120 frames instead of 600. Measure reuploads, memory and frame times before accepting this provisional threshold.

## Build 14 decisions

The build 13 device report identified a main-thread keyboard hide callback following a discarded SDL window. The separate CPU resource report recorded no termination. Treat these as separate signals. The menu observation was a visible background with missing labels and buttons. Original text tables and Latin font were present, but that does not prove that the rendered glyphs were correct. Protect the first draw of alpha atlases and correct packed-pixel expansion and the byte versus word count in texture conversion. Preserve hardware BC uploads where supported. No content replacement and no change to the original resource manifest.

Use 80 by 16 aligned backbuffer dimensions. The graphics preset overrides width and height at launch. Switch affinity settings have no demonstrated iOS benefit. GPU time samples are delayed and may be absent. Compare equal gameplay routes and log coverage before drawing conclusions.

## Build 15 experiments

Build 14 still showed selection art without labels. The font experiment follows the [upstream converter](https://github.com/hyc1743/prototype-ios/commit/3c4b697d02a1056564580feb108c4bc3e22ec719) with only the original Latin outlines. Leave the resource packs intact. Verify menu and pause rendering separately. The three-plane upload hypothesis needs video playback on device.

The prior device logs showed high GPU time and sporadic pipeline stalls. Reduce active pass breaks and bandwidth in the two lower presets. Preserve synchronous compilation for visible draws. Checkpoint warmup keys every ten seconds at most when at least 64 new keys accumulate or compilation has been quiet for five seconds. On failure keep the old cache and retry later. See [Apple GPU guidance](https://developer.apple.com/videos/play/wwdc2020/10632/).

## Build 16 decisions

The previous mount logged success without a guest font open. The upstream localization tool also hides the archive member. Supply the converted Latin font through the verified packed read path to cover archive-first loading while leaving disk resources unchanged. A missing map could be a separate fault. Do not treat font access as visual acceptance.

Low uses the existing narrow HDR renderer mode experimentally. It lacks alpha and reduces precision. Check lighting, blending and effects against Balanced before enabling more broadly. Avoid blind shader skips and retain a hard cap of 256 draws even when the previous frame qualifies for larger batches.

## Build 17 research

Compared [Prototype Switch 1.5](https://github.com/fungalspores/prototype-switch/tree/3bfc92e5336d5bea36bdd871975bafeae4093255) and [Blacklight ReSwitch](https://github.com/lemasterxar5/blacklight_reswitch). The former expects density literals absent from the pinned translation. The latter identifies the ambient manager fields. Verified the three relevant routines locally and adjusted only default pedestrian and vehicle values at initialization and reset. The successor uses a different graphics backend. Its Switch measurements cannot predict iOS performance. Avoid broad volatile removal in generated polling code. Retain the audited generator because the newer output still requires a runtime migration.

The game read the archive index and at least part of the converted font without visible text. Investigate render masks and view reuse before any further changes to font outlines. Check the last-byte signal separately. A slow gameplay sample attributed approximately 85% of measured GPU time to one scene pass. Pitch alone does not establish sample count. Preserve wider draw scopes when needed. Use Balanced as an original-font comparison with no crowd or sample adjustment.

## Performance work after the menu source changes

[MoltenVK 1.4.2 caching](https://github.com/KhronosGroup/MoltenVK/blob/v1.4.2/Docs/MoltenVK_Runtime_UserGuide.md) serializes translated MSL through the Vulkan pipeline cache. The existing initialization calls InitializeShaderStorage before guest execution. Retain the renderer prewarm key list separately. Validate the [driver header](https://github.com/KhronosGroup/MoltenVK/blob/v1.4.2/MoltenVK/MoltenVK/GPUObjects/MVKPipeline.mm#L2471-L2477) and compare payload digests, including equal-sized changes. This path does not control native Metal pipeline descriptors for an independent [MTLBinaryArchive](https://developer.apple.com/documentation/metal/mtlbinaryarchive).

[MetalFX spatial scaling](https://developer.apple.com/documentation/metalfx/mtlfxspatialscaler) requires compatible input and output Metal textures and command-buffer encoding. The current swap writes Vulkan images and the SDK presenter owns presentation and synchronization. A future MetalFX implementation needs explicit lifetime, queue and format compatibility at that boundary, device support checks and comparative GPU timings. The scene, text and overlays are already composited there. A presenter-only resolution reduction would leave the expensive scene unchanged. The backbuffer is initialized by proto_quality.cpp on an 80 by 16 grid. Live resizing needs coordinated guest target recreation, pitch, scissor, resolve and HUD validation. Leave existing bilinear and FSR modes and all preset dimensions in place. Do not apply unverified half-rate reflection or shadow skipping rules from a different game.

Use [Apple thermal notifications](https://developer.apple.com/documentation/foundation/processinfo/thermalstate-swift.enum/serious) for pacing. Compare sustained frame time and temperature on A15 and native BC hardware before treating the thresholds as tuned.

## Build 18 A15 candidate

Keep the tested [MoltenVK 1.4.2](https://github.com/KhronosGroup/MoltenVK/releases/tag/v1.4.2) and [SDL development snapshot](https://github.com/libsdl-org/SDL/blob/8bf3b7215ad9fc3deb583c6a3a37c6c67f2e24e4/include/SDL3/SDL_version.h). The [ReXGlue 0.16.1](https://github.com/rexglue/rexglue-sdk/releases/tag/v0.16.1) migration experiment generated 53,319 functions versus 53,211 and requires an SDK ABI migration. Keep the 0.10.0 generator until that migration is verified. Preserve the v3 pipeline list. Old keys remain generic because they carry no guest gamma bit. New variants must be learned. Keep synchronous fallback for unknown draws. No device cache or game files go into source control.

A15 evidence shows 116 cached pipelines testing equal depth without writes. Retain the depth prepass. Cached Metal uses optnone helpers for constrained arithmetic. Permit fusion only in eligible early-Z scene pixel programs. Compare visual output for precision drift. The GPU profile and cache do not establish which exact shader dominates the scene.

Prioritize cached glyph programs before depth-free overlays and specialized scene work. Filter preset-incompatible host export variants only in the worker copy. Permit direct unsigned sampling only for the recorded text shader slot zero with neutral signs and scaling. Other classes retain the generic path.

## Build 19 candidate

A replay at a single address within one frame could select a different shader with the same type, size and first 16 words. The device cache contained 104 shaders in 37 such groups, excluding the glyph pair. Actual same-frame address reuse on device is unknown. Remove the prefix shortcut and redundant location table. Profile the additional CPU reads on the A15. Preserve the original game archive, resource download and save location.
