"""Font lookup beyond the system folders, the per-user font folders, and missing-font
messages that name the styles. No Typst needed: the fonts are minimal hand-made files."""
import contextlib
import io
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import build_typ as B  # noqa: E402
import engine  # noqa: E402
import fontfind  # noqa: E402
import pdf_publisher  # noqa: E402
import tagged  # noqa: E402


def fake_font(path, family, subfamily="Regular", mac=False):
    """An sfnt with only a 'name' table: enough for fontfind.family_names."""
    recs = [(1, family), (2, subfamily)]
    strings, entries = b"", []
    for nid, text in recs:
        raw = text.encode("mac_roman") if mac else text.encode("utf-16-be")
        pid, eid, lid = (1, 0, 0) if mac else (3, 1, 0x409)
        entries.append(struct.pack(">HHHHHH", pid, eid, lid, nid, len(raw), len(strings)))
        strings += raw
    name = struct.pack(">HHH", 0, len(entries), 6 + 12 * len(entries)) + b"".join(entries) + strings
    head = struct.pack(">IHHHH", 0x00010000, 1, 16, 0, 0)
    table = struct.pack(">4sIII", b"name", 0, 12 + 16, len(name))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(head + table + name)


class FamilyNames(unittest.TestCase):
    def test_windows_and_mac_names(self):
        with tempfile.TemporaryDirectory() as d:
            fake_font(Path(d) / "a.otf", "Demo Grotesk")
            fake_font(Path(d) / "b.ttf", "Mac Serif", mac=True)
            (Path(d) / "c.otf").write_bytes(b"not a font")
            self.assertEqual(fontfind.family_names(Path(d) / "a.otf"), {"Demo Grotesk"})
            self.assertEqual(fontfind.family_names(Path(d) / "b.ttf"), {"Mac Serif"})
            self.assertEqual(fontfind.family_names(Path(d) / "c.otf"), set())

    def test_collection(self):
        with tempfile.TemporaryDirectory() as d:
            one = Path(d) / "one.otf"
            fake_font(one, "Inner Family")
            font = one.read_bytes()
            ttc = struct.pack(">4sHHII", b"ttcf", 1, 0, 1, 16) + font
            # offsets inside the single font are relative to the file start: shift its name table
            ttc = bytearray(ttc)
            off = struct.unpack_from(">I", ttc, 16 + 12 + 8)[0]
            struct.pack_into(">I", ttc, 16 + 12 + 8, off + 16)
            (Path(d) / "c.ttc").write_bytes(bytes(ttc))
            self.assertEqual(fontfind.family_names(Path(d) / "c.ttc"), {"Inner Family"})


class Locate(unittest.TestCase):
    def home(self, d):
        h = Path(d)
        lib = h / "Fonts" / "Foundries.rightfontlibrary" / "fonts" / "U"
        fake_font(lib / "Urban Demo Regular" / "UD-Regular.otf", "Urban Demo")
        fake_font(lib / "Urban Demo Bold" / "UD-Bold.otf", "Urban Demo", "Bold")
        fake_font(h / "Fonts" / "Foundries.rightfontlibrary" / "fonts" / "L" / "Lipa" / "l.otf", "Lipa Demo")
        fake_font(h / "Library/Application Support/Adobe/CoreSync/plugins/livetype/.r/.123.otf", "Adobe Demo")
        fake_font(h / ".hidden" / "x.rightfontlibrary" / "fonts" / "h.otf", "Hidden Demo")
        return h

    def test_manager_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            dirs = fontfind.manager_dirs(h)
            self.assertIn(h / "Fonts/Foundries.rightfontlibrary/fonts", dirs)
            self.assertIn(h / "Library/Application Support/Adobe/CoreSync/plugins/livetype", dirs)
            self.assertFalse(any(".hidden" in str(x) for x in dirs))

    def test_locate_gives_the_folder_with_every_cut(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            found = fontfind.locate(["urban demo", "Adobe Demo", "Nowhere"], fontfind.manager_dirs(h))
            self.assertEqual(found["urban demo"], str(h / "Fonts/Foundries.rightfontlibrary/fonts/U"))
            self.assertEqual(found["Adobe Demo"],
                             str(h / "Library/Application Support/Adobe/CoreSync/plugins/livetype/.r"))
            self.assertNotIn("Nowhere", found)

    def test_hint_names_the_exact_font_path(self):
        with tempfile.TemporaryDirectory() as d:
            h = self.home(d)
            lines = pdf_publisher.font_path_hint(["Urban Demo"], home=h)
            text = "\n".join(lines)
            self.assertIn(f'Urban Demo: --font-path "{h / "Fonts/Foundries.rightfontlibrary/fonts/U"}"', text)
            self.assertIn("not added automatically", text)
            self.assertIn("font_paths = [", text)
            self.assertEqual(pdf_publisher.font_path_hint(["Nowhere"], home=h), [])


class UserFontPaths(unittest.TestCase):
    def test_env_then_config(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "cfg" / "pdf-publisher" / "config.toml"
            cfg.parent.mkdir(parents=True)
            cfg.write_text('font_paths = ["~/Fonts/A", "/opt/fonts"]\n', encoding="utf-8")
            env = {"XDG_CONFIG_HOME": str(Path(d) / "cfg"),
                   fontfind.ENV: os.pathsep.join(["/x/one", " ", "/x/two"])}
            got = fontfind.user_font_paths(env, home=d)
            self.assertEqual([p for p, _ in got],
                             ["/x/one", "/x/two", str(Path("~/Fonts/A").expanduser()), "/opt/fonts"])
            self.assertEqual(got[0][1], fontfind.ENV)
            self.assertEqual(got[2][1], str(cfg))

    def test_nothing_set(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(fontfind.user_font_paths({}, home=d), [])
            self.assertEqual(fontfind.config_file({}, home=d), Path(d) / ".config/pdf-publisher/config.toml")


class MissingVariantNamesStyles(unittest.TestCase):
    def test_italic_from_a_character_style(self):
        cfg = json.loads((SKILL / "presets/annual-report-215-square/styles.json").read_text(encoding="utf-8"))
        src = SKILL / "examples/sample-report/text.txt"
        job = B.Job(cfg, target="print", base=src.parent)
        job.typ(tagged.read(src, cfg["paragraph_styles"], cfg.get("aliases", {})))
        body = job.family(job.eff("text", "font"))
        rec = job.fonts_needed[(body, 400, True)]
        self.assertIn("character style {i:} in @text", rec["styles"])
        available = {body: {(300, False), (400, False), (500, False), (700, False)}}
        errors, _ = engine.check_fonts({(body, 400, True): rec}, available)
        self.assertEqual(len(errors), 1)
        self.assertIn("asked for by character style {i:} in @text", errors[0])
        self.assertIn("has: 300, 400, 500, 700", errors[0])
        errors, warnings = engine.check_fonts({(body, 400, True): rec}, available, allow_fallback=True)
        self.assertEqual(errors, [])
        self.assertIn("{i:}", warnings[0])

    def test_family_lists_every_style(self):
        need = {("Gone Sans", 700, False): {"line": "line 4", "styles": ["paragraph style @h1", "paragraph style @h2"]}}
        errors, _ = engine.check_fonts(need, {})
        self.assertIn("asked for by paragraph style @h1, paragraph style @h2; first used: line 4", errors[0])


if __name__ == "__main__":
    unittest.main()
