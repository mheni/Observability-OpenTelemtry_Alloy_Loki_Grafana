"""Programme autonome : traitement d'une commande client avec spans manuels.

Lancement (depuis la racine du projet, venv actif) :
    export OTEL_EXPORTER=console
    python -m app.demo
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time

from opentelemetry.trace import SpanKind

from app import telemetry

SERVICE_NAME = "atelier03-demo"
SERVICE_VERSION = "1.0.0"
DEVISE = "EUR"
TVA = 0.20
SUPPLEMENT_EXPRESS = 15.0

CATALOGUE = {
    "REF-CLAVIER-01": {"stock": 40, "prix": 89.9},
    "REF-ECRAN-24": {"stock": 12, "prix": 160.0},
    "REF-SOURIS-02": {"stock": 3, "prix": 16.5},
}


class ErreurTraitement(Exception):
    """Erreur metier du traitement de commande (stock, validation)."""


def pause(minimum_ms, maximum_ms):
    """Simule un traitement : la duree devient visible dans les spans."""
    time.sleep(random.uniform(minimum_ms, maximum_ms) / 1000.0)


def reception_commande(tracer, commande):
    with tracer.start_as_current_span("reception_commande") as span:
        span.set_attribute("commande.id", commande["id"])
        span.set_attribute("commande.type", commande["type"])
        span.set_attribute("commande.statut", "recue")
        pause(20, 60)
        span.add_event("commande.recue", {"commande.quantite": commande["quantite"]})


def verifier_stock(tracer, commande):
    with tracer.start_as_current_span("verifier_stock") as span:
        span.set_attribute("produit.reference", commande["produit"])
        span.set_attribute("commande.quantite", commande["quantite"])
        pause(40, 120)
        produit = CATALOGUE.get(commande["produit"])
        if produit is None:
            raise ErreurTraitement("Produit inconnu : " + commande["produit"])
        span.set_attribute("produit.stock_disponible", produit["stock"])
        if commande["quantite"] > produit["stock"]:
            span.set_attribute("commande.statut", "stock_insuffisant")
            raise ErreurTraitement(
                "Stock insuffisant pour %s : %d demande(s), %d disponible(s)"
                % (commande["produit"], commande["quantite"], produit["stock"])
            )
        span.set_attribute("commande.statut", "stock_verifie")


def calculer_total(tracer, commande):
    with tracer.start_as_current_span("calculer_total") as span:
        span.set_attribute("commande.devise", DEVISE)
        pause(15, 50)
        produit = CATALOGUE[commande["produit"]]
        total = produit["prix"] * commande["quantite"] * (1 + TVA)
        if commande["type"] == "express":
            total += SUPPLEMENT_EXPRESS
        total = round(total, 2)
        span.set_attribute("commande.montant", total)
        span.set_attribute("commande.statut", "calculee")
        return total


def valider_commande(tracer, commande, montant):
    with tracer.start_as_current_span("valider_commande") as span:
        span.set_attribute("commande.id", commande["id"])
        span.set_attribute("commande.montant", montant)
        pause(30, 90)
        span.set_attribute("commande.statut", "validee")


def traiter_commande(tracer, commande):
    """Span parent commande_traitement et quatre spans enfants."""
    with tracer.start_as_current_span("commande_traitement", kind=SpanKind.INTERNAL) as parent:
        parent.set_attribute("commande.id", commande["id"])
        parent.set_attribute("commande.type", commande["type"])
        parent.set_attribute("commande.devise", DEVISE)
        parent.set_attribute("produit.reference", commande["produit"])
        parent.set_attribute("commande.statut", "en_cours")
        trace_id = format(parent.get_span_context().trace_id, "032x")
        try:
            reception_commande(tracer, commande)
            verifier_stock(tracer, commande)
            montant = calculer_total(tracer, commande)
            parent.set_attribute("commande.montant", montant)
            valider_commande(tracer, commande, montant)
        except ErreurTraitement:
            parent.set_attribute("commande.statut", "refusee")
            raise
        parent.set_attribute("commande.statut", "validee")
        return {"commande": commande["id"], "montant": montant, "devise": DEVISE, "statut": "validee", "trace_id": trace_id}


def construire_arguments(argv=None):
    parser = argparse.ArgumentParser(description="Traitement de commande instrumente avec OpenTelemetry")
    parser.add_argument("--id", default="CMD-2026-0001", help="identifiant de commande")
    parser.add_argument("--type", choices=["standard", "express"], default="standard")
    parser.add_argument("--produit", default="REF-ECRAN-24", choices=sorted(CATALOGUE))
    parser.add_argument("--quantite", type=int, default=2)
    parser.add_argument("--graine", type=int, default=None, help="graine aleatoire pour des durees reproductibles")
    parser.add_argument("--echec-stock", action="store_true", help="demande une quantite superieure au stock")
    parser.add_argument("--repetitions", type=int, default=1, help="nombre de commandes traitees")
    parser.add_argument("--sans-arret-propre", action="store_true",
                        help="experience : termine le processus sans flush ni shutdown (os._exit)")
    arguments = parser.parse_args(argv)
    if arguments.quantite < 1 or arguments.repetitions < 1:
        parser.error("--quantite et --repetitions doivent etre superieurs a zero")
    return arguments


def main(argv=None):
    arguments = construire_arguments(argv)
    if arguments.graine is not None:
        random.seed(arguments.graine)
    try:
        tracer = telemetry.setup_tracing(SERVICE_NAME, SERVICE_VERSION)
    except telemetry.ConfigurationTelemetrieError as erreur:
        print("Configuration OpenTelemetry invalide : %s" % erreur, file=sys.stderr)
        return 1
    code_retour = 0
    try:
        for numero in range(arguments.repetitions):
            quantite = CATALOGUE[arguments.produit]["stock"] + 5 if arguments.echec_stock else arguments.quantite
            identifiant = arguments.id if arguments.repetitions == 1 else "%s-%d" % (arguments.id, numero + 1)
            commande = {"id": identifiant, "type": arguments.type, "produit": arguments.produit, "quantite": quantite}
            try:
                resultat = traiter_commande(tracer, commande)
                print("Commande %(commande)s validee : %(montant).2f %(devise)s (trace_id=%(trace_id)s)" % resultat,
                      file=sys.stderr)
            except ErreurTraitement as erreur:
                print("Commande %s refusee : %s" % (identifiant, erreur), file=sys.stderr)
                code_retour = 2
    finally:
        if not arguments.sans_arret_propre:
            # Un programme court se termine avant l'envoi du lot : forcer l'export puis arreter le SDK.
            telemetry.flush()
            telemetry.shutdown()
    if arguments.sans_arret_propre:
        sys.stderr.flush()
        os._exit(code_retour)  # contourne atexit : les spans encore en file sont perdus
    return code_retour


if __name__ == "__main__":
    raise SystemExit(main())
