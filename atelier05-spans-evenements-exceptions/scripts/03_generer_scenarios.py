"""Genere des scenarios d'erreurs et de paiements vers l'API Flask de l'atelier 05.

Exemples (Flask lance en mode OTLP) :
    python scripts/03_generer_scenarios.py --scenario normal --duree 120
    python scripts/03_generer_scenarios.py --scenario refus --duree 90
    python scripts/03_generer_scenarios.py --scenario panne --duree 90

Scenarios : normal (surtout des succes), refus (paiements refuses et erreurs metier attendues),
panne (delais de la passerelle de paiement : erreurs inattendues), mixte.
Bibliotheque standard uniquement.
"""
import argparse
import collections
import json
import random
import sys
import time
import urllib.error
import urllib.request

CARTE = "4242424242424242"
COMPTEUR = [0]


class Client:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.statuts = collections.Counter()

    def appeler(self, methode, chemin, corps=None):
        donnees = None if corps is None else json.dumps(corps).encode("utf-8")
        entetes = {"Content-Type": "application/json"} if corps is not None else {}
        requete = urllib.request.Request(self.base + chemin, data=donnees, headers=entetes, method=methode)
        try:
            with urllib.request.urlopen(requete, timeout=15) as reponse:
                contenu = reponse.read()
                self.statuts[reponse.status] += 1
                return reponse.status, contenu
        except urllib.error.HTTPError as erreur:
            contenu = erreur.read()
            self.statuts[erreur.code] += 1
            return erreur.code, contenu


def lecture(client):
    client.appeler("GET", random.choice(["/", "/health", "/clients", "/clients/42", "/commandes", "/commandes/1001"]))


def creation_client(client):
    COMPTEUR[0] += 1
    client.appeler("POST", "/clients", {"nom": "Client %d" % COMPTEUR[0], "email": "c%d-%d@example.com" % (COMPTEUR[0], int(time.time() * 1000))})


def commande_puis_paiement(mode):
    def action(client):
        statut, contenu = client.appeler("POST", "/commandes", {"client_id": random.choice([42, 15]), "montant": round(random.uniform(20, 900), 2)})
        if statut == 201:
            identifiant = json.loads(contenu)["data"]["id"]
            client.appeler("POST", "/commandes/%d/payer" % identifiant, {"carte": CARTE, "simuler": mode})
    return action


def erreur_attendue(client):
    random.choice([
        lambda: client.appeler("GET", "/clients/9999"),
        lambda: client.appeler("GET", "/commandes/9999"),
        lambda: client.appeler("GET", "/inexistant"),
        lambda: client.appeler("POST", "/clients", {"nom": "", "email": "invalide"}),
        lambda: client.appeler("POST", "/commandes", {"client_id": 7, "montant": 10}),
        lambda: client.appeler("POST", "/commandes/1001/payer", {"carte": CARTE}),
    ])()


SCENARIOS = {
    "normal": [(8, lecture), (2, creation_client), (4, commande_puis_paiement("ok")), (1, erreur_attendue)],
    "refus": [(4, lecture), (6, commande_puis_paiement("refus")), (4, erreur_attendue), (2, commande_puis_paiement("ok"))],
    "panne": [(4, lecture), (6, commande_puis_paiement("timeout")), (2, erreur_attendue), (3, commande_puis_paiement("ok"))],
    "mixte": [(5, lecture), (2, creation_client), (3, commande_puis_paiement("ok")), (2, commande_puis_paiement("refus")),
              (2, commande_puis_paiement("timeout")), (3, erreur_attendue)],
}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere des scenarios vers l'API Flask de l'atelier 05")
    parser.add_argument("--url", default="http://127.0.0.1:5000")
    parser.add_argument("--duree", type=int, default=120, help="duree en secondes")
    parser.add_argument("--pause", type=float, default=0.3, help="pause entre deux actions, en secondes")
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="normal")
    parser.add_argument("--graine", type=int, default=None)
    arguments = parser.parse_args(argv)
    if arguments.duree < 1 or arguments.pause < 0:
        parser.error("--duree doit etre >= 1 et --pause >= 0")
    if arguments.graine is not None:
        random.seed(arguments.graine)
    client = Client(arguments.url)
    poids = [p for p, _ in SCENARIOS[arguments.scenario]]
    actions = [a for _, a in SCENARIOS[arguments.scenario]]
    echecs = 0
    debut = time.monotonic()
    print("Scenario %s pendant %d s vers %s (Ctrl+C pour arreter)" % (arguments.scenario, arguments.duree, client.base))
    try:
        while time.monotonic() - debut < arguments.duree:
            try:
                random.choices(actions, weights=poids, k=1)[0](client)
                echecs = 0
            except (urllib.error.URLError, OSError) as erreur:
                echecs += 1
                if echecs >= 5:
                    print("Service injoignable (%s) : lancer d'abord python -m app.flask_app" % getattr(erreur, "reason", erreur), file=sys.stderr)
                    return 1
            time.sleep(arguments.pause)
    except KeyboardInterrupt:
        print("Interrompu.")
    print("Requetes envoyees : %d en %.0f s" % (sum(client.statuts.values()), time.monotonic() - debut))
    for statut, nombre in sorted(client.statuts.items()):
        print("  HTTP %s : %d" % (statut, nombre))
    return 0


if __name__ == "__main__":
    sys.exit(main())
