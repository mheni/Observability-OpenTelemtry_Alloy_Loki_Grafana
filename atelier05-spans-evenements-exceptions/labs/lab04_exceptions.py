"""Laboratoire 4 : exceptions, enregistrement automatique et manuel, statut ERROR, statut OK final.

    export OTEL_EXPORTER=console
    python -m labs.lab04_exceptions
"""
import sys

from opentelemetry.trace import Status, StatusCode

from labs.commun import lancer

SERVICE = "atelier05-lab04"


def _echouer():
    raise ValueError("montant negatif")


def executer(tracer):
    bilan = {}

    # A. Comportement par defaut : l'exception qui sort du bloc est enregistree et le span passe en ERROR.
    try:
        with tracer.start_as_current_span("lab04.a_automatique"):
            _echouer()
    except ValueError:
        pass

    # B. Enregistrement automatique desactive : le span n'enregistre rien, meme si l'exception traverse.
    try:
        with tracer.start_as_current_span("lab04.b_sans_enregistrement", record_exception=False, set_status_on_exception=False):
            _echouer()
    except ValueError:
        pass

    # C. Enregistrement manuel complet : evenement exception + statut ERROR + attributs supplementaires.
    with tracer.start_as_current_span("lab04.c_manuel") as span:
        try:
            _echouer()
        except ValueError as erreur:
            span.record_exception(erreur, attributes={"commande.id": "CMD-1"}, escaped=False)
            span.set_status(Status(StatusCode.ERROR, str(erreur)))
            span.set_attribute("error.type", "ValueError")

    # D. Exception geree sans consequence : pas d'evenement exception, pas de statut ERROR.
    with tracer.start_as_current_span("lab04.d_geree") as span:
        try:
            _echouer()
        except ValueError:
            span.set_attribute("app.valeur_de_repli", True)

    # E. Le statut OK est final : un ERROR pose ensuite est ignore.
    with tracer.start_as_current_span("lab04.e_ok_final") as span:
        span.set_status(Status(StatusCode.OK))
        span.set_status(Status(StatusCode.ERROR, "ignore"))

    bilan["a"] = "evenement exception + ERROR (automatique)"
    bilan["b"] = "rien d'enregistre"
    bilan["c"] = "evenement exception avec attributs + ERROR + error.type"
    bilan["d"] = "ni evenement ni ERROR : l'erreur est geree"
    bilan["e"] = "statut OK conserve"
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
