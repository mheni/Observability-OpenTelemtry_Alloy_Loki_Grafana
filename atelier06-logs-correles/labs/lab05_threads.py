"""Laboratoire 5 : le contexte de trace dans un thread (suite de l'atelier 05) : le log suit le span.

    source scripts/env_console.sh
    python -m labs.lab05_threads
"""
import contextvars
import logging
import sys
import threading

from app.journal import contexte_courant, journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-lab05"
LOG = obtenir_logger("lab05")


def travail(resultats, cle):
    journaliser(LOG, logging.INFO, "Log depuis un thread (%s)" % cle)
    resultats[cle] = contexte_courant()


def executer(tracer):
    resultats = {}
    with tracer.start_as_current_span("lab05.parent"):
        parent = contexte_courant()
        fil = threading.Thread(target=travail, args=(resultats, "naif"))
        fil.start()
        fil.join()
        copie = contextvars.copy_context()
        fil = threading.Thread(target=copie.run, args=(travail, resultats, "copie"))
        fil.start()
        fil.join()
    return {"parent": parent, "thread_naif": resultats["naif"], "thread_copie": resultats["copie"],
            "lecon": "sans copie du contexte, le log du thread n'a ni trace_id ni span_id"}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
