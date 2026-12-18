"""Tagged-text reader shared by every output (scripts/tagged.py)."""
import sys
import tempfile
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL / "scripts"))
import tagged  # noqa: E402
import typography  # noqa: E402

PS = {"_base": {"name": "Base"}, "text": {"name": "Body", "just": "LeftJustified"},
      "h1": {"name": "H1"}, "odr": {"name": "Bullet", "list": "bullet"},
      "item": {"name": "Item", "based": "odr"}, "quote": {"name": "Quote", "just": "FullyJustified"},
      "lead": {"name": "Lead", "just": "LeftJustified", "balance": True}}
CS = {"b": {}, "i": {}, "b+i": {}}


class Reader(unittest.TestCase):
    def test_read_and_detect(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "t.txt"
            p.write_text("# c\n=== 01 One | cols=2 lang=de\n@h1 Title\n@p Body\n@odrk last\n", encoding="utf-8")
            self.assertTrue(tagged.is_tagged(p))
            st = tagged.read(p, PS, {"p": "text"})
            self.assertEqual(st[0]["name"], "01 One")
            self.assertEqual(st[0]["opts"], {"cols": "2", "lang": "de"})
            self.assertEqual([k for k, _, _ in st[0]["paras"]], ["h1", "text", "odr"])
            p.write_text("=== A\n@img pics/a.jpg | A chapel\n@text x\n", encoding="utf-8")
            self.assertEqual(tagged.read(p, PS)[0]["paras"][0], (tagged.IMAGE, "pics/a.jpg | A chapel", 2))
            p.write_text("plain prose\n", encoding="utf-8")
            self.assertFalse(tagged.is_tagged(p))

    def test_runs_with_typography(self):
        r = tagged.runs('Ano {b:{i:"x"}} v Praze<br>end', CS, typography.load("cs"))
        self.assertEqual(r[0], (frozenset(), "Ano "))
        self.assertEqual(r[1], (frozenset({"b", "i"}), "„x“"))
        self.assertIn("v\u00a0Praze\u2028end", "".join(t for _, t in r))

    def test_unclosed_tag(self):
        with self.assertRaises(ValueError):
            tagged.parse_inline("{b:open", CS)

    def test_wrap(self):
        self.assertEqual(tagged.wrap(PS, "h1")[:2], (True, False))
        self.assertEqual(tagged.wrap(PS, "text")[:2], (False, True))
        self.assertEqual(tagged.wrap(PS, "item")[:2], (False, True))     # list inherited from odr
        self.assertFalse(tagged.wrap(PS, "quote")[0])                     # justified: no balance
        self.assertEqual(tagged.wrap(PS, "lead")[:2], (False, True))      # … even when asked for
        self.assertIsNotNone(tagged.wrap(PS, "lead")[2])
        self.assertEqual(tagged.effective(PS, "item", "list"), "bullet")


if __name__ == "__main__":
    unittest.main()
