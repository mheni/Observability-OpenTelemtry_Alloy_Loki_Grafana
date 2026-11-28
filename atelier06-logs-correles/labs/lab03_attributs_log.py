"""Laboratoire 3 : champs d'un log (attributs), types acceptes, secrets masques, valeurs ignorees.

    source scripts/env_console.sh
    python -m labs.lab03_attributs_log
"""
import logging
import sys

from app.instrumentation import attributs_surs
from app.journal import journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-lab03"
LOG = obtenir_logger("lab03")

CHAMPS = {
    "Commande ID": "CMD-2026-0007",
    "client.id": 42,
    "carte": "4111111111111111",
    "produits": ["REF-A", "REF-B"],
    "options": {"cadeau": True},
    "note": None,
    "message": "x" * 400,
}


def executer(tracer):
    with tracer.start_as_current_span("lab03.champs"):
        journaliser(LOG, logging.INFO, "Log avec champs varies", CHAMPS)
    surs = attributs_surs(CHAMPS)
    surs["message"] = "(%d caracteres)" % len(surs["message"])
    return {"champs_exportes": surs, "champ_ignore": "note"}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
