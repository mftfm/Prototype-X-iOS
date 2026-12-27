from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import regenerate


class RegenerationTests(unittest.TestCase):
    def test_require_exact_hash_even_after_normalizing_newlines(self):
        for want in (b"example\n", b"example\r\n"):
            entry = {"path": "entry.cpp", "bytes": len(want), "sha256": regenerate.digest(want)}
            for source in (b"example\n", b"example\r\n"):
                self.assertEqual(regenerate.matching_bytes(source, entry), want)
            self.assertIsNone(regenerate.matching_bytes(b"EXAMPLE\n", entry))

    def test_only_exact_inventory_is_publishable(self):
        with tempfile.TemporaryDirectory() as work:
            source, out = Path(work)/"source", Path(work)/"target"
            source.mkdir()
            (source/"x.h").write_bytes(b"data")
            (source/"y.h").write_bytes(b"evil")
            (source/"codegen.stamp").write_bytes(b"ignored")
            (source/"extra.cpp").write_bytes(b"extra")
            records = [{"path": name, "bytes": 4, "sha256": regenerate.digest(b"data")}
                       for name in ("x.h", "y.h", "z.h")]
            result = regenerate.collect(source, out, records)
            self.assertEqual(result, {"missing": ["z.h"], "unexpected": ["extra.cpp"], "changed": ["y.h"]})
            self.assertEqual([p.name for p in out.iterdir()], ["x.h"])

    def test_wrong_game_is_never_staged(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            (root/"default.xex").write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "default.xex"):
                regenerate.stage_inputs(root, root, root/"stage")
            self.assertFalse((root/"stage").exists())
            self.assertEqual((root/"default.xex").read_bytes(), b"wrong")
