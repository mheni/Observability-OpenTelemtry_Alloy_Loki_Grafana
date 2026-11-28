"""Application REST Flask : erreurs attendues et inattendues traitees par la politique de l'atelier 05.

Routes : /, /health, /clients (GET, POST), /clients/<id>, /commandes (GET, POST), /commandes/<id>,
POST /commandes/<id>/payer (corps : {"carte": "4242424242424242", "simuler": "ok|refus|timeout"}).

Lancement (depuis la racine du projet, venv actif) :
    export OTEL_EXPORTER=console
    python -m app.flask_app
"""
from __future__ import annotations

import os
import signal
import sys
import time

from flask import Flask, jsonify, request
from opentelemetry import trace
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from werkzeug.exceptions import HTTPException

from app import metier, telemetry
from app.instrumentation import signaler_exception

SERVICE_NAME = "atelier05-flask"
SERVICE_VERSION = "1.0.0"
DEMARRAGE = time.time()


def reponse_erreur(statut, code, message, details=None):
    corps = {"erreur": {"code": code, "message": message, "details": details or {}}}
    return jsonify(corps), statut


def create_app():
    """Fabrique l'application : telemetrie d'abord, puis instrumentation Flask."""
    telemetry.setup_tracing(SERVICE_NAME, SERVICE_VERSION)
    app = Flask(__name__)
    app.json.sort_keys = False
    FlaskInstrumentor().instrument_app(app)

    @app.after_request
    def enrichir_span_http(reponse):
        span = trace.get_current_span()
        contexte = span.get_span_context()
        if contexte.is_valid:
            reponse.headers["X-Trace-Id"] = format(contexte.trace_id, "032x")
            route = request.url_rule.rule if request.url_rule is not None else "inconnue"
            span.set_attribute("app.http.route", route)
            span.set_attribute("app.http.status_code", reponse.status_code)
        return reponse

    @app.errorhandler(metier.ErreurMetier)
    def gerer_erreur_metier(erreur):
        signaler_exception(trace.get_current_span(), erreur)  # attendue : pas de statut ERROR
        return reponse_erreur(erreur.statut_http, erreur.code, erreur.message, erreur.details)

    @app.errorhandler(metier.PasserelleIndisponible)
    def gerer_passerelle(erreur):
        signaler_exception(trace.get_current_span(), erreur)  # inattendue : exception + statut ERROR
        return reponse_erreur(503, erreur.code, "Service de paiement indisponible")

    @app.errorhandler(HTTPException)
    def gerer_erreur_http(erreur):
        signaler_exception(trace.get_current_span(), erreur, attendue=True)
        return reponse_erreur(erreur.code or 500, erreur.name.lower().replace(" ", "_"), erreur.description)

    @app.errorhandler(Exception)
    def gerer_erreur_inattendue(erreur):
        signaler_exception(trace.get_current_span(), erreur, attendue=False)
        return reponse_erreur(500, "erreur_interne", "Erreur interne du service")

    def corps_json():
        donnees = request.get_json(silent=True)
        if donnees is None:
            raise metier.ErreurValidation("Corps JSON requis (en-tete Content-Type: application/json)")
        return donnees

    @app.get("/")
    def accueil():
        return jsonify({
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "endpoints": ["/health", "/clients", "/clients/<id>", "/commandes", "/commandes/<id>",
                          "POST /commandes/<id>/payer"],
        })

    @app.get("/health")
    def sante():
        return jsonify({"status": "ok", "service": SERVICE_NAME, "version": SERVICE_VERSION,
                        "uptime_s": round(time.time() - DEMARRAGE, 1)})

    @app.get("/clients")
    def liste_clients():
        clients = metier.lister_clients()
        return jsonify({"data": clients, "meta": {"total": len(clients)}})

    @app.get("/clients/<int:client_id>")
    def detail_client(client_id):
        trace.get_current_span().set_attribute("client.id", client_id)
        return jsonify({"data": metier.recuperer_client(client_id)})

    @app.post("/clients")
    def creation_client():
        client = metier.creer_client(corps_json())
        reponse = jsonify({"data": client})
        reponse.status_code = 201
        reponse.headers["Location"] = "/clients/%d" % client["id"]
        return reponse

    @app.get("/commandes")
    def liste_commandes():
        commandes = metier.lister_commandes()
        return jsonify({"data": commandes, "meta": {"total": len(commandes)}})

    @app.get("/commandes/<int:commande_id>")
    def detail_commande(commande_id):
        return jsonify({"data": metier.recuperer_commande(commande_id)})

    @app.post("/commandes")
    def creation_commande():
        commande = metier.creer_commande(corps_json())
        reponse = jsonify({"data": commande})
        reponse.status_code = 201
        reponse.headers["Location"] = "/commandes/%d" % commande["id"]
        return reponse

    @app.post("/commandes/<int:commande_id>/payer")
    def paiement_commande(commande_id):
        return jsonify({"data": metier.payer_commande(commande_id, corps_json())})

    return app


def main():
    hote = os.environ.get("HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("PORT", "5000"))
    except ValueError:
        print("PORT doit etre un entier", file=sys.stderr)
        return 1
    try:
        application = create_app()
    except telemetry.ConfigurationTelemetrieError as erreur:
        print("Configuration OpenTelemetry invalide : %s" % erreur, file=sys.stderr)
        return 1
    signal.signal(signal.SIGTERM, lambda numero, cadre: sys.exit(0))
    try:
        application.run(host=hote, port=port, debug=False, use_reloader=False, threaded=True)
    except OSError as erreur:
        print("Impossible de demarrer sur %s:%d : %s" % (hote, port, erreur), file=sys.stderr)
        print("Port occupe ? Voir : ss -ltnp | grep :%d   ou lancer avec PORT=5001" % port, file=sys.stderr)
        return 1
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
