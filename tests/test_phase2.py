import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from apple_phase2 import font_mount, font_open, gpu_source
from latin_font import BUTTONS, Font, check_menu, convert, validate_exports, convert_exports
from swf_font_scale import scale_metric


class PhaseTwo(unittest.TestCase):
    def test_pins(self):
        for transform in (font_mount, font_open, gpu_source, convert):
            with self.assertRaises(ValueError):
                transform(b"" if transform is convert else "")

    def test_font_metrics_and_wide_code_table(self):
        self.assertEqual(scale_metric((-200).to_bytes(2, "little", signed=True)),
                         (-10).to_bytes(2, "little", signed=True))
        glyph = (bytes(2), bytes((12, 0)), bytes((8, 0)))
        font = Font(3, 0x8c, 1, b"Test", bytes(6), {65: glyph, 0x120: glyph},
                    [(65, 0x120, bytes((255, 255)))])
        self.assertEqual(Font.parse(font.encode()), font)

    def test_prompt_coverage(self):
        menu = {str(c) + "_SYMBOL": chr(c) for c in BUTTONS if c != 184}
        menu["tutorial"] = "".join(map(chr, range(33, 127))) + chr(184)
        glyph = (b"abc", bytes((32, 0)), bytes((8, 0)))
        fonts = {i: Font(i, 0x8c, 1, b"Test", bytes(6),
                         dict.fromkeys(set(range(33, 127)) | BUTTONS, glyph), [])
                 for i in (1, 3, 5)}
        check_menu(fonts, menu)
        for bad in (None, (b"", glyph[1], glyph[2]), (b"abc", bytes(2), glyph[2]),
                    (b"xyz", glyph[1], glyph[2])):
            if bad is None:
                del fonts[1].glyphs[9674]
            else:
                fonts[1].glyphs[9674] = bad
            with self.assertRaises(ValueError):
                check_menu(fonts, menu)

    def test_exported_menu_font_ids_are_not_the_latin_ids(self):
        import struct
        def movie(tags):
            data = bytearray(b'GFX\x08' + bytes(9))
            for kind, body in tags:
                data.extend(struct.pack('<HI', kind << 6 | 63, len(body)))
                data.extend(body)
            data.extend(bytes(2))
            struct.pack_into('<I', data, 4, len(data))
            return bytes(data)

        glyph = (b"abc", bytes((32, 0)), bytes((8, 0)))
        latin, linked = [], []
        for source, ident, name in [(5, 1, b'TitleFont'), (1, 2, b'SubtitleFont'), (3, 3, b'BodyFont')]:
            face = Font(source, 0x8c, 1, name, bytes(6), dict.fromkeys(BUTTONS, glyph), [])
            latin.append((48, face.encode()))
            face.ident = ident
            linked.append((48, face.encode()))
            linked.append((56, struct.pack('<HH', 1, ident) + name + b'\0'))
        faces = validate_exports(movie(linked), movie(latin))
        self.assertEqual([faces[i].ident for i in [1, 3, 5]], [2, 3, 1])
        for bad in [linked[:-1], linked + [linked[-1]]]:
            with self.assertRaises(ValueError):
                validate_exports(movie(bad), movie(latin))
        with self.assertRaises(ValueError):
            convert_exports(movie(linked), movie(latin))

    def test_mount_is_transient(self):
        source = """#include <chrono>
  root_entry_ = std::unique_ptr<Entry>(root_entry);
      startup_trace::OnMount(this);
  SaveIndex();
  startup_trace::OnMount(this);"""
        result = font_mount(source)
        self.assertEqual(result.count("mount_ui();"), 2)
        self.assertLess(result.index("SaveIndex();"), result.rindex("mount_ui();"))
        self.assertIn('art->ResolvePath("hud")', result)
        self.assertIn("!read_only_", result)
