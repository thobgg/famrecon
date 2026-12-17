"""Eine Datumszelle geht ganz in die GEDCOM: das Datum als DATE, "in <Ort>" als Ort, der Rest (Uhrzeit, "(!!)", "Nachtrag")
als Notiz. Ein Datum, das es nicht gibt oder das verschrieben ist, steht mit seinem Wortlaut da (GEDCOM 5.5.1: INT <Datum>
(<Wortlaut>)) und wird nicht still zum Monat. 00 und xx heissen unbekannt. Ein Sterbedatum im Taufeintrag geht neben dem
Sterbeeintrag nicht verloren: gleich als weiterer Beleg, fehlend als Datum, anders als eigener Tod."""
import unittest

from famrecon.gedcom import datum_zelle, tod_passt


class Datumszelle(unittest.TestCase):
    def test_sauber(self):
        self.assertEqual(datum_zelle("1790-03-02"), ("2 MAR 1790", None, None))
        self.assertEqual(datum_zelle("12.3.1790"), ("12 MAR 1790", None, None))
        self.assertEqual(datum_zelle("1790-3-2"), ("2 MAR 1790", None, None))
        self.assertEqual(datum_zelle("um 1750"), ("ABT 1750", None, None))

    def test_unbekannte_stellen(self):
        self.assertEqual(datum_zelle("1789-11-xx")[0], "NOV 1789")
        self.assertEqual(datum_zelle("1786-02-00")[0], "FEB 1786")
        self.assertEqual(datum_zelle("xx.xx.1749")[0], "1749")

    def test_unmoeglich_mit_wortlaut(self):
        self.assertEqual(datum_zelle("1788-08-91")[0], "INT AUG 1788 (1788-08-91)")
        self.assertEqual(datum_zelle("1792-010-04")[0], "INT 1792 (1792-010-04)")
        self.assertEqual(datum_zelle("178801-06")[0], "(178801-06)")
        self.assertEqual(datum_zelle("17xx-05-14")[0], "(17xx-05-14)")
        self.assertEqual(datum_zelle("1794-00-17")[0], "INT 1794 (1794-00-17)")
        self.assertIn("(1790-02-29)", datum_zelle("1790-02-29")[0])
        self.assertEqual(datum_zelle("1792-02-29")[0], "29 FEB 1792")

    def test_ort_und_zusatz(self):
        self.assertEqual(datum_zelle("1797-04-03 in Hochdorf / Unterland"), ("3 APR 1797", "Hochdorf / Unterland", None))
        self.assertEqual(datum_zelle("1799-05-05 im Hospital"), ("5 MAY 1799", None, "im Hospital"))
        self.assertEqual(datum_zelle("1787-03-29\nmorgens um 5 Uhr"), ("29 MAR 1787", None, "morgens um 5 Uhr"))
        self.assertEqual(datum_zelle("1798-05-17 (!!) in Tiefenbach"), ("17 MAY 1798", "Tiefenbach", "(!!)"))
        self.assertEqual(datum_zelle("in Unterdorf"), (None, "Unterdorf", None))
        self.assertEqual(datum_zelle("Nachtrag"), (None, None, "Nachtrag"))

    def test_tod_passt(self):
        self.assertTrue(tod_passt("17xx-05-14", (1791, 5, 14)))
        self.assertTrue(tod_passt("1796-02-11", (1796, 2, 11)))
        self.assertTrue(tod_passt("1796-02-11", (1796, None, None)))
        self.assertFalse(tod_passt("1849-11-22", (1802, 6, 19)))
        self.assertFalse(tod_passt("1793-16-04", (1793, 4, 16)))


if __name__ == "__main__":
    unittest.main()
