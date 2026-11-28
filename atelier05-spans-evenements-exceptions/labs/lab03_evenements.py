"""Laboratoire 3 : evenements (jalons), horodatage explicite, evenement ou span enfant ?

    export OTEL_EXPORTER=console
    python -m labs.lab03_evenements
"""
import sys
import time

from app.instrumentation import jalon
from labs.commun import lancer

SERVICE = "atelier05-lab03"


def executer(tracer):
    with tracer.start_as_current_span("lab03.traitement_de_lot") as span:
        jalon(span, "lot.debut", {"lot.taille": 3})
        for index in range(3):
            # Un evenement est un point dans le temps : pas de duree propre, tres bon marche.
            jalon(span, "element.traite", {"element.index": index, "element.statut": "ok"})
        # Horodatage explicite : un evenement observe apres coup, date quelques ms plus tot.
        jalon(span, "controle.externe_recu", {"source": "file_d_attente"}, horodatage_ns=time.time_ns() - 50_000_000)
        # Une etape qui a une DUREE a analyser merite un span enfant, pas un evenement.
        with tracer.start_as_current_span("lab03.etape_longue"):
            time.sleep(0.02)
        jalon(span, "lot.fin", {"lot.traites": 3})
    return {"evenements_poses": 6, "regle": "evenement = jalon sans duree ; span enfant = etape a mesurer"}


if __name__ == "__main__":
    sys.exit(lancer(SERVICE, executer))
