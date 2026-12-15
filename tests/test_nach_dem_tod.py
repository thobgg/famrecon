"""Wer in einem Eintrag selbst handelt (Braut, Braeutigam, Mutter, Vater), lebt an diesem Tag."""
import unittest

from famrecon.verknuepfen import nach_dem_tod


def ident(tod):
    return {"tod": tod}


class NachDemTod(unittest.TestCase):
    def test_braut_wochen_nach_dem_tod(self):
        self.assertTrue(nach_dem_tod(ident((1788, 10, 24)), {"pfad": "braut", "datum": (1788, 12, 8), "datum_genau": True}))

    def test_sterbevermerk_hebt_es_nicht_auf(self):
        p = {"pfad": "braut", "datum": (1810, 7, 29), "verstorben": 1}
        self.assertTrue(nach_dem_tod(ident((1787, 4, 25)), p))

    def test_mutter_stirbt_nach_der_geburt(self):
        self.assertFalse(nach_dem_tod(ident((1794, 11, 9)), {"pfad": "mutter", "datum": (1794, 11, 7), "datum_genau": True}))

    def test_mutter_stirbt_vor_der_geburt(self):
        self.assertTrue(nach_dem_tod(ident((1794, 11, 1)), {"pfad": "mutter", "datum": (1794, 11, 7), "datum_genau": True}))

    def test_nur_taufdatum_laesst_spielraum(self):
        self.assertFalse(nach_dem_tod(ident((1794, 11, 1)), {"pfad": "mutter", "datum": (1794, 11, 7)}))

    def test_nachgeborenes_kind(self):
        v = {"pfad": "vater", "datum": (1795, 1, 10), "datum_genau": True}
        self.assertFalse(nach_dem_tod(ident((1794, 6, 1)), v))
        self.assertTrue(nach_dem_tod(ident((1793, 11, 8)), v))

    def test_ohne_tag_nach_jahren(self):
        self.assertFalse(nach_dem_tod(ident((1794, None, None)), {"pfad": "vater", "datum": (1795, 5, 5)}))
        self.assertTrue(nach_dem_tod(ident((1794, None, None)), {"pfad": "mutter", "datum": (1795, 5, 5)}))

    def test_andere_rollen_nicht(self):
        self.assertFalse(nach_dem_tod(ident((1780, 1, 1)), {"pfad": "verstorbener_ehepartner", "datum": (1790, 1, 1)}))


if __name__ == "__main__":
    unittest.main()
