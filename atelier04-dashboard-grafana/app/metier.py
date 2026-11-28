"""Logique metier clients et commandes - identique a l'atelier 03.

Ce module ne depend pas de Flask. Les fonctions publiques creent des spans metier.
Attributs utiles au dashboard de l'atelier 04 : client.id, commande.id, commande.statut,
commande.montant_ht/_tva/_ttc, app.resultat ("trouve" ou "introuvable"), app.resultat.nombre.
"""
from __future__ import annotations

import os
import random
import re
import threading
import time

from opentelemetry import trace

tracer = trace.get_tracer("atelier03.metier")

TVA = 0.20
MONTANT_MAX = 10000.0
DEVISES_ACCEPTEES = ("EUR", "USD", "MAD")
STATUTS_COMMANDE = ("en_attente", "validee", "expediee", "annulee")
EMAIL_MOTIF = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErreurMetier(Exception):
    """Erreur metier de base : code applicatif et statut HTTP associes."""

    code = "erreur_metier"
    statut_http = 422

    def __init__(self, message, details=None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ErreurValidation(ErreurMetier):
    code = "validation_invalide"
    statut_http = 400


class RessourceIntrouvable(ErreurMetier):
    code = "ressource_introuvable"
    statut_http = 404

    def __init__(self, ressource, identifiant):
        super().__init__("%s %s introuvable" % (ressource, identifiant), {"ressource": ressource, "id": identifiant})


class ConflitMetier(ErreurMetier):
    code = "conflit_metier"
    statut_http = 409


class Depot:
    """Stockage en memoire, protege par un verrou (serveur Flask multi-thread)."""

    def __init__(self):
        self.verrou = threading.Lock()
        self.reinitialiser()

    def reinitialiser(self):
        with self.verrou:
            self.clients = {
                42: {"id": 42, "nom": "Amina Benali", "email": "amina.benali@example.com", "actif": True},
                15: {"id": 15, "nom": "Julien Martin", "email": "julien.martin@example.com", "actif": True},
                7: {"id": 7, "nom": "Karim Haddad", "email": "karim.haddad@example.com", "actif": False},
            }
            self.commandes = {
                1001: {"id": 1001, "client_id": 42, "montant": 249.9, "devise": "EUR", "statut": "validee",
                       "lignes": [{"produit": "REF-CLAVIER-01", "quantite": 1, "prix_unitaire": 89.9},
                                  {"produit": "REF-ECRAN-24", "quantite": 1, "prix_unitaire": 160.0}]},
                1002: {"id": 1002, "client_id": 15, "montant": 49.5, "devise": "EUR", "statut": "en_attente",
                       "lignes": [{"produit": "REF-SOURIS-02", "quantite": 3, "prix_unitaire": 16.5}]},
            }
            self.prochain_client = 100
            self.prochaine_commande = 1003


DEPOT = Depot()


def _facteur_latence():
    try:
        return max(0.0, float(os.environ.get("APP_LATENCE_FACTEUR", "1.0")))
    except ValueError:
        return 1.0


def _simuler_traitement(minimum_ms, maximum_ms):
    """Pause aleatoire pour rendre les durees visibles ; APP_LATENCE_FACTEUR=0 la supprime."""
    facteur = _facteur_latence()
    if facteur > 0:
        time.sleep(random.uniform(minimum_ms, maximum_ms) / 1000.0 * facteur)


def _est_nombre(valeur):
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool)


def valider_client(donnees):
    """Valide le corps d'un POST /clients ; retourne les donnees nettoyees."""
    if not isinstance(donnees, dict):
        raise ErreurValidation("Corps JSON objet requis", {"champ": "corps"})
    erreurs = {}
    nom = donnees.get("nom")
    email = donnees.get("email")
    if not isinstance(nom, str) or not nom.strip():
        erreurs["nom"] = "chaine non vide requise"
    elif len(nom.strip()) > 100:
        erreurs["nom"] = "100 caracteres maximum"
    if not isinstance(email, str) or not EMAIL_MOTIF.match(email.strip()):
        erreurs["email"] = "adresse email valide requise"
    if erreurs:
        raise ErreurValidation("Donnees client invalides", erreurs)
    return {"nom": nom.strip(), "email": email.strip().lower()}


def valider_commande(donnees):
    """Valide le corps d'un POST /commandes ; retourne les donnees nettoyees."""
    if not isinstance(donnees, dict):
        raise ErreurValidation("Corps JSON objet requis", {"champ": "corps"})
    erreurs = {}
    client_id = donnees.get("client_id")
    montant = donnees.get("montant")
    devise = donnees.get("devise", "EUR")
    if not isinstance(client_id, int) or isinstance(client_id, bool) or client_id <= 0:
        erreurs["client_id"] = "entier positif requis"
    if not _est_nombre(montant) or montant <= 0:
        erreurs["montant"] = "nombre strictement positif requis"
    elif montant > MONTANT_MAX:
        erreurs["montant"] = "plafond de %.0f depasse" % MONTANT_MAX
    if devise not in DEVISES_ACCEPTEES:
        erreurs["devise"] = "valeur parmi " + ", ".join(DEVISES_ACCEPTEES)
    if erreurs:
        raise ErreurValidation("Donnees commande invalides", erreurs)
    return {"client_id": client_id, "montant": round(float(montant), 2), "devise": devise}


# ----------------------------------------------------------------- clients

def lister_clients():
    with tracer.start_as_current_span("lister_clients") as span:
        _simuler_traitement(5, 20)
        with DEPOT.verrou:
            clients = [dict(c) for _, c in sorted(DEPOT.clients.items())]
        span.set_attribute("app.resultat.nombre", len(clients))
        return clients


def _rechercher_client(client_id):
    with tracer.start_as_current_span("rechercher_client") as span:
        span.set_attribute("client.id", client_id)
        _simuler_traitement(10, 40)
        with DEPOT.verrou:
            client = DEPOT.clients.get(client_id)
            client = dict(client) if client else None
        if client is None:
            span.set_attribute("app.resultat", "introuvable")
            raise RessourceIntrouvable("client", client_id)
        span.set_attribute("app.resultat", "trouve")
        return client


def recuperer_client(client_id):
    with tracer.start_as_current_span("recuperer_client") as span:
        span.set_attribute("client.id", client_id)
        return _rechercher_client(client_id)


def creer_client(donnees):
    with tracer.start_as_current_span("creer_client") as span:
        with tracer.start_as_current_span("valider_client") as valider:
            _simuler_traitement(2, 8)
            propres = valider_client(donnees)
            valider.set_attribute("app.champs.valides", 2)
        with tracer.start_as_current_span("verifier_unicite_email") as unicite:
            _simuler_traitement(5, 15)
            with DEPOT.verrou:
                existe = any(c["email"] == propres["email"] for c in DEPOT.clients.values())
            unicite.set_attribute("app.email.deja_utilise", existe)
            if existe:
                raise ConflitMetier("Email deja utilise", {"email": propres["email"]})
        with tracer.start_as_current_span("enregistrer_client") as enregistrer:
            _simuler_traitement(10, 30)
            with DEPOT.verrou:
                client_id = DEPOT.prochain_client
                DEPOT.prochain_client += 1
                client = {"id": client_id, "nom": propres["nom"], "email": propres["email"], "actif": True}
                DEPOT.clients[client_id] = client
            enregistrer.set_attribute("client.id", client_id)
        span.set_attribute("client.id", client_id)
        return dict(client)


# --------------------------------------------------------------- commandes

def _calculer_montant(commande):
    with tracer.start_as_current_span("calculer_montant") as span:
        _simuler_traitement(5, 15)
        ht = round(float(commande["montant"]), 2)
        tva = round(ht * TVA, 2)
        ttc = round(ht + tva, 2)
        span.set_attribute("commande.montant_ht", ht)
        span.set_attribute("commande.montant_tva", tva)
        span.set_attribute("commande.montant_ttc", ttc)
        span.set_attribute("commande.devise", commande["devise"])
        return {"ht": ht, "tva": tva, "ttc": ttc, "devise": commande["devise"]}


def _rechercher_commande(commande_id):
    with tracer.start_as_current_span("rechercher_commande") as span:
        span.set_attribute("commande.id", commande_id)
        _simuler_traitement(15, 50)
        with DEPOT.verrou:
            commande = DEPOT.commandes.get(commande_id)
            commande = dict(commande) if commande else None
        if commande is None:
            span.set_attribute("app.resultat", "introuvable")
            raise RessourceIntrouvable("commande", commande_id)
        span.set_attribute("app.resultat", "trouve")
        return commande


def _verifier_statut(commande):
    with tracer.start_as_current_span("verifier_statut") as span:
        _simuler_traitement(3, 10)
        statut = commande["statut"]
        span.set_attribute("commande.statut", statut)
        if statut not in STATUTS_COMMANDE:
            raise ErreurMetier("Statut de commande inconnu", {"statut": statut})
        return {"statut": statut, "modifiable": statut == "en_attente"}


def recuperer_commande(commande_id):
    """Hierarchie : recuperer_commande > rechercher_commande, verifier_statut, calculer_montant."""
    with tracer.start_as_current_span("recuperer_commande") as span:
        span.set_attribute("commande.id", commande_id)
        commande = _rechercher_commande(commande_id)
        etat = _verifier_statut(commande)
        montants = _calculer_montant(commande)
        span.set_attribute("commande.statut", commande["statut"])
        resultat = dict(commande)
        resultat["modifiable"] = etat["modifiable"]
        resultat["montants"] = montants
        return resultat


def lister_commandes():
    with tracer.start_as_current_span("lister_commandes") as span:
        _simuler_traitement(10, 30)
        with DEPOT.verrou:
            commandes = [dict(c) for _, c in sorted(DEPOT.commandes.items())]
        span.set_attribute("app.resultat.nombre", len(commandes))
        return commandes


def _verifier_client_actif(client_id):
    with tracer.start_as_current_span("verifier_client_actif") as span:
        span.set_attribute("client.id", client_id)
        client = _rechercher_client(client_id)
        span.set_attribute("client.actif", client["actif"])
        if not client["actif"]:
            raise ConflitMetier("Client inactif : commande refusee", {"client_id": client_id})
        return client


def creer_commande(donnees):
    with tracer.start_as_current_span("creer_commande") as span:
        with tracer.start_as_current_span("valider_commande_entree"):
            _simuler_traitement(2, 8)
            propres = valider_commande(donnees)
        span.set_attribute("client.id", propres["client_id"])
        _verifier_client_actif(propres["client_id"])
        montants = _calculer_montant(propres)
        with tracer.start_as_current_span("enregistrer_commande") as enregistrer:
            _simuler_traitement(10, 30)
            with DEPOT.verrou:
                commande_id = DEPOT.prochaine_commande
                DEPOT.prochaine_commande += 1
                commande = {"id": commande_id, "client_id": propres["client_id"], "montant": propres["montant"],
                            "devise": propres["devise"], "statut": "en_attente", "lignes": []}
                DEPOT.commandes[commande_id] = commande
            enregistrer.set_attribute("commande.id", commande_id)
            enregistrer.set_attribute("commande.statut", "en_attente")
        span.set_attribute("commande.id", commande_id)
        resultat = dict(commande)
        resultat["montants"] = montants
        return resultat
