"""Interroge l'API de Loki : logs par requete LogQL ou par identifiant de trace.

    python scripts/05_verifier_logs_loki.py --logql '{service_name="atelier06-flask"}'
    python scripts/05_verifier_logs_loki.py --trace-id <32 hexa>
    python scripts/05_verifier_logs_loki.py --trace-id <32 hexa> --flux '{job="atelier06-fichier"}'

Par defaut, --trace-id filtre les logs OTLP : {service_name="atelier06-flask"} | trace_id="<id>".
Les logs du fichier JSON se filtrent sur le texte : --flux '{job="atelier06-fichier"}' (filtre de ligne).
"""
import argparse
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

FLUX_OTLP = '{service_name="atelier06-flask"}'


def requete_loki(base, logql, fenetre, limite_lignes):
    fin = time.time_ns()
    parametres = urllib.parse.urlencode({"query": logql, "limit": limite_lignes, "direction": "backward",
                                         "start": fin - fenetre * 1_000_000_000, "end": fin})
    with urllib.request.urlopen(base + "/loki/api/v1/query_range?" + parametres, timeout=15) as reponse:
        return json.load(reponse)


def main():
    parser = argparse.ArgumentParser(description="Verifier la reception des logs dans Loki")
    parser.add_argument("--url", default="http://127.0.0.1:3100")
    parser.add_argument("--logql", help="requete LogQL complete")
    parser.add_argument("--trace-id", help="identifiant de trace (32 hexa)")
    parser.add_argument("--flux", default=FLUX_OTLP, help="selecteur de flux utilise avec --trace-id")
    parser.add_argument("--attente", type=int, default=60)
    parser.add_argument("--fenetre", type=int, default=3600, help="fenetre de recherche en secondes")
    parser.add_argument("--lignes", type=int, default=20)
    arguments = parser.parse_args()
    if bool(arguments.logql) == bool(arguments.trace_id):
        parser.error("Choisir exactement une option parmi --logql et --trace-id")
    if arguments.trace_id:
        if not re.fullmatch(r"[0-9a-fA-F]{32}", arguments.trace_id):
            parser.error("--trace-id doit contenir 32 caracteres hexadecimaux")
        identifiant = arguments.trace_id.lower()
        if arguments.flux == FLUX_OTLP:
            logql = '%s | trace_id="%s"' % (arguments.flux, identifiant)
        else:
            logql = '%s |= "%s"' % (arguments.flux, identifiant)
    else:
        logql = arguments.logql
    base = arguments.url.rstrip("/")
    limite = time.monotonic() + arguments.attente
    while True:
        try:
            resultat = requete_loki(base, logql, arguments.fenetre, arguments.lignes)
        except urllib.error.HTTPError as erreur:
            print("Requete refusee (HTTP %d) : %s" % (erreur.code, erreur.read().decode("utf-8", "replace")[:300]), file=sys.stderr)
            return 1
        except urllib.error.URLError as erreur:
            print("Loki injoignable :", getattr(erreur, "reason", erreur), file=sys.stderr)
            return 1
        flux = resultat.get("data", {}).get("result", [])
        total = sum(len(f.get("values", [])) for f in flux)
        if total:
            print("%d ligne(s) pour %s" % (total, logql))
            for entree in flux:
                for horodatage, ligne in entree.get("values", [])[: arguments.lignes]:
                    print("  %s  %s" % (horodatage, ligne[:160]))
            return 0
        if time.monotonic() >= limite:
            print("Aucun log pour %s apres %d s" % (logql, arguments.attente), file=sys.stderr)
            return 1
        print("En attente de logs...", flush=True)
        time.sleep(3)


if __name__ == "__main__":
    sys.exit(main())
