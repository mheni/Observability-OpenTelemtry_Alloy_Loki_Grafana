"""Laboratoire 6 : liens entre spans (Link) pour un traitement par lot.

    export OTEL_EXPORTER=console
    python -m labs.lab06_liens
"""
import sys

from opentelemetry.trace import Link, SpanKind

from labs.commun import lancer

SERVICE = "atelier05-lab06"


def executer(tracer):
    # Trois requetes independantes, chacune dans sa propre trace.
    contextes = []
    for index in range(3):
        with tracer.start_as_current_span("lab06.requete", kind=SpanKind.SERVER, attributes={"requete.index": index}) as span:
            contextes.append(span.get_span_context())

    # Un traitement par lot les regroupe plus tard : il demarre SA trace et la relie aux trois requetes par des liens.
    # Un lien n'est pas une relation parent-enfant : le lot n'est pas « dans » les requetes.
    liens = [Link(contexte, attributes={"requete.index": index}) for index, contexte in enumerate(contextes)]
    with tracer.start_as_current_span("lab06.lot", kind=SpanKind.CONSUMER, links=liens, attributes={"lot.taille": 3}) as lot:
        lot_contexte = lot.get_span_context()
    return {
        "traces_des_requetes": [format(c.trace_id, "032x") for c in contextes],
        "trace_du_lot": format(lot_contexte.trace_id, "032x"),
        "liens": len(liens),
    }


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
