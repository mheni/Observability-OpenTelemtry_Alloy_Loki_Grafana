"""Fournisseur de traces en memoire pour les tests : un seul TracerProvider par processus.

OpenTelemetry n'autorise qu'un provider global ; ce module l'installe a l'import. Les tests lisent les
spans termines dans EXPORTER et le videntent avant chaque cas (``vider()``).
"""
import os

os.environ.setdefault("APP_LATENCE_FACTEUR", "0")

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

EXPORTER = InMemorySpanExporter()
_PROVIDER = TracerProvider()
_PROVIDER.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(_PROVIDER)


def tracer(nom="tests"):
    return trace.get_tracer(nom)


def vider():
    EXPORTER.clear()


def spans():
    return list(EXPORTER.get_finished_spans())


def par_nom(nom):
    trouves = [s for s in spans() if s.name == nom]
    if len(trouves) != 1:
        raise AssertionError("%d span(s) nomme(s) %r : %s" % (len(trouves), nom, [s.name for s in spans()]))
    return trouves[0]


def evenements(span, nom=None):
    return [e for e in span.events if nom is None or e.name == nom]
