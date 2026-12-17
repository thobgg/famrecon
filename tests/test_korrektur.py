"""Berichtigung einzelner Zellen beim Einlesen: die Tabelle bleibt, die Berichtigung steht als Daten daneben."""
import csv
import tempfile
import unittest
from pathlib import Path

from famrecon import db, korrektur, lesen

KOPF = ["ID", "Geb-Datum", "Tauf-Datum", "Name", "Vorname", "Vater"]
ZEILEN = [["7", "1795-09-19", "1705-09-20", "Abel", "Anna", "Abel, Hans"],
          ["8", "1796-01-02", "1796-01-03", "Bauer", "Jakob", "Bauer, Jakob"]]
ZUORDNUNG = """[allgemein]
leer = ["-"]
[register.taufe]
register = "taufe"
blatt = "taufen"
leitdatum = ["geburt_datum", "tauf_datum"]
[register.taufe.spalten]
A = "lfd_nr"
B = "geburt_datum"
C = "tauf_datum"
D = "kind_name"
E = "kind_vorname"
F = "vater"
"""


class Korrektur(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        with open(self.d / "taufen.csv", "w", encoding="utf-8", newline="") as f:
            csv.writer(f, delimiter=";").writerows([KOPF] + ZEILEN)
        (self.d / "z.toml").write_text(ZUORDNUNG, encoding="utf-8")

    def bau(self, zeilen):
        (self.d / "k.tsv").write_text("eintrag_schluessel\taktion\two\talt\tneu\tquelle\n" + "\n".join("\t".join(z) for z in zeilen) + "\n",
                                      encoding="utf-8")
        con = db.oeffnen(self.d / "p.db")
        try:
            lesen.einlesen(con, lesen.zuordnung_laden(self.d / "z.toml"), [self.d / "taufen.csv"], korrektur.laden(self.d / "k.tsv"))
        except SystemExit:
            con.close()                                   # Abbruch mitten im Einlesen: die Projektdatei wieder freigeben
            raise
        self.addCleanup(con.close)
        return con

    def feld(self, con, zeile, name):
        return con.execute("SELECT f.wert FROM feld f JOIN eintrag e ON e.id=f.eintrag WHERE e.zeile=? AND f.name=?", (zeile, name)).fetchone()[0]

    def test_nach_zeile_und_ueberschrift(self):
        con = self.bau([["taufen:2", "ersetze", "Tauf-Datum", "1705-09-20", "1795-09-20", "Antwort des Autors"]])
        self.assertEqual(self.feld(con, 2, "tauf_datum"), "1795-09-20")
        self.assertEqual(self.feld(con, 3, "tauf_datum"), "1796-01-03")
        r = con.execute("SELECT alt, neu, quelle, stand FROM korrektur").fetchall()
        self.assertEqual([tuple(x) for x in r], [("1705-09-20", "1795-09-20", "Antwort des Autors", "angewandt")])
        self.assertEqual(con.execute("SELECT roh FROM zelle z JOIN eintrag e ON e.id=z.eintrag WHERE e.zeile=2 AND z.spalte=3").fetchone()[0],
                         "1795-09-20")

    def test_nach_kennung_und_buchstabe_jede_spalte(self):
        con = self.bau([["taufen.csv|taufen:ID=8", "ersetze", "F", "Bauer, Jakob", "Bauer, Johann", "x"]])
        self.assertEqual(self.feld(con, 3, "vater"), "Bauer, Johann")

    def test_leitdatum_folgt_der_berichtigung(self):
        con = self.bau([["taufen:ID=7", "ersetze", "Geb-Datum", "1795-09-19", "1794-09-19", "x"]])
        self.assertEqual(con.execute("SELECT jahr FROM eintrag WHERE zeile=2").fetchone()[0], 1794)

    def test_zelle_hat_sich_geaendert(self):
        with self.assertRaises(SystemExit) as e:
            self.bau([["taufen:2", "ersetze", "Tauf-Datum", "1700-01-01", "1795-09-20", "x"]])
        self.assertIn("erwartet '1700-01-01'", str(e.exception))

    def test_autor_hat_selbst_berichtigt(self):
        con = self.bau([["taufen:3", "ersetze", "Tauf-Datum", "1790-01-03", "1796-01-03", "x"]])
        self.assertEqual(con.execute("SELECT stand FROM korrektur").fetchone()[0], "steht schon in der Tabelle")

    def test_zeile_oder_spalte_fehlt(self):
        for z in (["taufen:99", "ersetze", "Tauf-Datum", "a", "b", "x"], ["taufen:ID=99", "ersetze", "Tauf-Datum", "a", "b", "x"],
                  ["taufen:2", "ersetze", "Gibtsnicht", "a", "b", "x"], ["anderes:2", "ersetze", "C", "a", "b", "x"],
                  ["taufen:2", "streiche", "C", "a", "b", "x"]):
            with self.assertRaises(SystemExit):
                self.bau([z])


if __name__ == "__main__":
    unittest.main()
