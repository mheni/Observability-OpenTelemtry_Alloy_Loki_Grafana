"""Verifie que Tempo calcule bien des metriques TraceQL (rate, quantile_over_time) a partir des traces.

Usage :
    python scripts/04_verifier_metriques_tempo.py --service atelier03-flask
    python scripts/04_verifier_metriques_tempo.py --service atelier03-demo --fenetre 1800

Utilise l'API de metriques de Tempo (/api/metrics/query_range). Si Tempo repond
"localblocks processor not found", le bloc overrides de tempo.yaml n'est pas actif.
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def interroger(base, requete, debut, fin, pas):
    parametres = urllib.parse.urlencode({"q": requete, "start": debut, "end": fin, "step": pas})
    requete_http = urllib.request.Request(base + "/api/metrics/query_range?" + parametres, headers={"Accept": "application/json"})
    with urllib.request.urlopen(requete_http, timeout=30) as reponse:
        return json.load(reponse)


def resumer(resultat):
    series = resultat.get("series", [])
    valeurs = [float(e.get("value", 0) or 0) for s in series for e in s.get("samples", [])]
    return len(series), len(valeurs), sum(1 for v in valeurs if v > 0)


def main():
    parser = argparse.ArgumentParser(description="Verifier les metriques TraceQL de Tempo")
    parser.add_argument("--url", default="http://127.0.0.1:3200")
    parser.add_argument("--service", required=True)
    parser.add_argument("--fenetre", type=int, default=900, help="fenetre en secondes (3 h maximum)")
    arguments = parser.parse_args()
    if not 60 <= arguments.fenetre <= 3 * 3600:
        parser.error("--fenetre doit etre comprise entre 60 et 10800 secondes")
    base = arguments.url.rstrip("/")
    fin = int(time.time())
    debut = fin - arguments.fenetre
    service = arguments.service.replace('"', "")
    requetes = [
        ("debit global", '{ resource.service.name = "%s" } | rate()' % service),
        ("debit par nom de span", '{ resource.service.name = "%s" } | rate() by (name)' % service),
        ("latence p95", '{ resource.service.name = "%s" } | quantile_over_time(duration, .95)' % service),
    ]
    anomalies = 0
    for nom, requete in requetes:
        try:
            series, points, positifs = resumer(interroger(base, requete, debut, fin, "30s"))
        except urllib.error.HTTPError as erreur:
            corps = erreur.read().decode("utf-8", "replace")
            print("  [ERR] %-22s HTTP %d : %s" % (nom, erreur.code, corps.strip()[:200]))
            if "localblocks" in corps:
                print("        -> activer overrides.defaults.metrics_generator.processors: [local-blocks] dans tempo.yaml")
            anomalies += 1
            continue
        except urllib.error.URLError as erreur:
            print("Tempo injoignable :", erreur.reason, file=sys.stderr)
            return 1
        etat = "OK " if positifs else "ERR"
        if not positifs:
            anomalies += 1
        print("  [%s] %-22s %d serie(s), %d point(s), %d point(s) non nuls" % (etat, nom, series, points, positifs))
    print()
    if anomalies:
        print("Aucune donnee exploitable : envoyer du trafic (scripts/03_generer_trafic.py) et patienter 30 s.")
        return 1
    print("Les metriques TraceQL fonctionnent pour le service %s." % service)
    return 0


if __name__ == "__main__":
    sys.exit(main())
