"""Corrige de l'exercice 5 : executer des taches en parallele en conservant le contexte de trace.

    python -m exercices.corriges.ex05_contexte
"""
import contextvars
import sys
from concurrent.futures import ThreadPoolExecutor

from labs.commun import lancer

SERVICE = "atelier05-ex05"


def executer_en_parallele(fonctions, max_workers=3):
    """Execute des fonctions dans un pool de threads, chacune dans une COPIE du contexte de l'appelant."""
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futurs = [pool.submit(contextvars.copy_context().run, fonction) for fonction in fonctions]
        return [futur.result() for futur in futurs]


def executer(tracer):
    def tache(numero):
        def interne():
            with tracer.start_as_current_span("ex05.tache_%d" % numero) as span:
                return None if span.parent is None else span.parent.span_id
        return interne

    with tracer.start_as_current_span("ex05.parent") as parent:
        parents = executer_en_parallele([tache(1), tache(2), tache(3)])
        attendu = parent.get_span_context().span_id
    return {"toutes_les_taches_ont_le_bon_parent": all(p == attendu for p in parents), "taches": len(parents)}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
