"""Laboratoire 2 : niveaux, filtrage par niveau et exceptions journalisees avec leur pile d'appels.

    source scripts/env_console.sh
    python -m labs.lab02_niveaux_exceptions
"""
import logging
import sys

from app.journal import journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-lab02"
LOG = obtenir_logger("lab02")


def _diviser(a, b):
    return a / b


def executer(tracer):
    with tracer.start_as_current_span("lab02.niveaux"):
        journaliser(LOG, logging.DEBUG, "Detail de mise au point (ignore au niveau INFO)")
        journaliser(LOG, logging.INFO, "Fait metier normal", {"commande.id": "CMD-1"})
        journaliser(LOG, logging.WARNING, "Anomalie recuperable", {"paiement.tentative": 1})
        try:
            _diviser(1, 0)
        except ZeroDivisionError as erreur:
            journaliser(LOG, logging.ERROR, "Panne de calcul", {"erreur.code": "calcul"}, exc_info=erreur)
    return {"niveau_du_logger": logging.getLevelName(logging.getLogger("atelier06").level),
            "logs_attendus": ["INFO", "WARNING", "ERROR avec exception.stacktrace"]}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
