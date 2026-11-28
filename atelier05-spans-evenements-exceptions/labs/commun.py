"""Execution commune des laboratoires : initialisation, affichage du resultat, arret propre."""
import json
import sys

from app import telemetry


def lancer(nom_service, executer):
    """Initialise OpenTelemetry (mode console par defaut), execute le laboratoire et affiche son bilan."""
    try:
        tracer = telemetry.setup_tracing(nom_service, "1.0.0")
    except telemetry.ConfigurationTelemetrieError as erreur:
        print("Configuration OpenTelemetry invalide : %s" % erreur, file=sys.stderr)
        return 1
    try:
        bilan = executer(tracer)
    finally:
        telemetry.flush()
        telemetry.shutdown()
    print("\n== Bilan du laboratoire %s ==" % nom_service, file=sys.stderr)
    print(json.dumps(bilan, indent=2, ensure_ascii=False, default=str), file=sys.stderr)
    return 0
