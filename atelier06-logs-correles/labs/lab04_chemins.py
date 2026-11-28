"""Laboratoire 4 : le meme log par le chemin A (OTLP) et par le chemin B (ligne JSON avec trace_id).

    source scripts/env_console.sh
    python -m labs.lab04_chemins
"""
import io
import json
import logging
import sys

from app import journal
from app.journal import FiltreContexteTrace, FormatteurJSON, contexte_courant, journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-lab04"
LOG = obtenir_logger("lab04")


def executer(tracer):
    flux = io.StringIO()
    handler = logging.StreamHandler(flux)
    handler.addFilter(FiltreContexteTrace())
    handler.setFormatter(FormatteurJSON(SERVICE))
    racine = logging.getLogger(journal.RACINE)
    racine.addHandler(handler)
    try:
        with tracer.start_as_current_span("lab04.commande"):
            trace_id, span_id = contexte_courant()
            journaliser(LOG, logging.INFO, "Commande enregistree", {"commande.id": 1003, "commande.montant_ttc": 300.6})
    finally:
        racine.removeHandler(handler)
    ligne = flux.getvalue().strip()
    return {"span": {"trace_id": trace_id, "span_id": span_id},
            "chemin_b_ligne_json": json.loads(ligne),
            "chemin_a": "voir le log OTLP dans la sortie console (trace_id et span_id du meme span)"}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
