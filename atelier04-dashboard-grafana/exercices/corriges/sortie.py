"""Utilitaire commun des corriges : ecrit un dashboard d'exercice dans le dossier provisionne par Grafana.

Chaque corrige produit un dashboard avec son propre uid, pour ne jamais ecraser le dashboard principal.
"""
import argparse
import sys
from pathlib import Path

from dashboard import construire, valider

DOSSIER = construire.SORTIE.parent / "exercices"


def publier(dashboard, nom_fichier, argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdout", action="store_true", help="afficher le JSON au lieu d'ecrire le fichier")
    arguments = parser.parse_args(argv)
    erreurs = valider.valider(dashboard)
    if erreurs:
        print("Dashboard invalide :", file=sys.stderr)
        for erreur in erreurs:
            print(" -", erreur, file=sys.stderr)
        return 1
    if arguments.stdout:
        sys.stdout.write(construire.serialiser(dashboard))
        return 0
    DOSSIER.mkdir(parents=True, exist_ok=True)
    chemin = Path(DOSSIER) / nom_fichier
    chemin.write_text(construire.serialiser(dashboard), encoding="utf-8")
    print("Ecrit :", chemin, "(Grafana le charge en quelques secondes)")
    return 0
