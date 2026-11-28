"""Interroge l'API de Tempo pour verifier que des traces (et leurs attributs) ont ete recues.

Usage :
    python scripts/04_verifier_traces_tempo.py --service atelier05-flask
    python scripts/04_verifier_traces_tempo.py --traceql '{ status = error }'
    python scripts/04_verifier_traces_tempo.py --traceql '{ span.app.erreur.attendue = true }'
    python scripts/04_verifier_traces_tempo.py --trace-id <32 caracteres hexadecimaux>
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request


def appeler(url, timeout=10):
    requete = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(requete, timeout=timeout) as reponse:
        return json.load(reponse)


def compter_spans(objet):
    """Compte recursivement les objets portant un spanId (format JSON OTLP, quelle que soit la version)."""
    if isinstance(objet, dict):
        return (1 if "spanId" in objet else 0) + sum(compter_spans(v) for v in objet.values())
    if isinstance(objet, list):
        return sum(compter_spans(v) for v in objet)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Verifier la reception des traces dans Tempo")
    parser.add_argument("--url", default="http://127.0.0.1:3200")
    parser.add_argument("--service", help="valeur de service.name a rechercher")
    parser.add_argument("--traceql", help="requete TraceQL complete, par exemple '{ status = error }'")
    parser.add_argument("--trace-id", help="identifiant de trace (32 hexa)")
    parser.add_argument("--attente", type=int, default=60, help="duree maximale d'attente en secondes")
    parser.add_argument("--fenetre", type=int, default=3600, help="fenetre de recherche en secondes")
    arguments = parser.parse_args()
    choix = [bool(arguments.service), bool(arguments.traceql), bool(arguments.trace_id)]
    if sum(choix) != 1:
        parser.error("Choisir exactement une option parmi --service, --traceql et --trace-id")
    base = arguments.url.rstrip("/")
    limite = time.monotonic() + arguments.attente

    if arguments.trace_id:
        if not re.fullmatch(r"[0-9a-fA-F]{32}", arguments.trace_id):
            parser.error("--trace-id doit contenir 32 caracteres hexadecimaux")
        while True:
            try:
                trace = appeler(base + "/api/traces/" + arguments.trace_id.lower())
                print("Trace %s trouvee : %d span(s)" % (arguments.trace_id.lower(), compter_spans(trace)))
                return 0
            except urllib.error.HTTPError as erreur:
                if erreur.code != 404:
                    print("Erreur HTTP", erreur.code, file=sys.stderr)
                    return 1
            except urllib.error.URLError as erreur:
                print("Tempo injoignable :", erreur.reason, file=sys.stderr)
                return 1
            if time.monotonic() >= limite:
                print("Trace absente apres %d s" % arguments.attente, file=sys.stderr)
                return 1
            time.sleep(3)

    requete = arguments.traceql or '{ resource.service.name = "%s" }' % arguments.service.replace('"', "")
    while True:
        fin = int(time.time())
        parametres = urllib.parse.urlencode({"q": requete, "limit": 10, "start": fin - arguments.fenetre, "end": fin + 60})
        try:
            resultat = appeler(base + "/api/search?" + parametres)
        except urllib.error.HTTPError as erreur:
            print("Requete refusee (HTTP %d) : %s" % (erreur.code, erreur.read().decode("utf-8", "replace")[:300]), file=sys.stderr)
            return 1
        except urllib.error.URLError as erreur:
            print("Tempo injoignable :", getattr(erreur, "reason", erreur), file=sys.stderr)
            return 1
        traces = resultat.get("traces", [])
        if traces:
            print("%d trace(s) pour %s" % (len(traces), requete))
            for trace in traces:
                print("  %s  racine=%s  duree=%s ms" % (trace.get("traceID"), trace.get("rootTraceName"), trace.get("durationMs", "?")))
            return 0
        if time.monotonic() >= limite:
            print("Aucune trace pour %s apres %d s" % (requete, arguments.attente), file=sys.stderr)
            return 1
        print("En attente de traces...", flush=True)
        time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
