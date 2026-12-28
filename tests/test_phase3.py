import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_phase3 import ARCHIVE_VIEW, archive_read, tile_source


class PhaseThree(unittest.TestCase):
    def test_pins(self):
        for transform in (archive_read, tile_source):
            with self.assertRaises(ValueError):
                transform("")

    def test_guest_read(self):
        compiler = shutil.which("clang++") or shutil.which("g++") or shutil.which("cl")
        if not compiler:
            self.skipTest("C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "view.cpp"
            exe = Path(tmp) / ("view.exe" if sys.platform == "win32" else "view")
            src.write_text("""
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <vector>
""" + ARCHIVE_VIEW + """
int main() {
  std::vector<uint8_t> font(101857), library(116820, 0x4D), buf(101861, 0xCC);
  for (size_t i = 0; i < font.size(); ++i) font[i] = uint8_t(i*17);
  for (size_t i = 0; i < 4; ++i)
    assert(PXFontView(buf.data()+i+1, 6944+i, 1, font, library) == 1);
  assert(buf[0] == 0xCC && buf[5] == 0xCC);
  assert(buf[1] == 0 && buf[2] == 1 && buf[3] == 0x8d && buf[4] == 0xe1);
  for (size_t step : {1u, 2048u, 65536u, 131072u}) {
    std::fill(buf.begin(), buf.end(), 0xCC);
    for (size_t i = 0; i < buf.size(); i += step)
      PXFontView(buf.data()+i, 34228222+i, std::min(step, buf.size()-i), font, library);
    assert(std::equal(font.begin(), font.end(), buf.begin()+2));
    assert(buf.front() == 0xCC && buf[1] == 0xCC && buf[101859] == 0xCC && buf.back() == 0xCC);
  }
  assert(!PXFontView(buf.data(), SIZE_MAX, 8, font, library));
  assert(!PXFontView(buf.data(), 34228224, 0, font, library));
  assert(PXFontView(buf.data(), 1340, 4, font, library) == 8);
  assert(buf[0] == 0 && buf[1] == 1 && buf[2] == 0xc8 && buf[3] == 0x54);
  std::vector<uint8_t> both(34359296 - 34228224 + library.size() + 2, 0xCC);
  assert(PXFontView(both.data(), 34228223, both.size(), font, library) == 18);
  assert(both[0] == 0xCC && both[1 + font.size()] == 0xCC && both.back() == 0xCC);
  assert(std::equal(library.begin(), library.end(), both.end() - library.size() - 1));
  assert(PXFontView(buf.data(), 34359296 + library.size() - 1, 2, font, library) == 16);
  assert(buf[0] == 0x4D && buf[1] == 1);
  library.pop_back();
  assert(!PXFontView(buf.data(), 6944, 8, font, library));
  library.push_back(0);
  font.pop_back();
  assert(!PXFontView(buf.data(), 6944, 8, font, library));
}
""", encoding="utf8")
            flags = (["/nologo", "/std:c++17", "/O2", "/Fe:"+str(exe)]
                     if Path(compiler).stem.lower() == "cl" else
                     ["-std=c++17", "-O2", "-o", str(exe)])
            subprocess.run([compiler, *flags, str(src)], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)
