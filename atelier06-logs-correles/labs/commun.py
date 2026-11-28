"""Execution commune des laboratoires : traces, logs, bilan, arret propre."""
import json
import sys

from app import telemetry
from app.journal import ConfigurationJournalError


def lancer(nom_service, executer):
    """Initialise traces et logs (mode console par defaut), execute le laboratoire, affiche le bilan."""
    try:
        tracer = telemetry.setup_tracing(nom_service, "1.0.0")
        actives = telemetry.setup_logging(nom_service)
    except (telemetry.ConfigurationTelemetrieError, ConfigurationJournalError) as erreur:
        print("Configuration invalide : %s" % erreur, file=sys.stderr)
        return 1
    print("Sorties de logs actives : %s" % (", ".join(actives) or "aucune"), file=sys.stderr)
    try:
        bilan = executer(tracer)
    finally:
        telemetry.flush()
        telemetry.shutdown()
    print("\n== Bilan du laboratoire %s ==" % nom_service, file=sys.stderr)
    print(json.dumps(bilan, indent=2, ensure_ascii=False, default=str), file=sys.stderr)
    return 0
