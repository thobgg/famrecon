"""Feste Nummern: aendert sich an der Tabelle ein Datum, behalten Personen und Familien ihre Nummer.

Ohne das verschoebe ein einziges geaendertes Datum die Nummern vieler Personen, weil das Verknuepfen nach Datum
verarbeitet und fortlaufend zaehlt."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from famrecon import db, kern, lesen, nummern, verknuepfen, zuordnung

EHEN = [("1750-05-10", "Kiefer", "Friedrich", "Burckhardt", "Catharina"),
        ("1752-02-03", "Maurer", "Jacob", "Haas", "Barbara")]
TAUFEN = [("1751-03-01", "Kiefer", "Johann", "Kiefer, Friedrich", "Burckhardt, Catharina"),
          ("1753-04-02", "Maurer", "Anna", "Maurer, Jacob", "Haas, Barbara"),
          ("1754-06-07", "Kiefer", "Michael", "Kiefer, Friedrich", "Burckhardt, Catharina"),
          ("1756-08-09", "Maurer", "Peter", "Maurer, Jacob", "Haas, Barbara")]
SPAETER = [("1757-03-01",) + TAUFEN[0][1:]] + TAUFEN[1:]            # die erste Taufe wird jetzt nach allen anderen verarbeitet


class Projekt:
    def __init__(self):
        self.d = Path(tempfile.mkdtemp())
        self.xlsx = self.d / "r.xlsx"
        self.con = None

    def lauf(self, ehen, taufen):
        wb = openpyxl.Workbook()
        ws = wb.active; ws.title = "Ehen"
        ws.append(["Trauungsdatum", "Bräutigam Name", "Bräutigam Vorname", "Braut Name", "Braut Vorname"])
        for r in ehen:
            ws.append(list(r))
        ws = wb.create_sheet("Taufen")
        ws.append(["Taufdatum", "Name", "Vorname", "Vater", "Mutter"])
        for r in taufen:
            ws.append(list(r))
        ws = wb.create_sheet("Tote")
        ws.append(["Sterbedatum", "Name", "Vorname", "Ehepartner"])
        ws.append(["1700-01-01", "Platzhalter", "Hans", None])
        wb.save(self.xlsx)
        if self.con is None:
            toml = self.d / "z.toml"
            toml.write_text(zuordnung.toml_text(str(self.xlsx), zuordnung.vorschlagen(self.xlsx)), encoding="utf-8")
            self.zu = lesen.zuordnung_laden(toml)
            self.con = db.oeffnen(self.d / "p.db")
        lesen.einlesen(self.con, self.zu, [self.xlsx])
        kern.personen_bauen(self.con)
        verknuepfen.verknuepfen(self.con)
        return self

    def personen(self):
        return {(r["name"], r["vorname"]): r["id"] for r in self.con.execute("SELECT id, name, vorname FROM identitaet")}

    def familien(self):
        return {(r["mann"], r["frau"]): r["id"] for r in self.con.execute("SELECT id, mann, frau FROM familie")}


class FesteNummern(unittest.TestCase):
    def test_geaendertes_datum_verschiebt_keine_nummer(self):
        p = Projekt().lauf(EHEN, TAUFEN)
        vorher, fam_vorher = p.personen(), p.familien()
        p.lauf(EHEN, SPAETER)
        self.assertEqual(p.personen(), vorher)
        self.assertEqual(p.familien(), fam_vorher)

    def test_ohne_festhalten_verschieben_sich_die_nummern(self):
        """Gegenprobe: derselbe Fall ohne gemerkten Stand zaehlt neu durch (sonst pruefte der Test oben nichts)."""
        p = Projekt().lauf(EHEN, TAUFEN)
        vorher = p.personen()
        p.con.execute("DELETE FROM nummer_person"); p.con.execute("DELETE FROM nummer_familie"); p.con.commit()
        p.lauf(EHEN, SPAETER)
        self.assertNotEqual(p.personen(), vorher)

    def test_neue_person_bekommt_neue_nummer_und_keine_freie(self):
        p = Projekt().lauf(EHEN, TAUFEN)
        vorher = p.personen()
        hoechste = max(vorher.values())
        p.lauf(EHEN, TAUFEN[:1] + TAUFEN[2:])                         # eine Taufe faellt weg: ihre Nummer wird frei
        frei = vorher[("Maurer", "Anna")]
        self.assertNotIn(frei, p.personen().values())                 # die naechste Zeile rueckt nach, erbt die Nummer aber nicht
        self.assertEqual({k: v for k, v in p.personen().items()}, {k: v for k, v in vorher.items() if k != ("Maurer", "Anna")})
        p.lauf(EHEN, TAUFEN[:1] + TAUFEN[2:] + [("1758-01-05", "Kiefer", "Elisabeth", "Kiefer, Friedrich", "Burckhardt, Catharina")])
        nach = p.personen()
        self.assertGreater(nach[("Kiefer", "Elisabeth")], hoechste)
        self.assertEqual({k: v for k, v in nach.items() if k in vorher}, {k: v for k, v in vorher.items() if k in nach})

    def test_stand_als_textdatei(self):
        p = Projekt().lauf(EHEN, TAUFEN)
        vorher = p.personen()
        tsv = p.d / "nummern.tsv"
        nummern.tabelle_schreiben(p.con, tsv)
        p.con.execute("DELETE FROM nummer_person"); p.con.execute("DELETE FROM nummer_familie"); p.con.commit()
        nummern.tabelle_lesen(p.con, tsv)
        p.lauf(EHEN, SPAETER)
        self.assertEqual(p.personen(), vorher)


if __name__ == "__main__":
    unittest.main()
