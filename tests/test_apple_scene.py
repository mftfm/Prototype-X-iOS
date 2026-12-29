import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_scene import guest_source, renderer, word_rotates


def rotate_expr(amount, mask):
    return (f"__builtin_rotateleft64(ctx.r11.u32 | (ctx.r11.u64 << 32), {amount})"
            f" & {mask:#X}").replace("0X", "0x")


class SceneTests(unittest.TestCase):
    def test_staged_guest_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clear = root / "prototype_recomp.26.cpp"
            clear.write_text("// dcbz r10,r7\n\tea = (address) & ~31;\n"
                             "\tmemset((void*)REX_RAW_ADDR(ea), 0, 32);\n" * 65)
            for unit, name, reg in ((71, "823B5D80", "r31"), (124, "823A5E68", "r3")):
                body = "".join(f"REX_STORE_U32(ctx.{reg}.u32 + {off}, temp.u32);\n"
                               for off in (1272, 1276, 1280))
                (root / f"prototype_recomp.{unit}.cpp").write_text(
                    f"DEFINE_REX_FUNC(sub_{name}) {{\n" + body + "}\n")
            scripted = root / "prototype_recomp.85.cpp"
            scripted.write_text("DEFINE_REX_FUNC(sub_823A5DD8) {}")
            op = root / "prototype_recomp.42.cpp"
            op.write_text(rotate_expr(27, 1) + ";\n" + rotate_expr(0, 0xFFFFFFFFFFFFFFFD) + ";")
            self.assertEqual(guest_source(root, root), {"xenon_dcbz": 65, "ambient_defaults": 2,
                                                     "word_rotates_narrow": 1,
                                                     "word_rotates_replicated": 1})
            self.assertEqual(op.read_text().count("__builtin_rotateleft32"), 2)
            self.assertEqual(clear.read_text().count("~127;"), 65)
            self.assertEqual(clear.read_text().count("0, 128);"), 65)
            for unit in (71, 124):
                code = (root / f"prototype_recomp.{unit}.cpp").read_text()
                self.assertIn("temp.u32 == 0x3f800000u", code)
                self.assertEqual(code.count(", adjusted.u32);"), 2)
                self.assertNotIn("1280, adjusted.u32", code)
            self.assertNotIn("px_ambient", scripted.read_text())
            with self.assertRaises(ValueError):
                guest_source(root, root)

    def test_keep_existing_arm_bitfield_patterns_and_unknown_expressions(self):
        source = rotate_expr(27, 1)
        for expr in (rotate_expr(2, 0xFFFFFFFC) + ";", source + ") | other",
                     source.replace("r11.u64", "r10.u64") + ";", source + "ULL;",
                     source + "0000000000000000;", rotate_expr(32, 1) + ";"):
            self.assertEqual(word_rotates(expr.encode()), (expr.encode(), [0, 0]))

    def test_replicated_word_equivalence(self):
        compiler = shutil.which("clang++") or shutil.which("g++") or shutil.which("cl")
        if not compiler:
            self.skipTest("C++20 compiler required")
        cases = []
        for shift in range(32):
            for mask in (1, 0xFFFF, 0x80000007, 0xFFFFFFFFFFFFFFFD, 0xFFFFFFFFBFFFFFFF):
                for insert in (False, True):
                    expr = rotate_expr(shift, mask)
                    if insert:
                        expr = f"({expr}) | (dest & ~uint64_t({mask:#x}));"
                    else:
                        expr += ";"
                    changed, counts = word_rotates(expr.encode())
                    if sum(counts):
                        cases.append("{ uint64_t before = " + expr + " uint64_t after = " +
                                     changed.decode() + " assert(before == after); }")
        self.assertGreater(len(cases), 150)
        code = r"""
#include <bit>
#include <cassert>
#include <cstdint>
uint64_t rotate64(uint64_t x, int n) { return std::rotl(x, n); }
uint32_t rotate32(uint32_t x, int n) { return std::rotl(x, n); }
int main() {
  struct { struct { uint64_t u64; uint32_t u32; } r11; } ctx;
  uint64_t state = 0;
  for (int i = 0; i < 2048; ++i) {
    ctx.r11 = {state, uint32_t(state)};
    state = state * 6364136223846793005ULL + 1442695040888963407ULL;
    uint64_t dest = (i & 1) ? state : ctx.r11.u64;
""" + "\n".join(cases) + "\n  }\n}\n"
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "rotates.cpp"
            exe = Path(tmp) / "rotates.exe"
            src.write_text(code.replace("__builtin_rotateleft", "rotate"), encoding="utf8")
            args = (["/nologo", "/std:c++20", str(src), "/Fe:" + str(exe)]
                    if Path(compiler).stem.lower() == "cl" else
                    ["-std=c++20", str(src), "-o", str(exe)])
            subprocess.run([compiler, *args], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)

    def test_profile_safety(self):
        source = (ROOT / "ios/source-port/PrototypeSDLMain.mm").read_text(encoding="utf8")
        self.assertIn("!bc && PXEnablePackedFont", source)
        self.assertLess(source.index("if (graphics.width <= 800)"), source.index("--proto_apple_single_sample=true"))
        self.assertNotIn("--p2_native_msaa=true", source)
        with self.assertRaises(ValueError):
            renderer("unexpected renderer")
