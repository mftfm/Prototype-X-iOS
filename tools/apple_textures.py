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
    edit('  kDXT3A,', '  kDXT3A,\n  kDecodeBC1, kDecodeBC1Packed, kDecodeBC2, kDecodeBC3, kDecodeBC4, kDecodeBC4S,\n'
         '  kDecodeBC5, kDecodeBC5S, kDecodeDXT3A,')
    edit('  kDXT3A,', '  kDXT3A, kExpand565, kExpand1555, kExpand4444, kWhiteMask,')
    edit('struct TextureCache::Impl {', '''struct TextureCache::Impl {
  bool native_bc = false, compact_bc1 = false, pack565 = false, pack1555 = false, pack4444 = false;
  prototype_bc::AtlasBudget atlas_budget, mono_budget{6, 4u << 20}, movie_budget{3, 2u << 20};
  prototype_bc::AtlasBudget icon_budget{4, 2u << 20};
  uint64_t atlas_uploads = 0, abandoned_streams = 0;''')
    anchor = '  im.upload_thread = std::thread([&im]() { im.UploadThread(); });'
    edit(anchor, '''  const auto& instance_fn = device->vulkan_instance()->functions();
  VkPhysicalDeviceFeatures available{};
  instance_fn.vkGetPhysicalDeviceFeatures(device->physical_device(), &available);
  im.native_bc = available.textureCompressionBC != VK_FALSE;
  auto usable = [&](VkFormat format) {
    constexpr VkFormatFeatureFlags needed = VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
        VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT | VK_FORMAT_FEATURE_TRANSFER_DST_BIT;
    VkFormatProperties props{};
    instance_fn.vkGetPhysicalDeviceFormatProperties(device->physical_device(), format, &props);
    return (props.optimalTilingFeatures & needed) == needed;
  };
  im.pack565 = usable(VK_FORMAT_R5G6B5_UNORM_PACK16);
  im.compact_bc1 = REXCVAR_GET(proto_apple_compact_bc1);
  im.pack1555 = usable(VK_FORMAT_A1R5G5B5_UNORM_PACK16);
  im.pack4444 = usable(VK_FORMAT_B4G4R4A4_UNORM_PACK16);
  if (im.native_bc) {
    for (VkFormat bc : {VK_FORMAT_BC1_RGBA_UNORM_BLOCK, VK_FORMAT_BC2_UNORM_BLOCK,
                        VK_FORMAT_BC3_UNORM_BLOCK, VK_FORMAT_BC4_UNORM_BLOCK,
                        VK_FORMAT_BC4_SNORM_BLOCK, VK_FORMAT_BC5_UNORM_BLOCK,
                        VK_FORMAT_BC5_SNORM_BLOCK}) {
      if (!usable(bc)) im.native_bc = false;
    }
  }
  if (!im.native_bc) REXLOG_WARN("[native] BC textures decoded during upload");
  REXLOG_WARN("[apple-textures] native BC={} 565={} 1555={} 4444={}",
              im.native_bc, im.pack565, im.pack1555, im.pack4444);
''' + anchor)
    anchor = '  HostFormat host_format = GetHostFormat(format);'
    edit(anchor, anchor + '''
  // Materialize the console 111W/111R masks on the fallback device.
  // Leave native BC devices, movies, signed views and other swizzles alone.
  const bool white_mask = !im.native_bc && !is_signed && base_page && !mip_max_level &&
      !depth_minus_1 && width_minus_1 < 1024 && height_minus_1 < 1024 &&
      fetch.dimension == xenos::DataDimension::k2DOrStacked &&
      (format == xenos::TextureFormat::k_8 || format == xenos::TextureFormat::k_8_A ||
       format == xenos::TextureFormat::k_8_B) &&
      GuestToHostSwizzle(fetch.swizzle, kSwizzleRRRR) == XE_GPU_MAKE_TEXTURE_SWIZZLE(1, 1, 1, R);
  if (white_mask) {
    host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, Conversion::kWhiteMask,
                   kSwizzleRGBA, false, 4};
  }
  // DXT3A has only eight guest bytes but its native BC2 expansion writes
  // sixteen. Use R8 on every device to avoid overlapping adjacent blocks.
  const bool signed_bc = !im.native_bc && is_signed &&
                         host_format.compressed && host_format.snorm != VK_FORMAT_UNDEFINED;
  if (host_format.conversion == Conversion::kSwapRB565 && !im.pack565) {
    host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, Conversion::kExpand565,
                   kSwizzleRGBB, false, 4};
  } else if (host_format.conversion == Conversion::kSwapRB1555 && !im.pack1555) {
    host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, Conversion::kExpand1555,
                   kSwizzleRGBA, false, 4};
  } else if (host_format.conversion == Conversion::kRGBA4ToBGRA4 && !im.pack4444) {
    host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, Conversion::kExpand4444,
                   kSwizzleRGBA, false, 4};
  } else if (host_format.conversion == Conversion::kDXT3A) {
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
        if (codec == Conversion::kDecodeBC1 && im.pack1555 && base_page && mip_page &&
            fetch.dimension == xenos::DataDimension::k2DOrStacked && !depth_minus_1 &&
            mip_max_level >= 3 && width_minus_1 >= 255 && height_minus_1 >= 255 &&
            im.compact_bc1) {
          host_format = {VK_FORMAT_A1R5G5B5_UNORM_PACK16, VK_FORMAT_UNDEFINED,
                         Conversion::kDecodeBC1Packed, swizzle, false, 2};
        } else {
          host_format = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_UNDEFINED, codec, swizzle, false, 4};
        }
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
         '  key.format = uint32_t(format) | (signed_bc ? 0x80000000u : 0u) | (white_mask ? 0x40000000u : 0u);')
    # Reuse the renderer's retirement and memo invalidation path. Only trim
    # idle images over budget, never pending transfers or the active set.
    anchor = 'if (IdleTextureExpired(frame, texture->last_used_frame, bool(texture->stream)))'
    edit(anchor, """if (im.native_bc ? IdleTextureExpired(frame, texture->last_used_frame, bool(texture->stream))
                       : (!texture->stream && frame > texture->last_used_frame &&
                          frame - texture->last_used_frame > 120))""")
    anchor = '    case Conversion::kCTX1:'
    cases = '''    case Conversion::kWhiteMask:
      prototype_bc::white_mask(in, SwapXor(endian), out);
      break;
    case Conversion::kExpand565:
    case Conversion::kExpand1555:
    case Conversion::kExpand4444: {
      uint16_t pixel;
      prototype_bc::copy_guest(&pixel, in, 2, SwapXor(endian));
      using Packed = prototype_bc::Packed;
      prototype_bc::packed_rgba(conversion == Conversion::kExpand565 ? Packed::RGB565 :
                                conversion == Conversion::kExpand1555 ? Packed::ARGB1555 :
                                Packed::RGBA4444, pixel, out);
      break;
    }
'''
    for fmt in ('BC1', 'BC1Packed', 'BC2', 'BC3', 'BC4', 'BC4S', 'BC5', 'BC5S', 'DXT3A'):
        size = 16 if fmt in ('BC2', 'BC3', 'BC5', 'BC5S') else 8
        cases += f'''    case Conversion::kDecode{fmt}: {{
      alignas(16) uint8_t block[{size}];
      prototype_bc::copy_guest(block, in, sizeof(block), SwapXor(endian));
      prototype_bc::decode(prototype_bc::Format::{fmt}, block, out, out_row_pitch);
      break;
    }}
'''
    edit(anchor, cases + anchor)
    old = 'texture_conversion::CopySwapBlock(endian, &v, in, 2);'
    if text.count(old) != 3:
        raise ValueError("packed texel swap anchors changed")
    text = text.replace(old, 'prototype_bc::copy_guest(&v, in, 2, SwapXor(endian));')
    edit('    case Conversion::kCTX1:\n      texture_conversion::ConvertTexelCTX1ToR8G8(endian, out, in, out_row_pitch);\n      break;',
         '''    case Conversion::kCTX1: {
      alignas(16) uint8_t block[8];
      prototype_bc::copy_guest(block, in, sizeof(block), SwapXor(endian));
      texture_conversion::ConvertTexelCTX1ToR8G8(xenos::Endian::kNone, out, block, out_row_pitch);
      break;
    }''')
    anchor = 'REXCVAR_DEFINE_BOOL(p2_native_resolve_format_alternates,'
    edit(anchor, '''REXCVAR_DEFINE_BOOL(proto_apple_compact_bc1, false, "Prototype",
                    "Reduce storage for large mipmapped BC1 fallback textures")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
''' + anchor)
    anchor = '  Impl::Checked& checked = im.checked[key_hash];'
    edit(anchor, '''  const bool mono = base_page && !mip_max_level && layers == 1 &&
      fetch.dimension == xenos::DataDimension::k2DOrStacked &&
      (format == xenos::TextureFormat::k_8 || format == xenos::TextureFormat::k_8_A ||
       format == xenos::TextureFormat::k_8_B);
  const bool movie = mono && !fetch.tiled &&
      ((width == 1280 && height == 720) || (width == 640 && height == 360));
''' + anchor)
    anchor = 'checked.base.Check(base_data, base_size, im.frame, key_hash, stats_.hash_bytes)'
    edit(anchor, 'mono ? checked.base.CheckExact(base_data, base_size, stats_.hash_bytes) : ' + anchor)
    edit('  const uint64_t valid_until =', '  const uint64_t valid_until = mono ? im.frame :')
    # An alpha atlas drawn once into a retained menu surface must be valid on
    # its first use. Never stall the frame on a whole scene of streamed mips.
    edit('  im.sync_bytes_left = im.sync_frame_bytes;',
         '  im.sync_bytes_left = im.sync_frame_bytes;\n  im.atlas_budget = {}; im.mono_budget = {6, 4u << 20}; im.movie_budget = {3, 2u << 20}; im.icon_budget = {4, 2u << 20};')
    anchor = '    if (!reuse_image && !force_upload_now && total >= kStreamBytes) {'
    edit(anchor, '''    VkDeviceSize staging_offset = 0;
    uint8_t* staging = nullptr;
    if (!reuse_image && !force_upload_now && base_page &&
        fetch.dimension == xenos::DataDimension::k2DOrStacked) {
      using F = xenos::TextureFormat;
      const bool alpha = format == F::k_8_8 || format == F::k_8 || format == F::k_8_A || format == F::k_8_B ||
          format == F::k_8_8_8_8 || format == F::k_8_8_8_8_A || format == F::k_4_4_4_4 ||
          format == F::k_1_5_5_5 || format == F::k_DXT1 || format == F::k_DXT2_3 ||
          format == F::k_DXT4_5 || format == F::k_DXT3A || format == F::k_DXT5A;
      auto& budget = movie ? im.movie_budget : mono ? im.mono_budget : im.atlas_budget;
      const bool mask = format == F::k_8 || format == F::k_8_A || format == F::k_8_B ||
          format == F::k_8_8 || format == F::k_DXT3A || format == F::k_DXT5A;
      if (budget.take(alpha, level_count, layers, total) ||
          im.icon_budget.take_icon(alpha, mask, width, height, level_count, layers, total)) {
        staging = upload.allocate(size_t(total), 16, staging_offset);
        if (staging) {
          ++im.atlas_uploads;
          force_upload_now = true;
        }
      }
    }
''' + anchor)
    edit('    VkDeviceSize staging_offset = 0;\n    uint8_t* staging = upload.allocate(size_t(total), 16, staging_offset);',
         '    if (!staging) staging = upload.allocate(size_t(total), 16, staging_offset);')
    edit('  uint32_t swizzle = GuestToHostSwizzle(fetch.swizzle, texture->host_format_swizzle);',
         '''  uint32_t swizzle = white_mask ? kSwizzleRGBA :
      GuestToHostSwizzle(fetch.swizzle, texture->host_format_swizzle);
  if (white_mask) {
    static const bool logged_mask = [] {
      REXLOG_WARN("[apple-ui] expanded guest alpha mask to RGBA");
      return true;
    }();
    (void)logged_mask;
  }''')
    # A previous resolve may have occupied this page before a block texture
    # was uploaded. Xenos cannot resolve directly to block-compressed formats.
    anchor = '  // A texture a resolve wrote: the image, not the memory.\n  if (fetch.dimension != xenos::DataDimension::k3D &&'
    edit(anchor, '''  const auto* fetch_info = FormatInfo::Get(rex::graphics::GetBaseFormat(fetch.format));
  if (base_page && fetch_info && fetch_info->block_width == 1 && fetch_info->block_height == 1 &&
      fetch.dimension != xenos::DataDimension::k3D &&''')
    edit('        dest.host_swizzle = host_swizzle;', '''        dest.host_swizzle = host_swizzle;
        im.ForgetAnswersAt(address, stats_);''')
    text = memory_source(text)
    return text


# The worker and GPU may read the same job across multiple submissions. Only
# the retired-staging queue knows when it is safe to reuse the mapped bytes.
STAGING_ALLOCATION = r"""
struct StreamAllocation {
  VkBuffer buffer = VK_NULL_HANDLE;
  VkDeviceMemory memory = VK_NULL_HANDLE;
  VkDeviceSize capacity = 0, bytes = 0;
  uint32_t type = 0;
  void* mapping = nullptr;
};
"""


STAGING_METHODS = r"""
  // Worker threads borrow and the deferred destruction thread returns. Never
  // hold the pool lock across a driver call, allocation or CPU untile.
  static constexpr VkDeviceSize kIdleUploadBytes = 4u << 20;
  std::mutex staging_mutex;
  StreamAllocation idle_uploads[8] = {};
  VkDeviceSize idle_bytes = 0;
  std::atomic<uint64_t> staging_hits{0}, staging_misses{0};

  void FreeUpload(StreamAllocation& a) {
    const auto& fn = device->functions();
    const auto d = device->device();
    if (a.mapping) fn.vkUnmapMemory(d, a.memory);
    if (a.buffer) fn.vkDestroyBuffer(d, a.buffer, nullptr);
    if (a.memory) fn.vkFreeMemory(d, a.memory, nullptr);
    a = {};
  }

  bool AcquireUpload(StreamAllocation& a, VkDeviceSize size) {
    if (texture_pool && size <= kIdleUploadBytes / 2) {
      std::lock_guard<std::mutex> guard(staging_mutex);
      StreamAllocation* best = nullptr;
      for (auto& entry : idle_uploads) {
        if (entry.buffer && entry.capacity >= size &&
            (!best || entry.capacity < best->capacity)) best = &entry;
      }
      if (best) {
        idle_bytes -= best->bytes;
        a = *best;
        *best = {};
        staging_hits.fetch_add(1, std::memory_order_relaxed);
        return true;
      }
    }
    staging_misses.fetch_add(1, std::memory_order_relaxed);
    a.capacity = size;
    if (!rex::ui::vulkan::util::CreateDedicatedAllocationBuffer(
            device, size, VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
            rex::ui::vulkan::util::MemoryPurpose::kUpload, a.buffer, a.memory,
            &a.type, &a.bytes)) return false;
    void* mapping = nullptr;
    if (device->functions().vkMapMemory(device->device(), a.memory, 0,
                                         VK_WHOLE_SIZE, 0, &mapping) != VK_SUCCESS) {
      FreeUpload(a);
      return false;
    }
    a.mapping = mapping;
    return true;
  }

  void RecycleUpload(StreamAllocation& a) {
    if (texture_pool && a.mapping && a.bytes <= kIdleUploadBytes / 2) {
      std::lock_guard<std::mutex> guard(staging_mutex);
      if (a.bytes <= kIdleUploadBytes - idle_bytes) {
        StreamAllocation* target = nullptr;
        for (auto& entry : idle_uploads) {
          if (!entry.buffer) { target = &entry; break; }
          // Keep the larger ranges when the entry cap is reached.
          if (entry.capacity < a.capacity &&
              (!target || entry.capacity < target->capacity)) target = &entry;
        }
        if (target) {
          idle_bytes = idle_bytes - target->bytes + a.bytes;
          std::swap(a, *target);
        }
      }
    }
    FreeUpload(a);
  }
"""


def memory_source(text):
    def edit(anchor, replacement):
        nonlocal text
        if text.count(anchor) != 1:
            raise ValueError("texture memory overlay anchor changed: " + anchor[:80])
        text = text.replace(anchor, replacement, 1)

    edit('struct StreamJob {', STAGING_ALLOCATION + 'struct StreamJob {')
    edit('''  VkBuffer staging_buffer = VK_NULL_HANDLE;
  VkDeviceMemory staging_memory = VK_NULL_HANDLE;''', '  StreamAllocation staging;')
    edit('  void StreamThread() {', STAGING_METHODS + '\n  void StreamThread() {')
    start = '        job->ok = rex::ui::vulkan::util::CreateDedicatedAllocationBuffer('
    end = '        RunUntile(job->untile);'
    edit(text[text.index(start):text.index(end)+len(end)], '''        job->ok = AcquireUpload(job->staging, job->staging_size);
      }
      if (job->ok) {
        job->untile.staging = static_cast<uint8_t*>(job->staging.mapping);
        RunUntile(job->untile);
        rex::ui::vulkan::util::FlushMappedMemoryRange(device, job->staging.memory,
            job->staging.type, 0, job->staging.bytes, job->staging_size);''')
    start = '  void DestroyStreamJob(StreamJob& job) {'
    end = '  struct RetiredStaging {'
    edit(text[text.index(start):text.index(end)],
         '  void DestroyStreamJob(StreamJob& job) { FreeUpload(job.staging); }\n\n')
    edit('upload.setup_commands, job.staging_buffer, pending.image,',
         'upload.setup_commands, job.staging.buffer, pending.image,')
    # Bursts of N completed uploads previously shifted the vector N times.
    edit('''  for (auto r = im.retired_staging.begin(); r != im.retired_staging.end();) {
    if (r->frame <= completed_frame) {
      std::shared_ptr<StreamJob> job = r->job;
      im.Reap([&im, job]() { im.DestroyStreamJob(*job); });
      r = im.retired_staging.erase(r);
    } else {
      ++r;
    }
  }''', '''  auto& uploads = im.retired_staging;
  uploads.erase(std::remove_if(uploads.begin(), uploads.end(), [&](const auto& retired) {
    if (retired.frame > completed_frame) return false;
    im.Reap([&im, job = retired.job]() { im.RecycleUpload(job->staging); });
    return true;
  }), uploads.end());''')
    edit('  im.retired_staging.clear();', '''  im.retired_staging.clear();
  for (auto& allocation : im.idle_uploads) im.FreeUpload(allocation);
  im.idle_bytes = 0;''')
    edit('    last = stats_;', '''    REXLOG_WARN("[apple-stream] staging_hits={} staging_misses={}",
                im.staging_hits.load(std::memory_order_relaxed),
                im.staging_misses.load(std::memory_order_relaxed));
    last = stats_;''')
    # A worker may finish after the final draw requesting its texture. Those
    # jobs own both mapped staging and an image, but can never become normal
    # eviction candidates until sampled again. Reap only published results.
    edit('    StreamJob& job = *pending.stream;', '''    pending.last_used_frame = im.frame;
    StreamJob& job = *pending.stream;''')
    anchor = '    uint64_t payload = 0;'
    edit(anchor, '''    for (auto it = im.textures.begin(); it != im.textures.end();) {
      auto& entry = *it->second;
      auto& job = entry.stream;
      if (!job || !prototype_bc::abandoned_stream(frame, entry.last_used_frame,
              job->done.load(std::memory_order_acquire))) {
        ++it;
        continue;
      }
      // No successful GetView ever exposed this entry to the GPU or memo.
      // DestroyLater also releases suballocated pool ranges on the reaper.
      im.DestroyLater(job->image, job->memory, {});
      im.Reap([&im, completed = job]() { im.DestroyStreamJob(*completed); });
      it = im.textures.erase(it);
      ++im.abandoned_streams;
    }
''' + anchor)
    # Avoid a 64 MiB reservation for the first small fallback allocation.
    # Keep the upstream native path's 64 MiB pool size.
    edit('  static constexpr VkDeviceSize kPoolBlockSize = VkDeviceSize(64) << 20;',
         '  VkDeviceSize pool_block_size = VkDeviceSize(64) << 20;')
    if text.count("kPoolBlockSize") != 4:
        raise ValueError("pool allocation anchors changed")
    text = text.replace("kPoolBlockSize", "pool_block_size")
    anchor = '  im.upload_thread = std::thread([&im]() { im.UploadThread(); });'
    edit(anchor, '''  im.pool_block_size = VkDeviceSize(im.native_bc ? 64 : 16) << 20;
''' + anchor)
    # Release the memory blocks themselves only after workers, GPU lifetime
    # tracking and all outstanding texture handles are drained.
    edit('  im.textures.clear();', '''  im.textures.clear();
  for (auto& block : im.pool_blocks) {
    if (block.memory) dfn.vkFreeMemory(d, block.memory, nullptr);
  }
  im.pool_blocks.clear();
  im.pool_owned.clear();''')
    # UIKit signals pressure. Only the ring may evict, and only the reaper
    # returns complete idle pool blocks after retirement. Keep indices stable.
    anchor = '#include "PrototypeBC.h"'
    edit(anchor, anchor + """
#if defined(__APPLE__) && defined(__ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__)
extern "C" bool PXConsumeMemoryWarning();
#endif""")
    anchor = '  std::vector<PoolBlock> pool_blocks;'
    edit(anchor, anchor + """
  unsigned px_trim_frames = 0;
  void TrimIdleMemory() {
    std::vector<VkDeviceMemory> release;
    {
      std::lock_guard<std::mutex> lock(pool_mutex);
      for (auto& b : pool_blocks) {
        if (!b.memory || b.free.size() != 1 || b.free.begin()->first != 0 ||
            b.free.begin()->second != pool_block_size) continue;
        release.push_back(b.memory);
        b = PoolBlock{};
      }
    }
    for (auto memory : release)
      device->functions().vkFreeMemory(device->device(), memory, nullptr);
    StreamAllocation unused[8] = {};
    {
      std::lock_guard<std::mutex> lock(staging_mutex);
      for (size_t i = 0; i < 8; ++i) {
        unused[i] = idle_uploads[i];
        idle_uploads[i] = {};
      }
      idle_bytes = 0;
    }
    for (auto& a : unused) if (a.buffer) FreeUpload(a);
    REXLOG_WARN("[apple-trim] released_blocks={} block_mib={}",
                release.size(), pool_block_size >> 20);
  }""")
    edit("""      pool_blocks.push_back(std::move(b));
      block = pool_blocks.size() - 1;""", """      block = 0;
      while (block < pool_blocks.size() && pool_blocks[block].memory) ++block;
      if (block == pool_blocks.size()) pool_blocks.push_back(std::move(b));
      else pool_blocks[block] = std::move(b);""")
    anchor = '  im.completed_frame = completed_frame;'
    edit(anchor, anchor + """
  bool pressure = false;
#if defined(__APPLE__) && defined(__ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__)
  pressure = PXConsumeMemoryWarning();
#endif
  if (pressure) im.px_trim_frames = 30;
  if (im.px_trim_frames && (pressure || im.px_trim_frames == 28 || im.px_trim_frames == 1))
    im.Reap([&im]() { im.TrimIdleMemory(); });
  if (im.px_trim_frames) --im.px_trim_frames;""")
    edit("  if (frame % 60 == 0) {", "  if (pressure || frame % 60 == 0) {")
    edit("      if (im.native_bc ? IdleTextureExpired", """      if (pressure ? (!texture->stream && texture->last_used_frame <= completed_frame &&
                      frame > texture->last_used_frame && frame - texture->last_used_frame > 30)
                   : im.native_bc ? IdleTextureExpired""")
    edit("      if (payload <= budget) break;", "      if (!pressure && payload <= budget) break;")
    anchor = '    last = stats_;'
    edit(anchor, '''    REXLOG_WARN("[apple-textures] live={} payload_mib={} retained_mib={} evicted={} "
                "atlas_uploads={} abandoned_streams={} pending={} unsupported={} streamed={}",
                im.textures.size(), im.cached_payload_bytes >> 20,
                REXCVAR_GET(p2_native_texture_cache_mb), im.cache_evictions,
                im.atlas_uploads, im.abandoned_streams, stats_.pending, stats_.unsupported, stats_.streamed);
''' + anchor)
    return text


def stage_textures(prototype, diffs):
    target = prototype / "src/native/native_textures.cpp"
    raw = target.read_bytes()
    before = raw.decode("utf8").replace("\r\n", "\n")
    import apple_glyphs
    after = apple_glyphs.textures(texture_source(before))
    header = Path(__file__).resolve().parents[1] / "ios/source-port/PrototypeBC.h"
    shutil.copyfile(header, target.with_name(header.name))
    target.write_text(after, encoding="utf8", newline="\n")
    patch = diffs / "prototype-native-textures.patch"
    path = "prototype/src/native/native_textures.cpp"
    patch.write_text("".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                     "a/" + path, "b/" + path)), encoding="utf8")
    return {"path": path, "before_sha256": hashlib.sha256(raw).hexdigest(),
            "after_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "diff": patch.name}
