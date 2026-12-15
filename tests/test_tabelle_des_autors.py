"""Eigenheiten einer Autorentabelle, die die Zuordnung als Daten nennt.

Zwei Kopfzeilen (oben die Gruppe, darunter das Feld), abgekuerzte Vornamen ("M." = Maria) und Namensvettern:
derselbe Name mit zwei klar verschiedenen Ehefrauen in denselben Jahren ist nicht ein Mann.
"""
import tempfile
import unittest
from pathlib import Path

from famrecon import db, gedcom, kern, lesen, verknuepfen
from famrecon import normalform as nf

KOPF = ",Kind,,,Vater,,Mutter,,\nNr.,Vorname,Nachname,Geburtsdatum,Vorname,Nachname,Vorname,Geburtsname,Vermerk\n"
TOML = '''
[allgemein]
leer = []
{vornamen}
[register.taufe]
register = "taufe"
blatt = "taufen"
kopfzeilen = 2
leitdatum = ["geburt_datum"]
fundstelle = "Geburt {{jahr}}/{{lfd_nr}}"
quelle = "Geburtenbuch Musterdorf"
[register.taufe.titel]
I = "Vermerk"
[register.taufe.spalten]
A = "lfd_nr"
B = "kind_vorname"
C = "kind_name"
D = "geburt_datum"
E = "vater_vorname"
F = "vater_name"
G = "mutter_vorname"
H = "mutter_name"
'''
VORNAMEN = '[allgemein.vornamen]\n"M." = "Maria"\n"Marg." = "Margaretha"\n"Jos." = ["Joseph", "Josepha"]\n'


def projekt(zeilen, vornamen=""):
    d = Path(tempfile.mkdtemp())
    (d / "taufen.csv").write_text(KOPF + "".join(",".join(z) + "\n" for z in zeilen), encoding="utf-8")
    (d / "z.toml").write_text(TOML.format(vornamen=vornamen), encoding="utf-8")
    con = db.oeffnen(d / "p.db")
    lesen.einlesen(con, lesen.zuordnung_laden(d / "z.toml"), [d / "taufen.csv"])
    kern.personen_bauen(con)
    verknuepfen.verknuepfen(con)
    return con


class ZweiKopfzeilen(unittest.TestCase):
    def setUp(self):
        self.con = projekt([("1", "Anna", "Berger", "02.01.1810", "Jakob", "Berger", "Eva", "Weiss", "x")])

    def tearDown(self):
        nf.vornamen_setzen(None)

    def test_zweite_kopfzeile_ist_kein_eintrag(self):
        self.assertEqual(self.con.execute("SELECT count(*) FROM eintrag").fetchone()[0], 1)
        self.assertEqual(self.con.execute("SELECT zeile FROM eintrag").fetchone()[0], 3)

    def test_ueberschrift_aus_gruppe_und_feld(self):
        titel = dict(self.con.execute("SELECT spalte, titel FROM kopf"))
        self.assertEqual(titel[1], "Nr.")
        self.assertEqual(titel[2], "Kind: Vorname")
        self.assertEqual(titel[6], "Vater: Nachname")
        self.assertEqual(titel[8], "Mutter: Geburtsname")
        self.assertEqual(titel[9], "Vermerk")                 # von Hand genannt, sonst gaelte die Gruppe weiter


class FundstelleUndQuelle(unittest.TestCase):
    def tearDown(self):
        nf.vornamen_setzen(None)

    def test_muster_wird_fundstelle(self):
        con = projekt([("7", "Anna", "Berger", "02.01.1810", "Jakob", "Berger", "Eva", "Weiss", "")])
        self.assertEqual(con.execute("SELECT wert FROM feld WHERE name='zitat'").fetchone()[0], "Geburt 1810/7")
        ged = Path(tempfile.mkdtemp()) / "p.ged"
        gedcom.schreiben(con, ged)
        text = ged.read_text(encoding="utf-8")
        self.assertIn("PAGE Geburt 1810/7", text)
        self.assertIn("1 TITL Geburtenbuch Musterdorf", text)


class VornamenDesAutors(unittest.TestCase):
    def tearDown(self):
        nf.vornamen_setzen(None)

    def test_abkuerzung_und_geschlecht(self):
        nf.vornamen_setzen({"M.": "Maria", "Jos.": ["Joseph", "Josepha"]})
        self.assertEqual(nf.vorname_kanon("M. Anna"), nf.vorname_kanon("Maria Anna"))
        self.assertEqual(nf.vorname_kanon("Fr. Jos.", "M"), nf.vorname_kanon("Fr. Joseph"))
        self.assertEqual(nf.vorname_kanon("M. Jos.", "F"), nf.vorname_kanon("Maria Josepha"))
        self.assertEqual(nf.vorname_kanon("Jos."), "jos")     # Geschlecht unbekannt: Kurzform bleibt
        nf.vornamen_setzen(None)
        self.assertEqual(nf.vorname_kanon("M. Anna"), "m ane")

    def test_eine_familie_trotz_abkuerzung(self):
        zeilen = [("1", "Anna", "Berger", "02.01.1810", "Jakob", "Berger", "Maria Margaretha", "Weiss", ""),
                  ("2", "Peter", "Berger", "05.03.1812", "Jakob", "Berger", "M. Marg.", "Weiss", "")]
        ohne = projekt(zeilen)
        self.assertEqual(ohne.execute("SELECT count(*) FROM identitaet WHERE geschlecht='F' AND name='Weiss'").fetchone()[0], 2)
        mit = projekt(zeilen, VORNAMEN)
        self.assertEqual(mit.execute("SELECT count(*) FROM familie").fetchone()[0], 1)
        self.assertEqual(mit.execute("SELECT vorname FROM person WHERE pfad='mutter' ORDER BY id DESC").fetchone()[0], "M. Marg.")   # Wortlaut bleibt


class Namensvettern(unittest.TestCase):
    def tearDown(self):
        nf.vornamen_setzen(None)

    def test_zwei_frauen_in_denselben_jahren_sind_zwei_maenner(self):
        con = projekt([("1", "Anna", "Berger", "02.01.1827", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("2", "Peter", "Berger", "05.03.1828", "Johann", "Berger", "Monica", "Feininger", ""),
                       ("3", "Eva", "Berger", "09.09.1829", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("4", "Jakob", "Berger", "01.02.1831", "Johann", "Berger", "Monica", "Feininger", "")])
        maenner = [r[0] for r in con.execute("SELECT DISTINCT mann FROM familie")]
        self.assertEqual(len(maenner), 2)
        offen = con.execute("SELECT count(*) FROM zuordnung WHERE stufe='neu' AND grund LIKE 'offen, Veto: in denselben Jahren%'").fetchone()[0]
        self.assertEqual(offen, 2)                             # beide Vater-Nennungen der zweiten Familie, mit Kandidat

    def test_urteil_dieselbe_person_geht_vor(self):
        con = projekt([("1", "Anna", "Berger", "02.01.1827", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("2", "Peter", "Berger", "05.03.1828", "Johann", "Berger", "Monica", "Feininger", ""),
                       ("3", "Eva", "Berger", "09.09.1829", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("4", "Jakob", "Berger", "01.02.1831", "Johann", "Berger", "Monica", "Feininger", "")])
        vater = dict(con.execute("SELECT e.zeile, p.id FROM person p JOIN eintrag e ON e.id=p.eintrag WHERE p.pfad='vater'"))
        verknuepfen.entscheiden_von_hand(con, vater[4], "gleich", vater[3])      # Zeile 4 = Eintrag 2, Zeile 3 = Eintrag 1
        verknuepfen.verknuepfen(con)
        self.assertEqual(len(con.execute("SELECT DISTINCT mann FROM familie").fetchall()), 1)
        self.assertEqual(con.execute("SELECT count(*) FROM zuordnung WHERE grund LIKE 'offen, Veto: in denselben Jahren%'").fetchone()[0], 0)
        verknuepfen.entscheiden_von_hand(con, vater[4], None)
        verknuepfen.entscheiden_von_hand(con, vater[3], "gleich", vater[4])      # umgekehrt genannt: gilt ebenso
        verknuepfen.verknuepfen(con)
        self.assertEqual(len(con.execute("SELECT DISTINCT mann FROM familie").fetchall()), 1)

    def test_witwer_bleibt_einer(self):
        con = projekt([("1", "Anna", "Berger", "02.01.1827", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("2", "Eva", "Berger", "09.09.1829", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("3", "Peter", "Berger", "05.03.1831", "Johann", "Berger", "Monica", "Feininger", "")])
        self.assertEqual(len(con.execute("SELECT DISTINCT mann FROM familie").fetchall()), 1)

    def test_aehnliche_frau_trennt_nicht(self):
        con = projekt([("1", "Anna", "Berger", "02.01.1827", "Johann", "Berger", "Theresia", "Matz", ""),
                       ("2", "Peter", "Berger", "05.03.1828", "Johann", "Berger", "Rosina", "Matz", ""),
                       ("3", "Eva", "Berger", "09.09.1829", "Johann", "Berger", "Theresia", "Matz", "")])
        self.assertEqual(len(con.execute("SELECT DISTINCT mann FROM familie").fetchall()), 1)


class GeschlechtAusRollen(unittest.TestCase):
    def tearDown(self):
        nf.vornamen_setzen(None)

    def test_unbekannter_vorname_aus_elternrolle(self):
        con = projekt([("1", "Wendelin", "Berger", "02.01.1810", "Wendelin", "Berger", "Genovefa", "Weiss", ""),
                       ("2", "Genovefa", "Berger", "05.03.1812", "Wendelin", "Berger", "Genovefa", "Weiss", ""),
                       ("3", "Xaveria", "Berger", "05.03.1814", "Wendelin", "Berger", "Genovefa", "Weiss", ""),
                       ("4", "Wend.", "Berger", "05.03.1816", "Wend.", "Berger", "Genovefa", "Weiss", "")])
        g = dict(con.execute("SELECT e.zeile, p.geschlecht FROM person p JOIN eintrag e ON e.id=p.eintrag WHERE p.pfad='kind'"))
        self.assertEqual((g[3], g[4]), ("M", "F"))
        self.assertIsNone(g[5])                                # nie in einer Elternrolle: bleibt offen
        self.assertIsNone(g[6])                                # Abkuerzung mit Punkt: bleibt offen

    def test_schreibvariante_und_abkuerzung_des_autors(self):
        con = projekt([("1", "Willhelm", "Berger", "02.01.1810", "Jakob", "Berger", "Eva", "Weiss", ""),
                       ("2", "Marg.", "Berger", "05.03.1812", "Jakob", "Berger", "Eva", "Weiss", ""),
                       ("3", "Jos.", "Berger", "05.03.1814", "Jakob", "Berger", "Eva", "Weiss", "")], VORNAMEN)
        g = dict(con.execute("SELECT e.zeile, p.geschlecht FROM person p JOIN eintrag e ON e.id=p.eintrag WHERE p.pfad='kind'"))
        self.assertEqual((g[3], g[4]), ("M", "F"))
        self.assertIsNone(g[5])                                # der Autor nennt beide Formen: bleibt offen


if __name__ == "__main__":
    unittest.main()
