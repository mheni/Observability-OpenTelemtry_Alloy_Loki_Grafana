"""Validation statique du dashboard genere (sans Grafana).

    python -m dashboard.valider [fichier.json]

Ce que le validateur controle : structure, identifiants uniques, mise en page sans chevauchement,
variables referencees et definies, coherence des variables custom, datasource, syntaxe de base des
requetes TraceQL (accolades, parentheses, guillemets, fonctions de metriques), fenetre de temps.
Il NE remplace PAS Tempo : il n'analyse pas la grammaire complete de TraceQL.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
DEFAUT = RACINE / "infra" / "grafana" / "dashboards" / "atelier04-python-flask.json"
DATASOURCES = RACINE / "infra" / "grafana" / "provisioning" / "datasources" / "datasources.yaml"

FONCTIONS_METRIQUES = ("rate", "count_over_time", "sum_over_time", "min_over_time", "max_over_time",
                       "avg_over_time", "quantile_over_time", "histogram_over_time")
DUREE_MAX_METRIQUES_HEURES = 3
REFERENCE = re.compile(r"\$\{(\w+)(?::\w+)?\}|\$(\w+)")


def uids_tempo(chemin=DATASOURCES):
    """Extrait les uid des datasources de type tempo du fichier de provisionnement (sans PyYAML)."""
    texte = Path(chemin).read_text(encoding="utf-8")
    return {uid for uid, genre in re.findall(r"uid:\s*(\w+)\s*\n\s*type:\s*(\w+)", texte) if genre == "tempo"}


def references(texte):
    noms = set()
    for avec_accolades, sans in REFERENCE.findall(texte or ""):
        nom = avec_accolades or sans
        if nom and not nom.startswith("__"):
            noms.add(nom)
    return noms


def _textes_du_panneau(panneau):
    textes = [panneau.get("title", ""), panneau.get("description", "")]
    for cible in panneau.get("targets", []):
        textes.append(cible.get("query", ""))
    contenu = panneau.get("options", {}).get("content")
    if contenu:
        textes.append(contenu)
    return textes


def _valider_traceql(requete, genre, erreurs, contexte):
    nettoye = re.sub(r"\$\{[^}]*\}", "X", requete)
    if nettoye.count("{") != nettoye.count("}"):
        erreurs.append("%s : accolades desequilibrees" % contexte)
    if nettoye.count("(") != nettoye.count(")"):
        erreurs.append("%s : parentheses desequilibrees" % contexte)
    if nettoye.count('"') % 2:
        erreurs.append("%s : guillemets desequilibres" % contexte)
    if re.search(r"status\s*[=!]=?\s*\"", nettoye):
        erreurs.append("%s : status se compare a un mot cle non quote (status = error)" % contexte)
    for litteral in re.findall(r"duration\s*(?:>=|<=|>|<|=|!=)\s*(\S+)", nettoye):
        if not re.fullmatch(r"(\d+(\.\d+)?(ns|us|ms|s|m|h)|X)", litteral):
            erreurs.append("%s : litteral de duree invalide %r" % (contexte, litteral))
    fonction = re.search(r"\|\s*(%s)\s*\(" % "|".join(FONCTIONS_METRIQUES), nettoye)
    if genre == "metriques":
        if not nettoye.strip().startswith("{"):
            erreurs.append("%s : une requete de metriques commence par un selecteur { ... }" % contexte)
        if fonction is None:
            erreurs.append("%s : aucune fonction de metriques (rate, quantile_over_time...)" % contexte)
    elif genre == "table" and fonction is not None:
        erreurs.append("%s : un tableau de traces ne doit pas contenir de fonction de metriques" % contexte)


def _duree_en_heures(valeur):
    correspondance = re.fullmatch(r"now-(\d+)([mhd])", valeur or "")
    if not correspondance:
        return None
    nombre, unite = int(correspondance.group(1)), correspondance.group(2)
    return nombre * {"m": 1 / 60, "h": 1, "d": 24}[unite]


def valider(dashboard, uids=None):
    """Retourne la liste des erreurs (vide si le dashboard est conforme)."""
    erreurs = []
    uids = uids if uids is not None else uids_tempo()
    for champ in ("uid", "title", "schemaVersion", "panels", "templating", "time"):
        if champ not in dashboard:
            erreurs.append("champ manquant : %s" % champ)
    if erreurs:
        return erreurs
    panneaux = dashboard["panels"]
    if not panneaux:
        erreurs.append("aucun panneau")

    identifiants = [p.get("id") for p in panneaux]
    if len(identifiants) != len(set(identifiants)) or None in identifiants:
        erreurs.append("identifiants de panneaux absents ou en double")

    # mise en page
    rectangles = []
    for panneau in panneaux:
        position = panneau.get("gridPos")
        nom = "panneau %s" % panneau.get("id")
        if not position or any(k not in position for k in ("x", "y", "w", "h")):
            erreurs.append("%s : gridPos incomplet" % nom)
            continue
        if position["x"] < 0 or position["w"] < 1 or position["h"] < 1 or position["x"] + position["w"] > 24:
            erreurs.append("%s : gridPos hors de la grille de 24 colonnes" % nom)
        rectangles.append((nom, position))
    for i, (nom_a, a) in enumerate(rectangles):
        for nom_b, b in rectangles[i + 1:]:
            if a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"] and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]:
                erreurs.append("chevauchement : %s et %s" % (nom_a, nom_b))

    # variables
    variables = {v["name"]: v for v in dashboard["templating"]["list"]}
    if len(variables) != len(dashboard["templating"]["list"]):
        erreurs.append("noms de variables en double")
    for nom, variable in variables.items():
        if variable["type"] == "custom":
            valeurs = [v for v in variable["query"].split(",") if v != ""]
            options = [o["value"] for o in variable["options"] if o["value"] != "$__all"]
            if valeurs != options:
                erreurs.append("variable %s : options differentes de la requete" % nom)
            if variable.get("includeAll") and "allValue" not in variable:
                erreurs.append("variable %s : includeAll sans allValue" % nom)
            if variable.get("multi") and not variable.get("includeAll"):
                erreurs.append("variable %s : multi sans includeAll (inattendu dans cet atelier)" % nom)
            courants = variable["current"]["value"]
            courants = courants if isinstance(courants, list) else [courants]
            autorises = [o["value"] for o in variable["options"]]
            if any(c not in autorises for c in courants):
                erreurs.append("variable %s : valeur courante hors options" % nom)
        elif variable["type"] != "textbox":
            erreurs.append("variable %s : type %s non prevu" % (nom, variable["type"]))

    utilisees = set()
    for panneau in panneaux:
        for texte in _textes_du_panneau(panneau):
            utilisees |= references(texte)
    for nom in sorted(utilisees - set(variables)):
        erreurs.append("variable utilisee mais non definie : %s" % nom)
    for nom in sorted(set(variables) - utilisees):
        erreurs.append("variable definie mais jamais utilisee : %s" % nom)

    # panneaux de donnees
    for panneau in panneaux:
        if panneau["type"] in ("row", "text"):
            continue
        contexte = "panneau %s (%s)" % (panneau["id"], panneau.get("title", "?"))
        if panneau.get("datasource", {}).get("uid") not in uids:
            erreurs.append("%s : datasource inconnue %r" % (contexte, panneau.get("datasource")))
        if not panneau.get("targets"):
            erreurs.append("%s : aucune requete" % contexte)
        for cible in panneau.get("targets", []):
            if cible.get("datasource", {}).get("uid") not in uids:
                erreurs.append("%s : datasource de requete inconnue" % contexte)
            requete = cible.get("query", "")
            if not requete.strip():
                erreurs.append("%s : requete vide" % contexte)
                continue
            if panneau["type"] in ("stat", "timeseries"):
                genre = "metriques"
            elif panneau["type"] == "table":
                genre = "table"
            else:
                genre = "trace"
            if genre == "trace":
                if requete.strip() != "${trace_id}":
                    erreurs.append("%s : la requete d'un panneau trace doit etre ${trace_id}" % contexte)
            else:
                _valider_traceql(requete, genre, erreurs, contexte)
            if genre == "metriques" and cible.get("metricsQueryType") != "range":
                erreurs.append("%s : metricsQueryType doit valoir range" % contexte)
        repetition = panneau.get("repeat")
        if repetition:
            if repetition not in variables or not variables[repetition].get("multi"):
                erreurs.append("%s : repeat sur une variable absente ou non multiple" % contexte)

    # fenetre de temps (Tempo 2.9 : 3 h maximum pour les metriques)
    heures = _duree_en_heures(dashboard["time"].get("from"))
    if heures is None or heures > DUREE_MAX_METRIQUES_HEURES:
        erreurs.append("fenetre de temps par defaut %r : au plus %d h pour les requetes de metriques"
                       % (dashboard["time"].get("from"), DUREE_MAX_METRIQUES_HEURES))
    return erreurs


def main(argv=None):
    chemin = Path((argv or sys.argv[1:] or [str(DEFAUT)])[0])
    if not chemin.exists():
        print("Fichier introuvable :", chemin, file=sys.stderr)
        return 1
    try:
        dashboard = json.loads(chemin.read_text(encoding="utf-8"))
    except json.JSONDecodeError as erreur:
        print("JSON invalide :", erreur, file=sys.stderr)
        return 1
    erreurs = valider(dashboard)
    if erreurs:
        print("%d erreur(s) dans %s" % (len(erreurs), chemin))
        for erreur in erreurs:
            print(" -", erreur)
        return 1
    nb = sum(1 for p in dashboard["panels"] if p["type"] != "row")
    print("Dashboard conforme : %d panneaux, %d variables (%s)" % (
        nb, len(dashboard["templating"]["list"]), chemin.name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
