"""Build 16 overlays on the verified guest read and render paths."""
from apple_phase2 import once


ARCHIVE_VIEW = r"""
// The guest opens the pack before looking for loose files. Only mutate the
// caller's returned span, after cache lookups and read-ahead have completed.
static bool PXPatchRange(uint8_t* dst, size_t offset, size_t count,
                         size_t start, const uint8_t* src, size_t length) {
  if (!count || offset >= start + length) return false;
  const size_t skip = offset < start ? start - offset : 0;
  if (skip >= count) return false;
  const size_t index = offset > start ? offset - start : 0;
  std::memcpy(dst + skip, src + index, std::min(count - skip, length - index));
  return true;
}

static unsigned PXFontMember(uint8_t* dst, size_t offset, size_t count,
                             size_t length_field, size_t start, const std::vector<uint8_t>& font) {
  const uint32_t n = uint32_t(font.size());
  const uint8_t length[] = {uint8_t(n >> 24), uint8_t(n >> 16), uint8_t(n >> 8), uint8_t(n)};
  unsigned result = PXPatchRange(dst, offset, count, length_field, length, sizeof(length)) ? 1 : 0;
  if (PXPatchRange(dst, offset, count, start, font.data(), font.size())) result |= 2;
  return result;
}

static unsigned PXFontView(uint8_t* dst, size_t offset, size_t count,
                           const std::vector<uint8_t>& font, const std::vector<uint8_t>& library) {
  if (font.size() != 101857 || library.size() != 116820) return 0;
  return PXFontMember(dst, offset, count, 6944, 34228224, font) |
         (PXFontMember(dst, offset, count, 1340, 34359296, library) << 3);
}
"""


def archive_read(text):
    text = once(text, "#include <cstring>", "#include <cstring>\n#include <cstdlib>\n#include <fstream>")
    start = "X_STATUS HostPathFile::ReadSync("
    end = "\n}\n\nX_STATUS HostPathFile::WriteSync("
    text = once(text, start, ARCHIVE_VIEW + "\n" + start)
    anchor = "  // No handle means a directory (see HostPathEntry::Open). A directory is enumerated, not read."
    left, body = text.split(start)
    body = once(body, anchor, "  auto read_original = [&]() -> X_STATUS {\n" + anchor)
    return left + start + once(body, end, r"""
  };
  const X_STATUS status = read_original();
  if (status == X_STATUS_SUCCESS && out_bytes_read && *out_bytes_read &&
      *out_bytes_read <= buffer.size() && byte_offset < 34504422 &&
      entry()->name() == "00art.rcf" && entry()->size() == 161851392 &&
      entry()->is_read_only() && entry()->device()->mount_path() == "\\Device\\Harddisk0\\Partition1" &&
      entry()->parent() && !entry()->parent()->parent() && std::getenv("PROTOTYPE_RCF_FONT")) {
    static const auto assets = [] {
      struct Fonts { std::vector<uint8_t> latin, exports; } files;
      if (const char* path = std::getenv("PROTOTYPE_RCF_FONT")) {
        std::string name(path);
        auto read = [](const std::string& file, size_t length, std::vector<uint8_t>& bytes) {
          std::ifstream input(file, std::ios::binary);
          bytes.resize(length);
          if (!input.read(reinterpret_cast<char*>(bytes.data()), length)) bytes.clear();
        };
        read(name, 101857, files.latin);
        read(name.substr(0, name.find_last_of('/') + 1) + "gfxfontlib.gfx", 116820, files.exports);
      }
      return files;
    }();
    unsigned touched = PXFontView(buffer.data(), byte_offset, *out_bytes_read, assets.latin, assets.exports);
    const auto end = byte_offset + *out_bytes_read;
    if ((touched & 2) && end >= 34228224 + assets.latin.size()) touched |= 4;
    if ((touched & 16) && end >= 34359296 + assets.exports.size()) touched |= 32;
    static std::atomic<unsigned> seen{0};
    if (touched && (touched & ~seen.fetch_or(touched))) {
      REXFS_WARN("[apple-ui] archive view index={} glyph_bytes={} last_byte={} export_index={} export_bytes={} export_end={} offset={} bytes={}",
                 bool(touched & 1), bool(touched & 2), bool(touched & 4),
                 bool(touched & 8), bool(touched & 16), bool(touched & 32), byte_offset, *out_bytes_read);
    }
  }
  return status;""" + end)


def tile_source(text):
    # Keep packed HDR opt-in. Unsupported blending or filtering must fall back.
    anchor = '  REXLOG_INFO("[native] HDR scene target {}",'
    text = once(text, anchor, """  if (g_float7e3_as_r11g11b10) {
    VkFormatProperties hdr = {};
    device->vulkan_instance()->functions().vkGetPhysicalDeviceFormatProperties(
        device->physical_device(), VK_FORMAT_B10G11R11_UFLOAT_PACK32, &hdr);
    constexpr VkFormatFeatureFlags needed = VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BIT |
        VK_FORMAT_FEATURE_COLOR_ATTACHMENT_BLEND_BIT | VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT |
        VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT | VK_FORMAT_FEATURE_TRANSFER_SRC_BIT |
        VK_FORMAT_FEATURE_TRANSFER_DST_BIT;
    g_float7e3_as_r11g11b10 = (hdr.optimalTilingFeatures & needed) == needed;
  }
  REXLOG_WARN("[apple-gpu] fragment_copies={} HDR scene target {}",
              fragment_copies,""")
    text = once(text, '  REXLOG_INFO("{}", line);', '  REXLOG_WARN("{}", line);')
    text = once(text, "if (++profiled_frames < 20)", "if (++profiled_frames < 8)")
    text = once(text, "about every 10 seconds at 30 fps", "every 128 frames")
    text = once(text, "static constexpr uint32_t kProfileQueries = 4096;",
                "static constexpr uint32_t kProfileQueries = 512;")
    text = once(text, "frame_draw_count < 1200 || submission_draws >= 256",
                "(frame_draw_count < 1200 && stats().frame_draws < 1200) || submission_draws >= 256")
    # Use attachment load actions for covering clears. A partial region needs
    # the existing LOAD plus vkCmdClearAttachments to retain surrounding pixels.
    text = once(text, "bool BeginPass(const PassTargets& targets);",
                "bool BeginPass(const PassTargets& targets, const VkClearAttachment* initial = nullptr, uint32_t clear_count = 0);")
    text = once(text, "bool Renderer::Impl::BeginPass(const PassTargets& targets) {",
                "bool Renderer::Impl::BeginPass(const PassTargets& targets, const VkClearAttachment* initial, uint32_t clear_count) {")
    anchor = "  dfn().vkCmdBeginRendering(cmd(), &info);"
    text = once(text, anchor, """  for (uint32_t i = 0; i < clear_count; ++i) {
    const auto& clear = initial[i];
    auto& attachment = (clear.aspectMask & VK_IMAGE_ASPECT_COLOR_BIT)
        ? colors[clear.colorAttachment] : depth;
    attachment.loadOp = VK_ATTACHMENT_LOAD_OP_CLEAR;
    attachment.clearValue = clear.clearValue;
  }
""" + anchor)
    text = once(text, """    if (BeginPass(clear_targets)) {
      c = cmd();""", """    if (depth_target || color_target) {""")
    anchor = "      rect.rect.offset = {int32_t(cx), int32_t(cy)};"
    text = once(text, anchor, """      auto covers = [&](const RenderTarget* rt) {
        return !rt || (width * sample_x >= rt->width && height * sample_y >= rt->height);
      };
      const bool full = !cx && !cy && covers(color_target) && covers(depth_target);
      if (!BeginPass(clear_targets, attachments, full ? count : 0)) {
        resolve_barrier_pending = true;
        return;
      }
      c = cmd();
""" + anchor)
    return once(text, """      if (rect.rect.extent.width && rect.rect.extent.height) {
        dfn().vkCmdClearAttachments(c, count, attachments, 1, &rect);""",
                """      if (!full && rect.rect.extent.width && rect.rect.extent.height) {
        dfn().vkCmdClearAttachments(c, count, attachments, 1, &rect);""")
