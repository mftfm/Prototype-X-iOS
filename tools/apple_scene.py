"""Prototype guest and renderer fixes for the reviewed iOS source pair."""
import re
from apple_phase2 import once


# Match only a duplicated guest word, a constant shift and a complete
# unsigned mask. Other 64-bit rotates, variable shifts and MMIO stay intact.
_WORD_ROTATE = re.compile(
    rb"__builtin_rotateleft64\((ctx\.r(?:[12]?\d|3[01]))\.u32 \| \(\1\.u64 << 32\), "
    rb"([12]?\d|3[01])\) & (0x[0-9A-F]{1,16})(?=(;|\) \| ))"
)


def word_rotates(data):
    """Lower replicated-word rlwinm / rlwimi expressions on the staged copy."""
    counts = [0, 0]

    def lower(match):
        reg, amount, literal, tail = match.groups()
        mask = int(literal, 16)
        split = 1 << int(amount)
        wide = mask > 0xFFFFFFFF
        # Keep plain shifts and single-field inserts in their original form.
        # LLVM already selects LSL / BFI / BFXIL for these on AArch64.
        if not wide and (not (mask & (split - 1)) or (tail != b";" and mask < split)):
            return match[0]
        # Rotating two identical words rotates each word identically. Only
        # wrapping masks need a second copy, made from the same 32-bit read.
        rotated = b"__builtin_rotateleft32(" + reg + b".u32, " + amount + b")"
        if wide:
            rotated = b"(" + rotated + b" * 0x100000001ULL)"
        counts[wide] += 1
        return rotated + b" & " + literal

    return _WORD_ROTATE.sub(lower, data), counts


def guest_source(gen, source):
    # Equivalent to prototype-switch prototype/tools/patch_generated.py.
    # This SDK emits the short PowerPC variant even on Xenon.
    dcbz = re.compile(r"(// dcbz [^\n]*\n\s*ea = [^\n;]*& )~31;(\n\s*memset\(\(void\*\)REX_RAW_ADDR\(ea\), 0, )32\);")
    sites = 0
    narrow = replicated = 0
    for p in sorted(gen.glob("prototype_recomp.*.cpp")):
        data, (low, high) = word_rotates(p.read_bytes())
        narrow += low
        replicated += high
        if b"// dcbz " not in data:
            if low or high:
                p.write_bytes(data)
            continue
        text = data.decode().replace("\r\n", "\n")
        text, count = dcbz.subn(r"\1~127;\g<2>128);", text)
        if count != text.count("// dcbz "):
            raise ValueError("Unknown dcbz instruction layout")
        sites += count
        p.write_text(text, encoding="utf8", newline="\n")
    if sites != 65:
        raise ValueError(f"Expected 65 Xenon cache clears, found {sites}")

    # Confirmed in the local translation against Blacklight ReSwitch's
    # prototype_natives.cpp. Only scale default ambient peds/vehicles at init
    # and reset. The game's explicit scripted density setter takes precedence.
    for unit, name, reg in ((71, "823B5D80", "r31"), (124, "823A5E68", "r3")):
        p = gen / f"prototype_recomp.{unit}.cpp"
        text = p.read_text(encoding="utf8")
        marker = f"DEFINE_REX_FUNC(sub_{name}) {{"
        head, body = text.split(marker)
        body, tail = body.split("\n}", 1)
        obj = "ctx." + reg + ".u32"
        for offset in (1272, 1276, 1280):
            if body.count(f"REX_STORE_U32({obj} + {offset}, temp.u32);") != 1:
                raise ValueError("Ambient manager layout changed")
        anchor = f"REX_STORE_U32({obj} + 1280, temp.u32);"
        body = once(body, anchor, anchor + """
    {
      const float density = px_ambient_default();
      if (density < 1.0f && temp.u32 == 0x3f800000u) {
        PPCRegister adjusted{};
        adjusted.f32 = density;
        REX_STORE_U32(MANAGER + 1272, adjusted.u32);
        REX_STORE_U32(MANAGER + 1276, adjusted.u32);
        REX_STORE_U8(MANAGER + 1300, 1);
      }
    }""".replace("MANAGER", obj))
        p.write_text(head + 'extern "C" float px_ambient_default();\n' + marker +
                     body + "\n}" + tail, encoding="utf8", newline="\n")
    quality = source / "proto_quality.cpp"
    with quality.open("a", encoding="utf8", newline="\n") as f:
        f.write("""
REXCVAR_DEFINE_UINT32(proto_apple_ambient_percent, 100, "Prototype",
                      "Default ambient crowd and traffic percentage")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
extern "C" float px_ambient_default() {
  const auto percent = std::clamp(REXCVAR_GET(proto_apple_ambient_percent), 10u, 100u);
  return float(percent) * 0.01f;
}
""")
    return {"xenon_dcbz": sites, "ambient_defaults": 2,
            "word_rotates_narrow": narrow, "word_rotates_replicated": replicated}


# Native uses host attachments, never the EDRAM interlock translator. Its two
# unused FSI bits can therefore carry host-only export facts in the existing
# shader, pipeline and prewarm keys. The backend checks the mode independently.
SCENE_EXPORT = """  // RB_SURFACE_INFO, RB_COLOR_INFO and RB_COLORCONTROL are in
  // Renderer::RegisterKinds' hashed context block (2000, 2001 and 2202).
  if (single_scene && surface_info.surface_pitch == 1840 && ps &&
      ps->writes_color_target(0) && (depth_control.z_enable || depth_control.stencil_enable) &&
      !r.Get<reg::RB_COLORCONTROL>().alpha_to_mask_enable) {
    using Mod = SpirvShaderTranslator::Modification;
    const auto color = r.Get<reg::RB_COLOR_INFO>(reg::RB_COLOR_INFO::rt_register_indices[0]);
    ps_mod.value |= Mod::kFSINoDepthLateInterlock;  // Host: static RT0, no alpha-to-coverage.
    if (color.color_format == xenos::ColorRenderTargetFormat::k_8_8_8_8_GAMMA)
      ps_mod.value |= Mod::kFSIFullDepthLateInterlock;  // Host: RT0 uses PWL gamma.
  }
"""

LINEAR_STORE = """      // Native host RT0, after exponent scaling. Preserve alpha,
      // depth export, guest kill, and every other target's color conversion.
      const bool static_rt0 = !edram_fragment_shader_interlock_ && color_target_index == 0 &&
          (GetSpirvShaderModification().value & Modification::kFSINoDepthLateInterlock);
      if (static_rt0 &&
          !(GetSpirvShaderModification().value & Modification::kFSIFullDepthLateInterlock)) {
        builder_->createStore(color, color_variable);
        continue;
      }

"""


def render_backend(text):
    anchor = """      if (edram_fragment_shader_interlock_) {
        // Write the color to the target in the EDRAM only it was written on the"""
    text = once(text, anchor, LINEAR_STORE + anchor)
    begin = text.index("        spv::Id is_gamma = builder_->createBinOp(")
    end = "        color_rgb = if_gamma.createMergePhi(color_rgb_gamma, color_rgb);"
    branch = text[begin:text.index(end, begin) + len(end)]
    return once(text, branch, """        if (static_rt0) {
          color_rgb = LinearToPWLGamma(color_rgb, false);
        } else {
""" + "\n".join("  " + line for line in branch.splitlines()) + "\n        }")


def fragment_interface(text):
    # The backend emits alpha-to-coverage only if the mask output exists or
    # FSI is active. The alpha test and shader's own kill instructions remain.
    anchor = "  bool alpha_to_coverage_possible = !is_depth_only_fragment_shader_ &&"
    return once(text, anchor, """  const bool host_no_coverage_mask = !edram_fragment_shader_interlock_ &&
      (GetSpirvShaderModification().value & Modification::kFSINoDepthLateInterlock);
  bool alpha_to_coverage_possible = !host_no_coverage_mask && !is_depth_only_fragment_shader_ &&""")


def renderer(text):
    anchor = ("  auto* vs_translation =\n"
              "      static_cast<VulkanShader::VulkanTranslation*>(vs->GetOrCreateTranslation(vs_mod.value));")
    text = once(text, anchor, SCENE_EXPORT + anchor)
    text = once(text, "  struct DrawSetup {", """  uint32_t linear_draws = 0, gamma_draws = 0;
  struct DrawSetup {
    bool static_export = false, gamma_export = false;""")
    anchor = "  key.ps_modification = ps ? ps_mod.value : 0;"
    text = once(text, anchor, anchor + """
  st.static_export = (key.ps_modification &
      SpirvShaderTranslator::Modification::kFSINoDepthLateInterlock) != 0;
  st.gamma_export = (key.ps_modification &
      SpirvShaderTranslator::Modification::kFSIFullDepthLateInterlock) != 0;""")
    anchor = "REXCVAR_DEFINE_BOOL(proto_apple_tile_batches,"
    text = once(text, anchor, """REXCVAR_DEFINE_BOOL(proto_apple_single_sample, false, "Prototype",
                     "Use one raster sample per guest pixel for the main scene")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
""" + anchor)
    text = once(text, "  bool multisample = true;", """  bool multisample = true;
  bool single_scene = false;
  uint32_t limited_width = UINT32_MAX;
  uint32_t pass_width_limit = UINT32_MAX;
  uint32_t narrow_passes = 0, reduced_samples = 0;""")
    text = once(text, "  multisample = REXCVAR_GET(p2_native_msaa);", """  multisample = REXCVAR_GET(p2_native_msaa);
  single_scene = !multisample && REXCVAR_GET(proto_apple_single_sample);
  if (single_scene) limited_width = uint32_t(proto_render_width());""")
    text = once(text, anchor, 'extern "C" int64_t proto_render_width();\n' + anchor)
    # Keep guest pitch/tile arithmetic, change only raster and copy sampling.
    # Use one policy for VPOS, depth aliases, viewport, clears and resolves.
    for axis in ("X", "Y"):
        marker = f"  uint32_t SampleScale{axis}(xenos::MsaaSamples guest) const {{"
        text = once(text, marker, marker + """
    if (single_scene && regs->Get<reg::RB_SURFACE_INFO>().surface_pitch == 1840) return 1;""")
    text = once(text, "    profile_draws = profile_pool && REXCVAR_GET(p2_native_gpu_profile_draws);",
                """    REXLOG_WARN("[apple-scene] pass_profile={} single_scene={} clip_width={}",
                profile_pool != VK_NULL_HANDLE, single_scene, limited_width);
    profile_draws = profile_pool && REXCVAR_GET(p2_native_gpu_profile_draws);""")
    # Render area can only be narrowed when the draw scissor proves it is safe.
    # Preserve the physical pitch, and reopen for a subsequent wider draw.
    text = once(text, "uint32_t clear_count = 0);",
                "uint32_t clear_count = 0, uint32_t area_limit = UINT32_MAX);")
    text = once(text, "const VkClearAttachment* initial, uint32_t clear_count) {",
                "const VkClearAttachment* initial, uint32_t clear_count, uint32_t area_limit) {")
    text = once(text, "    if (targets.depth != pass.depth) compatible = false;",
                """    if (targets.depth != pass.depth || area_limit > pass_width_limit) compatible = false;""")
    text = once(text, "  info.renderArea.extent = {width, height};\n  info.layerCount = 1;\n  info.colorAttachmentCount = color_count;",
                """  pass_width_limit = area_limit;
  if (area_limit < width) {
    ++narrow_passes;
    width = area_limit;
  }
  info.renderArea.extent = {width, height};
  info.layerCount = 1;
  info.colorAttachmentCount = color_count;""")
    text = once(text, "  if (!BeginPass(targets)) return skip(14);", """  uint32_t area_limit = UINT32_MAX;
  if (single_scene && targets.depth && r.Get<reg::RB_SURFACE_INFO>().surface_pitch == 1840) {
    if (uint64_t(st.scissor.offset[0]) + st.scissor.extent[0] <= limited_width)
      area_limit = limited_width;
    if (r.Get<reg::RB_SURFACE_INFO>().msaa_samples != xenos::MsaaSamples::k1X)
      ++reduced_samples;
  }
  if (!BeginPass(targets, nullptr, 0, area_limit)) return skip(14);
  linear_draws += st.static_export && !st.gamma_export;
  gamma_draws += st.gamma_export;""")
    anchor = '      REXLOG_WARN("[apple-perf] 60 scene frames'
    text = once(text, anchor, """      REXLOG_WARN("[apple-export] linear_rt0={} gamma_rt0={}",
                  linear_draws, gamma_draws);
      linear_draws = gamma_draws = 0;
      REXLOG_WARN("[apple-scene] narrowed_passes={} reduced_sample_draws={}",
                  narrow_passes, reduced_samples);
      narrow_passes = reduced_samples = 0;
""" + anchor)
    anchor = "    ResolveDestination* dest = textures.GetResolveDestination(\n        dest_base & 0x1FFFFFFF, dest_width, dest_height, dest_format, host_swizzle, c);"
    return once(text, anchor, """    if (!is_depth) {
      using CF = xenos::ColorFormat;
      const auto fmt = dest_info.copy_dest_format;
      if (fmt == CF::k_8 || fmt == CF::k_8_A || fmt == CF::k_8_B) {
        host_swizzle = dest_info.copy_dest_swap ? XE_GPU_MAKE_TEXTURE_SWIZZLE(B, B, B, B)
                                                : XE_GPU_MAKE_TEXTURE_SWIZZLE(R, R, R, R);
      } else if (fmt == CF::k_8_8) {
        host_swizzle = dest_info.copy_dest_swap ? XE_GPU_MAKE_TEXTURE_SWIZZLE(B, G, G, G)
                                                : XE_GPU_MAKE_TEXTURE_SWIZZLE(R, G, G, G);
      }
    }
""" + anchor)
