"""Aides d'instrumentation des spans (reprises de l'atelier 05, inchangees).

- attributs_surs / ajouter_attributs : types acceptes, cles normalisees, secrets masques ;
- jalon : evenement de span ; signaler_exception : politique d'erreurs ; span_metier : span + politique.
Erreur ATTENDUE (classe avec ``attendue = True``) : span sans ERROR, evenement ``erreur.attendue``.
Erreur INATTENDUE : evenement ``exception``, statut ERROR, attribut ``error.type``.
"""
from __future__ import annotations

import json
import re
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

LONGUEUR_MAX_VALEUR = 256
MAX_ELEMENTS_LISTE = 20
MASQUE = "[masque]"
MOTS_SENSIBLES = ("password", "motdepasse", "mot_de_passe", "token", "secret", "carte", "card",
                  "authorization", "cookie")


def normaliser_cle(cle):
    brut = re.sub(r"[^a-z0-9_.]+", "_", str(cle).strip().lower())
    brut = re.sub(r"\.{2,}", ".", brut).strip("._")
    if not brut:
        return "attr"
    return brut if brut[0].isalpha() else "attr_" + brut


def est_sensible(cle):
    minuscule = str(cle).lower()
    return any(mot in minuscule for mot in MOTS_SENSIBLES)


def normaliser_valeur(valeur):
    """Valeur acceptee par OpenTelemetry (str, bool, int, float, liste homogene) ou None si ignoree."""
    if valeur is None:
        return None
    if isinstance(valeur, (bool, int, float)):
        return valeur
    if isinstance(valeur, str):
        return valeur[:LONGUEUR_MAX_VALEUR]
    if isinstance(valeur, (list, tuple, set, frozenset)):
        elements = sorted(valeur, key=str) if isinstance(valeur, (set, frozenset)) else list(valeur)
        elements = [e for e in elements if e is not None][:MAX_ELEMENTS_LISTE]
        types = {type(e) for e in elements}
        if not elements:
            return []
        if types == {str}:
            return [e[:LONGUEUR_MAX_VALEUR] for e in elements]
        if types <= {int, float}:
            return [float(e) for e in elements] if types == {int, float} else elements
        if types == {bool}:
            return elements
        return [str(e)[:LONGUEUR_MAX_VALEUR] for e in elements]
    try:
        texte = json.dumps(valeur, default=str, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        texte = repr(valeur)
    return texte[:LONGUEUR_MAX_VALEUR]


def attributs_surs(attributs, prefixe=None):
    resultat = {}
    for cle, valeur in (attributs or {}).items():
        nom = normaliser_cle("%s.%s" % (prefixe, cle) if prefixe else cle)
        if est_sensible(nom):
            resultat[nom] = MASQUE
            continue
        valeur_sure = normaliser_valeur(valeur)
        if valeur_sure is not None:
            resultat[nom] = valeur_sure
    return resultat


def ajouter_attributs(span, attributs, prefixe=None):
    surs = attributs_surs(attributs, prefixe)
    for cle, valeur in surs.items():
        span.set_attribute(cle, valeur)
    return surs


def jalon(span, nom, attributs=None, horodatage_ns=None):
    span.add_event(nom, attributes=attributs_surs(attributs) or None, timestamp=horodatage_ns)


def est_attendue(exception):
    return bool(getattr(exception, "attendue", False))


def nom_qualifie(exception):
    classe = type(exception)
    if classe.__module__ in ("builtins", "__main__"):
        return classe.__qualname__
    return "%s.%s" % (classe.__module__, classe.__qualname__)


def signaler_exception(span, exception, attendue=None, attributs=None):
    """Applique la politique d'erreurs. Retourne True si le span est passe en ERROR."""
    attendue = est_attendue(exception) if attendue is None else bool(attendue)
    code = getattr(exception, "code", None)
    code = None if code is None else str(code)
    ajouter_attributs(span, {"app.erreur.type": type(exception).__name__, "app.erreur.attendue": attendue,
                             "app.erreur.code": code})
    if attendue:
        evenement = {"erreur.type": type(exception).__name__, "erreur.message": str(exception), "erreur.code": code}
        evenement.update(attributs or {})
        jalon(span, "erreur.attendue", evenement)
        return False
    ajouter_attributs(span, {"error.type": nom_qualifie(exception)})
    span.record_exception(exception, attributes=attributs_surs(attributs) or None)
    span.set_status(Status(StatusCode.ERROR, str(exception) or type(exception).__name__))
    return True


@contextmanager
def span_metier(tracer, nom, kind=SpanKind.INTERNAL, attributs=None, links=None):
    with tracer.start_as_current_span(nom, kind=kind, links=links,
                                      record_exception=False, set_status_on_exception=False) as span:
        if attributs:
            ajouter_attributs(span, attributs)
        try:
            yield span
        except Exception as exception:
            signaler_exception(span, exception)
            raise


def span_courant():
    return trace.get_current_span()
