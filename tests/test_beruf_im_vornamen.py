"""Beruf oder Zusatz ohne Komma hinter dem Vornamen (Namen und Werte erfunden)."""
import unittest
from famrecon import normalform as nf


class BerufImVornamen(unittest.TestCase):
    def fall(self, zelle):
        p = nf.person_zerlegen(zelle)
        return p["vorname"], p["beruf"], p.get("bemerkung"), p["verstorben"]

    def test_abgetrennt(self):
        self.assertEqual(self.fall("Hollner, Joseph ein Weber")[:2], ("Joseph", "ein Weber"))
        self.assertEqual(self.fall("Hollner, Johann Adam Bürger u. Glasermeister")[:2], ("Johann Adam", "Bürger u. Glasermeister"))
        self.assertEqual(self.fall("Hollner, Andreas. Musquetier")[:2], ("Andreas", "Musquetier"))
        self.assertEqual(self.fall("Hollner, Aloys Sergeant")[:2], ("Aloys", "Sergeant"))
        self.assertEqual(self.fall("Hollner, Johann Trompeter unter der Garde")[:2], ("Johann", "Trompeter unter der Garde"))

    def test_klammer(self):
        self.assertEqual(self.fall("Hollner, Christine (kath.)")[:3], ("Christine", None, "(kath.)"))
        self.assertEqual(self.fall("Hollner geb. Rauch, Magdalena (weiland)")[0::3], ("Magdalena", True))

    def test_bleibt_name(self):
        for zelle, vn in [("Hollner, Maria Charitas", "Maria Charitas"), ("Hollner, Johann georg", "Johann georg"),
                          ("Hollner, Joh. Baptista", "Joh. Baptista"), ("Hollner, Johann Georg sen.", "Johann Georg sen."),
                          ("Hollner, Anna (in)", "Anna"), ("Hollner, Johann Evangelist", "Johann Evangelist")]:
            self.assertEqual(self.fall(zelle)[0], vn, zelle)


if __name__ == "__main__":
    unittest.main()
