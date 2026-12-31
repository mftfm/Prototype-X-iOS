"""Apple submission, resolves and pipeline persistence on the pinned renderer."""
from apple_phase2 import once


def system(text):
    anchor = "#include <chrono>"
    text = once(text, anchor, anchor + '''
#include "PrototypeFramePolicy.h"
#if defined(__APPLE__) && defined(__ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__)
extern "C" uint32_t PXThermalState();
#endif''')
    anchor = "  std::atomic<uint64_t> vblanks_{0};"
    text = once(text, anchor, anchor + """
  std::mutex px_vblank_mutex;
  std::condition_variable px_vblank_signal;
  std::atomic<unsigned> px_hz{60};
  px_frame::ThermalPacing px_thermal;""")
    anchor = "    if (running_.exchange(false)) {"
    text = once(text, anchor, anchor + """
      {
        std::lock_guard<std::mutex> lock(px_vblank_mutex);
        px_vblank_signal.notify_all();
      }""")
    anchor = "    const double hz = std::max(1.0, double(float(mode.refresh_rate)));"
    text = once(text, anchor, anchor + """
    px_hz.store(unsigned(std::min(hz, 240.0) + 0.5), std::memory_order_relaxed);""")
    text = once(text, "        vblanks_.fetch_add(1, std::memory_order_release);", """        {
          std::lock_guard<std::mutex> lock(px_vblank_mutex);
          vblanks_.fetch_add(1, std::memory_order_release);
        }
        px_vblank_signal.notify_one();""")
    anchor = "    const uint32_t min_vblanks = REXCVAR_GET(p2_min_frame_vblanks);"
    text = once(text, anchor, """    uint32_t min_vblanks = REXCVAR_GET(p2_min_frame_vblanks);
#if defined(__APPLE__) && defined(__ENVIRONMENT_IPHONE_OS_VERSION_MIN_REQUIRED__)
    auto previous = px_thermal.level;
    const auto hz = px_hz.load(std::memory_order_relaxed);
    min_vblanks = px_thermal.update(min_vblanks, PXThermalState(), hz);
    if (previous != px_thermal.level)
      REXLOG_WARN("[apple-thermal] level={} virtual_hz={} vblanks={}",
                  px_thermal.level, hz, min_vblanks);
#endif""")
    return once(text, """      while (vblanks_.load(std::memory_order_acquire) < target &&
             running_.load(std::memory_order_acquire) && Clock::now() < limit) {
        rex::thread::Sleep(std::chrono::microseconds(250));
      }""", """      {
        std::unique_lock<std::mutex> lock(px_vblank_mutex);
        px_vblank_signal.wait_until(lock, limit, [&] {
          return vblanks_.load(std::memory_order_acquire) >= target ||
                 !running_.load(std::memory_order_acquire);
        });
      }""")


def renderer(text):
    anchor = '#include "native_textures.h"'
    text = once(text, anchor, anchor + '\n#include "PrototypeFramePolicy.h"')
    text = resource_safety(bindings(text))
    anchor = "  bool in_pass = false;"
    text = once(text, anchor, anchor + """
  px_frame::DepthRepeat px_depth;
  uint32_t px_empty = 0, px_duplicates = 0, px_direct = 0, px_null = 0;
  uint32_t px_deferred = 0, px_inline_depth = 0;""")
    text = once(text, "      in_pass = false;", """      px_depth = {};
      in_pass = false;""")
    # Decide after setup has identified the next attachments, before allocating
    # indices/streams or obtaining any command-buffer-local handles.
    start = text.index("#if defined(__APPLE__)\n  // A full scene may contain thousands")
    stop = text.index("#endif", start) + len("#endif")
    text = text[:start] + text[stop:]
    anchor = "  // Indices.\n  BeginRecording();"
    text = once(text, anchor, """  // Setup has already excluded vertex/pixel memory exports.
  if (!occlusion.open_count() && occlusion_batch_index == QueryTracker::invalid && !capture_all &&
      (!st.scissor.extent[0] || !st.scissor.extent[1])) {
    ++px_empty;
    return;
  }
#if defined(__APPLE__)
  const auto batch_limit = std::clamp(REXCVAR_GET(proto_apple_draw_batch), 64u, 256u);
  if (submission_draws >= batch_limit) {
    bool same = in_pass && targets.depth == pass.depth;
    for (unsigned i = 0; same && i < 4; ++i) same = targets.color[i] == pass.color[i];
    const bool busy = frame_draw_count >= 1200 || stats().frame_draws >= 1200;
    if (px_frame::split(submission_draws, batch_limit,
                        REXCVAR_GET(proto_apple_tile_batches), in_pass, busy, same)) {
      Submit();
    } else {
      ++px_deferred;
    }
  }
#endif
""" + anchor)
    anchor = "  if (profile_draws && profile_frame) {\n    // Its own segment:"
    text = once(text, anchor, """  // A second identical depth-only rasterization is idempotent. No
  // material, stencil, occlusion, texture read, index or binding changes.
  const bool pure_depth = targets.depth && !ps && !targets.color[0] &&
      !targets.color[1] && !targets.color[2] && !targets.color[3] &&
      !st.counts[0] && st.depth_control.z_enable && st.depth_control.z_write_enable &&
      !st.depth_control.stencil_enable && !occlusion.open_count() && !capture_all &&
      occlusion_batch_index == QueryTracker::invalid &&
      !profile_draws && !use_static_constants;
  if (px_depth.discard(pure_depth, (d.flags & ~uint32_t(kDrawIndexed)) != 0,
                       d.count, host_indexed)) {
    ++px_duplicates;
    return;
  }
""" + anchor)
    anchor = "  ++stats().resolves;\n\n  BeginRecording();"
    text = once(text, anchor, """  if (copy_control.copy_command == xenos::CopyCommand::kNull &&
      !copy_control.depth_clear_enable && !copy_control.color_clear_enable &&
      !capture_all && !occlusion.open_count() && occlusion_batch_index == QueryTracker::invalid) {
    ++px_null;
    return;
  }
  // Keep clear-only shadow and depth prepasses on tile when the entire
  // rectangle fits the currently bound depth target. No resolve or alias.
  if (is_depth && copy_control.copy_command == xenos::CopyCommand::kNull &&
      copy_control.depth_clear_enable && !copy_control.color_clear_enable &&
      in_pass && pass.depth && !pass.color[0] && !pass.color[1] && !pass.color[2] &&
      !pass.color[3] && !capture_all && !occlusion.open_count() &&
      occlusion_batch_index == QueryTracker::invalid &&
      x0 >= 0 && y0 >= 0 && uint64_t(x1) * sample_x <= pass_extent.width &&
      uint64_t(y1) * sample_y <= pass_extent.height) {
    const auto di = r.Get<reg::RB_DEPTH_INFO>();
    const RenderTargetKey key{uint32_t(di.depth_base), surface_info.surface_pitch * sample_x,
                              uint32_t(di.depth_format), msaa, 1};
    if (pass.depth->key == key) {
      VkClearAttachment clear{};
      clear.aspectMask = VK_IMAGE_ASPECT_DEPTH_BIT;
      if (HasStencil(pass.depth->format)) clear.aspectMask |= VK_IMAGE_ASPECT_STENCIL_BIT;
      const uint32_t value = r[rex::graphics::XE_GPU_REG_RB_DEPTH_CLEAR];
      clear.clearValue.depthStencil.depth = di.depth_format == xenos::DepthRenderTargetFormat::kD24FS8
          ? xenos::Float20e4To32(value >> 8) : xenos::UNorm24To32(value >> 8);
      clear.clearValue.depthStencil.stencil = value & 255;
      VkClearRect rect{};
      rect.rect.offset = {x0 * int32_t(sample_x), y0 * int32_t(sample_y)};
      rect.rect.extent = {uint32_t(x1-x0) * sample_x, uint32_t(y1-y0) * sample_y};
      rect.layerCount = 1;
      dfn().vkCmdClearAttachments(cmd(), 1, &clear, 1, &rect);
      px_depth = {};
      resolve_barrier_pending = true;
      ++px_inline_depth;
      ++stats().resolves;
      return;
    }
  }
""" + anchor)
    # Same-format RGBA8 copies preserve all bits, including alpha. Both images
    # have transfer usage and the existing resolve barriers cover this branch.
    anchor = "      } else if (!msaa && textures.StorageCapable(dest->format) &&"
    text = once(text, anchor, """      } else if (px_frame::identity_copy(!msaa && source->samples == VK_SAMPLE_COUNT_1_BIT,
                     sample_x, sample_y, resolve_scale, resolve_clamp,
                     source->format == VK_FORMAT_R8G8B8A8_UNORM && source->format == dest->format,
                     source->image != dest->image) &&
                 uint64_t(x0) + width <= std::min(source->width, dest->width) &&
                 uint64_t(y0) + height <= std::min(source->height, dest->height)) {
        // A newly allocated destination may have just been cleared. A
        // recycled one may still be read by a shader or transfer.
        VkMemoryBarrier before = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, nullptr,
            VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT | VK_ACCESS_TRANSFER_WRITE_BIT |
            VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT,
            VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT};
        constexpr VkPipelineStageFlags consumers = VK_PIPELINE_STAGE_VERTEX_SHADER_BIT |
            VK_PIPELINE_STAGE_FRAGMENT_SHADER_BIT | VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT |
            VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT | VK_PIPELINE_STAGE_TRANSFER_BIT;
        dfn().vkCmdPipelineBarrier(c, consumers, VK_PIPELINE_STAGE_TRANSFER_BIT,
                                   0, 1, &before, 0, nullptr, 0, nullptr);
        VkImageCopy region = {};
        region.srcSubresource = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1};
        region.dstSubresource = region.srcSubresource;
        region.srcOffset = region.dstOffset = {x0, y0, 0};
        region.extent = {width, height, 1};
        Extra(device).vkCmdCopyImage(c, source->image, VK_IMAGE_LAYOUT_GENERAL, dest->image,
                                    VK_IMAGE_LAYOUT_GENERAL, 1, &region);
        VkMemoryBarrier after = {VK_STRUCTURE_TYPE_MEMORY_BARRIER, nullptr,
            VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT,
            VK_ACCESS_TRANSFER_READ_BIT | VK_ACCESS_TRANSFER_WRITE_BIT |
            VK_ACCESS_SHADER_READ_BIT | VK_ACCESS_SHADER_WRITE_BIT |
            VK_ACCESS_COLOR_ATTACHMENT_READ_BIT | VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT};
        dfn().vkCmdPipelineBarrier(c, VK_PIPELINE_STAGE_TRANSFER_BIT, consumers,
                                   0, 1, &after, 0, nullptr, 0, nullptr);
        probe_path = 6;
        ++px_direct;
""" + anchor)
    anchor = "      narrow_passes = reduced_samples = 0;"
    text = once(text, anchor, anchor + """
      REXLOG_WARN("[apple-work] empty={} repeat_depth={} direct_rgba={} null_resolve={} deferred_draws={} inline_depth={}",
                  px_empty, px_duplicates, px_direct, px_null, px_deferred, px_inline_depth);
      px_empty = px_duplicates = px_direct = px_null = px_deferred = px_inline_depth = 0;""")
    return warmup(cache(text))


def cache(text):
    # The loaded bytes are MoltenVK's serialized shader cache. Independently
    # retain the renderer's pipeline-key prewarm file.
    anchor = "  size_t driver_cache_saved_size = 0;"
    text = once(text, anchor, """  std::atomic<uint64_t> px_saved_digest{0};
  std::atomic<bool> px_cache_retry{false};
  std::chrono::steady_clock::time_point px_last_attempt{};""")
    anchor = "  if (newer.size() > data.size()) {"
    text = once(text, anchor, """  VkPhysicalDeviceProperties physical{};
  im.device->vulkan_instance()->functions().vkGetPhysicalDeviceProperties(
      im.device->physical_device(), &physical);
  auto valid = [&](const auto& blob) {
    return px_frame::compatible(blob.data(), blob.size(), physical.vendorID,
                                physical.deviceID, physical.pipelineCacheUUID);
  };
  if (!valid(data)) data.clear();
  if (!valid(newer)) newer.clear();
  std::error_code temp_error, file_error;
  auto temp_time = std::filesystem::last_write_time(temporary, temp_error);
  auto file_time = std::filesystem::last_write_time(im.driver_cache_path, file_error);
  if (!newer.empty() && (data.empty() || (!temp_error && !file_error && temp_time > file_time))) {""")
    text = once(text, "  im.driver_cache_saved_size = data.size();", """  if (!data.empty()) im.px_saved_digest.store(XXH3_64bits(data.data(), data.size()));
  REXLOG_WARN("[apple-cache] accepted_bytes={}", data.size());""")
    text = once(text, """  if (!driver_cache_path.empty() && stats().pipelines_created != pipelines_at_last_save &&
      now - last_pipeline_time > std::chrono::seconds(5) && !driver_cache_writing.load()) {""",
                """  if (!driver_cache_path.empty() && !driver_cache_writing.load() &&
      (stats().pipelines_created != pipelines_at_last_save || px_cache_retry.load()) &&
      now - px_last_attempt > std::chrono::seconds(15) &&
      now - last_pipeline_time > std::chrono::seconds(5)) {
    px_last_attempt = now;""")
    text = once(text, "  pipelines_at_last_save = stats().pipelines_created;", """  pipelines_at_last_save = stats().pipelines_created;
  px_cache_retry.store(true);""")
    text = once(text, "size < 32 || size == driver_cache_saved_size", "size < 32 || size > (128u << 20)")
    text = once(text, """  data->resize(size);
  driver_cache_saved_size = size;""", """  if (size < 32 || size > data->size()) return;
  data->resize(size);""")
    anchor = '    rex::thread::set_current_thread_name("GPU cache save");'
    text = once(text, anchor, anchor + """
    const auto digest = XXH3_64bits(data->data(), data->size());
    if (digest == px_saved_digest.load()) {
      px_cache_retry.store(false);
      driver_cache_writing = false;
      return;
    }""")
    text = once(text, """      const uint64_t header[] = {kDriverCacheMagic, uint64_t(data->size()),
                                 XXH3_64bits(data->data(), data->size())};""",
                """      const uint64_t header[] = {kDriverCacheMagic, uint64_t(data->size()), digest};""")
    return once(text, """        std::filesystem::remove(path, error);
        std::filesystem::rename(temporary, path, error);""", """        // Atomic replacement on iOS. Never unlink the last good cache first.
        std::filesystem::rename(temporary, path, error);
        if (!error) {
          px_saved_digest.store(digest);
          px_cache_retry.store(false);
        }""")


def bindings(text):
    # Derive the immutable slot mask once per setup. The binding key still
    # hashes all six live register words for every used slot on every draw.
    anchor = "    uint64_t plain_slots = 0;"
    text = once(text, anchor, anchor + "\n    uint32_t px_slot_mask = 0;")
    start = text.index("  uint32_t slot_mask = 0;\n  for (const VulkanShader* shader : stage_shaders)")
    end = text.index("  uint64_t tb_key =", start)
    gather = text[start:end]
    text = once(text, gather, "  const uint32_t slot_mask = st.px_slot_mask;\n")
    anchor = "  st.layout = GetPipelineLayout(st.counts[0], st.counts[1], st.counts[2], st.counts[3]);"
    text = once(text, anchor, gather + "  st.px_slot_mask = slot_mask;\n" + anchor)
    start = text.index("    if (d.flags & kDrawSharedSet) {")
    end = text.index("    if (d.flags & kDrawViewport)", start)
    return once(text, text[start:end], """    static_assert(SpirvShaderTranslator::kDescriptorSetSharedMemoryAndEdram == 0 &&
                  SpirvShaderTranslator::kDescriptorSetConstants == 1 &&
                  SpirvShaderTranslator::kDescriptorSetTexturesVertex == 2 &&
                  SpirvShaderTranslator::kDescriptorSetTexturesPixel == 3);
    static_assert(kDrawSharedSet == 2 && kDrawConstants == 4 &&
                  kDrawTexturesVertex == 8 && kDrawTexturesPixel == 16);
    px_frame::bind_sets((d.flags >> 1) & 15, d,
        [&](uint32_t first, uint32_t count, const VkDescriptorSet* sets, bool constants) {
          const bool dynamic = constants && !use_static_constants;
          f.vkCmdBindDescriptorSets(c, VK_PIPELINE_BIND_POINT_GRAPHICS, d.layout, first,
              count, sets, dynamic ? SpirvShaderTranslator::kConstantBufferCount : 0u,
              dynamic ? d.offsets : nullptr);
        });
""")


def warmup(text):
    # The driver's serialized MSL data is tens of MiB. Both queries and the
    # allocation belong on the joined writer, not inside Swap. The cache uses
    # Vulkan's default internal synchronization. Retry VK_INCOMPLETE next save.
    begin = text.index("  size_t size = 0;", text.index("void Renderer::Impl::SaveDriverCache()"))
    end = text.index("  driver_cache_writing = true;", begin)
    snapshot = text[begin:end]
    text = once(text, snapshot, "")
    text = once(text, "driver_cache_writer = std::thread([this, data, path]() {",
                "driver_cache_writer = std::thread([this, path]() {")
    anchor = '    rex::thread::set_current_thread_name("GPU cache save");'
    text = once(text, anchor, anchor + """
    struct Finish {
      std::atomic<bool>& flag;
      ~Finish() { flag.store(false); }
    } finish{driver_cache_writing};
""" + "\n".join("  " + line for line in snapshot.splitlines()))
    text = once(text, "      driver_cache_writing = false;\n      return;", "      return;")
    text = once(text, "    driver_cache_writing = false;\n  });", "  });")
    anchor = "  // Called before the guest runs, so the ring thread is not using the old one."
    text = once(text, anchor, anchor + """
  if (im.driver_cache_writer.joinable()) im.driver_cache_writer.join();""")
    # Keep the loader's phase-one shader ownership rules. Jobs consume only
    # handles after their layouts are ready. Keep at most two workers, and
    # join before destroying any of the temporary layouts or geometry modules.
    anchor = "  rex::thread::set_current_thread_name(\"GPU prewarm\");"
    text = once(text, anchor, anchor + "\n" + WARM_ORDER)
    anchor = "  std::mutex prewarm_mutex;"
    text = once(text, anchor, anchor + """
  std::condition_variable px_warm_ready;
  std::unordered_set<uint64_t> px_foreground, px_compiling;
  uint32_t px_joined = 0, px_cold = 0;""")
    anchor = "  if (pending_pipelines.count(hash)) {"
    text = once(text, anchor, """  if (prewarm_thread.joinable() && (prewarm_key_hashes.count(hash) ||
      key.ps_hash == UINT64_C(0x79CD7A11F5EF092E))) {
    // A hit can arrive between DrainPrewarmed and this lock. Serialize claims,
    // never Vulkan calls. No draw is dropped on a miss or on a worker failure.
    std::unique_lock<std::mutex> lock(prewarm_mutex);
    px_foreground.insert(hash);
    if (px_compiling.count(hash)) {
      ++px_joined;
      px_warm_ready.wait(lock, [&] { return !px_compiling.count(hash); });
    }
    lock.unlock();
    DrainPrewarmed();
    auto ready = pipelines.find(hash);
    if (ready != pipelines.end()) return ready->second;
  }
""" + anchor)
    anchor = "  stats().pipeline_ns += NowNs() - pipeline_start;"
    text = once(text, anchor, anchor + "\n  ++px_cold;")
    anchor = "  uint32_t created = 0, skipped = 0;"
    text = once(text, anchor, """  uint32_t skipped = 0;
  std::vector<PipelineJob> px_jobs;
  px_jobs.reserve(keys.size());""")
    begin = text.index("    VkPipeline pipeline = CreatePipeline(job);", text.index("  px_jobs.reserve(keys.size());"))
    end = text.index("  for (auto& [id, layout] : layouts)", begin)
    text = once(text, text[begin:end], """    px_jobs.push_back(job);
  }
""" + WARM_WORKERS + """
  REXLOG_WARN("[apple-warm] loaded={} prepared={} created={} elapsed_ms={}",
              keys.size(), px_jobs.size(), created, (NowNs() - start) / 1000000);
""")
    anchor = "      narrow_passes = reduced_samples = 0;"
    return once(text, anchor, anchor + """
      REXLOG_WARN("[apple-warm] hits_total={} joined={} cold={} known={}",
                  stats().prewarm_pipelines, px_joined, px_cold, prewarm_keys.size());
      px_joined = px_cold = 0;""")


WARM_WORKERS = """  std::atomic<size_t> next_job{0};
  std::atomic<uint32_t> created_count{0};
  auto build = [&] {
    while (!prewarm_stop.load(std::memory_order_relaxed)) {
      const auto i = next_job.fetch_add(1, std::memory_order_relaxed);
      if (i >= px_jobs.size()) break;
      const auto& job = px_jobs[i];
      {
        std::lock_guard<std::mutex> lock(prewarm_mutex);
        if (px_foreground.count(job.hash)) continue;
        px_compiling.insert(job.hash);
      }
      VkPipeline pipeline = CreatePipeline(job);
      if (pipeline) ++created_count;
      {
        std::lock_guard<std::mutex> lock(prewarm_mutex);
        prewarm_completed.emplace_back(job.hash, pipeline);
        prewarm_completed_count.fetch_add(1, std::memory_order_release);
        px_compiling.erase(job.hash);
      }
      px_warm_ready.notify_all();
    }
  };
  std::thread helper;
  if (px_jobs.size() >= 16) helper = std::thread(build);
  build();
  if (helper.joinable()) helper.join();
  const uint32_t created = created_count.load();"""


# Only reorder the worker's private queue. Never guess a color mode for a
# legacy key, and leave the full persistent list available for preset changes.
WARM_ORDER = """  using WarmMod = SpirvShaderTranslator::Modification;
  auto scene_export = [](const PipelineKey& key) {
    return bool(key.ps_modification & WarmMod::kFSINoDepthLateInterlock);
  };
  if (!single_scene) {
    keys.erase(std::remove_if(keys.begin(), keys.end(), scene_export), keys.end());
  }
  // Legacy caches only know the generic glyph program. Predict neutral
  // companions locally, never replace a key. The draw must independently
  // select the identical full key before a predicted pipeline can be used.
  constexpr uint64_t text_hash = UINT64_C(0x79CD7A11F5EF092E);
  if (specialize_signs) {
    const size_t existing = keys.size();
    unsigned extra = 0;
    for (size_t i = 0; i < existing && extra < 8; ++i) {
      auto candidate = keys[i];
      if (candidate.ps_hash != text_hash || (candidate.ps_modification & WarmMod::kPlainMask) ||
          (candidate.texture_signs[0] & 255u)) continue;
      candidate.ps_modification |= WarmMod::PlainSlot(0);
      if (std::none_of(keys.begin(), keys.end(), [&](const PipelineKey& other) {
            return std::memcmp(&candidate, &other, sizeof(candidate)) == 0;
          })) {
        keys.push_back(candidate);
        ++extra;
      }
    }
  }
  auto priority = [&](const PipelineKey& key) {
    if (key.ps_hash == UINT64_C(0x79CD7A11F5EF092E)) return 0;
    if (!key.depth_format) return 1;
    if (scene_export(key)) return 2;
    return 3;
  };
  std::stable_sort(keys.begin(), keys.end(), [&](const PipelineKey& a, const PipelineKey& b) {
    return priority(a) < priority(b);
  });"""


def resource_safety(text):
    # Address reuse within a frame can preserve the first 16 dwords and
    # change later instructions. Use the same full key as the prewarm cache.
    start = text.index("  struct KnownShader {")
    end = text.index("  VulkanShader* active_vs", start)
    text = once(text, text[start:end], "")
    start = text.index("  // The game switches shaders for most draws")
    end = text.index("  auto& shaders = impl_->shaders;", start)
    text = once(text, text[start:end], """  (void)guest_address;
  const uint64_t hash = XXH3_64bits(ucode, size_t(dword_count) * sizeof(uint32_t));
""")
    text = once(text, """  if (location) {
    impl_->shaders_by_location[location] = {shader, sample, impl_->frame, head};
  }
""", "")
    # Vulkan allows trying another pool on fragmentation or exhaustion.
    # Never retry an OOM/device error or repeat a failed fresh allocation.
    for index, pools in (("set_pool_used", "set_pools"),
                         ("s.descriptor_pool_used", "s.descriptor_pools")):
        anchor = f"      if ({index} >= {pools}.size()) {{"
        text = once(text, anchor, f"      const bool fresh = {index} >= {pools}.size();\n      if (fresh) {{")
        anchor = """      if (dfn().vkAllocateDescriptorSets(vk, &info, &set) == VK_SUCCESS) {
        return set;
      }
      ++""" + index + ";"
        text = once(text, anchor, """      const VkResult result = dfn().vkAllocateDescriptorSets(vk, &info, &set);
      if (result == VK_SUCCESS) return set;
      if (fresh || (result != VK_ERROR_OUT_OF_POOL_MEMORY && result != VK_ERROR_FRAGMENTED_POOL)) {
        if (fresh) {
          dfn().vkDestroyDescriptorPool(vk, info.descriptorPool, nullptr);
          """ + pools + """.pop_back();
        }
        static std::atomic<unsigned> failures{0};
        if (failures.fetch_add(1, std::memory_order_relaxed) < 4)
          REXLOG_ERROR("[apple-pool] descriptor allocation failed result={} fresh={}", int(result), fresh);
        return VK_NULL_HANDLE;
      }
      ++""" + index + ";")
    # Both shader stages must refer to one pool generation. Rolling over
    # between stages lets a stale vertex set survive retirement in the cache.
    text = once(text, """      if (texture_set_cache.size() >= 16384) {
        FlushSetCache();
      }
""", "")
    anchor = "    tb = TextureBindings();"
    return once(text, anchor, """    if (texture_set_cache.size() > 16384u - 2u) FlushSetCache();
""" + anchor)
