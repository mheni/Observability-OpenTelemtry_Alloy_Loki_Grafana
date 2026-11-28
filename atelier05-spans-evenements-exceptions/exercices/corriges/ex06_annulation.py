"""Corrige de l'exercice 6 : annulation d'une commande (metier instrumente + route Flask).

    export OTEL_EXPORTER=console
    python -m exercices.corriges.ex06_annulation            # serveur Flask avec la nouvelle route
    curl -X POST http://127.0.0.1:5000/commandes/1002/annuler
"""
import os
import sys

from opentelemetry import trace

from app import metier
from app.instrumentation import ajouter_attributs, jalon, span_metier

tracer = trace.get_tracer("atelier05.exercice06")


def annuler_commande(commande_id):
    """annuler_commande > rechercher_commande ; erreurs attendues : 404 (absente), 409 (deja payee)."""
    with span_metier(tracer, "annuler_commande", attributs={"commande.id": commande_id}) as span:
        jalon(span, "annulation.demandee", {"commande.id": commande_id})
        commande = metier._rechercher_commande(commande_id)
        if commande["statut"] != "en_attente":
            raise metier.ConflitMetier("Seule une commande en attente peut etre annulee", {"statut": commande["statut"]})
        with metier.DEPOT.verrou:
            metier.DEPOT.commandes[commande_id]["statut"] = "annulee"
        ajouter_attributs(span, {"commande.statut": "annulee"})
        jalon(span, "annulation.effectuee", {"commande.id": commande_id})
        return {"commande_id": commande_id, "statut": "annulee"}


def create_app():
    from flask import jsonify

    from app import flask_app

    application = flask_app.create_app()

    @application.post("/commandes/<int:commande_id>/annuler")
    def route_annuler(commande_id):
        return jsonify({"data": annuler_commande(commande_id)})

    return application


def main():
    from app import telemetry

    application = create_app()
    try:
        application.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False, use_reloader=False)
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
