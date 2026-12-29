"""Exercise the same mask selector the source overlay injects into Draw."""
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import apple_glyphs


class MenuShader(unittest.TestCase):
    def test_text_filter(self):
        compiler = shutil.which("cl") or shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            self.skipTest("C++17 compiler required")
        code = r"""
#include <cassert>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <cstdlib>
#include <cstdint>
#include "PrototypeBC.h"
""" + apple_glyphs.GEOMETRY + r"""
namespace xenos {
enum class TextureFormat { k_8, k_8_A, k_8_B, k_8_8_8_8 };
enum class FetchConstantType { kTexture, kInvalid };
enum class DataDimension { k2DOrStacked, k3D };
}
struct Fetch {
  xenos::FetchConstantType type = xenos::FetchConstantType::kTexture;
  xenos::TextureFormat format = xenos::TextureFormat::k_8;
  xenos::DataDimension dimension = xenos::DataDimension::k2DOrStacked;
  unsigned base_address=1, mip_max_level=0, stacked=0, swizzle=0, signs=0;
  struct { unsigned width=511, height=511; } size_2d;
  Fetch GetTextureFetch(unsigned slot) const {assert(slot==0); return *this;}
};
namespace rex::graphics {
auto GetBaseFormat(xenos::TextureFormat f) {return f;}
namespace texture_util {unsigned SwizzleSigns(Fetch f) {return f.signs;}}
}
struct Shader {
  uint64_t hash;
  uint64_t ucode_data_hash() const { return hash; }
};
bool select_mask(const Shader* active_ps, const Fetch& r) {
""" + apple_glyphs.SELECT + r"""
  return glyph_mask;
}
int main() {
  Shader text{UINT64_C(0x79CD7A11F5EF092E)}, other{1};
  Fetch f;
  assert(!select_mask(nullptr,f) && !select_mask(&other,f));
  if (!std::getenv("PROTOTYPE_RCF_FONT")) {
    assert(!select_mask(&text,f)); return 0;
  }
  for(unsigned s=0; s<4096; ++s) {
    f.swizzle=s;
    assert(select_mask(&text,f)==((s>>9)<4));
  }
  f.swizzle=0;
  for(unsigned i=1;i<=255;++i) {
    f.signs=i; assert(!select_mask(&text,f));
  }
  f.signs=0;
  f.stacked=1; assert(!select_mask(&text,f)); f.stacked=0;
  f.mip_max_level=1; assert(!select_mask(&text,f)); f.mip_max_level=0;
  f.size_2d.width=1024; assert(!select_mask(&text,f)); f.size_2d.width=511;
  f.format=xenos::TextureFormat::k_8_8_8_8; assert(!select_mask(&text,f));
  f.format=xenos::TextureFormat::k_8_A; assert(select_mask(&text,f));
  alignas(4) uint8_t coverage[4]={0,32,128,255};
  for(unsigned x=0;x<4;x++) {
    uint8_t pixel[4]={};
    prototype_bc::white_mask(coverage+x,0,pixel);
    assert(pixel[3]==coverage[x]);
  }
  // The actual text VS uses a stride of five dwords in VF95.
  float light[4] = {0,0,0,0}, sentinel[4] = {};
  uint32_t vertex[5] = {0x41200000,0x40000000,0x80ffffff,0x3f000000,0x3e800000};
  PXGlyphGeometry g;
  for (int i=0;i<3;++i) g.observe(vertex,light);
  assert(g.recover(sentinel) && g.alpha==128 && g.u==0.5f && g.v==0.25f);
  float uv[4];
  g.bounds(uv);
  assert(uv[0]==0.5f && uv[2]==0.5f && uv[1]==0.25f && uv[3]==0.25f);
  auto batch=g;
  vertex[3]=0x3e000000;
  vertex[4]=0x3f400000;
  batch.observe(vertex,light);
  batch.bounds(uv);
  assert(uv[0]==0.125f && uv[1]==0.25f && uv[2]==0.5f && uv[3]==0.75f);
  batch.invalid=true;
  batch.bounds(uv);
  assert(uv[0]>uv[2]);
  sentinel[3]=1;
  assert(!g.recover(sentinel));
  sentinel[1]=std::numeric_limits<float>::quiet_NaN();
  assert(g.recover(sentinel));
  auto selected=g;
  selected.invalid=true;
  assert(!selected.recover(sentinel));
  vertex[2]=0xffffff;
  PXGlyphGeometry transparent;
  for(int i=0;i<3;++i) transparent.observe(vertex,light);
  assert(!transparent.recover(sentinel));
  light[3]=100;
  g.observe(vertex,light);
  assert(g.rejected==3 && !g.recover(sentinel));
  vertex[3]=0x7fc00000;
  transparent.observe(vertex,light);
  assert(transparent.invalid);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "glyph.cpp"
            exe = Path(tmp) / "glyph.exe"
            inc = str(ROOT / "ios/source-port")
            src.write_text(code, encoding="utf8")
            args = (["/nologo", "/EHsc", "/std:c++17", "/I"+inc, str(src), "/Fe:"+str(exe)]
                    if Path(compiler).stem.lower() == "cl"
                    else ["-std=c++17", "-I"+inc, str(src), "-o", str(exe)])
            subprocess.run([compiler, *args], cwd=tmp, check=True)
            env = os.environ.copy()
            env.pop("PROTOTYPE_RCF_FONT", None)
            subprocess.run([str(exe)], cwd=tmp, env=env, check=True)
            env["PROTOTYPE_RCF_FONT"] = "enabled"
            subprocess.run([str(exe)], cwd=tmp, env=env, check=True)
