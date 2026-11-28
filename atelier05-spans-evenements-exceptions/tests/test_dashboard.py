import json
import unittest

from dashboard import construire


class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.dashboard = construire.construire()

    def test_fichier_a_jour(self):
        self.assertEqual(construire.SORTIE.read_text(encoding="utf-8"), construire.serialiser(self.dashboard))

    def test_identifiants_uniques(self):
        ids = [p["id"] for p in self.dashboard["panels"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_pas_de_chevauchement_ni_debordement(self):
        rectangles = [p["gridPos"] for p in self.dashboard["panels"]]
        for r in rectangles:
            self.assertLessEqual(r["x"] + r["w"], 24)
        for i, a in enumerate(rectangles):
            for b in rectangles[i + 1:]:
                recouvre = a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]
                self.assertFalse(recouvre, (a, b))

    def test_requetes_traceql_coherentes(self):
        for panneau in self.dashboard["panels"]:
            for cible in panneau.get("targets", []):
                requete = cible["query"]
                self.assertEqual(requete.count("{"), requete.count("}"), requete)
                self.assertEqual(requete.count("("), requete.count(")"), requete)
                self.assertEqual(requete.count('"') % 2, 0, requete)
                self.assertNotIn('status = "', requete)
                self.assertEqual(cible["datasource"]["uid"], "tempo")
                metrique = panneau["type"] in ("stat", "timeseries")
                self.assertEqual("| " in requete, metrique, requete)
                if metrique:
                    self.assertEqual(cible["metricsQueryType"], "range")

    def test_json_valide_et_fenetre(self):
        json.loads(construire.serialiser(self.dashboard))
        self.assertEqual(self.dashboard["time"]["from"], "now-30m")


if __name__ == "__main__":
    unittest.main()
