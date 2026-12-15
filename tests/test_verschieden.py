"""Urteil von Hand "nicht dieselbe Person": zwei Nennungen eines Vaters in zwei Familien werden zwei Personen.

Von selbst trennt die Nachlese nur, wenn die Ehefrauen klar verschieden heissen. Heissen sie gleich mit Vornamen
(oder gleich mit Nachnamen), bleibt es ein Mann mit zwei Familien; das Urteil trennt ihn."""
import unittest

from famrecon import verknuepfen
from tests.test_nummern import Projekt

EHEN = [("1740-01-10", "Platz", "Hans", "Halter", "Eva")]
TAUFEN = [("1751-03-01", "Kiefer", "Johann", "Kiefer, Friedrich", "Burckhardt, Catharina"),
          ("1752-04-02", "Kiefer", "Anna", "Kiefer, Friedrich", "Haas, Catharina"),
          ("1753-06-07", "Kiefer", "Michael", "Kiefer, Friedrich", "Burckhardt, Catharina"),
          ("1754-08-09", "Kiefer", "Peter", "Kiefer, Friedrich", "Haas, Catharina")]


def vaeter(con):
    return {r["v"]: r["mann"] for r in con.execute(
        "SELECT i.vorname v, f.mann FROM kind k JOIN identitaet i ON i.id=k.ident JOIN familie f ON f.id=k.familie")}


def schluessel(con, vorname, pfad="vater"):
    r = con.execute("SELECT p.id FROM person p JOIN person k ON k.eintrag=p.eintrag AND k.pfad='kind' WHERE k.vorname=? AND p.pfad=?",
                    (vorname, pfad)).fetchone()
    return verknuepfen.person_schluessel(con, r["id"])


class Verschieden(unittest.TestCase):
    def test_ohne_urteil_ein_mann(self):
        p = Projekt().lauf(EHEN, TAUFEN)
        v = vaeter(p.con)
        self.assertEqual(len({v["Johann"], v["Anna"], v["Michael"], v["Peter"]}), 1)

    def test_urteil_trennt_und_gilt_bei_jedem_lauf(self):
        p = Projekt().lauf(EHEN, TAUFEN)
        p.con.execute("INSERT INTO verschieden(a, b, angelegt) VALUES (?,?,?)", (schluessel(p.con, "Anna"), schluessel(p.con, "Johann"), "test"))
        p.con.commit()
        for _lauf in (1, 2):
            p.lauf(EHEN, TAUFEN)
            v = vaeter(p.con)
            self.assertEqual(v["Johann"], v["Michael"])
            self.assertEqual(v["Anna"], v["Peter"])
            self.assertNotEqual(v["Johann"], v["Anna"])
        offen = p.con.execute("SELECT COUNT(*) FROM zuordnung WHERE stufe='neu' AND alternativen<>'[]' AND grund LIKE 'von Hand%'").fetchone()[0]
        self.assertEqual(offen, 0)                                    # entschieden, nicht offen


if __name__ == "__main__":
    unittest.main()


class ZuDicht(unittest.TestCase):
    """Zwei Geburten einer Mutter in zwei Familien, weniger als sieben Monate auseinander: zwei Frauen."""
    EHEN = [("1740-01-10", "Platz", "Hans", "Halter", "Eva")]

    def muetter(self, taufen):
        p = Projekt().lauf(self.EHEN, taufen)
        return {r["v"]: r["frau"] for r in p.con.execute(
            "SELECT i.vorname v, f.frau FROM kind k JOIN identitaet i ON i.id=k.ident JOIN familie f ON f.id=k.familie")}

    def test_zwei_monate_auseinander_sind_zwei_frauen(self):
        m = self.muetter([("1751-03-01", "Kiefer", "Johann", "Kiefer, Johann", "Haas, Catharina"),
                          ("1751-05-02", "Maurer", "Anna", "Maurer, Johannes", "Haas, Catharina"),
                          ("1753-06-07", "Kiefer", "Michael", "Kiefer, Johann", "Haas, Catharina")])
        self.assertEqual(m["Johann"], m["Michael"])
        self.assertNotEqual(m["Johann"], m["Anna"])

    def test_zwei_jahre_auseinander_bleibt_eine_frau(self):
        m = self.muetter([("1751-03-01", "Kiefer", "Johann", "Kiefer, Johann", "Haas, Catharina"),
                          ("1753-05-02", "Maurer", "Anna", "Maurer, Johannes", "Haas, Catharina")])
        self.assertEqual(m["Johann"], m["Anna"])


class KindIstNichtDerErwachsene(unittest.TestCase):
    """Ein Taeufling wird als der spaetere Braeutigam gleichen Namens gefuehrt; das Urteil trennt Kind und Erwachsenen."""
    EHEN = [("1730-01-10", "Kiefer", "Friedrich", "Haas", "Eva"), ("1766-05-10", "Kiefer", "Johann", "Maurer", "Anna")]
    TAUFEN = [("1740-03-01", "Kiefer", "Johann", "Kiefer, Friedrich", "Haas, Eva"),
              ("1767-04-02", "Kiefer", "Peter", "Kiefer, Johann", "Maurer, Anna")]

    def test_urteil_trennt_kind_und_vater(self):
        p = Projekt().lauf(self.EHEN, self.TAUFEN)
        kind = p.con.execute("SELECT z.ident FROM zuordnung z JOIN person q ON q.id=z.person WHERE q.pfad='kind' AND q.vorname='Johann'").fetchone()[0]
        vater = p.con.execute("SELECT z.ident FROM zuordnung z JOIN person q ON q.id=z.person JOIN person k ON k.eintrag=q.eintrag AND k.pfad='kind' "
                              "WHERE q.pfad='vater' AND k.vorname='Peter'").fetchone()[0]
        self.assertEqual(kind, vater)                                  # ohne Urteil: derselbe
        p.con.execute("INSERT INTO verschieden(a, b, angelegt) VALUES (?,?,?)",
                      (schluessel(p.con, "Johann", "kind"), schluessel(p.con, "Peter", "vater"), "test"))
        p.con.commit()
        p.lauf(self.EHEN, self.TAUFEN)
        r = {x["pfad"] + ":" + (x["kv"] or ""): x for x in p.con.execute(
            "SELECT q.pfad, k.vorname kv, z.ident, i.geb_jahr, i.famc FROM zuordnung z JOIN person q ON q.id=z.person JOIN identitaet i ON i.id=z.ident "
            "JOIN eintrag e ON e.id=q.eintrag AND e.register='taufe' JOIN person k ON k.eintrag=q.eintrag AND k.pfad='kind'")}
        self.assertNotEqual(r["kind:Johann"]["ident"], r["vater:Peter"]["ident"])
        self.assertEqual(r["kind:Johann"]["geb_jahr"], 1740)
        self.assertIsNotNone(r["kind:Johann"]["famc"])
        self.assertIsNone(r["vater:Peter"]["geb_jahr"])
        self.assertIsNone(r["vater:Peter"]["famc"])
