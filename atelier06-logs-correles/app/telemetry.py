"""Initialisation OpenTelemetry : traces (setup_tracing) et logs (setup_logging).

Variables d'environnement :
- OTEL_EXPORTER : ``console`` (defaut) ou ``otlp`` ; commun aux traces et aux logs OTLP.
- OTEL_EXPORTER_OTLP_ENDPOINT : endpoint OTLP/gRPC (defaut http://127.0.0.1:4317).
- DEPLOYMENT_ENVIRONMENT : valeur de deployment.environment (defaut ``lab``).
- APP_LOGS : sorties de logs, separees par des virgules : ``otlp`` (defaut), ``fichier``, ``texte``, ``aucune``.
- APP_LOG_FICHIER : chemin du fichier JSON (defaut logs/app.jsonl) ; APP_LOG_NIVEAU : INFO par defaut.
"""
from __future__ import annotations

import atexit
import logging
import os
import threading
from urllib.parse import urlparse

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

LOGGER = logging.getLogger(__name__)
EXPORTEURS_VALIDES = ("console", "otlp")
ENDPOINT_OTLP_PAR_DEFAUT = "http://127.0.0.1:4317"

_verrou = threading.RLock()
_provider = None
_resource = None
_nom_service = None
_arrete = False
_atexit_enregistre = False


class ConfigurationTelemetrieError(ValueError):
    """Configuration OpenTelemetry invalide."""


def lire_exporteur():
    brut = os.environ.get("OTEL_EXPORTER")
    if brut is None:
        return "console"
    valeur = brut.strip().lower()
    if valeur not in EXPORTEURS_VALIDES:
        raise ConfigurationTelemetrieError("OTEL_EXPORTER=%r est invalide. Valeurs acceptees : %s." % (brut, ", ".join(EXPORTEURS_VALIDES)))
    return valeur


def lire_endpoint():
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", ENDPOINT_OTLP_PAR_DEFAUT).strip()
    analyse = urlparse(endpoint)
    if analyse.scheme not in ("http", "https") or not analyse.hostname:
        raise ConfigurationTelemetrieError("OTEL_EXPORTER_OTLP_ENDPOINT=%r est invalide. Exemple : %s" % (endpoint, ENDPOINT_OTLP_PAR_DEFAUT))
    return endpoint


def _creer_exporteur_spans(exporteur):
    if exporteur == "otlp":
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        except ImportError as erreur:
            raise ConfigurationTelemetrieError("Exporteur OTLP/gRPC indisponible : installer opentelemetry-exporter-otlp-proto-grpc (%s)." % erreur) from erreur
        endpoint = lire_endpoint()
        return OTLPSpanExporter(endpoint=endpoint, insecure=endpoint.startswith("http://")), "otlp/grpc -> " + endpoint
    return ConsoleSpanExporter(), "console"


def get_resource():
    """Resource commune aux traces et aux logs (None avant setup_tracing)."""
    return _resource


def setup_tracing(service_name, version="1.0.0", environment=None):
    """Initialise une seule fois le TracerProvider et retourne un Tracer."""
    global _provider, _resource, _nom_service, _arrete, _atexit_enregistre
    if not isinstance(service_name, str) or not service_name.strip():
        raise ConfigurationTelemetrieError("service_name doit etre une chaine non vide")
    service_name = service_name.strip()
    with _verrou:
        if _provider is not None:
            if service_name != _nom_service:
                LOGGER.warning("TracerProvider deja initialise pour %r ; Resource inchange pour %r", _nom_service, service_name)
            return trace.get_tracer(service_name, version)
        exporteur, description = _creer_exporteur_spans(lire_exporteur())
        environnement = (environment or os.environ.get("DEPLOYMENT_ENVIRONMENT") or "lab").strip()
        resource = Resource.create({"service.name": service_name, "service.version": version,
                                    "deployment.environment": environnement,
                                    "deployment.environment.name": environnement})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(exporteur))
        trace.set_tracer_provider(provider)
        _provider, _resource, _nom_service, _arrete = provider, resource, service_name, False
        if not _atexit_enregistre:
            atexit.register(shutdown)
            _atexit_enregistre = True
        LOGGER.info("Traces initialisees : service=%s exporteur=%s", service_name, description)
        return trace.get_tracer(service_name, version)


def setup_logging(service_name=None):
    """Configure les sorties de logs (APP_LOGS). A appeler apres setup_tracing. Retourne la description."""
    from app import journal
    return journal.configurer_journaux(service_name or _nom_service)


def get_tracer(nom):
    return trace.get_tracer(nom)


def est_initialise():
    with _verrou:
        return _provider is not None and not _arrete


def flush(timeout_millis=5000):
    """Exporte les spans et les logs en attente. Retourne True si les deux ont abouti."""
    with _verrou:
        provider = _provider if not _arrete else None
    resultat = bool(provider.force_flush(timeout_millis)) if provider is not None else False
    try:
        from app import otel_logs
        otel_logs.flush(timeout_millis)
    except ImportError:
        pass
    return resultat


def shutdown():
    """Arrete proprement traces et logs. Idempotent."""
    global _arrete
    try:
        from app import otel_logs
        otel_logs.arreter()
    except ImportError:
        pass
    with _verrou:
        if _provider is None or _arrete:
            return
        _arrete = True
        provider = _provider
    provider.shutdown()
