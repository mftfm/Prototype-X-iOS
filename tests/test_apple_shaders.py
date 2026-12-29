from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import apple_shaders as shaders


class ShaderTests(unittest.TestCase):
    def test_unknown_sdk_rejected(self):
        for transform in (shaders.header, shaders.fetch, shaders.renderer):
            with self.assertRaises(ValueError):
                transform("unreviewed")

    def test_native_selection_and_view_reuse(self):
        compiler = shutil.which("cl") or shutil.which("g++") or shutil.which("clang++")
        if not compiler:
            self.skipTest("C++17 compiler required")
        code = r"""
#include <cassert>
#include <cstdint>
#include <vector>
namespace rex::graphics::ucode { enum class FetchOpcode { kTextureFetch, kGetTextureComputedLod }; }
namespace xenos {
enum class FetchOpDimension { k2D, k3DOrStacked };
struct xe_gpu_texture_fetch_t {
    unsigned signs;
    int32_t exp_adjust : 6;
    int32_t lod_bias : 10;
};
}
namespace rex::graphics::texture_util {
unsigned SwizzleSigns(const xenos::xe_gpu_texture_fetch_t& x) { return x.signs; }
}
""" + shaders.SAMPLE_CLASS + r"""
using Op = rex::graphics::ucode::FetchOpcode;
using Dim = xenos::FetchOpDimension;
struct SpirvShaderTranslator { struct Modification {
""" + shaders.BITS + r"""
    uint64_t value;
}; };
using Mod = SpirvShaderTranslator::Modification;
struct Binding {
    unsigned fetch_constant;
    struct { Op opcode; Dim dimension; } fetch_instr;
    bool is_signed;
};
struct Shader {
    std::vector<Binding> bindings;
    uint64_t hash = 0;
    uint64_t ucode_data_hash() const { return hash; }
    const auto& texture_bindings() const { return bindings; }
};
struct Registers {
    xenos::xe_gpu_texture_fetch_t slots[32] = {};
    auto GetTextureFetch(unsigned slot) const { return slots[slot]; }
};
uint64_t select_slots(Shader* ps, Registers r, bool specialize_signs=true,
                      unsigned pitch=1840, bool depth=true) {
    struct { unsigned surface_pitch; } surface_info{pitch};
    struct { bool z_enable, stencil_enable; } depth_control{depth,false};
    Mod ps_mod{~Mod::kPlainMask};
""" + shaders.SELECT + r"""
    assert((ps_mod.value & ~Mod::kPlainMask) == ~Mod::kPlainMask);
    return ps_mod.value & Mod::kPlainMask;
}
bool use_signed(uint64_t mask, unsigned stage, Binding b) {
    struct { uint64_t plain_slots; } st{mask};
    uint64_t tb_key = 123;
""" + shaders.VIEWS + r"""
    assert(tb_key == (123 ^ mask));
    return needs_signed_view(stage,b);
}
bool direct(bool ps, bool texture_sign_specialization_enabled_, uint64_t mask,
            unsigned fetch_constant_index, Binding b) {
    namespace ucode = rex::graphics::ucode;
    auto is_pixel_shader = [&]{ return ps; };
    auto GetSpirvShaderModification = [&]{ return Mod{mask}; };
    using Modification = Mod;
    auto instr = b.fetch_instr;
""" + shaders.PLAIN + r"""
    return plain_sample;
}
int main() {
    Registers r;
    assert(!select_slots(nullptr,r));
    for (unsigned slot=0; slot<32; ++slot) {
        Binding b{slot,{Op::kTextureFetch,Dim::k2D},true};
        Shader ps{{b,b}};
        for (unsigned x=0; x<256; ++x) {
            r.slots[slot].signs = x;
            auto mask = select_slots(&ps,r);
            bool fast = x == 0 && slot < 11;
            assert(mask == (fast ? uint64_t(1) << (53+slot) : 0));
            assert(direct(true,true,mask,slot,b) == fast);
            assert(!direct(false,true,mask,slot,b));
            assert(!direct(true,false,mask,slot,b));
            assert(use_signed(mask,0,b));
            assert(use_signed(mask,1,b) == !fast);
        }
        r.slots[slot].signs = 0;
        assert(!select_slots(&ps,r,false));
        assert(!select_slots(&ps,r,true,640));
        assert(!select_slots(&ps,r,true,1840,false));
        b.fetch_instr.opcode = Op::kGetTextureComputedLod;
        assert(!direct(true,true,Mod::kPlainMask,slot,b));
        b.fetch_instr = {Op::kTextureFetch,Dim::k3DOrStacked};
        assert(!direct(true,true,Mod::kPlainMask,slot,b));
        Shader stacked{{b}};
        assert(!select_slots(&stacked,r));
    }
    Shader mixed{{{0,{Op::kTextureFetch,Dim::k2D},true},
                  {10,{Op::kTextureFetch,Dim::k2D},true}}};
    Shader glyph=mixed;
    glyph.hash=UINT64_C(0x79CD7A11F5EF092E);
    assert(select_slots(&glyph,r,true,640,false)==Mod::PlainSlot(0));
    assert(!select_slots(&glyph,r,false,640,false));
    r.slots[0].lod_bias=1;
    assert(!select_slots(&glyph,r,true,640,false));
    r.slots[0]={};
    r.slots[0].signs=255;
    assert(!select_slots(&glyph,r,true,640,false));
    assert(select_slots(&mixed,r)==Mod::PlainSlot(10));
    r.slots[0].signs=0;
    assert(select_slots(&mixed,r)==(Mod::PlainSlot(0)|Mod::PlainSlot(10)));
    for (int exp=-32; exp<32; ++exp) {
        for (int lod=-512; lod<512; ++lod) {
            auto& f=r.slots[0];
            f.exp_adjust=exp;
            f.lod_bias=lod;
            bool neutral=exp==0 && lod==0;
            assert((AppleSampleClass(f)==0)==neutral);
            assert(AppleSampleClass(f)==(neutral?0:0x200u));
            auto mask=select_slots(&mixed,r);
            assert(mask==(Mod::PlainSlot(10)|(neutral?Mod::PlainSlot(0):0)));
        }
    }
    r.slots[0]={};
    assert(select_slots(&mixed,r)==(Mod::PlainSlot(0)|Mod::PlainSlot(10)));
}
"""
        code += r"""
#include <vector>
namespace spv { enum { OpDecorate=71, DecorationNoContraction=42 }; }
struct TestMath {
  struct Modification {
    enum class DepthStencilMode { kEarlyHint, kNone };
    struct { DepthStencilMode depth_stencil_mode; } pixel;
    static constexpr uint64_t kFSINoDepthLateInterlock=1ull<<49, kPlainMask=~0ull<<53;
    uint64_t value;
  };
  unsigned flags;
  bool is_pixel_shader() const { return flags&1; }
  bool implicit_early_z_write_allowed() const { return flags&2; }
  TestMath& current_shader() { return *this; }
  Modification GetSpirvShaderModification() {
    return {{flags&4 ? Modification::DepthStencilMode::kEarlyHint : Modification::DepthStencilMode::kNone},
       (flags&8 ? 1ull<<49 : 0) | (flags&16 ? 1ull<<53 : 0)};
  }
  void run(std::vector<unsigned int>& module_uints) {
    bool edram_fragment_shader_interlock_=flags&32, is_depth_only_fragment_shader_=flags&64;
""" + shaders.SCENE_MATH + r"""
  }
};
int regression() {
  std::vector<unsigned> original{0x07230203,0,0,0,0, 0x30047,7,42, 0x40047,8,33,42, 0x10000};
  auto trimmed=original;
  trimmed.erase(trimmed.begin()+5,trimmed.begin()+8);
  for(unsigned f=0;f<128;++f) {
    auto words=original;
    TestMath{f}.run(words);
    assert(words==(f==31 ? trimmed : original));
    words=original;
    words.back()=0x50001;
    auto bad=words;
    TestMath{f}.run(words);
    assert(words==bad);
  }
  return 0;
}
int tested=regression();
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "shader.cpp"
            src.write_text(code, encoding="utf8")
            exe = Path(tmp) / "shader.exe"
            args = (["/nologo", "/EHsc", "/std:c++17", str(src), "/Fe:" + str(exe)]
                    if Path(compiler).stem.lower() == "cl"
                    else ["-std=c++17", str(src), "-o", str(exe)])
            subprocess.run([compiler, *args], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)
