"""Aides d'instrumentation de reference de l'atelier 05.

Ce module range, au meme endroit, les regles qui rendent les spans fiables et comparables :

- ``attributs_surs`` / ``ajouter_attributs`` : types acceptes, cles normalisees, valeurs tronquees,
  donnees sensibles masquees ;
- ``jalon`` : evenement date et documente sur un span ;
- ``signaler_exception`` : politique d'erreurs unique (erreur attendue ou inattendue) ;
- ``span_metier`` : gestionnaire de contexte qui cree le span et applique cette politique.

Politique d'erreurs (voir le chapitre 5 du support) :

- erreur INATTENDUE (panne, bug, delai depasse) : evenement ``exception`` (type, message, pile), statut du
  span ``ERROR``, attribut standard ``error.type`` ;
- erreur ATTENDUE (validation, ressource absente, conflit, refus metier) : le span n'est PAS en erreur ; un
  evenement ``erreur.attendue`` et des attributs ``app.erreur.*`` portent l'information.
  Une exception est attendue si sa classe porte l'attribut ``attendue = True``.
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
CLE_VALIDE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")


def normaliser_cle(cle):
    """Transforme une cle en nom d'attribut conforme : minuscules, points et soulignes."""
    brut = re.sub(r"[^a-z0-9_.]+", "_", str(cle).strip().lower())
    brut = re.sub(r"\.{2,}", ".", brut).strip("._")
    if not brut:
        return "attr"
    if not brut[0].isalpha():
        brut = "attr_" + brut
    return brut


def est_sensible(cle):
    """Vrai si le nom de l'attribut evoque une donnee a ne jamais exporter."""
    minuscule = str(cle).lower()
    return any(mot in minuscule for mot in MOTS_SENSIBLES)


def normaliser_valeur(valeur):
    """Retourne une valeur acceptee par OpenTelemetry, ou None si elle doit etre ignoree.

    Types acceptes : str, bool, int, float, ou liste homogene de ces types. Tout autre objet (dict,
    instance...) est converti en texte JSON tronque. None est ignore.
    """
    if valeur is None:
        return None
    if isinstance(valeur, (bool, int, float)):
        return valeur
    if isinstance(valeur, str):
        return valeur[:LONGUEUR_MAX_VALEUR]
    if isinstance(valeur, (list, tuple, set, frozenset)):
        elements = list(valeur)
        if isinstance(valeur, (set, frozenset)):
            elements = sorted(elements, key=str)
        elements = [e for e in elements if e is not None][:MAX_ELEMENTS_LISTE]
        types = {type(e) for e in elements}
        if not elements:
            return []
        if types == {str}:
            return [e[:LONGUEUR_MAX_VALEUR] for e in elements]
        if types <= {int, float} and types:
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
    """Retourne un dictionnaire d'attributs pret a etre envoye, sans rien modifier sur un span."""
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
    """Ajoute des attributs surs a un span. Retourne ce qui a ete ajoute."""
    surs = attributs_surs(attributs, prefixe)
    for cle, valeur in surs.items():
        span.set_attribute(cle, valeur)
    return surs


def jalon(span, nom, attributs=None, horodatage_ns=None):
    """Ajoute un evenement (jalon) date au span, avec des attributs surs."""
    surs = attributs_surs(attributs)
    span.add_event(nom, attributes=surs or None, timestamp=horodatage_ns)


def est_attendue(exception):
    """Une exception est attendue si sa classe declare ``attendue = True``."""
    return bool(getattr(exception, "attendue", False))


def nom_qualifie(exception):
    """Nom complet de la classe (valeur de l'attribut standard error.type)."""
    classe = type(exception)
    if classe.__module__ in ("builtins", "__main__"):
        return classe.__qualname__
    return "%s.%s" % (classe.__module__, classe.__qualname__)


def signaler_exception(span, exception, attendue=None, attributs=None):
    """Applique la politique d'erreurs du projet. Retourne True si le span est passe en ERROR."""
    attendue = est_attendue(exception) if attendue is None else bool(attendue)
    code = getattr(exception, "code", None)
    code = None if code is None else str(code)
    ajouter_attributs(span, {"app.erreur.type": type(exception).__name__,
                             "app.erreur.attendue": attendue,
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
    """Cree un span courant et applique la politique d'erreurs du projet.

    L'enregistrement automatique des exceptions du SDK est desactive : c'est ``signaler_exception`` qui
    decide, selon que l'erreur est attendue ou non. L'exception est toujours relancee.
    """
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
    """Retourne le span courant (non enregistrant s'il n'y en a pas)."""
    return trace.get_current_span()
