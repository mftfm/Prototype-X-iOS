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
    text = once(text, "  if (!tb_hit && binding_revalidate &&",
                "  if (!glyph_mask && !tb_hit && binding_revalidate &&")
    # Both signed and unsigned descriptors are declared by the translator.
    # This shader only samples the unsigned view for a zero sign byte.
    for indent in (34, 37):
        anchor = "SlotView(binding.fetch_constant, binding.dimension,\n" + " " * indent + "needs_signed_view(stage, binding))"
        text = once(text, anchor, anchor[:-1] + ",\n" + " " * indent +
                    "glyph_mask && stage == 1 && binding.fetch_constant == 0)")
    return text


def textures(text):
    anchor = "bool is_signed,\n                                  UploadTarget& upload) {"
    text = once(text, anchor, anchor[:-3] + ", bool glyph_mask) {")
    anchor = "UploadTarget& upload, VkImageView null_view) {"
    text = once(text, anchor, anchor[:-3] + ", bool glyph_mask) {")
    # A CPU-generated atlas may occupy a page previously used for a resolve.
    # Never let the resolve memo or an in-progress scene stream supply its view.
    anchor = "uint64_t(dimension) | (uint64_t(is_signed) << 2));"
    text = once(text, anchor, anchor[:-2] + " | (uint64_t(glyph_mask) << 3));")
    text = once(text, "  if (memo.view && (memo.frame == im.frame || memo.valid_until >= im.frame)) {",
                "  if (!glyph_mask && memo.view && (memo.frame == im.frame || memo.valid_until >= im.frame)) {")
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
        size_t visible = 0;
        for (size_t i = stride - 1; i < size_t(width) * height * stride; i += stride)
          visible += staging[i] != 0;
        REXLOG_WARN("[apple-glyph] staged={}x{} nonzero={} rgba={}",
                    width, height, visible, glyph_alpha);
      }
    } else {
      im.EnqueueUpload([job]() { RunUntile(*job); });
    }""")
    anchor = "  uint64_t atlas_uploads = 0, abandoned_streams = 0;"
    text = once(text, anchor, anchor + "\n  unsigned glyph_reports = 0, glyph_missing = 0;")
    anchor = "  VkImageView result_view = GetViewUncached(fetch, dimension, is_signed, upload, null_view);"
    return once(text, anchor, anchor[:-2] + ", glyph_mask);" + """
  if (glyph_mask && result_view == null_view && im.glyph_missing < 4) {
    ++im.glyph_missing;
    REXLOG_WARN("[apple-glyph] missing atlas view");
  }""")
