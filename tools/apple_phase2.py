"""Post-process only the pinned ReXGlue mount and audited Apple renderer."""


def once(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError("Phase two source anchor changed: " + anchor[:60])
    return text.replace(anchor, replacement)


def font_mount(text):
    text = once(text, "#include <chrono>", "#include <chrono>\n#include <cstdlib>")
    anchor = "  root_entry_ = std::unique_ptr<Entry>(root_entry);"
    text = once(text, anchor, anchor + r"""
  // Mount after index loading/saving. Bundle paths must never enter a disk index.
  auto mount_ui = [&]() {
    const char* bundle = std::getenv("PROTOTYPE_UI_ART");
    if (!bundle || !read_only_ || mount_path_ != "\\Device\\Harddisk0\\Partition1") return;
    auto* art = static_cast<HostPathEntry*>(root_entry->ResolvePath("art"));
    if (!art || art->ResolvePath("hud")) return;  // Preserve custom loose files.
    const std::filesystem::path source(bundle);
    for (const auto& info : rex::filesystem::ListFiles(source)) {
      if (info.name != "hud" || info.type != rex::filesystem::FileInfo::Type::kDirectory) continue;
      auto* hud = HostPathEntry::Create(this, art, source / info.name, info);
      art->children_.push_back(std::unique_ptr<Entry>(hud));
      PopulateEntry(hud);
      REXFS_WARN("[apple-ui] read-only Latin font mounted={}", hud->ResolvePath("fonts_latin.gfx") != nullptr);
      break;
    }
  };""")
    for spaces in ("      ", "  "):
        anchor = "\n" + spaces + "startup_trace::OnMount(this);"
        text = once(text, anchor, "\n" + spaces + "mount_ui();" + anchor)
    return text


def font_open(text):
    anchor = "  *out_file = new HostPathFile(desired_access, this, std::move(file_handle));"
    return once(text, anchor, """  if (name() == "gfxfontlib.gfx") {
    REXFS_WARN("[apple-ui] guest opened exported menu fonts");
  } else if (name() == "fonts_latin.gfx") {
    static const bool recorded = [] {
      REXFS_WARN("[apple-ui] guest opened Latin font");
      return true;
    }();
    (void)recorded;
  }
""" + anchor)


def gpu_source(text):
    anchor = "REXCVAR_DEFINE_UINT32(proto_apple_draw_batch,"
    text = once(text, anchor, """REXCVAR_DEFINE_BOOL(proto_apple_tile_batches, false, "Prototype",
                     "Extend automatic batches during heavy active render passes");
""" + anchor)
    text = once(text, "  if (submission_draws >= std::clamp(REXCVAR_GET(proto_apple_draw_batch), 64u, 256u)) Submit();",
                """  const auto batch_limit = std::clamp(REXCVAR_GET(proto_apple_draw_batch), 64u, 256u);
  if (submission_draws >= batch_limit &&
      (!in_pass || frame_draw_count < 1200 || submission_draws >= 256 ||
       !REXCVAR_GET(proto_apple_tile_batches))) Submit();""")
    # Keep the last complete prewarm file until its replacement has closed.
    text = once(text, "  size_t prewarm_saved_keys = 0;", """  std::atomic<size_t> prewarm_saved_keys{0};
  std::chrono::steady_clock::time_point last_checkpoint{};""")
    text = once(text, """  if (prewarm_enabled && !prewarm_path.empty() && prewarm_keys.size() != prewarm_saved_keys &&
      now - last_pipeline_time > std::chrono::seconds(5) && !prewarm_writing.load()) {
    SavePrewarm();""", """  if (prewarm_enabled && !prewarm_path.empty() && !prewarm_writing.load() &&
      now - last_checkpoint > std::chrono::seconds(10) &&
      prewarm_keys.size() != prewarm_saved_keys.load() &&
      (now - last_pipeline_time > std::chrono::seconds(5) ||
       prewarm_keys.size() >= prewarm_saved_keys.load() + 64)) {
    last_checkpoint = now;
    SavePrewarm();""")
    text = once(text, "void Renderer::Impl::SavePrewarm() {\n  prewarm_saved_keys = prewarm_keys.size();",
                "void Renderer::Impl::SavePrewarm() {")
    before, tail = text.split("void Renderer::Impl::SaveDriverCache() {")
    prefix, save = before.split("void Renderer::Impl::SavePrewarm() {")
    save = once(save, """        std::filesystem::remove(path, error);
        std::filesystem::rename(temporary, path, error);""",
                """        std::filesystem::rename(temporary, path, error);
        written = !error;
        if (written) prewarm_saved_keys.store(key_count);""")
    return prefix + "void Renderer::Impl::SavePrewarm() {" + save + "void Renderer::Impl::SaveDriverCache() {" + tail
