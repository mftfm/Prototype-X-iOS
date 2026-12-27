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

Use a separate bundle ID and the original game tree. Bring forward selected v1.0.0 fixes without the Chinese installer. Do not mix the profile tag's codegen transforms into the release baseline without a reproducible translation and measured comparisons.

## Translation compatibility

ReXGlue 0.10.0 reproduced the approved translation. Version 0.16.1 with the renamed shim table emitted 53,319 function names and different headers and physical offset requirements. Keep this experiment isolated until the Apple SDK and overlays support it. Use English by default and make Chinese explicitly selectable alongside Persian. Keep all 14 original packs unchanged.

## Validated solutions

An unsupported BC1 request preceded invalid Metal pixel format zero on A15. Format selection must occur before creating either VkImage. The SDK now enables the BC feature when supported. The fallback retains original swizzles and uses single or dual channel output when appropriate.

## Research and open hypotheses

See [Apple BC support](https://developer.apple.com/documentation/metal/mtldevice/supportsbctexturecompression), [Vulkan format properties](https://docs.vulkan.org/refpages/latest/refpages/source/vkGetPhysicalDeviceFormatProperties.html) and [block encoding](https://learn.microsoft.com/en-us/windows/win32/direct3d10/d3d10-graphics-programming-guide-resources-block-compression). BC1 to RGBA8 expands eightfold before staging overhead. The fallback allows over-budget idle textures to retire after 120 frames instead of 600. Measure reuploads, memory and frame times before accepting this provisional threshold.
