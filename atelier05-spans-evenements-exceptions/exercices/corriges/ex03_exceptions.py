"""Corrige de l'exercice 3 : qualifier deux erreurs et gerer une nouvelle tentative.

    python -m exercices.corriges.ex03_exceptions
"""
import sys

from app.instrumentation import jalon, span_metier
from labs.commun import lancer

SERVICE = "atelier05-ex03"


class RemboursementImpossible(Exception):
    """Erreur metier ATTENDUE : la commande n'est pas remboursable."""

    attendue = True
    code = "remboursement_impossible"


class ServiceComptableIndisponible(Exception):
    """Panne INATTENDUE du service comptable."""

    code = "comptabilite_indisponible"


def comptabiliser(tracer, mode, tentatives=2):
    with span_metier(tracer, "ex03.comptabiliser", attributs={"comptabilite.mode_simule": mode}) as span:
        for tentative in range(1, tentatives + 1):
            jalon(span, "comptabilite.tentative", {"comptabilite.tentative": tentative})
            if mode == "refus":
                raise RemboursementImpossible("commande deja remboursee")
            if mode == "panne":
                if tentative < tentatives:
                    jalon(span, "comptabilite.nouvelle_tentative", {"raison": "delai_depasse"})
                    continue
                raise ServiceComptableIndisponible("service comptable injoignable apres %d tentatives" % tentatives)
            return "ok"


def executer(tracer):
    bilan = {}
    for mode in ("ok", "refus", "panne"):
        try:
            bilan[mode] = comptabiliser(tracer, mode)
        except Exception as erreur:
            bilan[mode] = "%s (attendue=%s)" % (type(erreur).__name__, getattr(erreur, "attendue", False))
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
