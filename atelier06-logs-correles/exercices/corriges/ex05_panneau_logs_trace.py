"""Corrige de l'exercice 5 : un panneau « logs de la trace saisie » lie a une variable Grafana.

    python -m exercices.corriges.ex05_panneau_logs_trace
"""
import json
import sys


def panneau_logs_trace(titre="Logs de la trace saisie", flux='{service_name="atelier06-flask"}', variable="trace_id"):
    """Panneau Loki de type « logs » : filtre sur la metadonnee trace_id, par expression reguliere (defaut .+)."""
    return {
        "type": "logs", "title": titre, "datasource": {"type": "loki", "uid": "loki"},
        "targets": [{"datasource": {"type": "loki", "uid": "loki"}, "refId": "A",
                     "expr": '%s | trace_id=~"$%s"' % (flux, variable), "queryType": "range"}],
        "options": {"showTime": True, "wrapLogMessage": True, "enableLogDetails": True, "sortOrder": "Descending"},
    }


def variable_trace_id(nom="trace_id"):
    """Variable de type zone de texte, valeur par defaut .+ (toutes les traces)."""
    return {"type": "textbox", "name": nom, "label": nom, "query": ".+",
            "current": {"selected": False, "text": ".+", "value": ".+"}}


if __name__ == "__main__":
    print(json.dumps({"panneau": panneau_logs_trace(), "variable": variable_trace_id()}, indent=2, ensure_ascii=False))
    sys.exit(0)
