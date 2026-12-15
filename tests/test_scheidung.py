"""Ein Scheidbrief im Eheregister ist keine Trauung: die Zuordnung kennzeichnet ihn (scheidung = Muster auf kb), famrecon
haengt ihn als DIV an die Familie des Paares; ohne Trauung im Bestand an eine eigene Familie ohne MARR."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from famrecon import db, gedcom, kern, lesen, pruefe, verknuepfen, zuordnung


def bauen(ehen):
    d = Path(tempfile.mkdtemp())
    xlsx = d / "r.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Ehen"
    ws.append(["Trauungsdatum", "KB", "Bräutigam Name", "Bräutigam Vorname", "Braut Name", "Braut Vorname"])
    for r in ehen:
        ws.append(list(r))
    wb.save(xlsx)
    text = zuordnung.toml_text(str(xlsx), zuordnung.vorschlagen(xlsx)).replace(
        'register = "ehe"', 'register = "ehe"\nscheidung = "Scheidbrief"', 1)
    (d / "z.toml").write_text(text, encoding="utf-8")
    con = db.oeffnen(d / "p.db")
    lesen.einlesen(con, lesen.zuordnung_laden(d / "z.toml"), [xlsx])
    kern.personen_bauen(con)
    verknuepfen.verknuepfen(con)
    gedcom.schreiben(con, d / "p.ged")
    return con, (d / "p.ged").read_text(encoding="utf-8"), pruefe.pruefen(con, d / "p.ged")


class Scheidung(unittest.TestCase):
    def test_an_die_trauung(self):
        con, ged, (_n, fehler) = bauen([("1801-05-12", "Ehebuch", "Kessler", "Peter", "Ruland", "Barbara"),
                                        ("1806-03-03", "Scheidbrief", "Kessler", "Peter", "Ruland", "Barbara")])
        self.assertEqual(con.execute("SELECT COUNT(*) FROM familie").fetchone()[0], 1)
        self.assertEqual((ged.count("1 MARR"), ged.count("1 DIV")), (1, 1))
        self.assertEqual(ged.count("EVEN DIV"), ged.count("PAGE") - ged.count("EVEN MARR"))   # jede Stelle des Scheidbriefs: DIV
        self.assertEqual(fehler, [])

    def test_ohne_trauung(self):
        con, ged, (_n, fehler) = bauen([("1806-03-03", "Scheidbrief", "Kessler", "Peter", "Ruland", "Barbara")])
        self.assertEqual((ged.count("1 MARR"), ged.count("1 DIV")), (0, 1))
        self.assertEqual(fehler, [])


if __name__ == "__main__":
    unittest.main()
