"""Specialize plain scene textures before SPIR-V emission. Keep descriptor order."""
import re
from textwrap import indent

from apple_phase2 import once


BITS = """    // 0..48 guest state, 49..50 FSI, 51..52 VPOS. Pixel stage only.
    static constexpr uint64_t PlainSlot(uint32_t slot) {
      return slot < 11 ? (uint64_t(1) << (53 + slot)) : 0;
    }
    static constexpr uint64_t kPlainMask = ~uint64_t(0) << 53;
"""


def header(text):
    return once(text, "    static constexpr uint32_t kVersion = 0x20261009;",
                BITS + "    static constexpr uint32_t kVersion = 0x2026100B;")


SAMPLE_CLASS = """// Zero means the sample needs no per-channel conversion, LOD bias or
// result scaling. Nonzero bias values use the same dynamic shader variant.
static uint32_t AppleSampleClass(const xenos::xe_gpu_texture_fetch_t& fetch) {
  const uint32_t signs = rex::graphics::texture_util::SwizzleSigns(fetch);
  return signs ? signs : (fetch.exp_adjust || fetch.lod_bias ? 0x200u : 0u);
}

"""


SELECT = """  // The recorded Scaleform text shader samples only slot zero's alpha.
  // Its unsigned neutral path needs no speculative signed fetch or conversion.
  const bool text_sample = ps && ps->ucode_data_hash() == UINT64_C(0x79CD7A11F5EF092E);
  if (specialize_signs && ps && (text_sample || (surface_info.surface_pitch == 1840 &&
      (depth_control.z_enable || depth_control.stencil_enable)))) {
    // Same analyzed bindings and sample class as the draw setup cache.
    for (const auto& b : ps->texture_bindings()) {
      if (text_sample && b.fetch_constant != 0) continue;
      if (b.fetch_instr.opcode != rex::graphics::ucode::FetchOpcode::kTextureFetch ||
          b.fetch_instr.dimension == xenos::FetchOpDimension::k3DOrStacked) continue;
      const auto bit = SpirvShaderTranslator::Modification::PlainSlot(b.fetch_constant);
      if (bit && !(ps_mod.value & bit) &&
          AppleSampleClass(r.GetTextureFetch(b.fetch_constant)) == 0)
        ps_mod.value |= bit;
    }
  }
"""


VIEWS = """  // Keep the descriptor layout intact. A plain pixel slot cannot consume
  // signed texels, so reuse its unsigned view even during cache refresh.
  auto needs_signed_view = [&](uint32_t stage, const auto& binding) {
    return bool(binding.is_signed) &&
        (stage != 1 || !(st.plain_slots &
             SpirvShaderTranslator::Modification::PlainSlot(binding.fetch_constant)));
  };
  tb_key ^= st.plain_slots;
"""


def renderer(text):
    anchor = "bool Renderer::Impl::BuildDrawSetup(uint32_t initiator_value) {"
    text = once(text, anchor, SAMPLE_CLASS + anchor)
    text = once(text, """0x100u | rex::graphics::texture_util::SwizzleSigns(
                                         r.GetTextureFetch(fetch))""",
                "0x100u | AppleSampleClass(r.GetTextureFetch(fetch))")
    anchor = "  TextureBindings& tb = tb_cache[tb_key];"
    text = once(text, anchor, VIEWS + anchor)
    for indent in (34, 37):
        anchor = "SlotView(binding.fetch_constant, binding.dimension,\n" + " " * indent + "bool(binding.is_signed))"
        text = once(text, anchor, anchor.replace("bool(binding.is_signed)", "needs_signed_view(stage, binding)"))
    text = once(text, "constexpr uint32_t kPrewarmVersion = 1;",
                "constexpr uint32_t kPrewarmVersion = 3;")
    anchor = "  auto* vs_translation =\n      static_cast<VulkanShader::VulkanTranslation*>(vs->GetOrCreateTranslation(vs_mod.value));"
    text = once(text, anchor, SELECT + anchor)
    text = once(text, "  struct DrawSetup {", """  uint32_t plain_draws = 0, scene_ps_draws = 0;
  std::unordered_set<uint64_t> ui_signatures;
  struct DrawSetup {
    uint64_t plain_slots = 0;""")
    anchor = "  key.ps_modification = ps ? ps_mod.value : 0;"
    text = once(text, anchor, anchor + """
  st.plain_slots = key.ps_modification & SpirvShaderTranslator::Modification::kPlainMask;""")
    anchor = "  if (!BeginPass(targets, nullptr, 0, area_limit)) return skip(14);"
    text = once(text, anchor, anchor + """
  if (st.ps && targets.depth && r.Get<reg::RB_SURFACE_INFO>().surface_pitch == 1840) {
    ++scene_ps_draws;
    plain_draws += st.plain_slots != 0;
  }
  // Sample overlay inputs once per distinct shader/slot/format. No image
  // readbacks, register writes or extra descriptor lookups.
  if (!targets.depth && st.ps && targets.color[0] && ui_signatures.size() < 48) {
    const auto hash = st.ps->ucode_data_hash();
    for (const auto& b : st.ps->texture_bindings()) {
      const auto f = r.GetTextureFetch(b.fetch_constant);
      const uint32_t format = uint32_t(f.format);
      const uint32_t swizzle = uint32_t(f.swizzle);
      const auto id = hash ^ Renderer::Mix(0x11000 + b.fetch_constant,
                                          format | (swizzle << 8));
      if (ui_signatures.size() >= 48 || !ui_signatures.insert(id).second) continue;
      REXLOG_WARN("[apple-overlay] ps={:016X} pitch={} t{} fmt={} {}x{} swizzle={:03X} "
                  "mask={:X} blend={:08X} scissor={}x{}", hash,
                  uint32_t(r.Get<reg::RB_SURFACE_INFO>().surface_pitch), b.fetch_constant,
                  format, f.size_2d.width + 1, f.size_2d.height + 1, swizzle,
                  r[rex::graphics::XE_GPU_REG_RB_COLOR_MASK],
                  r.Get<reg::RB_BLENDCONTROL>(reg::RB_BLENDCONTROL::rt_register_indices[0]).value,
                  st.scissor.extent[0], st.scissor.extent[1]);
    }
  }""")
    anchor = "      narrow_passes = reduced_samples = 0;"
    return once(text, anchor, anchor + """
      REXLOG_WARN("[apple-shader] sign_specialization={} plain_variant_draws={} scene_ps_draws={}",
                  specialize_signs, plain_draws, scene_ps_draws);
      plain_draws = scene_ps_draws = 0;""")


PLAIN = """    const bool plain_sample = is_pixel_shader() && texture_sign_specialization_enabled_ &&
          instr.dimension != xenos::FetchOpDimension::k3DOrStacked &&
          instr.opcode == ucode::FetchOpcode::kTextureFetch &&
          (GetSpirvShaderModification().value & Modification::PlainSlot(fetch_constant_index));
"""


def fetch(text):
    text = _neutral_sampling(text)
    anchor = "    uint32_t fetch_constant_word_0_index = 6 * fetch_constant_index;\n"
    text = once(text, anchor, anchor + PLAIN)
    anchor = """      image_2d_array_or_cube_signed =
          builder_->createLoad(image_2d_array_or_cube_signed_binding.variable, spv::NoPrecision);"""
    text = once(text, anchor, """      if (!plain_sample) {
        image_2d_array_or_cube_signed =
            builder_->createLoad(image_2d_array_or_cube_signed_binding.variable, spv::NoPrecision);
      }""")
    anchor = """      // Sampling and conversion code below stays unchanged; native supplies exact words.
      spv::Id swizzled_signs_word;
      if (texture_sign_specialization_enabled_) {"""
    text = once(text, anchor, """      // Plain fetches do not need a sign word, even if adjacent slots do.
      spv::Id swizzled_signs_word = spv::NoResult;
      if (!plain_sample && texture_sign_specialization_enabled_) {""")
    anchor = "        swizzled_signs_word = spec;\n      } else {"
    text = once(text, anchor, anchor.replace("else {", "else if (!plain_sample) {"))
    anchor = """            builder_->makeUintConstant(uint32_t(xenos::TextureSign::kSigned));
        {"""
    text = once(text, anchor, anchor[:-1] + "if (!plain_sample) {")
    text = once(text, "        spv::Id is_any_unsigned =\n",
                "        spv::Id is_any_unsigned = plain_sample ? spv::NoResult :\n")
    # Keep both descriptors declared for shared layout compatibility. Emit
    # only the actual sample, in the consuming block, with the original LOD.
    anchor = """          SampleTexture(texture_parameters, image_operands_mask, image_2d_array_or_cube_unsigned,
                        image_2d_array_or_cube_signed, sampler, is_any_unsigned, is_any_signed,
                        sample_result_unsigned, sample_result_signed);"""
    text = once(text, anchor, """          if (plain_sample) {
            const auto image = image_2d_array_or_cube_unsigned;
            texture_parameters.sampler = builder_->createBinOp(
                spv::OpSampledImage, builder_->makeSampledImageType(builder_->getTypeId(image)),
                image, sampler);
            sample_result_unsigned = builder_->createTextureCall(
                spv::NoPrecision, type_float4_, false, false, false, false, false,
                texture_parameters, image_operands_mask);
            sample_result_signed = const_float4_0_;
          } else {
""" + "\n".join("  " + line for line in anchor.splitlines()) + """
          }""")
    anchor = "              spv::Id swizzle_sample_result = builder_->createTriOp("
    text = once(text, anchor, anchor.replace("= builder_", "= plain_sample ? sample_result_unsigned :\n                  builder_"))
    anchor = "                    : result[result_component_index];"
    return once(text, anchor, anchor + """
            if (plain_sample) {
              result[result_component_index] = sample_result_component_unsigned;
              continue;
            }""")


def _neutral_sampling(text):
    """Keep dynamic fetch words for biased and stacked samples, including Z filtering."""
    start = text.index("        // Load the fetch constant word 3, needed for result exponent biasing.")
    stop = text.index("        // Register LOD.", start)
    loads = text[start:stop]
    dynamic = loads
    for symbol in ("fetch_constant_word_3_signed", "fetch_constant_word_4", "lod"):
        dynamic = once(dynamic, "spv::Id " + symbol + " =", symbol + " =")
    text = once(text, loads, """        spv::Id fetch_constant_word_3_signed = spv::NoResult;
        spv::Id fetch_constant_word_4 = spv::NoResult;
        spv::Id lod = const_float_0_;
        if (!plain_sample) {
""" + indent(dynamic, "  ") + "        }\n")
    # The instruction may still request a register LOD or apply its own bias.
    # Leave those sources and all explicit gradient normalization intact.
    anchor = "          spv::Id lod_gradient_scale = builder_->createUnaryBuiltinCall("
    text = once(text, anchor, """          const bool scale_gradients = !plain_sample ||
              instr.attributes.use_register_lod || instr.attributes.lod_bias != 0;
          spv::Id lod_gradient_scale = !scale_gradients ? spv::NoResult :
              builder_->createUnaryBuiltinCall(""")
    pattern = r"^              gradient(?:s_h|_h_1d) = builder_->createNoContractionBinOp\([^;]+lod_gradient_scale\);\n" \
              r"              gradient(?:s_v|_v_1d) = builder_->createNoContractionBinOp\([^;]+lod_gradient_scale\);\n"
    text, count = re.subn(pattern, lambda m: "              if (scale_gradients) {\n" +
                          indent(m[0], "  ") + "              }\n", text, flags=re.MULTILINE)
    if count != 4:
        raise ValueError("Unexpected texture gradient layout")
    start = text.index("        // Apply the exponent bias from the bits 13:18")
    stop = text.index("\n      }\n", start)
    bias = text[start:stop]
    return once(text, bias, "        if (!plain_sample) {\n" + indent(bias, "  ") + "\n        }")


# The A15 Metal cache wraps NoContraction operations in clang::optnone
# functions. Permit contraction in the Performance/Low early-Z scene only.
# Keep the existing operand guards, types and all non-arithmetic decorations.
SCENE_MATH = """  if (!is_depth_only_fragment_shader_ && is_pixel_shader() &&
      !edram_fragment_shader_interlock_ && current_shader().implicit_early_z_write_allowed() &&
      GetSpirvShaderModification().pixel.depth_stencil_mode ==
          Modification::DepthStencilMode::kEarlyHint &&
      (GetSpirvShaderModification().value & Modification::kFSINoDepthLateInterlock) &&
      (GetSpirvShaderModification().value & Modification::kPlainMask)) {
    auto compact = [](std::vector<unsigned int>& words) {
      // Validate before rewriting so malformed input is never partly modified.
      if (words.size() < 5 || words[0] != 0x07230203u) return;
      for (size_t i = 5; i < words.size();) {
        const auto count = words[i] >> 16;
        if (!count || count > words.size() - i) return;
        i += count;
      }
      size_t out = 5;
      for (size_t i = 5; i < words.size();) {
        const auto count = words[i] >> 16;
        if (!(count == 3 && (words[i] & 65535u) == uint32_t(spv::OpDecorate) &&
              words[i + 2] == uint32_t(spv::DecorationNoContraction))) {
          for (unsigned j = 0; j < count; ++j) words[out++] = words[i + j];
        }
        i += count;
      }
      words.resize(out);
    };
    compact(module_uints);
  }"""


def scene_math(text):
    anchor = "  builder_->dump(module_uints);"
    return once(text, anchor, anchor + "\n" + SCENE_MATH)
