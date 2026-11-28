"""Corrige de l'exercice 1 : normaliser les attributs d'une commande avant de les exporter.

    python -m exercices.corriges.ex01_attributs
"""
import sys

from app.instrumentation import ajouter_attributs
from labs.commun import lancer

SERVICE = "atelier05-ex01"

COMMANDE = {
    "id": "CMD-2026-0042",
    "client": {"id": 42, "segment": "pro"},
    "lignes": [{"produit": "REF-A", "quantite": 2}, {"produit": "REF-B", "quantite": 1}],
    "montant": 349.5,
    "express": True,
    "mot_de_passe_client": "secret",
    "note": None,
}


def attributs_commande(commande):
    """Aplatit une commande en attributs de span surs (pas d'objet imbrique, pas de secret, pas de None)."""
    return {
        "commande.id": commande["id"],
        "client.id": commande["client"]["id"],
        "client.segment": commande["client"]["segment"],
        "commande.produits": [ligne["produit"] for ligne in commande["lignes"]],
        "commande.nombre_lignes": len(commande["lignes"]),
        "commande.montant": commande["montant"],
        "commande.express": commande["express"],
        "client.mot_de_passe": commande["mot_de_passe_client"],
        "commande.note": commande["note"],
    }


def executer(tracer):
    with tracer.start_as_current_span("ex01.commande") as span:
        ajoutes = ajouter_attributs(span, attributs_commande(COMMANDE))
    return {"attributs": ajoutes}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
