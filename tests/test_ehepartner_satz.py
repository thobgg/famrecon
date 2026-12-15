"""Zusatz nach Semikolon oder neuer Zeile, Ehepartner-Spalte als Satz oder Familienstand, Zeilen ohne Person und Datum.
Werte erfunden, in der Form, wie Forscher sie schreiben."""
import unittest

from famrecon import normalform as nf


class ZusatzNachSemikolon(unittest.TestCase):
    def test_semikolon_nach_vorname(self):
        p = nf.person_zerlegen("Kranzler, Matthias; Schutzbürger u. Seiler allhier als Witwer")
        self.assertEqual((p["name"], p["vorname"], p["beruf"], p["stand"]),
                         ("Kranzler", "Matthias", "Schutzbürger u. Seiler allhier als", "verwitwet"))

    def test_neue_zeile_nach_vorname(self):
        p = nf.person_zerlegen("Ebner(in), Anna Barbara\ndes Ebner, Jacob, Müllers hinterlassene Tochter")
        self.assertEqual((p["name"], p["vorname"]), ("Ebner", "Anna Barbara"))
        self.assertIsNone(p["beruf"])                        # Abstammungssatz ist kein Beruf, sondern Vermerk
        self.assertTrue(p["bemerkung"].startswith("des Ebner"))

    def test_ohne_komma_bleibt_es(self):
        self.assertEqual(nf.person_zerlegen("Ruland; Peter")["name"], "Ruland; Peter")


class EhepartnerSatz(unittest.TestCase):
    def test_gewohnte_form_unveraendert(self):
        self.assertEqual(nf.ehepartner_satz("Ruland, Peter, Maurer"), ("Ruland, Peter, Maurer", None, None))

    def test_nur_familienstand(self):
        self.assertEqual(nf.ehepartner_satz("ledig"), (None, "ledig", None))
        self.assertEqual(nf.ehepartner_satz("verh.; k.A. zur Ehefrau"), (None, "verheiratet", None))
        self.assertEqual(nf.ehepartner_satz("Jungfer;"), (None, "ledig", None))

    def test_satz_mit_vorname_und_name(self):
        self.assertEqual(nf.ehepartner_satz("Ehemann war Adam Kessler; Maurer u. Hintersaß")[0],
                         "Kessler, Adam, Maurer u. Hintersaß")
        self.assertEqual(nf.ehepartner_satz("Wittwe des Johannes Gerber, Bürger"),
                         ("Gerber, Johannes, weyl., Bürger", "verwitwet", None))
        self.assertEqual(nf.ehepartner_satz("Ehefrau: Rulandin, Barbara")[0], "Rulandin, Barbara")

    def test_unklar_bleibt_text(self):
        for t in ("Ehefrau des Handelsmannes Peter Ruland",             # Beruf vor dem Namen
                  "Ehemann: Jacob Conrad",                               # Nachname ist auch ein Vorname
                  "1. Ehemann: Franz Ruland / 2. Ehemann: Georg Kessler"):
            person, _stand, rest = nf.ehepartner_satz(t)
            self.assertIsNone(person, t)
            self.assertTrue(rest, t)


if __name__ == "__main__":
    unittest.main()
