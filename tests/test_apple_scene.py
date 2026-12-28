import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_scene import guest_source, renderer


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
            self.assertEqual(guest_source(root, root), {"xenon_dcbz": 65, "ambient_defaults": 2})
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

    def test_profile_safety(self):
        source = (ROOT / "ios/source-port/PrototypeSDLMain.mm").read_text(encoding="utf8")
        self.assertIn("!bc && graphics.width <= 800 && PXEnablePackedFont", source)
        self.assertLess(source.index("if (graphics.width <= 800)"), source.index("--proto_apple_single_sample=true"))
        self.assertNotIn("--p2_native_msaa=true", source)
        with self.assertRaises(ValueError):
            renderer("unexpected renderer")
