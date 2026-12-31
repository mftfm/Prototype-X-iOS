import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_textures import stage_textures, texture_source


class TextureTests(unittest.TestCase):
    def test_unknown_renderer_rejected(self):
        with self.assertRaises(ValueError):
            texture_source("")

    def test_pinned_cache(self):
        native = ROOT / "references/prototype-switch/prototype/src/native"
        if not native.is_dir():
            self.skipTest("Pinned renderer checkout needed")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "src/native"
            folder.mkdir(parents=True)
            file = folder / "native_textures.cpp"
            shutil.copyfile(native / file.name, file)
            result = stage_textures(root, root)
            self.assertNotEqual(result["before_sha256"], result["after_sha256"])
            self.assertTrue((folder / "PrototypeBC.h").is_file())
            text = file.read_text(encoding="utf8")
            self.assertLess(text.index("const bool signed_bc"), text.index("bool host_blocks = host_format"))
            self.assertEqual(text.count("info.format = host_format.unorm;"), 2)
            self.assertIn("signed_bc ? 0x80000000u", text)
            self.assertIn("if (im.native_bc)", text)
            self.assertIn("pressure = PXConsumeMemoryWarning()", text)
            self.assertIn("texture->last_used_frame <= completed_frame", text)
            self.assertIn("b.free.begin()->second != pool_block_size", text)
            self.assertIn("im.px_trim_frames == 28", text)
            self.assertIn("else pool_blocks[block] = std::move(b);", text)
            for kind in ("565", "1555", "4444"):
                self.assertIn(f"!im.pack{kind}", text)
                self.assertIn(f"case Conversion::kExpand{kind}:", text)
            self.assertNotIn("CopySwapBlock(endian, &v, in, 2);", text)
            self.assertNotIn("CopySwapBlock(endian, block", text)
            self.assertIn("ConvertTexelCTX1ToR8G8(xenos::Endian::kNone", text)
            self.assertLess(text.index("if (budget.take"), text.index("total >= kStreamBytes"))
            self.assertIn("if (!staging) staging = upload.allocate", text)
            self.assertIn("im.atlas_budget = {};", text)
            self.assertIn("white_mask ? 0x40000000u", text)
            self.assertIn("!im.native_bc && !is_signed && base_page", text)
            self.assertIn("fetch_info->block_width == 1 && fetch_info->block_height == 1", text)
            self.assertIn("dest.host_swizzle = host_swizzle;\n        im.ForgetAnswersAt(address, stats_);", text)
            self.assertIn("im.compact_bc1 = REXCVAR_GET(proto_apple_compact_bc1);", text)
            self.assertIn("mono ? checked.base.CheckExact", text)
            self.assertIn("movie ? im.movie_budget : mono ? im.mono_budget", text)
            self.assertIn("prototype_bc::abandoned_stream", text)
            self.assertIn("pending.last_used_frame = im.frame;", text)
            self.assertIn("im.native_bc ? 64 : 16", text)
            self.assertLess(text.index("im.reap_thread.join()"), text.index("im.pool_blocks.clear()"))
            self.assertLess(text.index("im.textures.clear()"), text.index("im.pool_blocks.clear()"))
            self.assertIn("[apple-textures]", text)
            # A private glyph replacement must leave unrelated scene entries live.
            start = text.index("VkImageView TextureCache::GetView(")
            lookup = text[start:text.index("Impl::Memo& memo =", start)]
            self.assertIn("if (glyph_mask)", lookup)
            self.assertIn("return glyph_view;", lookup)
            replace = text.split("im.textures.erase(existing);")[-1].split("if (!texture || reuse_image)")[0]
            self.assertLess(replace.index("if (!glyph_mask)"), replace.index("im.memo.clear()"))
            self.assertIn("!glyph_mask && checked.frame == im.frame", text)
            self.assertIn("!glyph_mask && base_page && fetch_info", text)
            self.assertIn("bool force_upload_now = glyph_mask", text)
            self.assertIn("if (glyph_mask) key.format |= 0x20000000u", text)
            self.assertIn("RunUntile(*job);", text)
            self.assertIn("bool white_mask = glyph_alpha ||", text)

            self.assertLess(text.index("if (retired.frame > completed_frame) return false;"),
                            text.index("im.RecycleUpload(job->staging)"))
            self.assertLess(text.index("im.reap_thread.join()"), text.index("im.idle_uploads"))
            self.assertLess(text.index("RunUntile(job->untile)"),
                            text.index("FlushMappedMemoryRange(device, job->staging"))
            self.assertLess(text.index("FlushMappedMemoryRange(device, job->staging"),
                            text.index("job->done.store(true"))
            self.assertNotIn("job.staging_buffer", text)

    def test_upload_reuse(self):
        from apple_textures import STAGING_ALLOCATION, STAGING_METHODS
        compiler = shutil.which("clang++") or shutil.which("g++") or shutil.which("cl")
        if not compiler:
            self.skipTest("C++17 compiler required")
        code = r"""
#include <cassert>
#include <atomic>
#include <cstdint>
#include <mutex>
#include <utility>
using VkDeviceSize = uint64_t;
using VkBuffer = unsigned;
using VkDeviceMemory = unsigned;
constexpr int VK_NULL_HANDLE = 0, VK_BUFFER_USAGE_TRANSFER_SRC_BIT = 1, VK_SUCCESS = 0;
constexpr uint64_t VK_WHOLE_SIZE = ~uint64_t(0);
struct Device {
  mutable unsigned made=0, freed=0, unmapped=0, destroyed=0;
  bool fail=false;
  unsigned device() const { return 1; }
  Device& functions() { return *this; }
  int vkMapMemory(unsigned, unsigned, int, uint64_t, int, void** out) {
    *out = this; return fail ? -1 : VK_SUCCESS;
  }
  void vkUnmapMemory(unsigned, unsigned) const { ++unmapped; }
  void vkDestroyBuffer(unsigned, unsigned, void*) const { ++destroyed; }
  void vkFreeMemory(unsigned, unsigned, void*) const { ++freed; }
};
namespace rex::ui::vulkan::util {
enum class MemoryPurpose { kUpload };
bool CreateDedicatedAllocationBuffer(Device* d, VkDeviceSize size, int, MemoryPurpose,
                                    unsigned& b, unsigned& m, unsigned* type, uint64_t* bytes) {
  b=m=++d->made; *type=1; *bytes=size+256; return true;
}
}
""" + STAGING_ALLOCATION + r"""
struct Cache {
  Device* device;
  bool texture_pool = true;
""" + STAGING_METHODS + r"""
};
int main(){
  Device dev;
  Cache pool{&dev};
  StreamAllocation a{}, b{}, c{};
  assert(pool.AcquireUpload(a,1000));
  assert(pool.AcquireUpload(b,6000));
  auto small=a.buffer, large=b.buffer;
  assert(small!=large && pool.idle_bytes==0);
  pool.RecycleUpload(b);
  pool.RecycleUpload(a);
  assert(!a.buffer && !b.buffer && pool.idle_bytes==7512);
  assert(pool.AcquireUpload(a,999) && a.buffer==small);
  assert(pool.AcquireUpload(b,6000) && b.buffer==large);
  assert(pool.staging_hits==2 && pool.idle_bytes==0 && dev.made==2);
  pool.FreeUpload(a);
  pool.FreeUpload(b);
  dev.fail=true;
  assert(!pool.AcquireUpload(c,5000));
  assert(!c.buffer && !c.mapping && dev.unmapped==2 && dev.freed==3);
  dev.fail=false;
  for(unsigned i=1;i<=16;++i){
    assert(pool.AcquireUpload(c,i*64000));
    pool.RecycleUpload(c);
    assert(pool.idle_bytes<=pool.kIdleUploadBytes && !c.buffer);
  }
  auto idle=pool.idle_bytes;
  pool.texture_pool=false;
  assert(pool.AcquireUpload(c,32));
  pool.RecycleUpload(c);
  assert(pool.idle_bytes==idle);
  for(auto& x:pool.idle_uploads)pool.FreeUpload(x);
  assert(dev.destroyed==dev.made && dev.freed==dev.made && dev.unmapped+1==dev.made);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "staging.cpp"
            exe = Path(tmp) / "staging.exe"
            src.write_text(code, encoding="utf8")
            flags = (["/nologo", "/std:c++17", "/EHsc", "/Fe:"+str(exe)]
                     if Path(compiler).stem.lower() == "cl" else
                     ["-std=c++17", "-o", str(exe)])
            subprocess.run([compiler, *flags, str(src)], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)

    def test_blocks(self):
        compiler = shutil.which("clang++") or shutil.which("g++") or shutil.which("cl")
        if not compiler:
            self.skipTest("C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / ("bc.exe" if sys.platform == "win32" else "bc")
            inc = str(ROOT / "ios/source-port")
            flags = (["/nologo", "/std:c++17", "/O2", "/I"+inc, "/Fe:"+str(exe)]
                     if Path(compiler).stem.lower() == "cl" else
                     ["-std=c++17", "-O2", "-I", inc, "-o", str(exe)])
            subprocess.run([compiler, *flags, str(ROOT / "tests/native/bc.cpp")], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)
