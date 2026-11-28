import json
import unittest
from pathlib import Path

import yaml

from dashboard import construire

DATASOURCES = Path(__file__).resolve().parents[1] / "infra" / "grafana" / "provisioning" / "datasources" / "datasources.yaml"


class TestDashboard(unittest.TestCase):
    def setUp(self):
        self.dashboard = construire.construire()

    def test_fichier_a_jour(self):
        self.assertEqual(construire.SORTIE.read_text(encoding="utf-8"), construire.serialiser(self.dashboard))

    def test_identifiants_uniques_et_pas_de_chevauchement(self):
        ids = [p["id"] for p in self.dashboard["panels"]]
        self.assertEqual(len(ids), len(set(ids)))
        rectangles = [p["gridPos"] for p in self.dashboard["panels"]]
        for r in rectangles:
            self.assertLessEqual(r["x"] + r["w"], 24)
        for i, a in enumerate(rectangles):
            for b in rectangles[i + 1:]:
                recouvre = a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]
                self.assertFalse(recouvre, (a, b))

    def test_requetes_equilibrees_et_sources(self):
        for panneau in self.dashboard["panels"]:
            for cible in panneau.get("targets", []):
                requete = cible.get("expr") or cible.get("query")
                for ouvrant, fermant in ("{}", "()", "[]"):
                    self.assertEqual(requete.count(ouvrant), requete.count(fermant), requete)
                self.assertEqual(requete.count('"') % 2, 0, requete)
                self.assertEqual(cible["datasource"]["uid"], panneau["datasource"]["uid"])
                self.assertIn(cible["datasource"]["uid"], ("loki", "tempo"))

    def test_variable_trace_id_utilisee(self):
        variables = self.dashboard["templating"]["list"]
        self.assertEqual([v["name"] for v in variables], ["trace_id"])
        utilisations = [c["expr"] for p in self.dashboard["panels"] for c in p.get("targets", []) if "$trace_id" in c.get("expr", "")]
        self.assertEqual(len(utilisations), 1)
        self.assertIn('trace_id=~"$trace_id"', utilisations[0])

    def test_json_valide(self):
        json.loads(construire.serialiser(self.dashboard))


class TestDatasources(unittest.TestCase):
    def setUp(self):
        document = yaml.safe_load(DATASOURCES.read_text(encoding="utf-8"))
        self.sources = {d["uid"]: d for d in document["datasources"]}

    def test_modeles_grafana_proteges_du_provisioning(self):
        texte = DATASOURCES.read_text(encoding="utf-8")
        self.assertNotIn("${__", texte.replace("$${__", ""))

    def test_tempo_vers_loki(self):
        lien = self.sources["tempo"]["jsonData"]["tracesToLogsV2"]
        self.assertEqual(lien["datasourceUid"], "loki")
        self.assertTrue(lien["customQuery"])
        self.assertIn('trace_id="$${__span.traceId}"', lien["query"])
        self.assertEqual(lien["tags"], [{"key": "service.name", "value": "service_name"}])

    def test_loki_vers_tempo(self):
        champs = self.sources["loki"]["jsonData"]["derivedFields"]
        self.assertEqual([c["matcherType"] for c in champs], ["label", "regex"])
        self.assertTrue(all(c["datasourceUid"] == "tempo" for c in champs))


if __name__ == "__main__":
    unittest.main()
