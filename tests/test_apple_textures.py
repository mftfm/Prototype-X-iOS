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
