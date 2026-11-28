"""Laboratoire 2 : types d'attributs, cles normalisees, valeurs invalides, donnees sensibles.

    export OTEL_EXPORTER=console
    python -m labs.lab02_attributs
"""
import sys

from app.instrumentation import ajouter_attributs
from labs.commun import lancer

SERVICE = "atelier05-lab02"


def executer(tracer):
    with tracer.start_as_current_span("lab02.attributs") as span:
        # Types valides posés directement : chaine, entier, flottant, booleen, liste homogene.
        span.set_attribute("commande.id", "CMD-2026-0001")
        span.set_attribute("commande.quantite", 3)
        span.set_attribute("commande.montant", 199.9)
        span.set_attribute("commande.express", True)
        span.set_attribute("commande.produits", ["REF-A", "REF-B"])

        # Valeurs qu'OpenTelemetry n'accepte pas telles quelles : le helper les rend surs.
        brut = {
            "Client ID": 42,                      # cle a normaliser
            "carte": "4111111111111111",          # donnee sensible : masquee
            "options": {"cadeau": True},          # objet : converti en texte JSON
            "vide": None,                         # None : ignore
            "liste mixte": [1, "a", 2.5],         # liste heterogene : convertie en liste de textes
            "etiquettes": {"b", "a"},             # ensemble : liste triee
            "message": "x" * 400,                 # trop long : tronque
        }
        surs = ajouter_attributs(span, brut, prefixe="lab")
    affiches = {cle: valeur for cle, valeur in surs.items() if cle != "lab.message"}
    return {"attributs_ajoutes_par_le_helper": affiches, "longueur_message": len(surs["lab.message"])}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
