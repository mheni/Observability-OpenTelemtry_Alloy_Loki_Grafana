"""Laboratoire 7 : le contexte ne traverse pas un thread tout seul.

    export OTEL_EXPORTER=console
    python -m labs.lab07_contexte
"""
import contextvars
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from opentelemetry import context

from labs.commun import lancer

SERVICE = "atelier05-lab07"


def travail(tracer, nom):
    """Cree un span et retourne l'identifiant de son parent (None si c'est une racine)."""
    with tracer.start_as_current_span(nom) as span:
        return None if span.parent is None else span.parent.span_id


def executer(tracer):
    bilan = {}
    with tracer.start_as_current_span("lab07.parent") as parent:
        id_parent = parent.get_span_context().span_id
        resultats = {}

        # A. Thread naif : le contexte courant n'est pas copie, le span devient une RACINE (nouvelle trace).
        def cible_naive():
            resultats["naif"] = travail(tracer, "lab07.thread_naif")
        fil = threading.Thread(target=cible_naive)
        fil.start()
        fil.join()

        # B. contextvars.copy_context().run : le thread s'execute dans une copie du contexte du parent.
        copie = contextvars.copy_context()
        fil = threading.Thread(target=lambda: resultats.__setitem__("copie", copie.run(travail, tracer, "lab07.thread_copie")))
        fil.start()
        fil.join()

        # C. Meme technique avec un pool de threads.
        with ThreadPoolExecutor(max_workers=2) as pool:
            resultats["pool"] = pool.submit(contextvars.copy_context().run, travail, tracer, "lab07.pool_copie").result()

        # D. Transmission explicite : on capture le contexte OpenTelemetry puis on l'attache dans le thread.
        contexte_capture = context.get_current()

        def cible_explicite():
            jeton = context.attach(contexte_capture)
            try:
                resultats["explicite"] = travail(tracer, "lab07.thread_explicite")
            finally:
                context.detach(jeton)
        fil = threading.Thread(target=cible_explicite)
        fil.start()
        fil.join()

        bilan["naif_est_une_racine"] = resultats["naif"] is None
        bilan["copy_context_garde_le_parent"] = resultats["copie"] == id_parent
        bilan["pool_avec_copy_context_garde_le_parent"] = resultats["pool"] == id_parent
        bilan["attach_explicite_garde_le_parent"] = resultats["explicite"] == id_parent
    return bilan


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
