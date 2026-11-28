"""Corrige de l'exercice 6 : un second dashboard, dedie a l'investigation d'une trace.

    python -m exercices.corriges.ex06_investigation
"""
import sys

from dashboard import construire as c
from exercices.corriges.sortie import publier


def construire():
    variables = [
        c.variable_custom("service", "Service", c.SERVICES, multi=True, tout=True),
        c.variable_texte("trace_id", "Trace ID", "Identifiant de la trace a examiner (en-tete X-Trace-Id)."),
    ]
    dashboard = c.dashboard_vide("atelier04-investigation", "Atelier 04 - Investigation d'une trace", variables, "now-1h")
    c.ajouter_en_bas(dashboard, c.tableau("Traces recentes du service",
                                          c.selecteur([c.SERVICE]), "traces", "Choisir un identifiant, puis le copier dans Trace ID."),
                     largeur=24, hauteur=8)
    c.ajouter_en_bas(dashboard, c.panneau_trace("Trace examinee"), largeur=24, hauteur=16)
    return dashboard


if __name__ == "__main__":
    sys.exit(publier(construire(), "ex06-investigation.json"))
