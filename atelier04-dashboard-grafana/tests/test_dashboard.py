"""Tests du generateur et du validateur de dashboard (aucune bibliotheque tierce requise).

Lancement : python -m unittest discover -s tests -v
"""
import copy
import json
import unittest
from pathlib import Path

from dashboard import construire, valider

FICHIER = Path(construire.SORTIE)


class TestGenerateur(unittest.TestCase):
    def test_dashboard_conforme(self):
        self.assertEqual(valider.valider(construire.construire()), [])

    def test_fichier_a_jour(self):
        """Le JSON fourni est exactement ce que produit le generateur."""
        self.assertEqual(FICHIER.read_text(encoding="utf-8"), construire.serialiser(construire.construire()))

    def test_sept_variables(self):
        noms = [v["name"] for v in construire.construire()["templating"]["list"]]
        self.assertEqual(noms, ["service", "route", "operation", "type_commande", "statut_min", "duree_min", "trace_id"])

    def test_panneau_repete(self):
        repetes = [p for p in construire.construire()["panels"] if p.get("repeat")]
        self.assertEqual([p["repeat"] for p in repetes], ["service"])

    def test_datasource_unique(self):
        for panneau in construire.construire()["panels"]:
            if panneau["type"] not in ("row", "text"):
                self.assertEqual(panneau["datasource"]["uid"], "tempo")

    def test_uid_provisionne(self):
        self.assertEqual(valider.uids_tempo(), {"tempo"})


class TestValidateur(unittest.TestCase):
    def setUp(self):
        self.dashboard = construire.construire()

    def _premier(self, genre):
        return next(p for p in self.dashboard["panels"] if p["type"] == genre)

    def test_variable_inconnue(self):
        self._premier("stat")["targets"][0]["query"] += ' && x = "${inconnue}"'
        self.assertTrue(any("inconnue" in e for e in valider.valider(self.dashboard)))

    def test_variable_inutilisee(self):
        self.dashboard["templating"]["list"].append(construire.variable_texte("orpheline", "Orpheline"))
        self.assertTrue(any("orpheline" in e for e in valider.valider(self.dashboard)))

    def test_chevauchement(self):
        panneaux = [p for p in self.dashboard["panels"] if p["type"] == "stat"]
        panneaux[1]["gridPos"] = dict(panneaux[0]["gridPos"])
        self.assertTrue(any("chevauchement" in e for e in valider.valider(self.dashboard)))

    def test_datasource_inconnue(self):
        self._premier("stat")["targets"][0]["datasource"] = {"type": "tempo", "uid": "autre"}
        self.assertTrue(any("datasource" in e for e in valider.valider(self.dashboard)))

    def test_accolade_manquante(self):
        self._premier("stat")["targets"][0]["query"] = "{ kind = server | rate()"
        self.assertTrue(any("accolades" in e for e in valider.valider(self.dashboard)))

    def test_status_entre_guillemets(self):
        self._premier("stat")["targets"][0]["query"] = '{ status = "error" } | rate()'
        self.assertTrue(any("status" in e for e in valider.valider(self.dashboard)))

    def test_metrique_sans_fonction(self):
        self._premier("timeseries")["targets"][0]["query"] = "{ kind = server }"
        self.assertTrue(any("fonction de metriques" in e for e in valider.valider(self.dashboard)))

    def test_table_avec_fonction(self):
        self._premier("table")["targets"][0]["query"] = "{ kind = server } | rate()"
        self.assertTrue(any("tableau" in e for e in valider.valider(self.dashboard)))

    def test_fenetre_trop_longue(self):
        self.dashboard["time"]["from"] = "now-12h"
        self.assertTrue(any("fenetre de temps" in e for e in valider.valider(self.dashboard)))

    def test_repeat_sur_variable_simple(self):
        panneau = next(p for p in self.dashboard["panels"] if p.get("repeat"))
        panneau["repeat"] = "duree_min"
        self.assertTrue(any("repeat" in e for e in valider.valider(self.dashboard)))

    def test_options_incoherentes(self):
        self.dashboard["templating"]["list"][0]["query"] = "atelier03-flask"
        self.assertTrue(any("options" in e for e in valider.valider(self.dashboard)))

    def test_json_serialisable(self):
        json.loads(construire.serialiser(self.dashboard))


if __name__ == "__main__":
    unittest.main()
