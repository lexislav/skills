"""
Typography tests.  Run from the skill folder:   python3 -m unittest discover -s tests

Notation: ~ = no-break space U+00A0, ^ = fixed no-break space U+202F.
The common-layer cases are ported from Station0 (tests/Support/TypographyTest.php);
for Czech they run with {"rules": False, "numbers": "nbsp"} so they test exactly the
ported layer (Station0 groups digits with U+00A0, print Czech uses U+202F).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import typography as T  # noqa: E402


def typo(code, text, **opts):
    return T.show(T.load(code, opts).full(text))


class CommonCzech(unittest.TestCase):
    O = {"rules": False, "numbers": "nbsp"}

    def t(self, s):
        return typo("cs", s, **self.O)

    def test_basics(self):
        self.assertEqual(self.t('Řekl "ahoj" a v Praze koupil 5 kg za 100 Kč (25 %).'),
                         "Řekl „ahoj“ a~v~Praze koupil 5~kg za 100~Kč (25~%).")
        self.assertEqual(self.t("Dne 1. 1. 2026 a 5. května - viz § 5 a č. 12..."),
                         "Dne 1.~1. 2026 a~5.~května~– viz §~5 a~č.~12…")
        self.assertEqual(self.t("Rock'n'roll a 'jednoduché'"), "Rock’n’roll a~‚jednoduché‘")

    def test_unit_vs_one_letter_word(self):
        # not Station0: "s" is a preposition here, not seconds
        self.assertEqual(self.t("v letech 2007 až 2021 s nesmírnou"), "v~letech 2007 až 2021 s~nesmírnou")
        self.assertEqual(typo("en", "wait 5 s please"), "wait 5~s please")

    def test_never_adds_space(self):
        self.assertEqual(self.t("5% a 5kg"), "5% a~5kg")

    def test_groups_numbers(self):
        self.assertEqual(self.t("Cena 1250000 Kč, 10000 lidí"), "Cena 1~250~000~Kč, 10~000 lidí")
        self.assertEqual(self.t("1 500 Kč, 12 345,50 Kč, volejte 777 123 456"),
                         "1~500~Kč, 12~345,50~Kč, volejte 777~123~456")

    def test_leaves_years_dates_codes(self):
        self.assertEqual(self.t("Rok 2026, 1. 5. 2026, verze 1.2.3, #12345, abc12345, 10:30, PSČ 110 00"),
                         "Rok 2026, 1.~5. 2026, verze 1.2.3, #12345, abc12345, 10:30, PSČ 110 00")

    def test_ids_not_grouped(self):
        self.assertEqual(self.t("PSČ 11000, IČO: 12345678, DIČ CZ12345678, tel. 777123456, č. ú. 1234567890"),
                         "PSČ 11000, IČO: 12345678, DIČ CZ12345678, tel.~777123456, č. ú. 1234567890")

    def test_numbers_opt_out(self):
        self.assertEqual(typo("cs", "Cena 1250000 Kč", rules=False, numbers=False), "Cena 1250000~Kč")

    def test_custom_options(self):
        self.assertEqual(typo("cs", '"x" v - y', rules=False, quotes="»«›‹", dashes=False, words=False), "»x« v - y")

    def test_not_station0_account_numbers(self):
        # deliberate difference from Station0: numbers glued to / or - are never grouped
        self.assertEqual(self.t("účet 10006-15531111/0100"), "účet 10006-15531111/0100")


class OtherLanguages(unittest.TestCase):
    def test_en(self):
        self.assertEqual(typo("en", "She said \"don't\" and 'yes' - ok..."),
                         "She said “don’t” and ‘yes’~– ok…")
        self.assertEqual(typo("en", "1250000 and 1 500"), "1250000 and 1 500")
        self.assertEqual(typo("en", "1250000", numbers=True), "1,250,000")

    def test_fr(self):
        self.assertEqual(typo("fr", 'Il a dit "bonjour" : vraiment? Oui! À 10:30'),
                         "Il a dit «^bonjour^»~: vraiment^? Oui^! À 10:30")

    def test_de(self):
        self.assertEqual(typo("de", 'Er sagte "Hallo" - gut.'), "Er sagte „Hallo“~– gut.")
        self.assertEqual(typo("de", "am 3. 10. 2025 und 3. Januar"), "am 3.~10. 2025 und 3. Januar")

    def test_pl(self):
        self.assertEqual(typo("pl", 'Powiedział "tak" i w domu'), "Powiedział „tak” i~w~domu")

    def test_ru(self):
        self.assertEqual(typo("ru", 'Он сказал "да" и в доме - всё'), "Он сказал «да» и~в~доме~— всё")

    def test_unknown_language(self):
        self.assertFalse(T.load("xx").active)
        self.assertEqual(typo("xx", '"x"', quotes="«»‹›"), "«x»")

    def test_region_falls_back(self):
        self.assertEqual(T.load("de-at").indesign_language, "$ID/German: 2006 Reform")
        self.assertEqual(T.load("en-gb").indesign_language, "$ID/English: UK")

    def test_every_language_loads(self):
        for code in T.languages():
            p = T.load(code)
            self.assertTrue(p.indesign_language.startswith("$ID/"), code)
            self.assertEqual(len(p.common["quotes"]), 4, code)


class TaggedText(unittest.TestCase):
    def test_quotes_across_tags(self):
        self.assertEqual(T.show(T.load("cs").normalize('a "{b:Praha}" b')), "a „{b:Praha}“ b")

    def test_urls_untouched(self):
        s = "viz https://x.cz/a...b--c a dál"
        self.assertIn("https://x.cz/a...b--c", T.load("cs").normalize(s))


class Czech(unittest.TestCase):
    """Full Czech = common layer + extras (languages/cs/rules.toml)."""

    def test_pack_examples(self):
        self.assertEqual(T.load("cs").test(), [])

    def test_print_conventions(self):
        self.assertEqual(typo("cs", "31 234 130 Kč k 31. 12. 2025"), "31^234^130~Kč k~31.~12.~2025")
        self.assertEqual(typo("cs", "Firma spol. s r. o., Ing. Jan Novák"), "Firma spol.~s~r.~o., Ing.~Jan Novák")
        self.assertEqual(typo("cs", "IČO 006 76 187, tel. +420 776 575 114"),
                         "IČO 006~76~187, tel. +420~776~575~114")


class TomlFallback(unittest.TestCase):
    def test_mini_toml_matches_tomllib(self):
        import mini_toml
        files = sorted((Path(T.ROOT)).glob("**/*.toml"))
        self.assertTrue(files)
        try:
            import tomllib
        except ModuleNotFoundError:          # Python < 3.11: at least it must parse
            for f in files:
                mini_toml.loads(f.read_text(encoding="utf-8"))
            return
        for f in files:
            t = f.read_text(encoding="utf-8")
            self.assertEqual(mini_toml.loads(t), tomllib.loads(t), f.name)


class AllPacks(unittest.TestCase):
    def test_examples(self):
        for code in T.available():
            with self.subTest(code=code):
                self.assertEqual(T.load(code).test(), [])


if __name__ == "__main__":
    unittest.main()
