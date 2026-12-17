"""pruefe.woerter: jedes Wort jeder Zelle muss in der GEDCOM bei der Fundstelle seines Eintrags ankommen. Ein Ort in der
Datumszelle und die Eltern eines Verstorbenen kommen an; nimmt man der Datei ein Wort, meldet die Pruefung es."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from famrecon import db, gedcom, kern, lesen, pruefe, verknuepfen, zuordnung


def bauen():
    d = Path(tempfile.mkdtemp())
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Taufen"
    ws.append(["Taufdatum", "Name", "Vorname", "Vater", "Mutter"])
    ws.append(["1781-04-02", "Wendling", "Kaspar", "Wendling, Lorenz", "Fiedlerin, Ursula"])
    ws = wb.create_sheet("Tote")
    ws.append(["Sterbedatum", "Name", "Vorname", "Alter", "Vater", "Mutter"])
    ws.append(["1783-01-05 in Hochdorf", "Wendling", "Kaspar", "1 J", "Wendling, Lorenz, Schuhmacher", "Fiedler, Ursula"])
    wb.save(d / "r.xlsx")
    (d / "z.toml").write_text(zuordnung.toml_text(str(d / "r.xlsx"), zuordnung.vorschlagen(d / "r.xlsx")), encoding="utf-8")
    con = db.oeffnen(d / "p.db")
    lesen.einlesen(con, lesen.zuordnung_laden(d / "z.toml"), [d / "r.xlsx"])
    kern.personen_bauen(con)
    verknuepfen.verknuepfen(con)
    gedcom.schreiben(con, d / "p.ged")
    return con, d / "p.ged"


class Woerter(unittest.TestCase):
    def test_alles_kommt_an(self):
        con, ged = bauen()
        self.assertEqual(pruefe.woerter(con, ged), [])

    def test_fehlendes_wort_wird_gemeldet(self):
        con, ged = bauen()
        text = ged.read_text(encoding="utf-8")
        self.assertIn("Schuhmacher", text)
        ged.write_text(text.replace("Schuhmacher", "Sattler"), encoding="utf-8")
        fehlt = pruefe.woerter(con, ged)
        self.assertEqual([w for *_x, weg in fehlt for w in weg], ["schuhmacher"])


if __name__ == "__main__":
    unittest.main()
