"""Generateur du dashboard « Atelier 05 - Spans, evenements et erreurs ».

    python -m dashboard.construire            # ecrit infra/grafana/dashboards/atelier05-erreurs.json
    python -m dashboard.construire --stdout

Les requetes sont du TraceQL envoye a la datasource Tempo (uid ``tempo``). Elles filtrent sur les attributs
poses par ``app/instrumentation.py`` : ``app.erreur.attendue``, ``app.erreur.type``, ``app.erreur.code`` et
le statut ``error``. Pour compter des requetes (et non des spans), les panneaux se limitent aux spans serveur
(``kind = server``) : une meme erreur traverse plusieurs spans imbriques.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DS = {"type": "tempo", "uid": "tempo"}
UID = "atelier05-erreurs"
TITRE = "Atelier 05 - Spans, evenements et erreurs (Tempo)"
SORTIE = Path(__file__).resolve().parent.parent / "infra" / "grafana" / "dashboards" / "atelier05-erreurs.json"

SERVEUR = "kind = server"
ERREUR_INATTENDUE = "status = error"
ERREUR_ATTENDUE = "span.app.erreur.attendue = true"


def selecteur(conditions):
    return "{ " + " && ".join(conditions) + " }"


def cible_metrique(requete):
    return {"datasource": DS, "refId": "A", "queryType": "traceql", "query": requete,
            "metricsQueryType": "range", "limit": 20, "filters": []}


def cible_table(requete, genre="traces"):
    return {"datasource": DS, "refId": "A", "queryType": "traceql", "query": requete,
            "tableType": genre, "limit": 20, "filters": []}


def stat(titre, requete, seuils, description=""):
    return {"type": "stat", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_metrique(requete)],
            "fieldConfig": {"defaults": {"unit": "reqps", "decimals": 2, "color": {"mode": "thresholds"},
                                         "thresholds": {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in seuils]}},
                            "overrides": []},
            "options": {"reduceOptions": {"calcs": ["mean"], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"}}


def serie(titre, requete, unite="reqps", barres=False, description=""):
    return {"type": "timeseries", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_metrique(requete)],
            "fieldConfig": {"defaults": {"unit": unite, "color": {"mode": "palette-classic"},
                                         "custom": {"drawStyle": "bars" if barres else "line", "lineWidth": 1,
                                                    "fillOpacity": 40 if barres else 10, "showPoints": "never",
                                                    "stacking": {"mode": "normal" if barres else "none", "group": "A"}}},
                            "overrides": []},
            "options": {"legend": {"displayMode": "table", "placement": "bottom", "showLegend": True, "calcs": ["mean", "max"]},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def tableau(titre, requete, genre="traces", description=""):
    return {"type": "table", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_table(requete, genre)],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}}, "overrides": []},
            "options": {"showHeader": True, "cellHeight": "sm"}}


def texte(titre, markdown):
    return {"type": "text", "title": titre, "options": {"mode": "markdown", "content": markdown},
            "fieldConfig": {"defaults": {}, "overrides": []}}


GUIDE = """**Deux familles d'erreurs, deux politiques**

- **Inattendues** (panne, delai depasse) : le span passe en `ERROR`, avec un evenement `exception` et l'attribut `error.type`.
- **Attendues** (validation, ressource absente, conflit, paiement refuse) : le span reste sans erreur ; l'evenement `erreur.attendue` et les attributs `app.erreur.*` portent l'information.

Les panneaux comptent des **requetes** (spans serveur) ; une erreur traverse plusieurs spans imbriques. Fenetre : 3 heures au maximum pour les panneaux de metriques.
"""


def construire():
    rangees = [
        ("Guide", [(texte("Guide de lecture", GUIDE), 24, 5)]),
        ("Vue d'ensemble des erreurs", [
            (stat("Requetes en erreur inattendue / s", selecteur([SERVEUR, ERREUR_INATTENDUE]) + " | rate()",
                  [("green", None), ("red", 0.001)], "Spans serveur au statut ERROR."), 6, 4),
            (stat("Requetes avec erreur attendue / s", selecteur([SERVEUR, ERREUR_ATTENDUE]) + " | rate()",
                  [("green", None), ("orange", 0.2)], "Erreurs metier gerees : 400, 402, 404, 409."), 6, 4),
            (stat("Requetes totales / s", selecteur([SERVEUR]) + " | rate()", [("green", None)]), 6, 4),
            (stat("Appels sortants paiement / s", selecteur(["kind = client", 'span.peer.service = "passerelle-paiement"']) + " | rate()",
                  [("green", None)], "Spans de type CLIENT vers la passerelle."), 6, 4),
        ]),
        ("Detail des erreurs", [
            (serie("Erreurs inattendues par type", selecteur([SERVEUR, ERREUR_INATTENDUE]) + " | rate() by (span.app.erreur.type)",
                   barres=True), 12, 8),
            (serie("Erreurs attendues par code", selecteur([SERVEUR, ERREUR_ATTENDUE]) + " | rate() by (span.app.erreur.code)",
                   barres=True), 12, 8),
            (serie("Latence p95 des appels de paiement",
                   selecteur(["kind = client", 'span.peer.service = "passerelle-paiement"']) + " | quantile_over_time(duration, .95) by (span.paiement.tentatives)", "s"), 12, 8),
            (serie("Latence p95 par operation metier",
                   selecteur(["kind = internal"]) + " | quantile_over_time(duration, .95) by (name)", "s"), 12, 8),
        ]),
        ("Traces a examiner", [
            (tableau("Traces avec erreur inattendue", selecteur([ERREUR_INATTENDUE]), "traces",
                     "Ouvrir une trace : span en erreur, evenement exception, tentatives de paiement."), 12, 8),
            (tableau("Traces avec erreur attendue", selecteur([ERREUR_ATTENDUE]), "traces",
                     "Ouvrir une trace : statut non en erreur, evenement erreur.attendue."), 12, 8),
            (tableau("Appels de paiement lents (> 100 ms)", selecteur(["kind = client", "duration > 100ms"]), "spans"), 24, 8),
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
    return {"uid": UID, "title": TITRE, "tags": ["atelier05", "opentelemetry", "tempo", "erreurs"],
            "timezone": "browser", "editable": True, "graphTooltip": 1, "schemaVersion": 39, "version": 1,
            "refresh": "30s", "time": {"from": "now-30m", "to": "now"},
            "description": "Erreurs attendues et inattendues, evenements et appels sortants (atelier 05).",
            "annotations": {"list": []}, "links": [], "templating": {"list": []}, "panels": panneaux}


def serialiser(dashboard):
    return json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere le dashboard Grafana de l'atelier 05")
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
