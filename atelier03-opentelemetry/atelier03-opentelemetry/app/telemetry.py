"""Module central d'initialisation OpenTelemetry (traces) de l'atelier 03.

Ce module est la version amelioree du code de reference du formateur
(voir docs/reference/telemetry_formateur.py). Il reste compatible avec lui :
``setup_tracing(service_name, version="1.0.0")`` retourne un Tracer.

Variables d'environnement lues :
- OTEL_EXPORTER : ``console`` (defaut) ou ``otlp``. Toute autre valeur est refusee.
- OTEL_EXPORTER_OTLP_ENDPOINT : endpoint OTLP/gRPC (defaut http://127.0.0.1:4317).
- DEPLOYMENT_ENVIRONMENT : valeur de deployment.environment (defaut ``lab``).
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
_nom_service = None
_arrete = False
_atexit_enregistre = False


class ConfigurationTelemetrieError(ValueError):
    """Configuration OpenTelemetry invalide (variable d'environnement ou argument)."""


def _lire_exporteur():
    """Lit OTEL_EXPORTER et refuse explicitement une valeur inconnue."""
    brut = os.environ.get("OTEL_EXPORTER")
    if brut is None:
        return "console"
    valeur = brut.strip().lower()
    if valeur not in EXPORTEURS_VALIDES:
        raise ConfigurationTelemetrieError(
            "OTEL_EXPORTER=%r est invalide. Valeurs acceptees : %s."
            % (brut, ", ".join(EXPORTEURS_VALIDES))
        )
    return valeur


def _lire_endpoint():
    """Lit l'endpoint OTLP et indique si la connexion est non chiffree."""
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", ENDPOINT_OTLP_PAR_DEFAUT).strip()
    analyse = urlparse(endpoint)
    if analyse.scheme not in ("http", "https") or not analyse.hostname:
        raise ConfigurationTelemetrieError(
            "OTEL_EXPORTER_OTLP_ENDPOINT=%r est invalide. Exemple : %s"
            % (endpoint, ENDPOINT_OTLP_PAR_DEFAUT)
        )
    return endpoint, analyse.scheme == "http"


def _creer_exporteur(exporteur):
    """Retourne (exporteur de spans, description lisible)."""
    if exporteur == "otlp":
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        except ImportError as erreur:
            raise ConfigurationTelemetrieError(
                "Exporteur OTLP/gRPC indisponible : installer opentelemetry-exporter-otlp-proto-grpc "
                "dans le venv actif (%s)." % erreur
            ) from erreur
        endpoint, non_chiffre = _lire_endpoint()
        return OTLPSpanExporter(endpoint=endpoint, insecure=non_chiffre), "otlp/grpc -> " + endpoint
    return ConsoleSpanExporter(), "console"


def setup_tracing(service_name, version="1.0.0", environment=None):
    """Initialise une seule fois le TracerProvider et retourne un Tracer.

    Un second appel ne cree pas de nouveau provider : il retourne un tracer du
    provider deja installe, ce qui evite le message "Overriding of current
    TracerProvider is not allowed" et les doubles exports.
    """
    global _provider, _nom_service, _arrete, _atexit_enregistre
    if not isinstance(service_name, str) or not service_name.strip():
        raise ConfigurationTelemetrieError("service_name doit etre une chaine non vide")
    service_name = service_name.strip()

    with _verrou:
        if _provider is not None:
            if service_name != _nom_service:
                LOGGER.warning(
                    "TracerProvider deja initialise pour %r ; le Resource n'est pas modifie pour %r",
                    _nom_service, service_name,
                )
            return trace.get_tracer(service_name, version)

        exporteur_choisi = _lire_exporteur()
        exporteur, description = _creer_exporteur(exporteur_choisi)
        environnement = (environment or os.environ.get("DEPLOYMENT_ENVIRONMENT") or "lab").strip()

        resource = Resource.create({
            "service.name": service_name,
            "service.version": version,
            "deployment.environment": environnement,
            "deployment.environment.name": environnement,
        })
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(exporteur))
        trace.set_tracer_provider(provider)
        if trace.get_tracer_provider() is not provider:
            LOGGER.warning("Un autre TracerProvider etait deja installe ; verifier l'ordre d'initialisation")

        _provider = provider
        _nom_service = service_name
        _arrete = False
        if not _atexit_enregistre:
            atexit.register(shutdown)
            _atexit_enregistre = True
        LOGGER.info("OpenTelemetry initialise : service=%s exporteur=%s", service_name, description)
        return trace.get_tracer(service_name, version)


def get_tracer(nom):
    """Retourne un tracer nomme pour un module (apres setup_tracing)."""
    return trace.get_tracer(nom)


def est_initialise():
    """Indique si le TracerProvider de l'atelier est actif."""
    with _verrou:
        return _provider is not None and not _arrete


def flush(timeout_millis=5000):
    """Force l'export des spans en attente. Retourne True si l'export a abouti a temps."""
    with _verrou:
        provider = _provider if not _arrete else None
    if provider is None:
        return False
    return bool(provider.force_flush(timeout_millis))


def shutdown():
    """Arrete proprement le SDK : exporte les spans restants puis libere l'exporteur.

    Idempotent : peut etre appele plusieurs fois, et l'est automatiquement a la
    fin du processus par atexit.
    """
    global _arrete
    with _verrou:
        if _provider is None or _arrete:
            return
        _arrete = True
        provider = _provider
    provider.shutdown()
