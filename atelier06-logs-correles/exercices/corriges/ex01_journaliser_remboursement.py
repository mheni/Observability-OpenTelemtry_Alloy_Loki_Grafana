"""Corrige de l'exercice 1 : journaliser une nouvelle operation (remboursement), sans fuite de donnees.

    source scripts/env_console.sh
    python -m exercices.corriges.ex01_journaliser_remboursement
"""
import logging
import sys

from app.instrumentation import ajouter_attributs, span_metier
from app.journal import journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-ex01"
LOG = obtenir_logger("remboursement")
SEUIL_IMPORTANT = 500.0


class ServiceComptableIndisponible(Exception):
    """Panne INATTENDUE."""


def rembourser(tracer, commande_id, montant, carte, panne=False):
    """Trois logs au plus : demande (INFO), montant eleve (WARNING), fin (INFO). Une panne est journalisee une fois."""
    with span_metier(tracer, "ex01.rembourser", attributs={"commande.id": commande_id}) as span:
        ajouter_attributs(span, {"remboursement.montant": montant})
        journaliser(LOG, logging.INFO, "Remboursement demande",
                    {"commande.id": commande_id, "remboursement.montant": montant, "paiement.carte": carte})
        if montant > SEUIL_IMPORTANT:
            journaliser(LOG, logging.WARNING, "Remboursement important", {"commande.id": commande_id, "remboursement.montant": montant})
        try:
            if panne:
                raise ServiceComptableIndisponible("service comptable injoignable")
        except ServiceComptableIndisponible as erreur:
            # L'exception est journalisee APRES avoir ete levee : seule une exception levee porte une pile d'appels.
            journaliser(LOG, logging.ERROR, "Remboursement impossible", {"commande.id": commande_id}, exc_info=erreur)
            raise
        journaliser(LOG, logging.INFO, "Remboursement termine", {"commande.id": commande_id})
        return {"commande_id": commande_id, "statut": "rembourse"}


def executer(tracer):
    bilan = {"petit": rembourser(tracer, "CMD-1", 120.0, "4242424242424242"),
             "gros": rembourser(tracer, "CMD-2", 900.0, "4242424242424242")}
    try:
        rembourser(tracer, "CMD-3", 80.0, "4242424242424242", panne=True)
    except ServiceComptableIndisponible:
        bilan["panne"] = "journalisee une fois, avec pile d'appels"
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
