from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ConfigDefaultsTests(unittest.TestCase):
    def test_profile_is_applied_after_selection_before_runtime_init(self):
        source = (ROOT / "ios/source-port/PrototypeSDLMain.mm").read_text(encoding="utf8")
        config = tomllib.loads((ROOT / "ios/config/prototype.toml").read_text(encoding="utf8"))
        self.assertIs(config["p2_native_texture_pool"], True)
        self.assertEqual(config["p2_native_texture_cache_mb"], 64)
        self.assertLess(source.index("bool ready = ImportResources"), source.index("PXGraphicsProfile()"))
        for axis in ["width", "height"]:
            flag = source.index("--proto_render_" + axis)
            self.assertLess(source.index("PXGraphicsProfile()"), flag)
            self.assertLess(flag, source.index("pointers.push_back"))
        self.assertIn("prototype.pre-x14.toml", source)

    def test_english_uses_original_game_data(self):
        config = tomllib.loads((ROOT / "ios/config/prototype.toml").read_text(encoding="utf8"))
        self.assertEqual(config["user_language"], 1)
        launch = (ROOT / "ios/source-port/PrototypeSDLMain.mm").read_text(encoding="utf8")
        self.assertNotIn("game-zh", launch)
        importer = (ROOT / "ios/import/PrototypeImportViewController.m").read_text(encoding="utf8")
        self.assertNotIn("PrototypeInstallChinese", importer)

    def test_upgrade_changes_old_factory_values_and_preserves_comments_and_custom_settings(self):
        compiler = shutil.which('g++') or shutil.which('clang++')
        if not compiler:
            self.skipTest('C++ compiler unavailable')
        source = r'''
#include "PrototypeConfigDefaults.h"
#include <cassert>
int main() {
  static_assert(PrototypeGraphics("auto", false).width == 800);
  static_assert(PrototypeGraphics("auto", true).height == 544);
  static_assert(PrototypeGraphics("quality", false).width == 1280);
  static_assert(PrototypeGraphics("balanced", false).width == 960);
  static_assert(PrototypeGraphics("performance", true).height == 448);
  static_assert(PrototypeGraphics("low", false).width == 640);
  static_assert(PrototypeGraphics("low", true).height == 352);
  for (auto preset : {"low", "auto", "quality", "balanced", "performance", "invalid"}) {
    const auto size = PrototypeGraphics(preset, false);
    assert(size.width % 80 == 0 && size.height % 16 == 0);
  }
  const auto migratedProfile = PrototypeUpgradeFPSDefaults(
      "p2_native_texture_cache_mb = 80 # customized\np2_native_texture_pool = 64\nuser_language = 1\n");
  assert(migratedProfile.find("p2_native_texture_cache_mb = 80 # customized") != std::string::npos);
  assert(migratedProfile.find("p2_native_texture_pool = true") != std::string::npos);
  assert(migratedProfile.find("user_language = 1") != std::string::npos);
  assert(PrototypeUpgradeFPSDefaults(migratedProfile) == migratedProfile);
  const auto defaults = {PrototypeFactoryValue{"fast", "true", "false"},
                         PrototypeFactoryValue{"renderer", "\"native\"", "\"xenos\""}};
  auto migrated = PrototypeMigrateFactoryValues(
    "# fast = true\r\n fast\t= true  # keep\r\nrenderer = \"native\"\r\npath = \"untouched\"", defaults);
  assert(migrated == "# fast = true\r\n fast\t= false  # keep\r\nrenderer = \"xenos\"\r\npath = \"untouched\"");
  assert(PrototypeMigrateFactoryValues(migrated, defaults) == migrated);
  assert(PrototypeMigrateFactoryValues("fast_extra = true\nfast = false\nrenderer = \"custom\"", defaults) ==
    "fast_extra = true\nfast = false\nrenderer = \"custom\"");
  assert(PrototypeMigrateFactoryValues("# no active values", defaults) ==
    "# no active values\nfast = false\nrenderer = \"xenos\"\n");
  assert(PrototypeMigrateFactoryValues("fast=true\nrenderer=\"native\" # note", defaults) ==
    "fast=false\nrenderer=\"xenos\" # note");
}
'''
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            cpp = directory / 'migration.cpp'
            cpp.write_text(source)
            binary = directory / ('migration.exe' if sys.platform == 'win32' else 'migration')
            subprocess.run([compiler, '-std=c++17', '-I', str(ROOT / 'ios/source-port'),
                            str(cpp), '-o', str(binary)], check=True, capture_output=True)
            subprocess.run([str(binary)], check=True, capture_output=True)


if __name__ == '__main__':
    unittest.main()
