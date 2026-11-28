"""Corrige de l'exercice 2 : ajouter une variable et un panneau qui l'utilise.

    python -m exercices.corriges.ex02_variable
"""
import sys

from dashboard import construire as c
from exercices.corriges.sortie import publier


def construire():
    dashboard = c.construire()
    dashboard["uid"] = c.UID + "-ex02"
    dashboard["title"] = "Atelier 04 - Exercice 2 (variable resultat)"
    dashboard["templating"]["list"].append(
        c.variable_custom("resultat", "Resultat de recherche", ["trouve", "introuvable"], multi=True, tout=True,
                          description="Attribut app.resultat des spans rechercher_client et rechercher_commande."))
    requete = (c.selecteur([c.SERVICE, 'name =~ "rechercher_.*"', 'span.app.resultat =~ "${resultat:pipe}"'])
               + " | count_over_time() by (span.app.resultat)")
    panneau = c.serie("Recherches par resultat", requete, "short", style="bars", empile=True)
    c.ajouter_en_bas(dashboard, panneau, largeur=12)
    return dashboard


if __name__ == "__main__":
    sys.exit(publier(construire(), "ex02-variable.json"))
