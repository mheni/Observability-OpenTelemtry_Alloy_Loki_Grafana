"""Corrige de l'exercice 6 : diagnostiquer un incident en partant d'une trace en erreur, puis de ses logs.

    python -m exercices.corriges.ex06_diagnostic

Le script rejoue une panne de la passerelle de paiement dans le processus, avec des exportateurs en memoire.
"""
import logging
import os
import sys

from opentelemetry.trace import StatusCode

from exercices.corriges.ex03_logs_d_une_trace import trace_id_hex


def diagnostiquer(spans, enregistrements):
    """Pour chaque trace contenant un span en ERROR : cause (span le plus profond en erreur) et logs de la trace."""
    par_trace = {}
    for span in spans:
        if span.status.status_code == StatusCode.ERROR:
            par_trace.setdefault(format(span.context.trace_id, "032x"), []).append(span)
    rapports = []
    for identifiant, en_erreur in par_trace.items():
        parents = {s.parent.span_id for s in en_erreur if s.parent is not None}
        causes = [s for s in en_erreur if s.context.span_id not in parents]
        cause = causes[0]
        logs = sorted((e for e in enregistrements if trace_id_hex(e) == identifiant), key=lambda e: e.timestamp or 0)
        rapports.append({
            "trace_id": identifiant,
            "cause": cause.name,
            "type_erreur": cause.attributes.get("error.type"),
            "tentatives": cause.attributes.get("paiement.tentatives"),
            "logs": [(e.severity_text, e.body) for e in logs],
        })
    return rapports


def demo():
    os.environ.setdefault("APP_LATENCE_FACTEUR", "0")
    from opentelemetry import trace
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    from app import journal, metier, otel_logs

    spans = InMemorySpanExporter()
    fournisseur = TracerProvider()
    fournisseur.add_span_processor(SimpleSpanProcessor(spans))
    trace.set_tracer_provider(fournisseur)
    logs = otel_logs.exporteur_memoire()
    provider = otel_logs.creer_provider(Resource.create({"service.name": "demo"}), logs, simple=True)
    journal.poser_handler(otel_logs.creer_handler(provider, logging.INFO))
    logging.getLogger(journal.RACINE).setLevel(logging.INFO)
    try:
        metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "timeout"})
    except metier.PasserelleIndisponible:
        pass
    for rapport in diagnostiquer(list(spans.get_finished_spans()), otel_logs.lire_enregistrements(logs)):
        print("Trace", rapport["trace_id"], "- cause :", rapport["cause"], "-", rapport["type_erreur"], "- tentatives :", rapport["tentatives"])
        for niveau, message in rapport["logs"]:
            print("   %-8s %s" % (niveau, message))
    return 0


if __name__ == "__main__":
    sys.exit(demo())
