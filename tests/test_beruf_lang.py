"""GEDCOM 5.5.1 begrenzt OCCU auf 90 Zeichen: laengere Angaben werden gekuerzt, der volle Wortlaut bleibt als NOTE."""
import unittest

from famrecon.gedcom import BERUF_MAX, beruf_kurz


class BerufLang(unittest.TestCase):
    def test_kurz_bleibt(self):
        self.assertEqual(beruf_kurz("Schneidermeister"), ("Schneidermeister", None))

    def test_bis_zum_komma(self):
        t = "Bürger u. Weber, Sohn des weil. Hans Krämer, gewesenen Bürgers u. Webers zu Unterau, u. der Anna Maria Brecht"
        kurz, voll = beruf_kurz(t)
        self.assertEqual(voll, t)
        self.assertLessEqual(len(kurz), BERUF_MAX)
        self.assertTrue(t.startswith(kurz) and kurz.endswith("Webers zu Unterau"))

    def test_ohne_komma(self):
        t = "Hofgaertner " + "und Gehilfe " * 10
        kurz, voll = beruf_kurz(t)
        self.assertLessEqual(len(kurz), BERUF_MAX)
        self.assertTrue(kurz.endswith("…"))
        self.assertEqual(voll, " ".join(t.split()))


if __name__ == "__main__":
    unittest.main()
