"""Corrige de l'exercice 3 : repeter un panneau pour chaque valeur d'une variable.

    python -m exercices.corriges.ex03_repetition
"""
import sys

from dashboard import construire as c
from exercices.corriges.sortie import publier


def construire():
    dashboard = c.construire()
    dashboard["uid"] = c.UID + "-ex03"
    dashboard["title"] = "Atelier 04 - Exercice 3 (repetition par route)"
    requete = c.selecteur([c.SERVICE, c.SERVEUR, c.ROUTE]) + " | quantile_over_time(duration, .95)"
    panneau = c.serie("Latence p95 - route ${route}", requete, "s", repeter="route",
                      description="Un panneau par route selectionnee.")
    panneau["maxPerRow"] = 3
    c.ajouter_en_bas(dashboard, panneau, largeur=8, hauteur=6)
    return dashboard


if __name__ == "__main__":
    sys.exit(publier(construire(), "ex03-repetition.json"))
