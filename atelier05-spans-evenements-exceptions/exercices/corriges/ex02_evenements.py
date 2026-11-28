"""Corrige de l'exercice 2 : jalons d'un remboursement.

    python -m exercices.corriges.ex02_evenements
"""
import sys
import time

from app.instrumentation import ajouter_attributs, jalon
from labs.commun import lancer

SERVICE = "atelier05-ex02"


def rembourser(tracer, commande_id, montant):
    """Un span, cinq jalons ; l'appel a la banque, qui a une duree, est un span enfant."""
    with tracer.start_as_current_span("ex02.rembourser") as span:
        ajouter_attributs(span, {"commande.id": commande_id, "remboursement.montant": montant})
        jalon(span, "remboursement.demande", {"remboursement.montant": montant})
        jalon(span, "droits.verifies", {"droits.ok": True})
        with tracer.start_as_current_span("ex02.appeler_banque"):
            time.sleep(0.01)
        jalon(span, "banque.reponse_recue", {"banque.statut": "accepte"})
        jalon(span, "ecriture.comptable_creee", {"ecriture.numero": "EC-2026-001"})
        jalon(span, "remboursement.termine", {"remboursement.montant": montant})
        return {"commande_id": commande_id, "montant": montant, "statut": "rembourse"}


def executer(tracer):
    return rembourser(tracer, "CMD-2026-0042", 120.0)


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
