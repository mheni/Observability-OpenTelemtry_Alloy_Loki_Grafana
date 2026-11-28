"""Verifie que les corriges d'exercices produisent des dashboards valides."""
import unittest

from dashboard import valider
from exercices.corriges import ex01_panneau, ex02_variable, ex03_repetition, ex04_lien, ex06_investigation


class TestCorriges(unittest.TestCase):
    def test_tous_les_corriges_sont_valides(self):
        for module in (ex01_panneau, ex02_variable, ex03_repetition, ex04_lien, ex06_investigation):
            with self.subTest(module=module.__name__):
                self.assertEqual(valider.valider(module.construire()), [])

    def test_uid_distincts(self):
        uids = {m.construire()["uid"] for m in (ex01_panneau, ex02_variable, ex03_repetition, ex04_lien, ex06_investigation)}
        self.assertEqual(len(uids), 5)
        self.assertNotIn("atelier04-python-flask", uids)

    def test_ex02_ajoute_variable_et_panneau(self):
        dashboard = ex02_variable.construire()
        self.assertIn("resultat", [v["name"] for v in dashboard["templating"]["list"]])

    def test_ex03_repetition_par_route(self):
        dashboard = ex03_repetition.construire()
        self.assertIn("route", [p.get("repeat") for p in dashboard["panels"]])

    def test_ex04_lien_present(self):
        dashboard = ex04_lien.construire()
        tableau = next(p for p in dashboard["panels"] if p["title"] == "Traces en erreur")
        self.assertTrue(tableau["fieldConfig"]["overrides"])


if __name__ == "__main__":
    unittest.main()
