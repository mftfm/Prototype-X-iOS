"""Adapt the pinned native texture cache before it computes staging sizes."""
from pathlib import Path
import difflib
import hashlib
import shutil


def texture_source(text):
    def edit(anchor, replacement):
        nonlocal text
        if text.count(anchor) != 1:
            raise ValueError("texture overlay anchor changed: " + anchor[:80])
        text = text.replace(anchor, replacement, 1)

    edit('#include "native_textures.h"', '#include "native_textures.h"\n#include "PrototypeBC.h"')
    edit('  kDXT3A,', '  kDXT3A,\n  kDecodeBC1, kDecodeBC2, kDecodeBC3, kDecodeBC4, kDecodeBC4S,\n'
         '  kDecodeBC5, kDecodeBC5S, kDecodeDXT3A,')
    edit('struct TextureCache::Impl {', 'struct TextureCache::Impl {\n  bool native_bc = false;')
    anchor = '  im.upload_thread = std::thread([&im]() { im.UploadThread(); });'
    edit(anchor, '''  const auto& instance_fn = device->vulkan_instance()->functions();
  VkPhysicalDeviceFeatures available{};
  instance_fn.vkGetPhysicalDeviceFeatures(device->physical_device(), &available);
  im.native_bc = available.textureCompressionBC != VK_FALSE;
  if (im.native_bc) {
    constexpr VkFormatFeatureFlags needed = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
        VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT | VK_FORMAT_FEATURE_TRANSFER_DST_BIT;
    for (VkFormat bc : {VK_FORMAT_BC1_RGBA_UNORM_BLOCK, VK_FORMAT_BC2_UNORM_BLOCK,
                        VK_FORMAT_BC3_UNORM_BLOCK, VK_FORMAT_BC4_UNORM_BLOCK,
                        VK_FORMAT_BC4_SNORM_BLOCK, VK_FORMAT_BC5_UNORM_BLOCK,
                        VK_FORMAT_BC5_SNORM_BLOCK}) {
      VkFormatProperties props{};
      instance_fn.vkGetPhysicalDeviceFormatProperties(device->physical_device(), bc, &props);
      if ((props.optimalTilingFeatures & needed) != needed) im.native_bc = false;
    }
  }
  if (!im.native_bc) REXLOG_WARN("[native] BC textures decoded during upload");
''' + anchor)
    anchor = '  HostFormat host_format = GetHostFormat(format);'
    edit(anchor, anchor + '''
  // DXT3A has only eight guest bytes but its native BC2 expansion writes
  // sixteen. Use R8 on every device to avoid overlapping adjacent blocks.
  const bool signed_bc = !im.native_bc && is_signed &&
                         host_format.compressed && host_format.snorm != VK_FORMAT_UNDEFINED;
  if (host_format.conversion == Conversion::kDXT3A) {
    host_format = {VK_FORMAT_R8_UNORM, VK_FORMAT_UNDEFINED, Conversion::kDecodeDXT3A,
                   kSwizzleRRRR, false, 1};
  } else if (!im.native_bc && host_format.compressed) {
    const auto swizzle = host_format.swizzle;
    switch (host_format.unorm) {
      case VK_FORMAT_BC1_RGBA_UNORM_BLOCK:
      case VK_FORMAT_BC2_UNORM_BLOCK:
      case VK_FORMAT_BC3_UNORM_BLOCK: {
        auto codec = host_format.unorm == VK_FORMAT_BC1_RGBA_UNORM_BLOCK ? Conversion::kDecodeBC1 :
                     host_format.unorm == VK_FORMAT_BC2_UNORM_BLOCK ? Conversion::kDecodeBC2 :
                     Conversion::kDecodeBC3;
        host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, codec, swizzle, false, 4};
        break;
      }
      case VK_FORMAT_BC4_UNORM_BLOCK:
        host_format = {signed_bc ? VK_FORMAT_R8_SNORM : VK_FORMAT_R8_UNORM, VK_FORMAT_UNDEFINED,
                       signed_bc ? Conversion::kDecodeBC4S : Conversion::kDecodeBC4, swizzle, false, 1};
        break;
      case VK_FORMAT_BC5_UNORM_BLOCK:
        host_format = {signed_bc ? VK_FORMAT_R8G8_SNORM : VK_FORMAT_R8G8_UNORM, VK_FORMAT_UNDEFINED,
                       signed_bc ? Conversion::kDecodeBC5S : Conversion::kDecodeBC5, swizzle, false, 2};
        break;
      default: host_format = {}; break;
    }
  }''')
    edit('  key.format = uint32_t(format);',
         '  key.format = uint32_t(format) | (signed_bc ? 0x80000000u : 0u);')
    # Reuse the renderer's retirement and memo invalidation path. Only trim
    # idle images over budget, never pending transfers or the active set.
    anchor = 'if (IdleTextureExpired(frame, texture->last_used_frame, bool(texture->stream)))'
    edit(anchor, """if (im.native_bc ? IdleTextureExpired(frame, texture->last_used_frame, bool(texture->stream))
                       : (!texture->stream && frame > texture->last_used_frame &&
                          frame - texture->last_used_frame > 120))""")
    anchor = '    case Conversion::kCTX1:'
    cases = ''
    for fmt in ('BC1', 'BC2', 'BC3', 'BC4', 'BC4S', 'BC5', 'BC5S', 'DXT3A'):
        cases += f'''    case Conversion::kDecode{fmt}: {{
      alignas(16) uint8_t block[16];
      texture_conversion::CopySwapBlock(endian, block, in, guest_bytes);
      prototype_bc::decode(prototype_bc::Format::{fmt}, block, out, out_row_pitch);
      break;
    }}
'''
    edit(anchor, cases + anchor)
    return text


def stage_textures(prototype, diffs):
    target = prototype / "src/native/native_textures.cpp"
    raw = target.read_bytes()
    before = raw.decode("utf8").replace("\r\n", "\n")
    after = texture_source(before)
    header = Path(__file__).resolve().parents[1] / "ios/source-port/PrototypeBC.h"
    shutil.copyfile(header, target.with_name(header.name))
    target.write_text(after, encoding="utf8", newline="\n")
    patch = diffs / "prototype-native-textures.patch"
    path = "prototype/src/native/native_textures.cpp"
    patch.write_text("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                     "a/" + path, "b/" + path)), encoding="utf8")
    return {"path": path, "before_sha256": hashlib.sha256(raw).hexdigest(),
            "after_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "diff": patch.name}
