"""Corrige de l'exercice 1 : ajouter un panneau Stat au dashboard.

    python -m exercices.corriges.ex01_panneau
"""
import sys

from dashboard import construire as c
from exercices.corriges.sortie import publier


def construire():
    dashboard = c.construire()
    dashboard["uid"] = c.UID + "-ex01"
    dashboard["title"] = "Atelier 04 - Exercice 1 (panneau ajoute)"
    requete = c.selecteur([c.SERVICE_DEMO, 'name = "commande_traitement"', 'span.commande.type = "express"']) + " | count_over_time()"
    panneau = c.stat("Commandes express traitees", requete, "short", 0, calcul="sum",
                     description="Nombre de commandes de type express sur la fenetre affichee.")
    c.ajouter_en_bas(dashboard, panneau, largeur=8, hauteur=4)
    return dashboard


if __name__ == "__main__":
    sys.exit(publier(construire(), "ex01-panneau.json"))
