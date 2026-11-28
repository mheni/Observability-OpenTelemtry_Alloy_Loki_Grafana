"""Generateur du dashboard Grafana « Atelier 04 - Observabilite Python / Flask ».

Le dashboard est du code : ce module produit le fichier JSON charge par Grafana au demarrage
(provisionnement). Utilisation, depuis la racine du projet :

    python -m dashboard.construire            # ecrit infra/grafana/dashboards/atelier04-python-flask.json
    python -m dashboard.construire --stdout   # affiche le JSON sans ecrire

Toutes les requetes sont du TraceQL envoye a la datasource Tempo (uid ``tempo``). Les requetes de
metriques (rate, quantile_over_time, ...) exigent l'option ``local-blocks`` de Tempo (voir tempo.yaml).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DS = {"type": "tempo", "uid": "tempo"}
UID = "atelier04-python-flask"
TITRE = "Atelier 04 - Observabilite Python / Flask (Tempo)"
SORTIE = Path(__file__).resolve().parent.parent / "infra" / "grafana" / "dashboards" / "atelier04-python-flask.json"
LARGEUR = 24

SERVICES = ["atelier03-flask", "atelier03-demo"]
ROUTES = ["/", "/health", "/clients", "/clients/<int:client_id>", "/commandes",
          "/commandes/<int:commande_id>", "/simuler/erreur", "/simuler/lent", "inconnue"]
OPERATIONS = [
    "lister_clients", "recuperer_client", "rechercher_client", "creer_client", "valider_client",
    "verifier_unicite_email", "enregistrer_client", "lister_commandes", "recuperer_commande",
    "rechercher_commande", "verifier_statut", "calculer_montant", "creer_commande",
    "valider_commande_entree", "verifier_client_actif", "enregistrer_commande",
    "commande_traitement", "reception_commande", "verifier_stock", "calculer_total", "valider_commande",
]
TYPES_COMMANDE = ["standard", "express"]

# ------------------------------------------------------------------ conditions TraceQL reutilisables
SERVICE = 'resource.service.name =~ "${service:pipe}"'
ROUTE = 'span.app.http.route =~ "${route:pipe}"'
OPERATION = 'name =~ "${operation:pipe}"'
TYPE_COMMANDE = 'span.commande.type =~ "${type_commande:pipe}"'
DUREE_MIN = "duration >= ${duree_min}"
STATUT_MIN = "span.app.http.status_code >= ${statut_min}"
SERVEUR = "kind = server"
INTERNE = "kind = internal"
SERVICE_DEMO = 'resource.service.name = "atelier03-demo"'

HTTP_BASE = [SERVICE, SERVEUR, ROUTE]
HTTP_FILTRE = HTTP_BASE + [STATUT_MIN, DUREE_MIN]


def selecteur(conditions):
    """Assemble des conditions en un selecteur TraceQL : { a && b }."""
    return "{ " + " && ".join(conditions) + " }"


# ------------------------------------------------------------------ cibles (requetes)
def cible_metrique(requete, ref="A"):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete,
            "metricsQueryType": "range", "limit": 20, "filters": []}


def cible_table(requete, genre="traces", ref="A", limite=20):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete,
            "tableType": genre, "limit": limite, "filters": []}


def cible_trace(requete="${trace_id}", ref="A"):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete, "limit": 20, "filters": []}


# ------------------------------------------------------------------ panneaux
def _seuils(etapes):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in etapes]}


def stat(titre, requete, unite="short", decimales=None, calcul="mean", seuils=None, description=""):
    defauts = {"unit": unite, "color": {"mode": "thresholds"},
               "thresholds": _seuils(seuils or [("green", None)])}
    if decimales is not None:
        defauts["decimals"] = decimales
    return {"type": "stat", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_metrique(requete)],
            "fieldConfig": {"defaults": defauts, "overrides": []},
            "options": {"reduceOptions": {"calcs": [calcul], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"}}


def serie(titre, requete, unite="short", style="line", empile=False, description="", repeter=None):
    panneau = {"type": "timeseries", "title": titre, "description": description, "datasource": DS,
               "targets": [cible_metrique(requete)],
               "fieldConfig": {"defaults": {"unit": unite, "color": {"mode": "palette-classic"},
                                            "custom": {"drawStyle": style, "lineWidth": 1, "fillOpacity": 40 if style == "bars" else 10,
                                                       "showPoints": "never", "spanNulls": False,
                                                       "stacking": {"mode": "normal" if empile else "none", "group": "A"}}},
                               "overrides": []},
               "options": {"legend": {"displayMode": "table", "placement": "bottom", "showLegend": True, "calcs": ["mean", "max"]},
                           "tooltip": {"mode": "multi", "sort": "desc"}}}
    if repeter:
        panneau.update({"repeat": repeter, "repeatDirection": "h", "maxPerRow": 2})
    return panneau


def tableau(titre, requete, genre="traces", description=""):
    return {"type": "table", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_table(requete, genre)],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}, "inspect": False}}, "overrides": []},
            "options": {"showHeader": True, "cellHeight": "sm"}}


def panneau_trace(titre, description=""):
    return {"type": "traces", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_trace()], "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}


def texte(titre, markdown):
    return {"type": "text", "title": titre, "options": {"mode": "markdown", "content": markdown},
            "fieldConfig": {"defaults": {}, "overrides": []}}


# ------------------------------------------------------------------ variables
def variable_custom(nom, label, valeurs, defaut=None, multi=False, tout=False, description=""):
    options = []
    if tout:
        options.append({"selected": defaut is None, "text": "All", "value": "$__all"})
    for valeur in valeurs:
        choisi = (valeur == defaut) if defaut is not None else (not tout and valeur == valeurs[0])
        options.append({"selected": choisi, "text": valeur, "value": valeur})
    if defaut is None and tout:
        courant = {"selected": True, "text": ["All"] if multi else "All", "value": ["$__all"] if multi else "$__all"}
    else:
        valeur = defaut if defaut is not None else valeurs[0]
        courant = {"selected": True, "text": [valeur] if multi else valeur, "value": [valeur] if multi else valeur}
    variable = {"type": "custom", "name": nom, "label": label, "description": description, "hide": 0,
                "query": ",".join(valeurs), "multi": multi, "includeAll": tout, "current": courant,
                "options": options, "skipUrlSync": False}
    if tout:
        variable["allValue"] = ".*"
    return variable


def variable_texte(nom, label, description=""):
    return {"type": "textbox", "name": nom, "label": label, "description": description, "hide": 0, "query": "",
            "current": {"selected": False, "text": "", "value": ""},
            "options": [{"selected": True, "text": "", "value": ""}], "skipUrlSync": False}


def variables():
    return [
        variable_custom("service", "Service", SERVICES, multi=True, tout=True,
                        description="Services instrumentes. Plusieurs choix possibles ; All = tous."),
        variable_custom("route", "Route HTTP", ROUTES, multi=True, tout=True,
                        description="Route Flask (attribut app.http.route). Concerne les panneaux HTTP."),
        variable_custom("operation", "Operation metier", OPERATIONS, multi=True, tout=True,
                        description="Nom du span metier. Concerne les panneaux de la section metier."),
        variable_custom("type_commande", "Type de commande", TYPES_COMMANDE, multi=True, tout=True,
                        description="Attribut commande.type du programme de traitement de commande."),
        variable_custom("statut_min", "Code HTTP minimal", ["0", "400", "500"], defaut="0",
                        description="0 = toutes les reponses ; 400 = erreurs client et serveur ; 500 = erreurs serveur."),
        variable_custom("duree_min", "Duree minimale", ["0ms", "50ms", "100ms", "200ms", "500ms"], defaut="0ms",
                        description="Ne garde que les spans plus longs que cette duree."),
        variable_texte("trace_id", "Trace ID", "Coller un identifiant de trace (en-tete X-Trace-Id) pour l'afficher en bas du dashboard."),
    ]


# ------------------------------------------------------------------ mise en page
GUIDE = """**Comment lire ce dashboard**

- Les **variables** en haut filtrent les requetes : service, route, operation metier, type de commande, code HTTP minimal, duree minimale.
- Les panneaux de **debit, d'erreurs et de latence** sont des *metriques calculees a la volee a partir des traces* (TraceQL metrics) : `rate()`, `quantile_over_time()`...
- Le panneau **Latence p95 par operation** est *repete* pour chaque service selectionne.
- Les **tableaux de traces** listent des traces reelles : cliquer un identifiant ouvre la trace.
- Pour examiner une trace ici meme, coller son identifiant (en-tete `X-Trace-Id`) dans la variable **Trace ID**.
- Fenetre de temps : 3 heures au maximum pour les panneaux de metriques.
"""


def construire():
    ligne = []

    def rang(titre, panneaux):
        ligne.append((titre, panneaux))

    rang("Guide", [(texte("Guide de lecture", GUIDE), 24, 5)])
    rang("Vue d'ensemble HTTP (service Flask)", [
        (stat("Requetes HTTP / s", selecteur(HTTP_FILTRE) + " | rate()", "reqps", 2,
              description="Debit de spans serveur correspondant aux filtres."), 4, 4),
        (stat("Erreurs serveur (5xx) / s", selecteur(HTTP_BASE + ["span.app.http.status_code >= 500"]) + " | rate()", "reqps", 2,
              seuils=[("green", None), ("red", 0.001)]), 4, 4),
        (stat("Erreurs client (4xx) / s", selecteur(HTTP_BASE + ["span.app.http.status_code >= 400", "span.app.http.status_code < 500"]) + " | rate()", "reqps", 2,
              seuils=[("green", None), ("orange", 0.05)]), 4, 4),
        (stat("Latence p50", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .5)", "s", 3), 4, 4),
        (stat("Latence p95", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .95)", "s", 3,
              seuils=[("green", None), ("orange", 0.2), ("red", 0.5)]), 4, 4),
        (stat("Latence max", selecteur(HTTP_FILTRE) + " | max_over_time(duration)", "s", 3, calcul="max"), 4, 4),
    ])
    rang("Trafic HTTP par route et par code", [
        (serie("Debit par route (req/s)", selecteur(HTTP_FILTRE) + " | rate() by (span.app.http.route)", "reqps"), 12, 8),
        (serie("Debit par code HTTP (req/s)", selecteur(HTTP_FILTRE) + " | rate() by (span.app.http.status_code)", "reqps",
               style="bars", empile=True), 12, 8),
        (serie("Latence p95 par route", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .95) by (span.app.http.route)", "s"), 12, 8),
        (serie("Erreurs (code >= 400) par route (req/s)", selecteur(HTTP_BASE + ["span.app.http.status_code >= 400"]) + " | rate() by (span.app.http.route)", "reqps",
               style="bars", empile=True), 12, 8),
    ])
    rang("Traitements metier (spans internes)", [
        (serie("Latence p95 par operation - ${service}",
               selecteur([SERVICE, INTERNE, OPERATION, DUREE_MIN]) + " | quantile_over_time(duration, .95) by (name)", "s",
               description="Panneau repete pour chaque service selectionne.", repeter="service"), 12, 8),
    ])
    rang("Operations et commandes", [
        (serie("Appels par operation (par seconde)", selecteur([SERVICE, INTERNE, OPERATION]) + " | rate() by (name)", "ops"), 12, 8),
        (serie("Commandes traitees par type (programme demo)",
               selecteur([SERVICE_DEMO, 'name = "commande_traitement"', TYPE_COMMANDE]) + " | count_over_time() by (span.commande.type)", "short",
               style="bars", empile=True), 12, 8),
        (serie("Montant moyen par type de commande",
               selecteur([SERVICE_DEMO, 'name = "commande_traitement"', TYPE_COMMANDE]) + " | avg_over_time(span.commande.montant) by (span.commande.type)",
               "currencyEUR"), 16, 8),
        (stat("Commandes refusees (stock)",
              selecteur([SERVICE_DEMO, 'name = "commande_traitement"', "status = error"]) + " | count_over_time()", "short", 0, calcul="sum",
              seuils=[("green", None), ("red", 1)]), 8, 8),
    ])
    rang("Traces a examiner", [
        (tableau("Traces recentes", selecteur([SERVICE, DUREE_MIN]), "traces",
                 "Cliquer l'identifiant pour ouvrir la trace."), 24, 8),
        (tableau("Traces en erreur", selecteur([SERVICE, "status = error"]), "traces"), 12, 8),
        (tableau("Spans metier les plus lents (> 100 ms)", selecteur([SERVICE, INTERNE, "duration > 100ms"]), "spans"), 12, 8),
    ])
    rang("Investigation d'une trace", [
        (panneau_trace("Trace selectionnee (variable Trace ID)",
                       "Renseigner la variable Trace ID avec l'identifiant d'une trace, par exemple celui de l'en-tete X-Trace-Id."), 24, 14),
    ])

    panneaux = []
    ident = 1
    y = 0
    for titre, contenu in ligne:
        panneaux.append({"id": ident, "type": "row", "title": titre, "collapsed": False, "panels": [],
                         "gridPos": {"x": 0, "y": y, "w": LARGEUR, "h": 1}})
        ident += 1
        y += 1
        x = 0
        hauteur_ligne = 0
        for panneau, largeur, hauteur in contenu:
            if x + largeur > LARGEUR:
                x = 0
                y += hauteur_ligne
                hauteur_ligne = 0
            panneau = dict(panneau)
            panneau["id"] = ident
            panneau["gridPos"] = {"x": x, "y": y, "w": largeur, "h": hauteur}
            panneaux.append(panneau)
            ident += 1
            x += largeur
            hauteur_ligne = max(hauteur_ligne, hauteur)
        y += hauteur_ligne

    return {
        "uid": UID, "title": TITRE, "tags": ["atelier04", "opentelemetry", "tempo", "traceql"],
        "timezone": "browser", "editable": True, "graphTooltip": 1, "schemaVersion": 39, "version": 1,
        "refresh": "30s", "time": {"from": "now-30m", "to": "now"},
        "description": "Dashboard dynamique construit depuis les traces de l'atelier 03 (Python, Flask, Tempo).",
        "annotations": {"list": []},
        "links": [{"title": "Explore (Tempo)", "type": "link", "icon": "external link", "url": "/explore", "targetBlank": True}],
        "templating": {"list": variables()},
        "panels": panneaux,
    }


def ajouter_en_bas(dashboard, panneau, largeur=LARGEUR, hauteur=8, x=0):
    """Ajoute un panneau sous tous les autres (utile aux exercices). Retourne le panneau ajoute."""
    panneau = dict(panneau)
    panneau["id"] = max(p["id"] for p in dashboard["panels"]) + 1 if dashboard["panels"] else 1
    bas = max((p["gridPos"]["y"] + p["gridPos"]["h"] for p in dashboard["panels"]), default=0)
    panneau["gridPos"] = {"x": x, "y": bas, "w": largeur, "h": hauteur}
    dashboard["panels"].append(panneau)
    return panneau


def dashboard_vide(uid, titre, liste_variables=None, depuis="now-30m"):
    """Squelette de dashboard provisionnable, avec les memes reglages que le dashboard principal."""
    return {"uid": uid, "title": titre, "tags": ["atelier04", "exercice"], "timezone": "browser", "editable": True,
            "graphTooltip": 1, "schemaVersion": 39, "version": 1, "refresh": "30s",
            "time": {"from": depuis, "to": "now"}, "annotations": {"list": []}, "links": [],
            "templating": {"list": liste_variables or []}, "panels": []}


def serialiser(dashboard):
    return json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"


def ecrire(chemin=SORTIE):
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(serialiser(construire()), encoding="utf-8")
    return chemin


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere le dashboard Grafana de l'atelier 04")
    parser.add_argument("--stdout", action="store_true", help="affiche le JSON au lieu d'ecrire le fichier")
    parser.add_argument("--sortie", default=str(SORTIE), help="fichier de sortie")
    arguments = parser.parse_args(argv)
    if arguments.stdout:
        sys.stdout.write(serialiser(construire()))
        return 0
    chemin = ecrire(arguments.sortie)
    print("Dashboard ecrit :", chemin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
