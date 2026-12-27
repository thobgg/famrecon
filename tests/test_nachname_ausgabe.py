"""Familienname in der GEDCOM: Varianten und Bemerkungen der Zelle nicht im Familiennamen, kein Schraegstrich darin,
Grossschreibung des Wortlauts als Gross-/Kleinschreibung; die Zelle bleibt als Notiz (erfundene Namen)."""
import unittest

from famrecon.gedcom import nachname_ausgabe


class NachnameAusgabe(unittest.TestCase):
    def test_variante_in_klammer(self):
        self.assertEqual(nachname_ausgabe("KORNBLUM (evtl. Kornbluhm)"), ("Kornblum", ["Kornbluhm"], "KORNBLUM (evtl. Kornbluhm)"))
        self.assertEqual(nachname_ausgabe("Wendler (eher: Wandler)")[:2], ("Wendler", ["Wandler"]))
        self.assertEqual(nachname_ausgabe("Hasel od. Hosel")[:2], ("Hasel", ["Hosel"]))
        self.assertEqual(nachname_ausgabe("Hasel (vermutl. Hosel)")[:2], ("Hasel", ["Hosel"]))
        self.assertEqual(nachname_ausgabe("Hasel (nun Brenner)")[:2], ("Hasel", ["Brenner"]))

    def test_schraegstrich(self):
        self.assertEqual(nachname_ausgabe("Linde / Eschmann (unehelich)")[:2], ("Linde", ["Eschmann"]))
        self.assertEqual(nachname_ausgabe("N. / Birkner")[:2], ("Birkner", []))
        self.assertEqual(nachname_ausgabe("H/Birkner")[:2], ("Birkner", []))
        for n in ("Lerch/Fink", "ROTH (Rath/Ruth) unehelich", "Kiesel (unehelich / evang.)"):
            leit, var, _ = nachname_ausgabe(n)
            self.assertNotIn("/", leit + "".join(var), n)

    def test_bemerkung_ist_keine_variante(self):
        for n in ("Pfeifer (!)", "Pfeifer (Zw.)", "Pfeifer (WE)", "PFEIFER (VON)", "PFEIFER unehelich", "Pfeifer [Nachtrag S. 4]"):
            leit, var, zelle = nachname_ausgabe(n)
            self.assertEqual((leit, var, zelle), ("Pfeifer", [], n))

    def test_grossschreibung(self):
        self.assertEqual(nachname_ausgabe("BRUNNHUEBER"), ("Brunnhueber", [], None))   # ue bleibt, keine Notiz
        self.assertEqual(nachname_ausgabe("v. LE BRUN")[0], "v. Le Brun")
        self.assertEqual(nachname_ausgabe("FALK(IN)")[0], "Falk(in)")
        self.assertEqual(nachname_ausgabe("[RV: Ostner")[0], "[RV: Ostner")              # Kuerzel bleibt

    def test_unveraendert(self):
        for n in ("Ammer", "v. Tannberg", "Mohr(e)", "Stein gen. Kiesling", "", None):
            self.assertEqual(nachname_ausgabe(n), (n, [], None))


if __name__ == "__main__":
    unittest.main()
