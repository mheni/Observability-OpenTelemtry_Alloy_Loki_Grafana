"""Laboratoire 5 : politique d'erreurs, attendues contre inattendues, propagation dans des spans imbriques.

    export OTEL_EXPORTER=console
    python -m labs.lab05_erreurs_attendues
"""
import sys

from app.instrumentation import span_metier
from labs.commun import lancer

SERVICE = "atelier05-lab05"


class StockEpuise(Exception):
    """Erreur metier ATTENDUE : le client peut recommencer avec une autre quantite."""

    attendue = True
    code = "stock_epuise"


class BaseInjoignable(Exception):
    """Panne technique INATTENDUE."""

    code = "base_injoignable"


def reserver(tracer, panne):
    with span_metier(tracer, "lab05.reserver", attributs={"produit.reference": "REF-A"}):
        with span_metier(tracer, "lab05.controler_stock"):
            raise panne


def executer(tracer):
    for panne in (StockEpuise("plus de stock pour REF-A"), BaseInjoignable("connexion refusee")):
        try:
            reserver(tracer, panne)
        except Exception:
            pass
    return {
        "attendue": "spans sans statut ERROR ; evenement erreur.attendue ; attributs app.erreur.*",
        "inattendue": "spans en ERROR ; evenement exception ; attribut error.type",
        "propagation": "chaque span traverse par l'exception la signale : compter les requetes sur le span serveur",
    }


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
