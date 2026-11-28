"""Laboratoire 1 : anatomie d'un span, span courant, start_span, use_span, nom, statut.

    export OTEL_EXPORTER=console
    python -m labs.lab01_anatomie
"""
import sys

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

from labs.commun import lancer

SERVICE = "atelier05-lab01"


def executer(tracer):
    bilan = {}
    with tracer.start_as_current_span("lab01.parent", kind=SpanKind.SERVER, attributes={"lab.numero": 1}) as parent:
        bilan["span_enregistre"] = parent.is_recording()
        bilan["parent_est_courant"] = trace.get_current_span() is parent

        with tracer.start_as_current_span("lab01.enfant_courant") as enfant:
            bilan["enfant_est_courant"] = trace.get_current_span() is enfant
            bilan["enfant_a_pour_parent_le_parent"] = enfant.parent.span_id == parent.get_span_context().span_id
        bilan["parent_redevient_courant"] = trace.get_current_span() is parent

        # start_span cree un span enfant du span courant, mais ne le rend PAS courant : il faut le terminer a la main.
        manuel = tracer.start_span("lab01.start_span_manuel")
        bilan["start_span_ne_change_pas_le_span_courant"] = trace.get_current_span() is parent
        manuel.end()

        # use_span rend courant un span deja cree (utile quand la creation et l'utilisation sont separees).
        autre = tracer.start_span("lab01.use_span")
        with trace.use_span(autre, end_on_exit=True):
            bilan["use_span_rend_courant"] = trace.get_current_span() is autre

        # Le nom peut changer tant que le span n'est pas termine (ex. route connue seulement apres le routage).
        parent.update_name("lab01.parent_renomme")
        # OK est reserve a une validation explicite ; par defaut un span sans erreur reste UNSET.
        parent.set_status(Status(StatusCode.OK))

        contexte = parent.get_span_context()
        bilan["trace_id"] = format(contexte.trace_id, "032x")
        bilan["span_id"] = format(contexte.span_id, "016x")
    bilan["apres_la_sortie"] = trace.get_current_span().get_span_context().is_valid
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
