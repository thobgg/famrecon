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

    def test_zelle_ohne_vornamen(self):
        self.assertEqual(self.fall("Hollner, Feldwebel bei der Artillerie")[:2], (None, "Feldwebel bei der Artillerie"))
        self.assertEqual(self.fall("NN., im Amt Sonnfeld ansässig")[:2], (None, "im Amt Sonnfeld ansässig"))
        self.assertEqual(self.fall("Hollner, Margarethe. T.d. Webers Daniel H.")[0], "Margarethe")

    def test_bleibt_name(self):
        for zelle, vn in [("Hollner, Maria Charitas", "Maria Charitas"), ("Hollner, Johann georg", "Johann georg"),
                          ("Hollner, Joh. Baptista", "Joh. Baptista"), ("Hollner, Johann Georg sen.", "Johann Georg sen."),
                          ("Hollner, Anna (in)", "Anna"), ("Hollner, Aug. Jacob. Henrietta", "Aug. Jacob. Henrietta"), ("Hollner, Johann Evangelist", "Johann Evangelist")]:
            self.assertEqual(self.fall(zelle)[0], vn, zelle)


if __name__ == "__main__":
    unittest.main()
