"""Zwei Fehlverbindungen der Rekonstitution: ein Kreuz mitten im Zusatz gilt einem anderen (nicht der Person), und eine
Verstorbene mit genanntem Geburtsnamen ist nicht die Frau, deren Maedchenname ein anderer ist."""
import unittest

from famrecon import kern


class Sterbevermerk(unittest.TestCase):
    def test_rand(self):
        for t in ("+ Bauknecht", "weyl. Bauknecht", "Bauknecht +"):
            self.assertTrue(kern.STERBEVERMERK_RAND.search(t), t)

    def test_mitten(self):
        self.assertFalse(kern.STERBEVERMERK_RAND.search("von Unterau, T.d. + Amtmanns Georg K., u.d. + Anna"))


class ZusatzVermerk(unittest.TestCase):
    def test_vermerk_der_mutter(self):
        from famrecon import normalform as nf
        p = nf.person_zerlegen("Kessler, Jacob, Soldat, S.d. Anton K., u.d. + Magdalena geb. Ruland")
        self.assertEqual((p["verstorben"], p["geburtsname"]), (False, None))
        self.assertTrue(p["beruf"].endswith("geb. Ruland"))

    def test_eigener_vermerk(self):
        from famrecon import normalform as nf
        self.assertEqual(nf.person_zerlegen("Kessler, Anna, geb. Ruland")["geburtsname"], "Ruland")
        self.assertTrue(nf.person_zerlegen("Kessler, Hans, Bauknecht +")["verstorben"])


if __name__ == "__main__":
    unittest.main()
