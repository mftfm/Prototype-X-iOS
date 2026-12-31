"""Connect the verified frontend text program to the guest glyph upload path."""
import difflib
import hashlib
from apple_phase2 import once


def stage_header(prototype, diffs):
    path = "src/native/native_textures.h"
    target = prototype / path
    raw = target.read_bytes()
    source = raw.decode("utf8").replace("\r\n", "\n")
    anchor = "bool is_signed,\n                      UploadTarget& upload);"
    patched = once(source, anchor, anchor[:-2] + ", bool glyph_mask = false);")
    anchor = "UploadTarget& upload, VkImageView null_view);"
    patched = once(patched, anchor, anchor[:-2] + ", bool glyph_mask);")
    patched = once(patched, "struct UploadTarget {", """struct UploadTarget {
  // Normalized bounds of the live indexed text batch, only for diagnostics.
  float glyph_uv[4] = {1, 1, 0, 0};""")
    target.write_text(patched, encoding="utf8", newline="\n")
    patch = diffs / "prototype-glyph-upload.patch"
    patch.write_text("".join(difflib.unified_diff(source.splitlines(True), patched.splitlines(True),
                     "a/prototype/" + path, "b/prototype/" + path)), encoding="utf8")
    return {"path": "prototype/" + path, "before_sha256": hashlib.sha256(raw).hexdigest(),
            "after_sha256": hashlib.sha256(target.read_bytes()).hexdigest(), "diff": patch.name}


# frontendshaders.p3d, gfxtextshader PS microcode at 57632, length 96.
# Its output opacity uses vertex alpha times diffuseMap.s0.w.
SELECT = """  const bool text_program = active_ps &&
      active_ps->ucode_data_hash() == UINT64_C(0x79CD7A11F5EF092E);
  bool glyph_mask = false;
  if (text_program) {
    const auto fetch = r.GetTextureFetch(0);
    using F = xenos::TextureFormat;
    const auto format = rex::graphics::GetBaseFormat(fetch.format);
    glyph_mask = std::getenv("PROTOTYPE_RCF_FONT") &&
        fetch.type == xenos::FetchConstantType::kTexture &&
        fetch.dimension == xenos::DataDimension::k2DOrStacked &&
        (format == F::k_8 || format == F::k_8_A || format == F::k_8_B) &&
        fetch.base_address && !fetch.mip_max_level && !fetch.stacked &&
        fetch.size_2d.width < 1024 && fetch.size_2d.height < 1024 &&
        ((fetch.swizzle >> 9) & 7) < 4 &&
        rex::graphics::texture_util::SwizzleSigns(fetch) == 0;
  }
"""


# The recorded frontend VS reads float2 XY, unorm8 RGBA and float2 UV
# from VF95. It redirects vertices outside c4's light sphere to c5. Keep
# the WVP and all raster state, including stencil, intact.
GEOMETRY = r"""
struct PXGlyphGeometry {
  uint32_t count = 0, rejected = 0, alpha = 0;
  bool invalid = false;
  float u = 0, v = 0;
  float u0 = 1, v0 = 1, u1 = 0, v1 = 0;
  void bounds(float* out) const {
    if (!count || invalid) {
      out[0] = out[1] = 1;
      out[2] = out[3] = 0;
      return;
    }
    out[0] = u0; out[1] = v0; out[2] = u1; out[3] = v1;
  }
  static bool finite(float x) {
    uint32_t bits;
    std::memcpy(&bits, &x, sizeof(bits));
    return (bits & 0x7f800000u) != 0x7f800000u;
  }
  void observe(const uint32_t* words, const float* light) {
    float x, y;
    std::memcpy(&x, words, 4);
    std::memcpy(&y, words + 1, 4);
    std::memcpy(&u, words + 3, 4);
    std::memcpy(&v, words + 4, 4);
    if (!finite(x) || !finite(y) || !finite(u) || !finite(v)) {
      invalid = true;
      return;
    }
    if (!count) { u0 = u1 = u; v0 = v1 = v; }
    u0 = std::min(u0, u); v0 = std::min(v0, v);
    u1 = std::max(u1, u); v1 = std::max(v1, v);
    alpha = std::max(alpha, words[2] >> 24);
    ++count;
    float dx = x - light[0], dy = y - light[1], dz = -light[2];
    if (std::sqrt(dx*dx + dy*dy + dz*dz) > 1.0f + light[3]) ++rejected;
  }
  bool recover(const float* sentinel) const {
    return !invalid && alpha && count >= 3 && count == rejected &&
        (!finite(sentinel[0]) || !finite(sentinel[1]) || !finite(sentinel[2]) ||
         !finite(sentinel[3]) || sentinel[3] == 0.0f);
  }
};
"""


def geometry(text):
    anchor = "  // Indices.\n  BeginRecording();"
    text = once(text, anchor, """  const bool glyph_geometry = glyph_mask && !st.depth_control.z_enable && targets.color[0] &&
      vs && vs->ucode_data_hash() == UINT64_C(0x74978A2FF1C5DB32) &&
      ps == active_ps && vs->vertex_bindings().size() == 1 &&
      vs->vertex_bindings()[0].fetch_constant == 95 && vs->vertex_bindings()[0].stride_words == 5;
  PXGlyphGeometry glyph;
""" + anchor)
    # A rewritten dynamic text batch can share the previous draw's address,
    # fetch registers and byte count. Preserve exact-content range reuse.
    anchor = "    if (dma_base && !convert_fan && !convert_loop && !expand_vertex && !convert_quad) {"
    text = once(text, anchor, anchor.replace("if (dma_base", "if (!glyph_geometry && dma_base"))
    anchor = "      if (fetch_resolved_frame[fetch_index] == frame) {"
    text = once(text, anchor, anchor.replace("if (", "if (!glyph_geometry && "))
    anchor = """      RangeHash(known, source, bytes, address);
      VertexRangeKey range_key = {address, bytes, known.hash, known.epoch, known.frame_local};"""
    text = once(text, anchor, """      VertexRangeKey range_key = {};
      if (glyph_geometry) {
        range_key = {address, bytes, XXH3_64bits(source, bytes), 0, false};
        vertex_hash_bytes += bytes;
      } else {
        RangeHash(known, source, bytes, address);
        range_key = {address, bytes, known.hash, known.epoch, known.frame_local};
      }""")
    anchor = "      dword0 = (guest_dword0 & 0x3) | uint32_t(range_offset);"
    text = once(text, anchor, anchor + """
      if (glyph_geometry && fetch_index == 95 && (vs_constants.float_bitmap[0] & 63) == 63) {
        float light[4];
        std::memcpy(light, &r[rex::graphics::XE_GPU_REG_SHADER_CONSTANT_000_X + 16], sizeof(light));
        const auto vf = r.GetVertexFetch(95);
        const uint32_t base = r[rex::graphics::XE_GPU_REG_VGT_INDX_OFFSET];
        const uint32_t lo = r[rex::graphics::XE_GPU_REG_VGT_MIN_VTX_INDX];
        const uint32_t hi = r[rex::graphics::XE_GPU_REG_VGT_MAX_VTX_INDX];
        for (uint32_t i = 0; i < guest_count; ++i) {
          const uint32_t index = read_index(i);
          if (reset_enabled && index == reset_index) continue;
          const uint32_t vertex = std::min(hi, std::max(lo, (index + base) & 0xffffffu));
          if (lo > hi || vertex >= bytes / 20) { glyph.invalid = true; break; }
          uint32_t data[5];
          std::memcpy(data, stream_mapping + range_offset + 20u * vertex, sizeof(data));
          for (auto& value : data) value = xenos::GpuSwap(value, vf.endian);
          glyph.observe(data, light);
        }
      }""")
    anchor = "  upload.submission = submission_number;\n  const VulkanShader* stage_shaders[2] = {vs, ps};"
    text = once(text, anchor, """  if (glyph_mask) glyph.bounds(upload.glyph_uv);
""" + anchor)
    anchor = "  if (Reusable(last_vs_float, owner->vs_float_generation_, vs)) {"
    text = once(text, anchor, anchor.replace("if (", "if (!glyph_geometry && "))
    anchor = "    last_vs_float = {submission_number, owner->vs_float_generation_, vs, frame, vs_float_offset};"
    text = once(text, anchor, """    if (glyph_geometry && (vs_constants.float_bitmap[0] & 63) == 63) {
      float sentinel[4];
      std::memcpy(sentinel, last_float_out + 80, sizeof(sentinel));
      const bool recover = glyph.recover(sentinel);
      if (recover) {
        // Only change this draw's private packed c4, never guest constants
        // or a previously submitted buffer. c0..c3 still position the text.
        const float unlit[4] = {0, 0, 0, 1.0e15f};
        std::memcpy(last_float_out + 64, unlit, sizeof(unlit));
      }
      if (glyph_draws < 6) {
        REXLOG_WARN("[apple-glyph] vertices={} invalid={} rejected={} recover={} max_alpha={} uv={},{}",
                    glyph.count, glyph.invalid, glyph.rejected, recover, glyph.alpha, glyph.u, glyph.v);
      }
      last_vs_float = {};
    } else {
  """ + anchor + """
    }""")
    return text


def renderer(text):
    text = once(text, "#include <chrono>", "#include <chrono>\n#include <cstdlib>")
    anchor = "  auto skip = [&](uint32_t reason) {\n    ++stats().draws_skipped;"
    text = once(text, anchor, SELECT + anchor + """
    if (text_program && glyph_skips < 4) {
      ++glyph_skips;
      REXLOG_WARN("[apple-glyph] skipped reason={} mask={:X}", reason,
                  r[rex::graphics::XE_GPU_REG_RB_COLOR_MASK]);
    }""")
    anchor = "  std::unordered_set<uint64_t> ui_signatures;"
    text = once(text, anchor, anchor + "\n  unsigned glyph_skips = 0, glyph_draws = 0;")
    anchor = "  if (!BeginPass(targets, nullptr, 0, area_limit)) return skip(14);"
    text = once(text, anchor, anchor + """
  if (text_program && glyph_draws < 6) {
    ++glyph_draws;
    const auto f = r.GetTextureFetch(0);
    REXLOG_WARN("[apple-glyph] draw={} fmt={} size={}x{} swizzle={:03X} glyph_mask={} "
                "alpha_mul={} alpha_add={} scissor={}x{} mask={:X}",
                glyph_draws, uint32_t(f.format), f.size_2d.width + 1, f.size_2d.height + 1,
                uint32_t(f.swizzle), glyph_mask,
                r.Get<float>(rex::graphics::XE_GPU_REG_SHADER_CONSTANT_256_X + 11),
                r.Get<float>(rex::graphics::XE_GPU_REG_SHADER_CONSTANT_256_X + 15),
                st.scissor.extent[0], st.scissor.extent[1],
                r[rex::graphics::XE_GPU_REG_RB_COLOR_MASK]);
  }""")
    anchor = "  VkImageView SlotView(uint32_t slot, xenos::FetchOpDimension dimension, bool is_signed) {"
    text = once(text, anchor, anchor.replace("bool is_signed)", "bool is_signed, bool glyph = false)"))
    text = once(text, "    SlotViewEntry& e = slot_views[slot][variant & 7];",
                "    if (glyph) variant = uint32_t(dimension) | 8;\n    SlotViewEntry& e = slot_views[slot][variant & 7];")
    anchor = """    VkImageView view =
        textures.GetView(regs->GetTextureFetch(slot), dimension, is_signed, upload);"""
    text = once(text, anchor, """    VkImageView view = textures.GetView(regs->GetTextureFetch(slot), dimension,
                                         glyph ? false : is_signed, upload, glyph);""")
    # The guest can populate more glyphs without changing the fetch registers.
    # Recheck content once per glyph draw. Still reuse the actual descriptor
    # set when the content and view are unchanged.
    anchor = "  bool tb_hit = reuse == BindingReuse::Hit;"
    text = once(text, anchor, """  bool tb_hit = !glyph_mask && reuse == BindingReuse::Hit;
  if (glyph_mask) {
    auto& previous = slot_views[0][uint32_t(xenos::FetchOpDimension::k2D)];
    previous.frame = UINT64_MAX;
  }""")
    # Revalidate the live image even on a descriptor hit. Refresh compares
    # both the view and its unique id before retaining the old descriptor.
    anchor = "      (reuse == BindingReuse::AnswersEpoch || reuse == BindingReuse::Expired) &&"
    text = once(text, anchor, """      (reuse == BindingReuse::AnswersEpoch || reuse == BindingReuse::Expired ||
       (glyph_mask && reuse == BindingReuse::Hit)) &&""")
    # Both signed and unsigned descriptors are declared by the translator.
    # This shader only samples the unsigned view for a zero sign byte.
    for indent in (34, 37):
        anchor = "SlotView(binding.fetch_constant, binding.dimension,\n" + " " * indent + "needs_signed_view(stage, binding))"
        text = once(text, anchor, anchor[:-1] + ",\n" + " " * indent +
                    "glyph_mask && stage == 1 && binding.fetch_constant == 0)")
    text = once(text, "#include <cstring>", "#include <cstring>\n" + GEOMETRY)
    return geometry(text)


def textures(text):
    anchor = "bool is_signed,\n                                  UploadTarget& upload) {"
    text = once(text, anchor, anchor[:-3] + ", bool glyph_mask) {")
    anchor = "UploadTarget& upload, VkImageView null_view) {"
    text = once(text, anchor, anchor[:-3] + ", bool glyph_mask) {")
    # A CPU-generated atlas may occupy a page previously used for a resolve.
    # Never let the resolve memo or an in-progress scene stream supply its view.
    anchor = "  if (im.memo.size() > 16384) {"
    text = once(text, anchor, """  // Glyphs have a separate layout key and are checked on each draw.
  // Keep them out of the material memo, including null answers.
  if (glyph_mask) {
    im.last_valid_until = im.frame;
    ++stats_.uncached;
    const auto glyph_view = GetViewUncached(fetch, dimension, false, upload, null_view, true);
    if (glyph_view == null_view && im.glyph_missing < 4) {
      ++im.glyph_missing;
      REXLOG_WARN("[apple-glyph] missing atlas view");
    }
    im.out_texture = im.last_texture;
    im.out_valid_until = im.frame;
    return glyph_view;
  }
""" + anchor)
    anchor = """      im.textures.erase(existing);
      im.memo.clear();
      ++im.answers_epoch;
      ++stats_.memo_full_clears;"""
    text = once(text, anchor, """      im.textures.erase(existing);
      if (!glyph_mask) {
        im.memo.clear();
        ++im.answers_epoch;
        ++stats_.memo_full_clears;
      }""")
    text = once(text, "  if (checked.frame == im.frame) {",
                "  if (!glyph_mask && checked.frame == im.frame) {")
    anchor = "  if (base_page && fetch_info && fetch_info->block_width == 1"
    text = once(text, anchor, anchor.replace("if (", "if (!glyph_mask && "))
    anchor = "  const bool white_mask = !im.native_bc && !is_signed && base_page && !mip_max_level &&"
    text = once(text, anchor, """  const bool glyph_alpha = glyph_mask && !im.native_bc;
  const bool white_mask = glyph_alpha || (!im.native_bc && !is_signed && base_page && !mip_max_level &&""")
    anchor = "== XE_GPU_MAKE_TEXTURE_SWIZZLE(1, 1, 1, R);"
    text = once(text, anchor, anchor[:-1] + ");")
    anchor = "  key.dimension = uint32_t(fetch.dimension);"
    text = once(text, anchor, "  if (glyph_mask) key.format |= 0x20000000u;\n" + anchor)
    text = once(text, "  bool force_upload_now = false;",
                "  bool force_upload_now = glyph_mask;")
    anchor = "    im.EnqueueUpload([job]() { RunUntile(*job); });"
    text = once(text, anchor, """    if (glyph_mask) {
      // Snapshot changing guest data now, before the next glyph batch.
      RunUntile(*job);
      if (im.glyph_reports < 6) {
        ++im.glyph_reports;
        const size_t stride = glyph_alpha ? 4 : 1;
        size_t visible = 0, inside = 0;
        const auto* uv = upload.glyph_uv;
        const bool bounded = uv[0] >= 0 && uv[1] >= 0 && uv[2] <= 1 && uv[3] <= 1 &&
                             uv[0] <= uv[2] && uv[1] <= uv[3];
        for (size_t i = 0; i < size_t(width) * height; ++i) {
          if (!staging[(i + 1) * stride - 1]) continue;
          ++visible;
          // Only count nonzero texels whose centers lie in the batch bounds.
          const float x = float(i % width) + 0.5f, y = float(i / width) + 0.5f;
          inside += bounded && x >= uv[0]*width && x <= uv[2]*width &&
                               y >= uv[1]*height && y <= uv[3]*height;
        }
        REXLOG_WARN("[apple-glyph] staged={}x{} nonzero={} rgba={} bounded={} in_bounds={}",
                    width, height, visible, glyph_alpha, bounded, inside);
      }
    } else {
      im.EnqueueUpload([job]() { RunUntile(*job); });
    }""")
    anchor = "  uint64_t atlas_uploads = 0, abandoned_streams = 0;"
    text = once(text, anchor, anchor + "\n  unsigned glyph_reports = 0, glyph_missing = 0;")
    anchor = "  VkImageView result_view = GetViewUncached(fetch, dimension, is_signed, upload, null_view);"
    return once(text, anchor, anchor[:-2] + ", false);")
