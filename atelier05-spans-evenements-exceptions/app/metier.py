"""Logique metier clients et commandes, instrumentee avec les aides de l'atelier 05.

Par rapport a l'atelier 04 :
- chaque operation utilise ``span_metier`` (politique d'erreurs unique) ;
- des jalons (evenements) jalonnent les etapes importantes ;
- une nouvelle operation, ``payer_commande``, appelle une passerelle de paiement simulee (span de type CLIENT),
  avec nouvelle tentative, erreur attendue (refus) et erreur inattendue (delai depasse).
"""
from __future__ import annotations

import os
import random
import re
import threading
import time

from opentelemetry import trace
from opentelemetry.trace import SpanKind

from app.instrumentation import ajouter_attributs, jalon, span_metier

tracer = trace.get_tracer("atelier05.metier")

TVA = 0.20
MONTANT_MAX = 10000.0
DEVISES_ACCEPTEES = ("EUR", "USD", "MAD")
STATUTS_COMMANDE = ("en_attente", "payee", "validee", "expediee", "annulee")
MODES_PAIEMENT = ("ok", "refus", "timeout")
TENTATIVES_PAIEMENT = 2
EMAIL_MOTIF = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ErreurMetier(Exception):
    """Erreur metier ATTENDUE : code applicatif et statut HTTP associes."""

    attendue = True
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


class PaiementRefuse(ErreurMetier):
    code = "paiement_refuse"
    statut_http = 402


class PasserelleIndisponible(Exception):
    """Panne de la passerelle de paiement : erreur INATTENDUE (pas d'attribut ``attendue``)."""

    code = "passerelle_indisponible"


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
                1001: {"id": 1001, "client_id": 42, "montant": 249.9, "devise": "EUR", "statut": "validee", "lignes": []},
                1002: {"id": 1002, "client_id": 15, "montant": 49.5, "devise": "EUR", "statut": "en_attente", "lignes": []},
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
    """Pause aleatoire ; APP_LATENCE_FACTEUR=0 la supprime (tests)."""
    facteur = _facteur_latence()
    if facteur > 0:
        time.sleep(random.uniform(minimum_ms, maximum_ms) / 1000.0 * facteur)


def _est_nombre(valeur):
    return isinstance(valeur, (int, float)) and not isinstance(valeur, bool)


def valider_client(donnees):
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


def valider_paiement(donnees):
    if not isinstance(donnees, dict):
        raise ErreurValidation("Corps JSON objet requis", {"champ": "corps"})
    erreurs = {}
    carte = donnees.get("carte")
    mode = donnees.get("simuler", "ok")
    if not isinstance(carte, str) or not re.fullmatch(r"\d{12,19}", carte):
        erreurs["carte"] = "numero de 12 a 19 chiffres requis"
    if mode not in MODES_PAIEMENT:
        erreurs["simuler"] = "valeur parmi " + ", ".join(MODES_PAIEMENT)
    if erreurs:
        raise ErreurValidation("Donnees de paiement invalides", erreurs)
    return {"carte": carte, "mode": mode}


# ----------------------------------------------------------------- clients

def lister_clients():
    with span_metier(tracer, "lister_clients") as span:
        _simuler_traitement(5, 20)
        with DEPOT.verrou:
            clients = [dict(c) for _, c in sorted(DEPOT.clients.items())]
        ajouter_attributs(span, {"app.resultat.nombre": len(clients)})
        return clients


def _rechercher_client(client_id):
    with span_metier(tracer, "rechercher_client", attributs={"client.id": client_id}) as span:
        _simuler_traitement(10, 40)
        with DEPOT.verrou:
            client = DEPOT.clients.get(client_id)
            client = dict(client) if client else None
        if client is None:
            ajouter_attributs(span, {"app.resultat": "introuvable"})
            raise RessourceIntrouvable("client", client_id)
        ajouter_attributs(span, {"app.resultat": "trouve"})
        return client


def recuperer_client(client_id):
    with span_metier(tracer, "recuperer_client", attributs={"client.id": client_id}):
        return _rechercher_client(client_id)


def creer_client(donnees):
    with span_metier(tracer, "creer_client") as span:
        with span_metier(tracer, "valider_client"):
            _simuler_traitement(2, 8)
            propres = valider_client(donnees)
        with span_metier(tracer, "verifier_unicite_email") as unicite:
            _simuler_traitement(5, 15)
            with DEPOT.verrou:
                existe = any(c["email"] == propres["email"] for c in DEPOT.clients.values())
            ajouter_attributs(unicite, {"app.email.deja_utilise": existe})
            if existe:
                raise ConflitMetier("Email deja utilise", {"email": propres["email"]})
        with span_metier(tracer, "enregistrer_client") as enregistrer:
            _simuler_traitement(10, 30)
            with DEPOT.verrou:
                client_id = DEPOT.prochain_client
                DEPOT.prochain_client += 1
                client = {"id": client_id, "nom": propres["nom"], "email": propres["email"], "actif": True}
                DEPOT.clients[client_id] = client
            ajouter_attributs(enregistrer, {"client.id": client_id})
            jalon(enregistrer, "client.enregistre", {"client.id": client_id})
        ajouter_attributs(span, {"client.id": client_id})
        return dict(client)


# --------------------------------------------------------------- commandes

def _calculer_montant(commande):
    with span_metier(tracer, "calculer_montant") as span:
        _simuler_traitement(5, 15)
        ht = round(float(commande["montant"]), 2)
        tva = round(ht * TVA, 2)
        ttc = round(ht + tva, 2)
        ajouter_attributs(span, {"commande.montant_ht": ht, "commande.montant_tva": tva,
                                 "commande.montant_ttc": ttc, "commande.devise": commande["devise"]})
        return {"ht": ht, "tva": tva, "ttc": ttc, "devise": commande["devise"]}


def _rechercher_commande(commande_id):
    with span_metier(tracer, "rechercher_commande", attributs={"commande.id": commande_id}) as span:
        _simuler_traitement(15, 50)
        with DEPOT.verrou:
            commande = DEPOT.commandes.get(commande_id)
            commande = dict(commande) if commande else None
        if commande is None:
            ajouter_attributs(span, {"app.resultat": "introuvable"})
            raise RessourceIntrouvable("commande", commande_id)
        ajouter_attributs(span, {"app.resultat": "trouve"})
        return commande


def _verifier_statut(commande):
    with span_metier(tracer, "verifier_statut") as span:
        _simuler_traitement(3, 10)
        statut = commande["statut"]
        ajouter_attributs(span, {"commande.statut": statut})
        if statut not in STATUTS_COMMANDE:
            raise ErreurMetier("Statut de commande inconnu", {"statut": statut})
        return {"statut": statut, "modifiable": statut == "en_attente"}


def recuperer_commande(commande_id):
    with span_metier(tracer, "recuperer_commande", attributs={"commande.id": commande_id}) as span:
        commande = _rechercher_commande(commande_id)
        etat = _verifier_statut(commande)
        montants = _calculer_montant(commande)
        ajouter_attributs(span, {"commande.statut": commande["statut"]})
        resultat = dict(commande)
        resultat["modifiable"] = etat["modifiable"]
        resultat["montants"] = montants
        return resultat


def lister_commandes():
    with span_metier(tracer, "lister_commandes") as span:
        _simuler_traitement(10, 30)
        with DEPOT.verrou:
            commandes = [dict(c) for _, c in sorted(DEPOT.commandes.items())]
        ajouter_attributs(span, {"app.resultat.nombre": len(commandes)})
        return commandes


def _verifier_client_actif(client_id):
    with span_metier(tracer, "verifier_client_actif", attributs={"client.id": client_id}) as span:
        client = _rechercher_client(client_id)
        ajouter_attributs(span, {"client.actif": client["actif"]})
        if not client["actif"]:
            raise ConflitMetier("Client inactif : commande refusee", {"client_id": client_id})
        return client


def creer_commande(donnees):
    """Quatre jalons : entree validee, client verifie, montant calcule, commande enregistree."""
    with span_metier(tracer, "creer_commande") as span:
        with span_metier(tracer, "valider_commande_entree"):
            _simuler_traitement(2, 8)
            propres = valider_commande(donnees)
        ajouter_attributs(span, {"client.id": propres["client_id"], "commande.devise": propres["devise"]})
        jalon(span, "commande.entree_validee", {"commande.montant": propres["montant"], "commande.devise": propres["devise"]})
        _verifier_client_actif(propres["client_id"])
        jalon(span, "client.verifie", {"client.id": propres["client_id"], "client.actif": True})
        montants = _calculer_montant(propres)
        jalon(span, "montant.calcule", {"commande.montant_ttc": montants["ttc"]})
        with span_metier(tracer, "enregistrer_commande") as enregistrer:
            _simuler_traitement(10, 30)
            with DEPOT.verrou:
                commande_id = DEPOT.prochaine_commande
                DEPOT.prochaine_commande += 1
                commande = {"id": commande_id, "client_id": propres["client_id"], "montant": propres["montant"],
                            "devise": propres["devise"], "statut": "en_attente", "lignes": []}
                DEPOT.commandes[commande_id] = commande
            ajouter_attributs(enregistrer, {"commande.id": commande_id, "commande.statut": "en_attente"})
        ajouter_attributs(span, {"commande.id": commande_id})
        jalon(span, "commande.enregistree", {"commande.id": commande_id})
        resultat = dict(commande)
        resultat["montants"] = montants
        return resultat


# ---------------------------------------------------------------- paiement

def _autoriser_paiement(commande, carte, mode):
    """Appel sortant vers la passerelle de paiement (simulee) : span de type CLIENT, avec reessai."""
    with span_metier(tracer, "paiement.autoriser", kind=SpanKind.CLIENT,
                     attributs={"peer.service": "passerelle-paiement", "paiement.montant": commande["montant"],
                                "paiement.devise": commande["devise"], "paiement.mode_simule": mode,
                                "paiement.carte": carte,
                                "paiement.derniers_chiffres": carte[-4:]}) as span:
        for tentative in range(1, TENTATIVES_PAIEMENT + 1):
            jalon(span, "paiement.demande_envoyee", {"paiement.tentative": tentative})
            _simuler_traitement(30, 90)
            if mode == "timeout":
                if tentative < TENTATIVES_PAIEMENT:
                    jalon(span, "paiement.nouvelle_tentative", {"paiement.tentative": tentative, "raison": "delai_depasse"})
                    continue
                ajouter_attributs(span, {"paiement.tentatives": tentative})
                raise PasserelleIndisponible("passerelle de paiement : delai depasse apres %d tentatives" % tentative)
            if mode == "refus":
                ajouter_attributs(span, {"paiement.tentatives": tentative})
                raise PaiementRefuse("paiement refuse par la banque", {"motif": "fonds_insuffisants"})
            jalon(span, "paiement.reponse_recue", {"paiement.tentative": tentative, "paiement.autorise": True})
            ajouter_attributs(span, {"paiement.tentatives": tentative})
            return {"autorise": True, "tentatives": tentative}


def payer_commande(commande_id, donnees):
    """Hierarchie : payer_commande > rechercher_commande, verifier_statut, paiement.autoriser (CLIENT)."""
    with span_metier(tracer, "payer_commande", attributs={"commande.id": commande_id}) as span:
        with span_metier(tracer, "valider_paiement"):
            _simuler_traitement(2, 6)
            paiement = valider_paiement(donnees)
        commande = _rechercher_commande(commande_id)
        etat = _verifier_statut(commande)
        if not etat["modifiable"]:
            raise ConflitMetier("Commande deja traitee : paiement impossible", {"statut": commande["statut"]})
        _autoriser_paiement(commande, paiement["carte"], paiement["mode"])
        with DEPOT.verrou:
            DEPOT.commandes[commande_id]["statut"] = "payee"
        ajouter_attributs(span, {"commande.statut": "payee"})
        jalon(span, "commande.payee", {"commande.id": commande_id})
        return {"commande_id": commande_id, "statut": "payee", "montant": commande["montant"], "devise": commande["devise"]}
