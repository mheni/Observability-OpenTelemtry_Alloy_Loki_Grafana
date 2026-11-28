"""Fournisseurs de traces et de logs en memoire, partages par les tests (un seul provider par processus).

- Traces : TracerProvider + SimpleSpanProcessor + InMemorySpanExporter.
- Logs : LoggerProvider + SimpleLogRecordProcessor + exportateur de logs en memoire (voir app/otel_logs.py :
  le nom de la classe depend de la version du SDK) ; un LoggingHandler est pose sur le logger ``atelier06``.
Les tests videntent les deux exportateurs avant chaque cas (``vider()``).
"""
import logging
import os

os.environ.setdefault("APP_LATENCE_FACTEUR", "0")

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import journal, otel_logs

EXPORTER = InMemorySpanExporter()
_PROVIDER = TracerProvider()
_PROVIDER.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(_PROVIDER)

LOG_EXPORTER = otel_logs.exporteur_memoire()
_LOGGER_PROVIDER = otel_logs.creer_provider(Resource.create({"service.name": "tests"}), LOG_EXPORTER, simple=True)
_RACINE = logging.getLogger(journal.RACINE)
_RACINE.setLevel(logging.INFO)
_RACINE.propagate = False
# Handler pose sans marque : configurer_journaux() et retirer_handlers() ne le retirent pas.
_RACINE.addHandler(otel_logs.creer_handler(_LOGGER_PROVIDER, logging.DEBUG))


def tracer(nom="tests"):
    return trace.get_tracer(nom)


def vider():
    EXPORTER.clear()
    LOG_EXPORTER.clear()


def spans():
    return list(EXPORTER.get_finished_spans())


def par_nom(nom):
    trouves = [s for s in spans() if s.name == nom]
    if len(trouves) != 1:
        raise AssertionError("%d span(s) nomme(s) %r : %s" % (len(trouves), nom, [s.name for s in spans()]))
    return trouves[0]


def evenements(span, nom=None):
    return [e for e in span.events if nom is None or e.name == nom]


def logs():
    return otel_logs.lire_enregistrements(LOG_EXPORTER)


def logs_de(message):
    return [e for e in logs() if e.body == message]


def trace_hex(enregistrement):
    identifiant = getattr(enregistrement, "trace_id", 0) or 0
    return format(identifiant, "032x") if identifiant else ""


def span_hex(enregistrement):
    identifiant = getattr(enregistrement, "span_id", 0) or 0
    return format(identifiant, "016x") if identifiant else ""
