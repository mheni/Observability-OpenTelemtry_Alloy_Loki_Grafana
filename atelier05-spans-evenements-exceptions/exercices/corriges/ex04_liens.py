"""Corrige de l'exercice 4 : un lot qui reference les spans de plusieurs commandes par des liens.

    python -m exercices.corriges.ex04_liens
"""
import sys

from opentelemetry.trace import Link, SpanKind

from app.instrumentation import ajouter_attributs
from labs.commun import lancer

SERVICE = "atelier05-ex04"


def expedier_lot(tracer, commandes):
    """Chaque commande a sa trace ; le lot d'expedition la reference par un lien porteur d'attributs."""
    contextes = []
    for commande in commandes:
        with tracer.start_as_current_span("ex04.commande", kind=SpanKind.SERVER) as span:
            ajouter_attributs(span, {"commande.id": commande})
            contextes.append((commande, span.get_span_context()))
    liens = [Link(contexte, attributes={"commande.id": commande}) for commande, contexte in contextes]
    with tracer.start_as_current_span("ex04.expedier_lot", kind=SpanKind.CONSUMER, links=liens) as lot:
        ajouter_attributs(lot, {"lot.taille": len(commandes)})
    return {"lot": len(commandes), "liens": len(liens)}


def executer(tracer):
    return expedier_lot(tracer, ["CMD-1", "CMD-2", "CMD-3", "CMD-4"])


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
