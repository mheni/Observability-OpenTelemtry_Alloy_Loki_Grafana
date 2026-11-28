"""Generateur du dashboard « Atelier 06 - Logs correles aux traces ».

    python -m dashboard.construire            # ecrit infra/grafana/dashboards/atelier06-logs.json
    python -m dashboard.construire --stdout

Panneaux Loki (LogQL) sur les logs OTLP du service ``atelier06-flask`` (chemin A) et sur les logs du fichier
JSON (chemin B, ``job="atelier06-fichier"``), panneaux Tempo (TraceQL) pour les traces en erreur.
Variable ``trace_id`` : saisie libre d'un identifiant de trace (defaut ``.+`` = tous les logs).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TEMPO = {"type": "tempo", "uid": "tempo"}
LOKI = {"type": "loki", "uid": "loki"}
UID = "atelier06-logs"
TITRE = "Atelier 06 - Logs correles aux traces (Loki et Tempo)"
SORTIE = Path(__file__).resolve().parent.parent / "infra" / "grafana" / "dashboards" / "atelier06-logs.json"
FLUX = '{service_name="atelier06-flask"}'
FLUX_FICHIER = '{job="atelier06-fichier"}'


def cible_loki(requete, instantane=False):
    return {"datasource": LOKI, "refId": "A", "expr": requete, "queryType": "instant" if instantane else "range"}


def stat_loki(titre, requete, couleur_seuil, description=""):
    return {"type": "stat", "title": titre, "description": description, "datasource": LOKI,
            "targets": [cible_loki(requete)],
            "fieldConfig": {"defaults": {"unit": "short", "decimals": 2, "color": {"mode": "thresholds"},
                                         "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}] +
                                                        ([{"color": couleur_seuil[0], "value": couleur_seuil[1]}] if couleur_seuil else [])}},
                            "overrides": []},
            "options": {"reduceOptions": {"calcs": ["mean"], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"}}


def stat_tempo(titre, requete, description=""):
    return {"type": "stat", "title": titre, "description": description, "datasource": TEMPO,
            "targets": [{"datasource": TEMPO, "refId": "A", "queryType": "traceql", "query": requete,
                         "metricsQueryType": "range", "limit": 20, "filters": []}],
            "fieldConfig": {"defaults": {"unit": "reqps", "decimals": 2, "color": {"mode": "thresholds"},
                                         "thresholds": {"mode": "absolute", "steps": [{"color": "green", "value": None}, {"color": "red", "value": 0.001}]}},
                            "overrides": []},
            "options": {"reduceOptions": {"calcs": ["mean"], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"}}


def serie_loki(titre, requete, description=""):
    return {"type": "timeseries", "title": titre, "description": description, "datasource": LOKI,
            "targets": [cible_loki(requete)],
            "fieldConfig": {"defaults": {"unit": "short", "color": {"mode": "palette-classic"},
                                         "custom": {"drawStyle": "bars", "lineWidth": 1, "fillOpacity": 40, "showPoints": "never",
                                                    "stacking": {"mode": "normal", "group": "A"}}},
                            "overrides": []},
            "options": {"legend": {"displayMode": "table", "placement": "bottom", "showLegend": True, "calcs": ["sum"]},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def journaux(titre, requete, description=""):
    return {"type": "logs", "title": titre, "description": description, "datasource": LOKI,
            "targets": [cible_loki(requete)],
            "options": {"showTime": True, "showLabels": False, "showCommonLabels": False, "wrapLogMessage": True,
                        "prettifyLogMessage": False, "enableLogDetails": True, "dedupStrategy": "none", "sortOrder": "Descending"}}


def table_tempo(titre, requete, description=""):
    return {"type": "table", "title": titre, "description": description, "datasource": TEMPO,
            "targets": [{"datasource": TEMPO, "refId": "A", "queryType": "traceql", "query": requete,
                         "tableType": "traces", "limit": 20, "filters": []}],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}}, "overrides": []},
            "options": {"showHeader": True, "cellHeight": "sm"}}


def texte(titre, markdown):
    return {"type": "text", "title": titre, "options": {"mode": "markdown", "content": markdown},
            "fieldConfig": {"defaults": {}, "overrides": []}}


GUIDE = """**Comment lire ce dashboard**

1. Reperez une anomalie (erreurs, avertissements) dans les compteurs.
2. Dans « Erreurs et avertissements recents », ouvrez une ligne et cliquez sur **Voir la trace** (champ derive).
3. Dans la trace (Tempo), ouvrez un span et suivez le lien vers ses logs.
4. Pour retrouver tous les logs d'une trace, collez son identifiant dans la variable **trace_id** en haut.

Logs OTLP : `service_name="atelier06-flask"`. Logs du fichier JSON : `job="atelier06-fichier"`.
"""


def construire():
    rangees = [
        ("Guide", [(texte("Guide de lecture", GUIDE), 24, 6)]),
        ("Vue d'ensemble", [
            (stat_loki("Logs / s", "sum(rate(%s [1m]))" % FLUX, None, "Tous les niveaux, logs OTLP."), 6, 4),
            (stat_loki("Avertissements / s", 'sum(rate(%s | detected_level="warn" [1m]))' % FLUX, ("orange", 0.2),
                       "Erreurs attendues et nouvelles tentatives."), 6, 4),
            (stat_loki("Erreurs / s", 'sum(rate(%s | detected_level="error" [1m]))' % FLUX, ("red", 0.001),
                       "Pannes journalisees avec pile d'appels."), 6, 4),
            (stat_tempo("Requetes en erreur (traces) / s", "{ kind = server && status = error } | rate()",
                        "A rapprocher des erreurs de logs."), 6, 4),
        ]),
        ("Logs", [
            (serie_loki("Logs par niveau", "sum by (detected_level) (count_over_time(%s [1m]))" % FLUX), 12, 8),
            (journaux("Erreurs et avertissements recents", '%s | detected_level=~"error|warn"' % FLUX,
                      "Ouvrir une ligne : champ derive « Voir la trace »."), 12, 8),
            (journaux("Logs de la trace saisie (variable trace_id)", '%s | trace_id=~"$trace_id"' % FLUX,
                      "Collez un identifiant de trace de 32 caracteres dans la variable trace_id."), 24, 9),
            (journaux("Logs du fichier JSON (chemin B)", FLUX_FICHIER, "Meme application, collecte par fichier."), 24, 8),
        ]),
        ("Traces", [
            (table_tempo("Traces avec erreur inattendue", "{ status = error }",
                         "Ouvrir une trace puis suivre le lien vers les logs du span."), 12, 8),
            (table_tempo("Paiements en erreur", '{ name = "paiement.autoriser" && status = error }'), 12, 8),
        ]),
    ]
    panneaux, ident, y = [], 1, 0
    for titre, contenu in rangees:
        panneaux.append({"id": ident, "type": "row", "title": titre, "collapsed": False, "panels": [],
                         "gridPos": {"x": 0, "y": y, "w": 24, "h": 1}})
        ident += 1
        y += 1
        x, hauteur_ligne = 0, 0
        for panneau, largeur, hauteur in contenu:
            if x + largeur > 24:
                x, y, hauteur_ligne = 0, y + hauteur_ligne, 0
            panneau = dict(panneau)
            panneau["id"] = ident
            panneau["gridPos"] = {"x": x, "y": y, "w": largeur, "h": hauteur}
            panneaux.append(panneau)
            ident += 1
            x += largeur
            hauteur_ligne = max(hauteur_ligne, hauteur)
        y += hauteur_ligne
    variable = {"type": "textbox", "name": "trace_id", "label": "trace_id", "query": ".+",
                "current": {"selected": False, "text": ".+", "value": ".+"},
                "options": [{"selected": True, "text": ".+", "value": ".+"}], "hide": 0}
    return {"uid": UID, "title": TITRE, "tags": ["atelier06", "opentelemetry", "loki", "tempo", "logs"],
            "timezone": "browser", "editable": True, "graphTooltip": 1, "schemaVersion": 39, "version": 1,
            "refresh": "30s", "time": {"from": "now-30m", "to": "now"},
            "description": "Logs correles aux traces : volume, erreurs, logs d'une trace (atelier 06).",
            "annotations": {"list": []}, "links": [], "templating": {"list": [variable]}, "panels": panneaux}


def serialiser(dashboard):
    return json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere le dashboard Grafana de l'atelier 06")
    parser.add_argument("--stdout", action="store_true")
    arguments = parser.parse_args(argv)
    if arguments.stdout:
        sys.stdout.write(serialiser(construire()))
        return 0
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(serialiser(construire()), encoding="utf-8")
    print("Dashboard ecrit :", SORTIE)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
