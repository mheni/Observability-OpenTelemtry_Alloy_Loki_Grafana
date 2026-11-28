"""Corrige des exercices 1 a 3 : nouveau span metier, attributs personnalises, hierarchie sur plusieurs niveaux.

    export OTEL_EXPORTER=console
    python -m exercices.corriges.ex01_03_demo_etendu
"""
from __future__ import annotations

import sys

from app import demo, telemetry

SERVICE_NAME = "atelier03-demo-etendu"


def appliquer_remise(tracer, commande, montant):
    """Exercice 1 (nouveau span) et exercice 2 (attributs personnalises)."""
    with tracer.start_as_current_span("appliquer_remise") as span:
        demo.pause(10, 30)
        pourcentage = 10 if montant >= 300 else 0
        montant_final = round(montant * (1 - pourcentage / 100.0), 2)
        span.set_attribute("commande.remise_pct", pourcentage)
        span.set_attribute("commande.montant_apres_remise", montant_final)
        span.set_attribute("client.segment", "professionnel")
        span.set_attribute("app.exercice", "ex02")
        return montant_final


def calculer_delai(tracer, transporteur):
    with tracer.start_as_current_span("calculer_delai") as span:
        demo.pause(5, 15)
        delai = 1 if transporteur == "express-24h" else 3
        span.set_attribute("expedition.delai_jours", delai)
        return delai


def choisir_transporteur(tracer, commande):
    with tracer.start_as_current_span("choisir_transporteur") as span:
        demo.pause(10, 25)
        transporteur = "express-24h" if commande["type"] == "express" else "standard-72h"
        span.set_attribute("expedition.transporteur", transporteur)
        delai = calculer_delai(tracer, transporteur)
        return transporteur, delai


def preparer_expedition(tracer, commande):
    """Exercice 3 : trois niveaux sous le span parent."""
    with tracer.start_as_current_span("preparer_expedition") as span:
        demo.pause(10, 20)
        transporteur, delai = choisir_transporteur(tracer, commande)
        span.set_attribute("expedition.transporteur", transporteur)
        span.set_attribute("expedition.delai_jours", delai)
        return transporteur


def main():
    tracer = telemetry.setup_tracing(SERVICE_NAME, "1.0.0")
    commande = {"id": "CMD-EX-0001", "type": "express", "produit": "REF-ECRAN-24", "quantite": 2}
    try:
        with tracer.start_as_current_span("commande_traitement_etendu") as parent:
            parent.set_attribute("commande.id", commande["id"])
            demo.reception_commande(tracer, commande)
            demo.verifier_stock(tracer, commande)
            montant = demo.calculer_total(tracer, commande)
            montant_final = appliquer_remise(tracer, commande, montant)
            demo.valider_commande(tracer, commande, montant_final)
            preparer_expedition(tracer, commande)
            parent.set_attribute("commande.statut", "validee")
        print("Commande %s : %.2f EUR apres remise" % (commande["id"], montant_final), file=sys.stderr)
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
