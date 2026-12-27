"""Dieselbe Taufe in zwei Kirchenbuechern (etwa im Register der ehelichen und dem der unehelichen Kinder) ist ein Kind;
zwei gleiche Eintraege im selben Buch oder mit Vermerk "Zwilling" sind zwei Kinder (Zwillinge gleichen Namens)."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from famrecon import db, kern, lesen, verknuepfen, zuordnung


def kinder(taufen):
    d = tempfile.mkdtemp()
    xlsx = Path(d) / "r.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Taufen"
    ws.append(["Taufdatum", "KB", "Name", "Vorname", "Vater", "Mutter", "Bemerkung"])
    for r in taufen:
        ws.append(list(r))
    wb.save(xlsx)
    toml = Path(d) / "z.toml"
    toml.write_text(zuordnung.toml_text(str(xlsx), zuordnung.vorschlagen(xlsx)), encoding="utf-8")
    con = db.oeffnen(Path(d) / "p.db")
    lesen.einlesen(con, lesen.zuordnung_laden(toml), [xlsx])
    kern.personen_bauen(con)
    verknuepfen.verknuepfen(con)
    return con.execute("SELECT COUNT(DISTINCT z.ident) FROM zuordnung z JOIN person p ON p.id=z.person WHERE p.pfad='kind'").fetchone()[0], \
        con.execute("SELECT COUNT(*) FROM familie").fetchone()[0]


TAUFE = ("1790-03-02", None, "Ruland", "Anna Maria", None, "Ruland, Justina", None)


def mit(kb, bemerkung=None):
    t = list(TAUFE)
    t[1], t[6] = kb, bemerkung
    return tuple(t)


class TaufeDoppelt(unittest.TestCase):
    def test_zwei_buecher_ein_kind(self):
        self.assertEqual(kinder([mit("Taufbuch eheliche Kinder"), mit("Taufbuch uneheliche Kinder")]), (1, 1))

    def test_selbes_buch_zwillinge(self):
        self.assertEqual(kinder([mit("Taufbuch"), mit("Taufbuch")])[0], 2)

    def test_mutter_anders_geschrieben(self):
        a = ("1790-03-02", "Taufbuch eheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Steinle, Walburga", None)
        b = ("1790-03-02", "Taufbuch uneheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Steinlin, Walpurga", None)
        self.assertEqual(kinder([a, b])[0], 1)

    def test_mutter_abgekuerzt(self):
        a = ("1790-03-02", "Taufbuch eheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Steinle, Maria Walburga", None)
        b = ("1790-03-02", "Taufbuch uneheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Steinlin, Mar. Walb.", None)
        self.assertEqual(kinder([a, b])[0], 1)

    def test_vater_nn(self):
        a = ("1790-03-02", "Taufbuch eheliche Kinder", "Ruland", "Anna Maria", "NN, Peter", "Ruland, Justina", None)
        b = ("1790-03-02", "Taufbuch uneheliche Kinder", "Ruland", "Anna Maria", "NN, Peter", "Ruland, Justina", None)
        self.assertEqual(kinder([a, b])[0], 1)

    def test_andere_mutter_zwei_kinder(self):
        a = ("1790-03-02", "Taufbuch eheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Steinle, Walpurga", None)
        b = ("1790-03-02", "Taufbuch uneheliche Kinder", "Ruland", "Anna Maria", "Ruland, Peter", "Hofacker, Walburga", None)
        self.assertEqual(kinder([a, b])[0], 2)

    def test_vermerk_zwilling(self):
        self.assertEqual(kinder([mit("Taufbuch 1", "Zwilling"), mit("Taufbuch 2", "Zwilling")])[0], 2)


if __name__ == "__main__":
    unittest.main()
