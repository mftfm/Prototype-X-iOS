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
            self.assertIn("!glyph_mask && memo.view", text)
            self.assertIn("!glyph_mask && checked.frame == im.frame", text)
            self.assertIn("!glyph_mask && base_page && fetch_info", text)
            self.assertIn("bool force_upload_now = glyph_mask", text)
            self.assertIn("if (glyph_mask) key.format |= 0x20000000u", text)
            self.assertIn("RunUntile(*job);", text)
            self.assertIn("bool white_mask = glyph_alpha ||", text)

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
