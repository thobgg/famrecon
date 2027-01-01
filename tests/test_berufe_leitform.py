"""Leitformen der Berufe: OCCU nur der Beruf, die Zelle als NOTE; ohne Beruf nur die NOTE; ohne Tabelle wie gelesen."""
import tempfile
import unittest
from pathlib import Path

from famrecon import db, gedcom, kern, lesen, verknuepfen

B = Path(__file__).resolve().parent.parent / "beispiel"


class Leitform(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.con = db.oeffnen(":memory:")
        lesen.einlesen(cls.con, lesen.zuordnung_laden(B / "kirchenbuchstil.toml"), [B / "kirchenbuchstil.xlsx"])
        kern.personen_bauen(cls.con)
        verknuepfen.verknuepfen(cls.con)
        cls.tmp = tempfile.TemporaryDirectory()
        cls.zellen = sorted({" ".join(r[0].split()) for r in cls.con.execute("SELECT beruf FROM person WHERE beruf <> ''")})

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def schreiben(self, tabelle):
        ziel = Path(self.tmp.name) / "b.ged"
        st = gedcom.schreiben(self.con, ziel, tabelle)
        return ziel.read_text(encoding="utf-8"), st

    def test_ohne_tabelle_wie_gelesen(self):
        text, st = self.schreiben(None)
        self.assertIn(f"1 OCCU {self.zellen[0]}", text)
        self.assertEqual(st["ohne_leitform"], [])

    def test_leitform_und_wortlaut(self):
        z = self.zellen[0]
        text, _ = self.schreiben({z: ["Beispielberuf"]})
        self.assertIn("1 OCCU Beispielberuf", text)
        self.assertIn(f"2 NOTE Wortlaut: {z}", text)
        self.assertNotIn(f"1 OCCU {z}\n", text)

    def test_kein_beruf_nur_notiz(self):
        z = self.zellen[0]
        text, st = self.schreiben({z: []})
        self.assertNotIn(f"1 OCCU {z}\n", text)
        self.assertIn(f"1 NOTE Beruf und Herkunft lt. Tabelle: {z}", text)
        self.assertEqual(len(st["ohne_leitform"]), len(self.zellen) - 1)

    def test_laden(self):
        p = Path(self.tmp.name) / "b.tsv"
        p.write_text("wortlaut\tberuf\nSchmied  und Wirt\tSchmied | Wirt\naus Beispielstadt\t\n", encoding="utf-8")
        self.assertEqual(gedcom.berufe_laden(p), {"Schmied und Wirt": ["Schmied", "Wirt"], "aus Beispielstadt": []})


if __name__ == "__main__":
    unittest.main()
