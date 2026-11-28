"""Isole les imports du signal « logs » du SDK OpenTelemetry Python.

Le signal logs du SDK Python est encore en developpement : les modules portent un prefixe ``_``
(``opentelemetry.sdk._logs``) et peuvent changer entre versions. Tout ce qui en depend est ici ;
si un import casse apres une mise a jour, c'est le seul fichier a adapter.
"""
from __future__ import annotations

import logging
import threading

from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, ConsoleLogExporter, SimpleLogRecordProcessor

_verrou = threading.RLock()
_provider = None


def creer_exporteur(nom, endpoint=None):
    """Exportateur de logs : ``console`` (JSON sur la sortie standard) ou ``otlp`` (gRPC)."""
    if nom == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
        return OTLPLogExporter(endpoint=endpoint, insecure=endpoint.startswith("http://"))
    return ConsoleLogExporter()


def creer_provider(resource, exporteur, simple=False):
    """Cree le LoggerProvider et l'installe comme provider global (une seule fois par processus)."""
    global _provider
    provider = LoggerProvider(resource=resource)
    processeur = SimpleLogRecordProcessor(exporteur) if simple else BatchLogRecordProcessor(exporteur)
    provider.add_log_record_processor(processeur)
    with _verrou:
        set_logger_provider(provider)
        _provider = provider
    return provider


def creer_handler(provider, niveau=logging.INFO):
    """Handler ``logging`` qui convertit chaque enregistrement en log OpenTelemetry (avec trace_id et span_id)."""
    return LoggingHandler(level=niveau, logger_provider=provider)


def flush(timeout_millis=5000):
    with _verrou:
        provider = _provider
    return bool(provider.force_flush(timeout_millis)) if provider is not None else False


def arreter():
    global _provider
    with _verrou:
        provider, _provider = _provider, None
    if provider is not None:
        provider.shutdown()


def exporteur_memoire():
    """Exportateur de logs en memoire pour les tests. Le nom de la classe depend de la version du SDK."""
    try:
        from opentelemetry.sdk._logs.export import InMemoryLogExporter as classe
    except ImportError:
        from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter as classe
    return classe()


def lire_enregistrements(exporteur):
    """Retourne les enregistrements termines, que le SDK expose un LogData (``.log_record``) ou l'enregistrement."""
    return [getattr(e, "log_record", e) for e in exporteur.get_finished_logs()]
