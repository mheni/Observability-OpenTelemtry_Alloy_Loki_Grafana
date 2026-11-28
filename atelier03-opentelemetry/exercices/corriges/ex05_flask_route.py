"""Corrige de l'exercice 5 : nouvelle route Flask avec spans metier.

    export OTEL_EXPORTER=console
    python -m exercices.corriges.ex05_flask_route
    curl http://127.0.0.1:5000/clients/42/commandes
"""
from __future__ import annotations

import os
import sys

from flask import jsonify
from opentelemetry import trace

from app import flask_app, metier, telemetry

tracer = trace.get_tracer("atelier03.exercice05")


def commandes_du_client(client_id):
    """Hierarchie : commandes_du_client > recuperer_client (existant), filtrer_commandes, totaliser."""
    with tracer.start_as_current_span("commandes_du_client") as span:
        span.set_attribute("client.id", client_id)
        metier.recuperer_client(client_id)
        with tracer.start_as_current_span("filtrer_commandes") as filtre:
            metier._simuler_traitement(10, 30)
            with metier.DEPOT.verrou:
                commandes = [dict(c) for c in metier.DEPOT.commandes.values() if c["client_id"] == client_id]
            filtre.set_attribute("app.resultat.nombre", len(commandes))
        with tracer.start_as_current_span("totaliser") as totalisation:
            total = round(sum(c["montant"] for c in commandes), 2)
            totalisation.set_attribute("commande.montant_ht_total", total)
        span.set_attribute("app.resultat.nombre", len(commandes))
        return {"client_id": client_id, "commandes": commandes, "total_ht": total}


def create_app():
    application = flask_app.create_app()

    @application.get("/clients/<int:client_id>/commandes")
    def route_commandes_du_client(client_id):
        return jsonify({"data": commandes_du_client(client_id)})

    return application


def main():
    application = create_app()
    try:
        application.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False, use_reloader=False)
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
