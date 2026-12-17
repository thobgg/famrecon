"""Ein Sterbeeintrag nennt die Eltern einer Person, die ihre Eltern schon aus der Taufe hat: die Nennungen gehoeren
diesen Eltern (dann kommt, was der Eintrag ueber sie sagt, etwa ein Beruf, bei ihnen an). Keine Nennung bleibt ohne
Person. Widerspricht ein genannter Elternteil dem aus der Taufe, wird er eine eigene Person, offen, mit dem Elternteil
der Taufe als Alternative; still gleichgesetzt wird er nicht."""
import tempfile
import unittest
from pathlib import Path

import openpyxl

from famrecon import db, kern, lesen, verknuepfen, zuordnung


def projekt(tote, vater="Wendling, Lorenz", mutter="Fiedlerin, Ursula"):
    d = tempfile.mkdtemp()
    xlsx = Path(d) / "r.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active; ws.title = "Taufen"
    ws.append(["Taufdatum", "Name", "Vorname", "Vater", "Mutter"])
    ws.append(["1781-04-02", "Wendling", "Kaspar", vater, mutter])
    ws = wb.create_sheet("Tote")
    ws.append(["Sterbedatum", "Name", "Vorname", "Alter", "Vater", "Mutter"])
    for r in tote:
        ws.append(list(r))
    wb.save(xlsx)
    toml = Path(d) / "z.toml"
    toml.write_text(zuordnung.toml_text(str(xlsx), zuordnung.vorschlagen(xlsx)), encoding="utf-8")
    con = db.oeffnen(Path(d) / "p.db")
    lesen.einlesen(con, lesen.zuordnung_laden(toml), [xlsx])
    kern.personen_bauen(con)
    verknuepfen.verknuepfen(con)
    return con


def ident(con, register, pfad):
    return con.execute("SELECT z.ident, z.grund FROM person p JOIN eintrag e ON e.id=p.eintrag LEFT JOIN zuordnung z ON z.person=p.id "
                       "WHERE e.register=? AND p.pfad=?", (register, pfad)).fetchone()


class ElternImSterbeeintrag(unittest.TestCase):
    def test_eltern_gehen_an_die_eltern_der_taufe(self):
        con = projekt([("1783-01-05", "Wendling", "Kaspar", "1 J", "Wendling, Lorenz, Schuhmacher", "Wendling geb. Fiedler, Ursula")])
        self.assertEqual(ident(con, "tod", "verstorbener")[0], ident(con, "taufe", "kind")[0])
        self.assertEqual(ident(con, "tod", "verstorbener_vater")[0], ident(con, "taufe", "vater")[0])
        self.assertEqual(ident(con, "tod", "verstorbener_mutter")[0], ident(con, "taufe", "mutter")[0])

    def test_kirchenbuchform_des_vornamens(self):
        con = projekt([("1783-01-05", "Wendling", "Kaspar", "1 J", "Wendling, Laurentii", "Fiedler, Ursula")], vater="Wendling, Laurentius")
        self.assertEqual(ident(con, "tod", "verstorbener")[0], ident(con, "taufe", "kind")[0])
        self.assertEqual(ident(con, "tod", "verstorbener_vater")[0], ident(con, "taufe", "vater")[0])

    def test_widerspruch_eigene_person_offen(self):
        con = projekt([("1783-01-05", "Wendling", "Kaspar", "1 J", "Wendling, Lorenz", "Hollerin, Barbara")])
        self.assertEqual(ident(con, "tod", "verstorbener")[0], ident(con, "taufe", "kind")[0])
        mutter = ident(con, "tod", "verstorbener_mutter")
        self.assertIsNotNone(mutter[0])
        self.assertNotEqual(mutter[0], ident(con, "taufe", "mutter")[0])
        self.assertIn("widerspricht", mutter[1])

    def test_geb_nn_laesst_die_mutter_unbekannt(self):
        d = projekt([("1783-01-05", "Wendling", "Kaspar", "1 J", "Wendling, Lorenz", "Wendling geb. NN., Ursula")], mutter="NN, Ursula")
        self.assertEqual(ident(d, "tod", "verstorbener_mutter")[0], ident(d, "taufe", "mutter")[0])
        self.assertNotIn("NN", d.execute("SELECT name FROM identitaet WHERE id=?", (ident(d, "taufe", "mutter")[0],)).fetchone()[0] or "")

    def test_keine_nennung_ohne_person(self):
        con = projekt([("1783-01-05", "Wendling", "Kaspar", "1 J", "Wendling, Lorenz", "Hollerin, Barbara")])
        self.assertEqual(con.execute("SELECT COUNT(*) FROM person p LEFT JOIN zuordnung z ON z.person=p.id WHERE z.person IS NULL").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
