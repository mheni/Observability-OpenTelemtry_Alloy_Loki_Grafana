"""Corrige de l'exercice 4 : lien de donnees depuis un tableau vers le panneau d'investigation.

    python -m exercices.corriges.ex04_lien

Le nom de la colonne d'identifiant depend de la version de Grafana : le corrige la designe par une
expression reguliere (/trace.?id/i). Si le lien n'apparait pas, verifier le nom de colonne dans la vue
tableau du panneau (Inspect > Data) et adapter le selecteur.
"""
import sys

from dashboard import construire as c
from exercices.corriges.sortie import publier

LIEN = {
    "title": "Examiner dans le dashboard",
    "url": "/d/%s?var-trace_id=${__value.raw}&from=${__from}&to=${__to}" % c.UID,
    "targetBlank": False,
}


def construire():
    dashboard = c.construire()
    dashboard["uid"] = c.UID + "-ex04"
    dashboard["title"] = "Atelier 04 - Exercice 4 (lien vers la trace)"
    tableau = next(p for p in dashboard["panels"] if p["type"] == "table" and p["title"] == "Traces en erreur")
    tableau["fieldConfig"]["overrides"].append({
        "matcher": {"id": "byRegexp", "options": "/trace.?id/i"},
        "properties": [{"id": "links", "value": [LIEN]}],
    })
    return dashboard


if __name__ == "__main__":
    sys.exit(publier(construire(), "ex04-lien.json"))
