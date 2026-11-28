"""Journalisation correlee aux traces : deux chemins pour retrouver les logs d'une trace.

Chemin A (``otlp``) : le LoggingHandler du SDK convertit chaque log en log OpenTelemetry, avec
``trace_id`` et ``span_id`` du span courant, puis l'envoie en OTLP (Alloy, puis Loki).
Chemin B (``fichier`` ou ``texte``) : un filtre copie le trace_id et le span_id dans l'enregistrement ;
le log est ecrit en JSON dans un fichier (collecte par Alloy) ou en texte lisible sur la sortie d'erreur.

Tous les loggers de l'application s'appellent ``atelier06.<module>`` : les handlers sont poses sur
le logger ``atelier06`` uniquement, jamais sur le logger racine (pas de boucle avec les journaux du SDK).
"""
from __future__ import annotations

import json
import logging
import os
import sys
from datetime import datetime, timezone

from opentelemetry import trace

from app.instrumentation import attributs_surs

RACINE = "atelier06"
SORTIES_VALIDES = ("otlp", "fichier", "texte", "aucune")
CHEMIN_FICHIER_PAR_DEFAUT = "logs/app.jsonl"
MARQUE = "_atelier06_handler"
RESERVES = set(logging.LogRecord("x", 0, "", 0, "", (), None).__dict__) | {"message", "asctime", "taskName"}


class ConfigurationJournalError(ValueError):
    """Configuration de journalisation invalide."""


def obtenir_logger(nom):
    """Logger de l'application : ``atelier06.<nom>``."""
    return logging.getLogger("%s.%s" % (RACINE, nom))


def journaliser(logger, niveau, message, champs=None, exc_info=None):
    """Emet un log avec des champs surs (cles normalisees, secrets masques, types acceptes)."""
    surs = {cle: valeur for cle, valeur in attributs_surs(champs).items() if cle not in RESERVES}
    logger.log(niveau, message, extra=surs, exc_info=exc_info, stacklevel=2)


def contexte_courant():
    """(trace_id, span_id) du span courant en hexadecimal ; chaines vides s'il n'y en a pas."""
    contexte = trace.get_current_span().get_span_context()
    if not contexte.is_valid:
        return "", ""
    return format(contexte.trace_id, "032x"), format(contexte.span_id, "016x")


class FiltreContexteTrace(logging.Filter):
    """Copie trace_id et span_id du span courant dans l'enregistrement (chemin B)."""

    def filter(self, record):
        record.trace_id, record.span_id = contexte_courant()
        return True


class FormatteurJSON(logging.Formatter):
    """Une ligne JSON par log : horodatage, niveau, logger, message, service, trace_id, span_id, champs."""

    def __init__(self, service="inconnu"):
        super().__init__()
        self.service = service

    def format(self, record):
        document = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(timespec="milliseconds"),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
            "service": self.service,
            "trace_id": getattr(record, "trace_id", ""),
            "span_id": getattr(record, "span_id", ""),
        }
        for cle, valeur in record.__dict__.items():
            if cle not in RESERVES and cle not in document and not cle.startswith("_"):
                document[cle] = valeur
        if record.exc_info:
            document["exception"] = self.formatException(record.exc_info)
        return json.dumps(document, ensure_ascii=False, default=str)


FORMAT_TEXTE = "%(asctime)s %(levelname)-7s [trace=%(trace_id)s span=%(span_id)s] %(name)s: %(message)s"


def lire_sorties():
    brut = os.environ.get("APP_LOGS", "otlp")
    sorties = [s.strip().lower() for s in brut.split(",") if s.strip()]
    inconnues = [s for s in sorties if s not in SORTIES_VALIDES]
    if inconnues or not sorties:
        raise ConfigurationJournalError("APP_LOGS=%r est invalide. Valeurs acceptees : %s." % (brut, ", ".join(SORTIES_VALIDES)))
    return [] if sorties == ["aucune"] else sorties


def lire_niveau():
    nom = os.environ.get("APP_LOG_NIVEAU", "INFO").strip().upper()
    niveau = logging.getLevelName(nom)
    if not isinstance(niveau, int):
        raise ConfigurationJournalError("APP_LOG_NIVEAU=%r est invalide (DEBUG, INFO, WARNING, ERROR)." % nom)
    return niveau


def retirer_handlers(logger=None):
    """Retire les handlers poses par ce module (idempotence)."""
    logger = logger or logging.getLogger(RACINE)
    for handler in list(logger.handlers):
        if getattr(handler, MARQUE, False):
            logger.removeHandler(handler)
            handler.close()


def poser_handler(handler, logger=None):
    setattr(handler, MARQUE, True)
    (logger or logging.getLogger(RACINE)).addHandler(handler)
    return handler


def configurer_journaux(service, sorties=None, niveau=None):
    """Pose les handlers demandes sur le logger ``atelier06``. Retourne la liste des sorties actives."""
    from app import otel_logs, telemetry
    sorties = lire_sorties() if sorties is None else list(sorties)
    niveau = lire_niveau() if niveau is None else niveau
    racine = logging.getLogger(RACINE)
    retirer_handlers(racine)
    racine.setLevel(niveau)
    racine.propagate = False
    actives = []
    if "otlp" in sorties:
        exporteur_nom = telemetry.lire_exporteur()
        endpoint = telemetry.lire_endpoint() if exporteur_nom == "otlp" else None
        try:
            exporteur = otel_logs.creer_exporteur(exporteur_nom, endpoint)
        except ImportError as erreur:
            raise ConfigurationJournalError("Exporteur de logs indisponible (%s)" % erreur) from erreur
        provider = otel_logs.creer_provider(telemetry.get_resource(), exporteur)
        poser_handler(otel_logs.creer_handler(provider, niveau), racine)
        actives.append("otlp:" + exporteur_nom)
    if "fichier" in sorties:
        chemin = os.environ.get("APP_LOG_FICHIER", CHEMIN_FICHIER_PAR_DEFAUT)
        os.makedirs(os.path.dirname(os.path.abspath(chemin)), exist_ok=True)
        handler = logging.FileHandler(chemin, encoding="utf-8")
        handler.addFilter(FiltreContexteTrace())
        handler.setFormatter(FormatteurJSON(service))
        poser_handler(handler, racine)
        actives.append("fichier:" + chemin)
    if "texte" in sorties:
        handler = logging.StreamHandler(sys.stderr)
        handler.addFilter(FiltreContexteTrace())
        handler.setFormatter(logging.Formatter(FORMAT_TEXTE))
        poser_handler(handler, racine)
        actives.append("texte:stderr")
    return actives
