"""Generateur de trafic : alimente le dashboard avec des requetes realistes.

Exemples (Flask lance en mode OTLP, voir le support) :
    python scripts/03_generer_trafic.py --duree 120 --rps 3 --avec-demo
    python scripts/03_generer_trafic.py --scenario erreurs --duree 90
    python scripts/03_generer_trafic.py --scenario lent --duree 90

Scenarios : normal, erreurs (beaucoup de 404/400/409 et quelques 500), lent (reponses lentes), mixte.
Bibliotheque standard uniquement.
"""
import argparse
import collections
import json
import os
import random
import subprocess
import sys
import time
import urllib.error
import urllib.request

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COMPTEUR = [0]


def get(chemin):
    return lambda: ("GET", chemin, None)


def nouveau_client():
    COMPTEUR[0] += 1
    return ("POST", "/clients", {"nom": "Client %d" % COMPTEUR[0], "email": "client%d-%d@example.com" % (COMPTEUR[0], int(time.time() * 1000))})


def nouvelle_commande():
    return ("POST", "/commandes", {"client_id": random.choice([42, 15]), "montant": round(random.uniform(20, 900), 2)})


def lent():
    return ("GET", "/simuler/lent?ms=%d" % random.randint(300, 1200), None)


NORMAL = [
    (2, get("/")), (2, get("/health")), (4, get("/clients")), (4, get("/clients/42")), (2, get("/clients/15")),
    (4, get("/commandes")), (4, get("/commandes/1001")), (3, get("/commandes/1002")),
    (2, nouveau_client), (3, nouvelle_commande),
]
ERREURS_COURANTES = [
    (2, get("/clients/9999")), (2, get("/commandes/9999")), (1, get("/inexistant")),
    (1, lambda: ("POST", "/clients", {"nom": "", "email": "invalide"})),
    (1, lambda: ("POST", "/commandes", {"client_id": 7, "montant": 10})),
    (1, lambda: ("POST", "/commandes", {"client_id": 42, "montant": -5})),
]
SCENARIOS = {
    "normal": NORMAL + [(poids // 2 or 1, f) for poids, f in ERREURS_COURANTES],
    "erreurs": NORMAL[:6] + [(poids * 3, f) for poids, f in ERREURS_COURANTES] + [(3, get("/simuler/erreur"))],
    "lent": NORMAL + [(5, lent)],
    "mixte": NORMAL + ERREURS_COURANTES + [(2, get("/simuler/erreur")), (3, lent)],
}


def envoyer(base, methode, chemin, corps):
    donnees = None if corps is None else json.dumps(corps).encode("utf-8")
    entetes = {"Content-Type": "application/json"} if corps is not None else {}
    requete = urllib.request.Request(base + chemin, data=donnees, headers=entetes, method=methode)
    try:
        with urllib.request.urlopen(requete, timeout=10) as reponse:
            reponse.read()
            return reponse.status
    except urllib.error.HTTPError as erreur:
        erreur.read()
        return erreur.code


def lancer_demo(arguments):
    commande = [sys.executable, "-m", "app.demo", "--type", random.choice(["standard", "standard", "express"]),
                "--produit", random.choice(["REF-CLAVIER-01", "REF-ECRAN-24", "REF-SOURIS-02"]),
                "--quantite", str(random.randint(1, 3))]
    if random.random() < (0.3 if arguments.scenario == "erreurs" else 0.1):
        commande.append("--echec-stock")
    return subprocess.run(commande, cwd=RACINE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere du trafic vers l'API Flask de l'atelier")
    parser.add_argument("--url", default="http://127.0.0.1:5000")
    parser.add_argument("--duree", type=int, default=120, help="duree en secondes")
    parser.add_argument("--rps", type=float, default=3.0, help="requetes par seconde (approximatif)")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="normal")
    parser.add_argument("--avec-demo", action="store_true", help="lance aussi le programme app.demo toutes les 10 s")
    parser.add_argument("--graine", type=int, default=None)
    arguments = parser.parse_args(argv)
    if arguments.duree < 1 or arguments.rps <= 0:
        parser.error("--duree doit etre >= 1 et --rps > 0")
    if arguments.graine is not None:
        random.seed(arguments.graine)
    base = arguments.url.rstrip("/")
    poids = [p for p, _ in SCENARIOS[arguments.scenario]]
    fabriques = [f for _, f in SCENARIOS[arguments.scenario]]

    statuts = collections.Counter()
    demos = collections.Counter()
    echecs_consecutifs = 0
    debut = time.monotonic()
    prochaine_demo = debut
    print("Trafic %s pendant %d s vers %s (Ctrl+C pour arreter)" % (arguments.scenario, arguments.duree, base))
    try:
        while time.monotonic() - debut < arguments.duree:
            demarrage = time.monotonic()
            methode, chemin, corps = random.choices(fabriques, weights=poids, k=1)[0]()
            try:
                statuts[envoyer(base, methode, chemin, corps)] += 1
                echecs_consecutifs = 0
            except (urllib.error.URLError, OSError) as erreur:
                echecs_consecutifs += 1
                statuts["connexion"] += 1
                if echecs_consecutifs >= 5:
                    print("Service injoignable (%s) : lancer d'abord python -m app.flask_app" % getattr(erreur, "reason", erreur), file=sys.stderr)
                    return 1
            if arguments.avec_demo and time.monotonic() >= prochaine_demo:
                demos["code_%d" % lancer_demo(arguments)] += 1
                prochaine_demo = time.monotonic() + 10
            reste = 1.0 / arguments.rps - (time.monotonic() - demarrage)
            if reste > 0:
                time.sleep(reste)
    except KeyboardInterrupt:
        print("Interrompu.")
    total = sum(statuts.values())
    print("Requetes envoyees : %d en %.0f s" % (total, time.monotonic() - debut))
    for statut, nombre in sorted(statuts.items(), key=lambda e: str(e[0])):
        print("  HTTP %-10s %d" % (statut, nombre))
    if demos:
        print("Traitements de commande (app.demo) :", dict(demos))
    return 0


if __name__ == "__main__":
    sys.exit(main())
