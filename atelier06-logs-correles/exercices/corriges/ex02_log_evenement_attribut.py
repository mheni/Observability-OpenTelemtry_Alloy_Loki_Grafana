"""Corrige de l'exercice 2 : le meme fait, en attribut, en evenement ou en log ?

    source scripts/env_console.sh
    python -m exercices.corriges.ex02_log_evenement_attribut
"""
import logging
import sys

from app.instrumentation import ajouter_attributs, jalon
from app.journal import journaliser, obtenir_logger
from labs.commun import lancer

SERVICE = "atelier06-ex02"
LOG = obtenir_logger("fraude")

# Regle appliquee : etat final recherchable = attribut ; jalon date dans la trace = evenement ;
# detail a lire par un humain ou a filtrer en volume = log.
REPONSES = {
    "montant de la commande": "attribut",
    "controle antifraude passe": "evenement",
    "score de risque detaille et regles declenchees": "log",
}


def controler(tracer, commande_id, montant):
    with tracer.start_as_current_span("ex02.controle_fraude") as span:
        ajouter_attributs(span, {"commande.montant": montant})
        jalon(span, "controle.fraude_passe", {"commande.id": commande_id})
        journaliser(LOG, logging.INFO, "Controle antifraude termine",
                    {"commande.id": commande_id, "fraude.score": 0.12, "fraude.regles": ["pays_connu", "montant_usuel"]})
        return {"commande_id": commande_id, "accepte": True}


def executer(tracer):
    controler(tracer, "CMD-9", 250.0)
    return REPONSES


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
