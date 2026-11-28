"""Laboratoire 1 : un log emis dans un span porte le trace_id et le span_id de ce span.

    source scripts/env_console.sh
    python -m labs.lab01_log_dans_span
"""
import logging
import sys

from app.journal import contexte_courant, journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-lab01"
LOG = obtenir_logger("lab01")


def executer(tracer):
    bilan = {}
    journaliser(LOG, logging.INFO, "Log hors de tout span")
    bilan["hors_span"] = contexte_courant()
    with tracer.start_as_current_span("lab01.parent"):
        bilan["parent"] = contexte_courant()
        journaliser(LOG, logging.INFO, "Log dans le span parent")
        with tracer.start_as_current_span("lab01.enfant"):
            bilan["enfant"] = contexte_courant()
            journaliser(LOG, logging.INFO, "Log dans le span enfant")
        journaliser(LOG, logging.INFO, "Log de nouveau dans le parent")
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
