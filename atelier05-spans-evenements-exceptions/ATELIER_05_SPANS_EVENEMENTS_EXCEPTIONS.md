# Atelier 05 — Maîtriser spans, attributs, événements et exceptions

## 0. Fiche de l'atelier

| Élément | Contenu |
|---|---|
| Public | Participants ayant suivi les ateliers 03 et 04 (instrumentation Python et Flask, Alloy, Tempo, Grafana) |
| Durée proposée | 5 à 6 heures, exercices compris. Les chapitres 1 à 8 se font sans Docker |
| Système | Ubuntu 24.04, Python 3.12 ; Docker Engine et Compose V2 à partir du chapitre 9 |
| Nouveauté | Un module de référence, `app/instrumentation.py`, qui fixe les règles pour les attributs, les événements et les erreurs ; sept laboratoires ; des tests qui lisent les spans en mémoire |
| Résultat | Une API Flask dont chaque span respecte une politique d'erreurs unique, un dashboard d'erreurs, et la capacité de vérifier ses spans par des tests |

### Objectifs

À la fin de l'atelier, vous saurez :

1. Décrire l'anatomie complète d'un span : nom, genre, contexte, parent, horodatages, attributs, événements, liens, statut.
2. Distinguer le span courant, `start_span`, `use_span`, et renommer un span.
3. Choisir les types, les noms et le contenu des **attributs** ; éviter les valeurs invalides, les clés incohérentes, les secrets et l'explosion de cardinalité.
4. Poser des **événements** utiles et décider entre un événement, un attribut et un span enfant.
5. Maîtriser le **statut** (`UNSET`, `OK`, `ERROR`) et l'enregistrement des **exceptions**, automatique ou manuel.
6. Appliquer une **politique d'erreurs** : erreurs attendues (métier) contre erreurs inattendues (pannes).
7. Utiliser les **liens** entre spans et le **genre** de span (`SERVER`, `CLIENT`, `CONSUMER`...).
8. Propager le contexte vers des threads et des pools.
9. **Tester** des spans avec `InMemorySpanExporter`, sans collecteur.
10. Lire dans Grafana les erreurs et les événements produits.

### Ce que cet atelier reprend

L'atelier est un projet autonome : il contient `app/telemetry.py` (inchangé), une version instrumentée de `app/metier.py` et `app/flask_app.py` (l'API des ateliers 03 et 04, plus une route de paiement), et la pile Docker de l'atelier 04 (même configuration de Tempo). Les points nouveaux sont signalés « NOUVEAU ».

### Arborescence

```text
atelier05-spans-evenements-exceptions/
├── README.md                                       plan de route
├── ATELIER_05_SPANS_EVENEMENTS_EXCEPTIONS.md       ce support
├── requirements.txt                                mêmes cinq paquets Python
├── app/
│   ├── telemetry.py                                module central (inchangé)
│   ├── instrumentation.py                          NOUVEAU : attributs sûrs, jalons, politique d'erreurs
│   ├── metier.py                                   instrumenté avec span_metier, jalons, paiement
│   └── flask_app.py                                gestionnaires d'erreurs selon la politique, route de paiement
├── labs/                                           NOUVEAU : sept laboratoires, un par notion
├── dashboard/construire.py                         NOUVEAU : dashboard « Spans, événements et erreurs »
├── infra/                                          pile Docker (Alloy, Tempo, Loki, Grafana)
├── scripts/                                        prérequis, pile, scénarios, vérification dans Tempo
├── tests/                                          tests des spans en mémoire
├── exercices/corriges/                             corrections exécutables
└── docs/RAPPORT_VERIFICATION.md
```

### Conventions

- Les commandes s'exécutent depuis la racine du projet. Les laboratoires se lancent avec `python -m labs.labNN_...`.
- Les sorties sont illustratives ; les identifiants et les durées seront différents chez vous.
- Un bloc **Interpréter** explique comment lire un résultat.

---

## 1. Anatomie d'un span

Un **span** représente une opération mesurée. Selon la spécification OpenTelemetry, il comporte : un nom, des horodatages de début et de fin, des attributs, des événements, des liens vers d'autres spans et un statut. Il porte aussi un genre et un contexte.

| Élément | Rôle | Où il se règle |
|---|---|---|
| **Nom** | Décrit l'opération (`recuperer_commande`, `GET /commandes/<id>`). Il doit rester à faible variabilité : pas d'identifiant dedans | `start_as_current_span(nom)`, `span.update_name()` |
| **Genre** (`SpanKind`) | `INTERNAL`, `SERVER`, `CLIENT`, `PRODUCER`, `CONSUMER` : le rôle de l'opération dans un échange | `kind=` à la création |
| **Contexte** | `trace_id` (32 hexadécimaux), `span_id` (16) | Généré |
| **Parent** | Le span qui l'englobe ; absent pour la racine | Implicite : le span courant à la création |
| **Horodatages** | Début et fin ; la durée en découle | Automatique |
| **Attributs** | Paires clé-valeur qui décrivent l'opération | `set_attribute` |
| **Événements** | Points datés dans la vie du span | `add_event` |
| **Liens** | Références à des spans d'autres traces | `links=` à la création |
| **Statut** | `UNSET`, `OK`, `ERROR` | `set_status` |

### 1.1 Les genres de span

| Genre | Quand l'utiliser | Exemple de l'atelier |
|---|---|---|
| `INTERNAL` | Opération interne, sans échange réseau (défaut) | `calculer_montant` |
| `SERVER` | Traitement d'une requête entrante | `POST /commandes/<id>/payer`, créé par `FlaskInstrumentor` |
| `CLIENT` | Appel sortant vers un autre système | `paiement.autoriser` vers la passerelle |
| `PRODUCER` | Envoi d'un message à une file | — |
| `CONSUMER` | Traitement d'un message reçu | `lab06.lot` |

Le genre sert aux outils : un backend peut construire un graphe de services à partir des paires `CLIENT` et `SERVER`, et les requêtes du dashboard utilisent `kind = server` pour compter des requêtes et `kind = client` pour compter des appels sortants.

### 1.2 Span courant, `start_span`, `use_span`

| Fonction | Crée un span | Le rend courant | Le termine |
|---|---|---|---|
| `start_as_current_span(...)` | Oui | Oui, pendant le bloc `with` | Oui, à la sortie |
| `start_span(...)` | Oui | **Non** | Non : appeler `span.end()` |
| `use_span(span, end_on_exit=...)` | Non (utilise un span existant) | Oui, pendant le bloc `with` | Selon `end_on_exit` |

Le span courant est celui qui devient le parent des spans créés ensuite. C'est ce mécanisme qui construit l'arbre sans que vous passiez le parent en paramètre.

### 1.3 Laboratoire 1

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console
python -m labs.lab01_anatomie
```

Le laboratoire exécute `labs/lab01_anatomie.py`, qui crée un span `SERVER`, un enfant courant, un span `start_span`, un span `use_span`, renomme le parent et pose le statut `OK`. Il affiche les spans en JSON, puis un bilan :

```json
{
  "span_enregistre": true,
  "parent_est_courant": true,
  "enfant_est_courant": true,
  "enfant_a_pour_parent_le_parent": true,
  "parent_redevient_courant": true,
  "start_span_ne_change_pas_le_span_courant": true,
  "use_span_rend_courant": true,
  "trace_id": "…",
  "span_id": "…",
  "apres_la_sortie": false
}
```

**Interpréter** : chaque `true` correspond à une ligne du tableau précédent. `apres_la_sortie` vaut `false` : hors de tout bloc, il n'y a plus de span courant valide.

**À retenir** : le nom du parent a changé en `lab01.parent_renomme`. Un nom peut être corrigé tant que le span n'est pas terminé, ce qui sert quand la route n'est connue qu'après le routage. Ne mettez jamais un identifiant variable dans un nom : mettez-le dans un attribut.

---

## 2. Les attributs

### 2.1 Ce qu'accepte OpenTelemetry

Selon la spécification, la clé d'un attribut est une chaîne non vide, et la valeur est soit un type primitif (chaîne, booléen, flottant, entier 64 bits), soit un **tableau homogène** de valeurs de ce type. Un tableau ne mélange pas les types. Le nombre d'attributs par span est limité (128 par défaut dans la spécification, réglable par variables d'environnement du SDK). Au-delà, les attributs en trop sont perdus.

| Valeur | Accepté ? | Que se passe-t-il |
|---|---|---|
| `"CMD-1"`, `3`, `199.9`, `True` | Oui | Enregistré tel quel |
| `["A", "B"]` ou `[1, 2]` | Oui | Tableau homogène |
| `[1, "a"]` | Non | Tableau hétérogène : le SDK ne peut pas l'enregistrer |
| `None` | Non en pratique | Le SDK Python journalise un avertissement et ignore la valeur |
| `{"a": 1}`, un objet | Non | Type non pris en charge : avertissement et valeur ignorée |

Ces refus sont silencieux pour l'application : le programme continue, mais l'attribut manque dans Tempo. C'est la raison d'être de `attributs_surs` (chapitre 5).

### 2.2 Nommer les attributs

- Utilisez des minuscules, des points pour hiérarchiser et des soulignés pour les mots : `commande.montant_ttc`, `paiement.derniers_chiffres`.
- Réutilisez les noms des **conventions sémantiques** quand ils existent : `error.type`, `peer.service`, `http.route`... Ces noms sont compris par les outils.
- Pour vos notions métier, un préfixe stable (`commande.`, `client.`, `paiement.`, `app.`) évite les collisions.
- Une même notion garde le même nom et le même type dans toute l'application. Un `client.id` tantôt entier, tantôt chaîne rend les recherches incohérentes.

### 2.3 Que mettre, que ne pas mettre

| À mettre | À éviter |
|---|---|
| Identifiants métier (commande, client) pour retrouver une trace | Mots de passe, jetons, numéros de carte complets, données personnelles |
| Valeurs à faible cardinalité servant à regrouper (type de commande, route-modèle, code d'erreur) | Valeurs à cardinalité illimitée dans un attribut que l'on regroupe (URL complète avec identifiants, horodatage, texte libre) |
| Tailles et compteurs (nombre de lignes, tentatives) | Corps de requête complets, objets volumineux |
| Résultat d'une recherche (`trouve` ou `introuvable`) | Informations déjà portées ailleurs (la durée est déjà dans le span) |

Le dashboard de l'atelier 04 regroupait par `app.http.route` (modèle de route) et non par URL : c'est la même règle de cardinalité.

### 2.4 Le module `instrumentation.py` : attributs sûrs

`attributs_surs(dict, prefixe=None)` transforme un dictionnaire quelconque en attributs acceptables :

| Étape | Règle |
|---|---|
| Clé | Normalisée en minuscules avec points et soulignés : `Client ID` devient `client_id` |
| Clé sensible | Si le nom contient `password`, `motdepasse`, `token`, `secret`, `carte`, `card`, `authorization` ou `cookie`, la valeur est remplacée par `[masque]` |
| `None` | Ignoré |
| Chaîne | Tronquée à 256 caractères |
| Liste, tuple, ensemble | Liste homogène conservée ; liste hétérogène convertie en liste de textes ; ensemble trié ; 20 éléments au plus |
| Objet quelconque | Converti en texte JSON tronqué |

Le masquage se fonde sur le **nom** de la clé : il ne détecte pas un secret placé dans une clé innocente. Il complète les bonnes pratiques, il ne les remplace pas.

### 2.5 Laboratoire 2

```bash
python -m labs.lab02_attributs
```

Résultat attendu (extrait du bilan) :

```json
{
  "attributs_ajoutes_par_le_helper": {
    "lab.client_id": 42,
    "lab.carte": "[masque]",
    "lab.options": "{\"cadeau\": true}",
    "lab.liste_mixte": ["1", "a", "2.5"],
    "lab.etiquettes": ["a", "b"]
  },
  "longueur_message": 256
}
```

**Interpréter** : la clé `Client ID` est devenue `lab.client_id` ; la carte est masquée ; l'objet est du texte JSON ; la liste mixte est une liste de textes ; `vide` (valeur `None`) n'apparaît pas ; le message de 400 caractères est tronqué à 256.

---

## 3. Les événements

### 3.1 Qu'est-ce qu'un événement ?

Un événement est un **point daté** dans la vie d'un span : un nom, un horodatage, des attributs. Il n'a pas de durée propre. Il se pose avec `span.add_event(nom, attributes=None, timestamp=None)`. Sans `timestamp`, le SDK utilise l'heure de l'appel ; avec un horodatage explicite (nanosecondes depuis 1970), on date un fait observé après coup.

### 3.2 Événement, attribut ou span enfant ?

| Besoin | Choix | Raison |
|---|---|---|
| Décrire un état final du span (statut, nombre de lignes) | Attribut | Une valeur par span, recherchable |
| Marquer qu'une étape a eu lieu, avec son moment | Événement | Ordre et horodatage, sans durée |
| Mesurer une étape qui a une durée à analyser | Span enfant | Durée propre, attributs propres, apparaît dans la cascade |
| Noter une répétition (nouvelle tentative) | Événement par tentative | Visible dans l'ordre, sans multiplier les spans |
| Consigner une erreur | Événement `exception` ou `erreur.attendue` (chapitre 4 et 5) | Détail de l'erreur |

### 3.3 Bonnes pratiques

- Des noms d'événements **stables** et en minuscules à points : `commande.enregistree`, `paiement.nouvelle_tentative`.
- Les détails variables vont dans les attributs de l'événement, pas dans son nom.
- Un événement par fait marquant, pas un par ligne de code : le nombre d'événements par span est limité (128 par défaut dans la spécification), et chaque événement alourdit la trace.
- Pas de donnée sensible dans les attributs d'événements : `jalon()` applique le même masquage que `ajouter_attributs`.

### 3.4 Les jalons dans l'API de l'atelier

`creer_commande` pose quatre jalons, dans cet ordre : `commande.entree_validee`, `client.verifie`, `montant.calcule`, `commande.enregistree`. `payer_commande` en pose un (`commande.payee`), et l'appel de paiement trois types : `paiement.demande_envoyee`, `paiement.nouvelle_tentative`, `paiement.reponse_recue`.

### 3.5 Laboratoire 3

```bash
python -m labs.lab03_evenements
```

Le span `lab03.traitement_de_lot` porte six événements : `lot.debut`, trois `element.traite`, `controle.externe_recu` (daté 50 ms plus tôt) et `lot.fin`. L'étape `lab03.etape_longue`, qui dure, est un span enfant.

**Interpréter** : dans la sortie JSON, comparez le champ `timestamp` de `controle.externe_recu` avec ceux des autres événements : il est antérieur au troisième `element.traite`, bien qu'il ait été posé après lui. L'horodatage explicite décrit quand le fait s'est produit, pas quand le code l'a signalé.

---

## 4. Statut et exceptions

### 4.1 Le statut d'un span

| Statut | Signification | Qui le pose |
|---|---|---|
| `UNSET` | Défaut : le span s'est terminé sans erreur signalée | Automatique |
| `OK` | L'opération a été explicitement validée comme réussie | Vous, rarement |
| `ERROR` | L'opération a échoué | Vous, ou le SDK si une exception sort du bloc |

Règles à connaître :

- **`OK` est final.** Une fois posé, un `ERROR` ultérieur est ignoré. Pour cette raison on ne pose `OK` que si l'on est sûr ; par défaut, `UNSET` signifie déjà « sans erreur ».
- Une description n'est utile que pour `ERROR` (le message de l'erreur).
- Le statut peut changer tant que le span n'est pas terminé.

### 4.2 Les exceptions : événement et statut

OpenTelemetry sépare deux gestes :

1. **Enregistrer** l'exception : `span.record_exception(exception, attributes=None)` ajoute un événement nommé `exception`, avec les attributs `exception.type`, `exception.message` et `exception.stacktrace`.
2. **Qualifier l'échec** : `span.set_status(Status(StatusCode.ERROR, message))`.

Le comportement par défaut de `start_as_current_span` fait les deux quand une exception sort du bloc `with` : événement `exception` puis statut `ERROR`. On peut le désactiver : `record_exception=False` et `set_status_on_exception=False`.

La spécification des exceptions recommande d'enregistrer un événement `exception` **si et seulement si** l'exception n'est pas gérée à la fin du span et fait passer son statut à `ERROR`. Corollaires :

- Une exception **gérée** (attrapée, avec une valeur de repli) ne se consigne pas comme exception sur un span réussi.
- Une erreur **métier attendue** (validation refusée, ressource absente) n'est pas une panne : marquer ces spans en `ERROR` rendrait les taux d'erreurs inutilisables.
- On renseigne aussi l'attribut standard `error.type` quand l'opération échoue.

### 4.3 Laboratoire 4 : cinq comportements

```bash
python -m labs.lab04_exceptions
```

| Cas | Code | Résultat dans le span |
|---|---|---|
| A. Automatique | Exception qui sort du `with` | Événement `exception`, statut `ERROR` |
| B. Désactivé | `record_exception=False`, `set_status_on_exception=False` | Ni événement, ni statut : l'exception traverse sans trace |
| C. Manuel | `record_exception(e, attributes=...)` + `set_status(ERROR)` + `error.type` | Événement avec attributs en plus, statut `ERROR` |
| D. Gérée | `except` avec valeur de repli | Rien : pas d'événement, pas d'`ERROR` |
| E. `OK` final | `set_status(OK)` puis `set_status(ERROR)` | Le statut reste `OK` |

**Interpréter** : dans la sortie console, un span en erreur contient `"status": {"status_code": "ERROR", "description": "ValueError: montant negatif"}` (la forme de la description peut varier selon la version), et un événement :

```json
{
    "name": "exception",
    "timestamp": "2026-11-28T18:02:11.482311Z",
    "attributes": {
        "exception.type": "ValueError",
        "exception.message": "montant negatif",
        "exception.stacktrace": "Traceback (most recent call last):\n  File ..."
    }
}
```

La pile d'appels (`exception.stacktrace`) est ce qui permet de localiser la ligne fautive depuis Grafana.

---

## 5. Une politique d'erreurs unique

### 5.1 Le problème

Dans l'API, un client inconnu (404), une validation refusée (400) et un paiement refusé (402) sont des **réponses normales** du service. Un délai dépassé de la passerelle de paiement est une **panne**. Si toutes ces situations passent en `ERROR` avec un événement `exception`, un taux d'erreurs mélange le comportement du client et la santé du service. Si aucune n'est marquée, les pannes disparaissent.

### 5.2 La règle de l'atelier

| | Erreur **attendue** | Erreur **inattendue** |
|---|---|---|
| Exemples | Validation, ressource introuvable, conflit, paiement refusé | Délai dépassé, bug, base injoignable |
| Déclaration | Classe d'exception avec `attendue = True` | Classe sans cet attribut |
| Statut du span | `UNSET` (pas d'erreur) | `ERROR`, avec le message en description |
| Événement | `erreur.attendue` (type, message, code) | `exception` (type, message, pile) |
| Attributs | `app.erreur.attendue = true`, `app.erreur.type`, `app.erreur.code` | Les mêmes avec `false`, plus `error.type` |
| Réponse HTTP | 400, 402, 404, 409 | 500, 503 |

La classe de base `ErreurMetier` de `app/metier.py` porte `attendue = True` ; `PasserelleIndisponible` n'a pas l'attribut.

### 5.3 Le module

```python
"""Aides d'instrumentation de reference de l'atelier 05.

Ce module range, au meme endroit, les regles qui rendent les spans fiables et comparables :

- ``attributs_surs`` / ``ajouter_attributs`` : types acceptes, cles normalisees, valeurs tronquees,
  donnees sensibles masquees ;
- ``jalon`` : evenement date et documente sur un span ;
- ``signaler_exception`` : politique d'erreurs unique (erreur attendue ou inattendue) ;
- ``span_metier`` : gestionnaire de contexte qui cree le span et applique cette politique.

Politique d'erreurs (voir le chapitre 5 du support) :

- erreur INATTENDUE (panne, bug, delai depasse) : evenement ``exception`` (type, message, pile), statut du
  span ``ERROR``, attribut standard ``error.type`` ;
- erreur ATTENDUE (validation, ressource absente, conflit, refus metier) : le span n'est PAS en erreur ; un
  evenement ``erreur.attendue`` et des attributs ``app.erreur.*`` portent l'information.
  Une exception est attendue si sa classe porte l'attribut ``attendue = True``.
"""
from __future__ import annotations

import json
import re
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import SpanKind, Status, StatusCode

LONGUEUR_MAX_VALEUR = 256
MAX_ELEMENTS_LISTE = 20
MASQUE = "[masque]"
MOTS_SENSIBLES = ("password", "motdepasse", "mot_de_passe", "token", "secret", "carte", "card",
                  "authorization", "cookie")
CLE_VALIDE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z0-9_]+)*$")


def normaliser_cle(cle):
    """Transforme une cle en nom d'attribut conforme : minuscules, points et soulignes."""
    brut = re.sub(r"[^a-z0-9_.]+", "_", str(cle).strip().lower())
    brut = re.sub(r"\.{2,}", ".", brut).strip("._")
    if not brut:
        return "attr"
    if not brut[0].isalpha():
        brut = "attr_" + brut
    return brut


def est_sensible(cle):
    """Vrai si le nom de l'attribut evoque une donnee a ne jamais exporter."""
    minuscule = str(cle).lower()
    return any(mot in minuscule for mot in MOTS_SENSIBLES)


def normaliser_valeur(valeur):
    """Retourne une valeur acceptee par OpenTelemetry, ou None si elle doit etre ignoree.

    Types acceptes : str, bool, int, float, ou liste homogene de ces types. Tout autre objet (dict,
    instance...) est converti en texte JSON tronque. None est ignore.
    """
    if valeur is None:
        return None
    if isinstance(valeur, (bool, int, float)):
        return valeur
    if isinstance(valeur, str):
        return valeur[:LONGUEUR_MAX_VALEUR]
    if isinstance(valeur, (list, tuple, set, frozenset)):
        elements = list(valeur)
        if isinstance(valeur, (set, frozenset)):
            elements = sorted(elements, key=str)
        elements = [e for e in elements if e is not None][:MAX_ELEMENTS_LISTE]
        types = {type(e) for e in elements}
        if not elements:
            return []
        if types == {str}:
            return [e[:LONGUEUR_MAX_VALEUR] for e in elements]
        if types <= {int, float} and types:
            return [float(e) for e in elements] if types == {int, float} else elements
        if types == {bool}:
            return elements
        return [str(e)[:LONGUEUR_MAX_VALEUR] for e in elements]
    try:
        texte = json.dumps(valeur, default=str, sort_keys=True, ensure_ascii=False)
    except (TypeError, ValueError):
        texte = repr(valeur)
    return texte[:LONGUEUR_MAX_VALEUR]


def attributs_surs(attributs, prefixe=None):
    """Retourne un dictionnaire d'attributs pret a etre envoye, sans rien modifier sur un span."""
    resultat = {}
    for cle, valeur in (attributs or {}).items():
        nom = normaliser_cle("%s.%s" % (prefixe, cle) if prefixe else cle)
        if est_sensible(nom):
            resultat[nom] = MASQUE
            continue
        valeur_sure = normaliser_valeur(valeur)
        if valeur_sure is not None:
            resultat[nom] = valeur_sure
    return resultat


def ajouter_attributs(span, attributs, prefixe=None):
    """Ajoute des attributs surs a un span. Retourne ce qui a ete ajoute."""
    surs = attributs_surs(attributs, prefixe)
    for cle, valeur in surs.items():
        span.set_attribute(cle, valeur)
    return surs


def jalon(span, nom, attributs=None, horodatage_ns=None):
    """Ajoute un evenement (jalon) date au span, avec des attributs surs."""
    surs = attributs_surs(attributs)
    span.add_event(nom, attributes=surs or None, timestamp=horodatage_ns)


def est_attendue(exception):
    """Une exception est attendue si sa classe declare ``attendue = True``."""
    return bool(getattr(exception, "attendue", False))


def nom_qualifie(exception):
    """Nom complet de la classe (valeur de l'attribut standard error.type)."""
    classe = type(exception)
    if classe.__module__ in ("builtins", "__main__"):
        return classe.__qualname__
    return "%s.%s" % (classe.__module__, classe.__qualname__)


def signaler_exception(span, exception, attendue=None, attributs=None):
    """Applique la politique d'erreurs du projet. Retourne True si le span est passe en ERROR."""
    attendue = est_attendue(exception) if attendue is None else bool(attendue)
    code = getattr(exception, "code", None)
    code = None if code is None else str(code)
    ajouter_attributs(span, {"app.erreur.type": type(exception).__name__,
                             "app.erreur.attendue": attendue,
                             "app.erreur.code": code})
    if attendue:
        evenement = {"erreur.type": type(exception).__name__, "erreur.message": str(exception), "erreur.code": code}
        evenement.update(attributs or {})
        jalon(span, "erreur.attendue", evenement)
        return False
    ajouter_attributs(span, {"error.type": nom_qualifie(exception)})
    span.record_exception(exception, attributes=attributs_surs(attributs) or None)
    span.set_status(Status(StatusCode.ERROR, str(exception) or type(exception).__name__))
    return True


@contextmanager
def span_metier(tracer, nom, kind=SpanKind.INTERNAL, attributs=None, links=None):
    """Cree un span courant et applique la politique d'erreurs du projet.

    L'enregistrement automatique des exceptions du SDK est desactive : c'est ``signaler_exception`` qui
    decide, selon que l'erreur est attendue ou non. L'exception est toujours relancee.
    """
    with tracer.start_as_current_span(nom, kind=kind, links=links,
                                      record_exception=False, set_status_on_exception=False) as span:
        if attributs:
            ajouter_attributs(span, attributs)
        try:
            yield span
        except Exception as exception:
            signaler_exception(span, exception)
            raise


def span_courant():
    """Retourne le span courant (non enregistrant s'il n'y en a pas)."""
    return trace.get_current_span()
```

### 5.4 Explication

- `normaliser_cle`, `normaliser_valeur`, `attributs_surs`, `ajouter_attributs` : chapitre 2.
- `jalon(span, nom, attributs, horodatage_ns)` : un événement avec attributs sûrs. Les attributs sont un **dictionnaire** (et non des arguments nommés) pour éviter toute collision avec les paramètres de la fonction.
- `est_attendue` lit l'attribut `attendue` de la classe de l'exception.
- `signaler_exception(span, exception, attendue=None, attributs=None)` applique la règle du 5.2. Elle retourne `True` si le span est passé en `ERROR`. Le paramètre `attendue` permet de forcer le classement (par exemple pour les erreurs HTTP de Flask, toujours attendues).
- `span_metier(tracer, nom, kind, attributs, links)` est un gestionnaire de contexte qui crée le span courant avec `record_exception=False` et `set_status_on_exception=False`, puis intercepte l'exception, appelle `signaler_exception` et la **relance**. Le comportement automatique du SDK est donc remplacé par la politique du projet, sans changer le déroulement du programme.

### 5.5 Propagation dans des spans imbriqués

Quand une exception traverse trois spans imbriqués, chacun applique la règle : trois spans `ERROR`, ou trois spans avec un événement `erreur.attendue`. C'est le comportement normal d'OpenTelemetry, qui permet de voir par où l'erreur est passée. Conséquence pour les requêtes : **pour compter des requêtes, filtrez sur `kind = server`**, pas sur tous les spans. Le dashboard de ce chapitre 9 le fait.

### 5.6 Laboratoire 5

```bash
python -m labs.lab05_erreurs_attendues
```

Deux pannes sont jouées dans des spans imbriqués : `StockEpuise` (attendue) et `BaseInjoignable` (inattendue). Résultat dans la console : les deux spans traversés par `StockEpuise` ont le statut `UNSET`, `app.erreur.attendue: true` et un événement `erreur.attendue` ; les deux spans traversés par `BaseInjoignable` ont le statut `ERROR`, `error.type` et un événement `exception`.

---

## 6. Liens, contexte et threads

### 6.1 Les liens entre spans

Un **lien** (`Link`) relie un span à un span d'une **autre** trace, sans relation parent-enfant. Il sert quand un traitement regroupe ou suit plusieurs requêtes indépendantes : un lot, un message consommé, une reprise après erreur. Les liens se déclarent à la **création** du span, avec des attributs éventuels :

```python
liens = [Link(contexte_de_la_requete, attributes={"requete.index": i}) for i, contexte_de_la_requete in enumerate(contextes)]
with tracer.start_as_current_span("lot", kind=SpanKind.CONSUMER, links=liens):
    ...
```

| | Parent-enfant | Lien |
|---|---|---|
| Même trace | Oui | Non nécessairement |
| Le parent « contient » l'enfant | Oui | Non |
| Cas d'usage | Appel imbriqué | Lot, file de messages, relance |

**Laboratoire 6** :

```bash
python -m labs.lab06_liens
```

Le bilan donne trois identifiants de trace pour les trois requêtes, un quatrième pour le lot, et `"liens": 3`. **Interpréter** : le span du lot est la racine de sa propre trace ; ses liens désignent les trois requêtes. Dans Grafana, la section « Links » (ou « References ») du span permet de rebondir vers elles.

### 6.2 Le contexte ne traverse pas un thread tout seul

Le span courant est stocké dans le contexte de l'exécution (`contextvars`). Un nouveau thread **ne copie pas** ce contexte : un span créé dans ce thread devient une racine, c'est-à-dire une nouvelle trace, et la trace est cassée.

| Technique | Code | Effet |
|---|---|---|
| Thread naïf | `threading.Thread(target=f)` | Racine (contexte perdu) |
| Copie du contexte | `contextvars.copy_context().run(f)` | Garde le parent |
| Pool de threads | `pool.submit(contextvars.copy_context().run, f)` | Garde le parent |
| Transmission explicite | `ctx = context.get_current()` puis, dans le thread, `token = context.attach(ctx)` ... `context.detach(token)` | Garde le parent |

**Laboratoire 7** :

```bash
python -m labs.lab07_contexte
```

Résultat : `naif_est_une_racine: true` et trois `true` pour les trois techniques qui conservent le parent. **Interpréter** : dans la sortie JSON, le span `lab07.thread_naif` a un `trace_id` différent de celui de `lab07.parent` et `"parent_id": null`.

Pensez à créer la copie du contexte **dans le thread appelant**, au moment de soumettre la tâche, et pas dans le thread de travail : c'est le contexte de l'appelant que vous voulez transporter.

---

## 7. L'application Flask instrumentée

### 7.1 Ce qui change par rapport à l'atelier 04

| Fichier | Changement |
|---|---|
| `app/metier.py` | Chaque opération utilise `span_metier` ; erreurs attendues par `ErreurMetier.attendue = True` ; quatre jalons dans `creer_commande` ; nouvelle opération `payer_commande` |
| `app/flask_app.py` | Gestionnaires d'erreurs qui appellent `signaler_exception` ; route `POST /commandes/<id>/payer` ; le hook qui ajoute `app.http.route` et `app.http.status_code` est conservé |

### 7.2 Le paiement : un appel sortant avec réessai

`payer_commande` enchaîne la validation du corps, la recherche de la commande, le contrôle de son statut (elle doit être en attente), puis l'appel à la passerelle simulée. Le corps accepte `carte` (12 à 19 chiffres) et `simuler`, qui choisit le comportement : `ok`, `refus` ou `timeout`.

```python
def _autoriser_paiement(commande, carte, mode):
    with span_metier(tracer, "paiement.autoriser", kind=SpanKind.CLIENT,
                     attributs={"peer.service": "passerelle-paiement", "paiement.montant": commande["montant"],
                                "paiement.devise": commande["devise"], "paiement.mode_simule": mode,
                                "paiement.carte": carte,
                                "paiement.derniers_chiffres": carte[-4:]}) as span:
        for tentative in range(1, TENTATIVES_PAIEMENT + 1):
            jalon(span, "paiement.demande_envoyee", {"paiement.tentative": tentative})
            ...
```

Points d'instrumentation :

- Le span est de genre `CLIENT` et porte `peer.service`, nom du système distant.
- `paiement.carte` reçoit le numéro entier **exprès** : le masquage de `attributs_surs` le remplace par `[masque]`. Seuls les quatre derniers chiffres sont exportés, dans `paiement.derniers_chiffres`.
- Chaque tentative pose un événement ; `timeout` fait deux tentatives avant d'échouer.
- `refus` lève `PaiementRefuse` (attendue, HTTP 402) ; `timeout` lève `PasserelleIndisponible` (inattendue, HTTP 503).

### 7.3 Les gestionnaires d'erreurs Flask

```python
    @app.errorhandler(metier.ErreurMetier)
    def gerer_erreur_metier(erreur):
        signaler_exception(trace.get_current_span(), erreur)  # attendue : pas de statut ERROR
        return reponse_erreur(erreur.statut_http, erreur.code, erreur.message, erreur.details)

    @app.errorhandler(metier.PasserelleIndisponible)
    def gerer_passerelle(erreur):
        signaler_exception(trace.get_current_span(), erreur)  # inattendue : exception + statut ERROR
        return reponse_erreur(503, erreur.code, "Service de paiement indisponible")
```

Flask appelle ces gestionnaires pendant que le span serveur créé par `FlaskInstrumentor` est actif : la politique s'applique donc aussi au span HTTP. Les erreurs HTTP de Flask (404 d'une URL inconnue, 405) sont toujours classées attendues ; toute autre exception est inattendue et donne une réponse 500.

### 7.4 Manipulations en mode console

Terminal 1 :

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console
python -m app.flask_app
```

Terminal 2 :

```bash
curl -X POST http://127.0.0.1:5000/commandes -H "Content-Type: application/json" -d '{"client_id":42,"montant":250.50}'
curl -X POST http://127.0.0.1:5000/commandes/1003/payer -H "Content-Type: application/json" -d '{"carte":"4242424242424242","simuler":"ok"}'
```

**M1 — Paiement réussi.** Arbre attendu :

```text
POST /commandes/<int:commande_id>/payer      SERVER
 └── payer_commande
      ├── valider_paiement
      ├── rechercher_commande
      ├── verifier_statut
      └── paiement.autoriser                 CLIENT   événements : paiement.demande_envoyee, paiement.reponse_recue
```

**M2 — Aucun numéro de carte dans la télémétrie.** Dans le terminal 1, interrompez le serveur (Ctrl+C) puis comptez les occurrences du numéro dans la sortie enregistrée. Pour cela, relancez le serveur en redirigeant la sortie :

```bash
python -m app.flask_app > sortie_console.json 2>&1
```

Après le paiement et l'arrêt du serveur :

```bash
grep -c 4242424242424242 sortie_console.json
grep -c '"paiement.carte": "\[masque\]"' sortie_console.json
```

Résultats attendus : `0` pour la première commande (le numéro n'apparaît nulle part), puis un nombre supérieur ou égal à `1` pour la seconde (l'attribut masqué).

**M3 — Paiement refusé (erreur attendue).** Créez une nouvelle commande, puis :

```bash
curl -i -X POST http://127.0.0.1:5000/commandes/1004/payer -H "Content-Type: application/json" -d '{"carte":"4242424242424242","simuler":"refus"}'
```

Réponse `402` avec `{"erreur": {"code": "paiement_refuse", ...}}`. Dans la console, les spans `paiement.autoriser`, `payer_commande` et le span serveur ont `"status_code": "UNSET"`, l'attribut `app.erreur.attendue: true` et un événement `erreur.attendue`. Aucun événement `exception`.

**M4 — Panne de la passerelle (erreur inattendue).** Nouvelle commande, puis `"simuler":"timeout"` : réponse `503`. Dans la console, `paiement.autoriser` a le statut `ERROR`, l'attribut `error.type` (`app.metier.PasserelleIndisponible`), deux événements `paiement.demande_envoyee`, un `paiement.nouvelle_tentative`, et un événement `exception` avec sa pile d'appels. La commande reste `en_attente` : un nouveau paiement est possible.

**M5 — Les erreurs de validation et de conflit.** Rejouez un paiement sur une commande déjà payée (409), une validation (`{"carte":"abc"}` : 400), une commande inconnue (404). Tous sont attendus : aucun statut `ERROR`.

---

## 8. Tester les spans

### 8.1 Pourquoi tester la télémétrie ?

Une instrumentation oubliée ou cassée ne fait planter personne : les spans manquent simplement dans Grafana, le jour où l'on en a besoin. Des tests qui lisent les spans produits par le code protègent cette observabilité comme une fonctionnalité.

### 8.2 `InMemorySpanExporter`

Le SDK fournit un exportateur qui garde les spans terminés en mémoire. Associé à `SimpleSpanProcessor` (qui exporte chaque span à sa fin, sans lot), il permet de lire les spans dans le test.

```python
"""Fournisseur de traces en memoire pour les tests : un seul TracerProvider par processus.

OpenTelemetry n'autorise qu'un provider global ; ce module l'installe a l'import. Les tests lisent les
spans termines dans EXPORTER et le videntent avant chaque cas (``vider()``).
"""
import os

os.environ.setdefault("APP_LATENCE_FACTEUR", "0")

from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

EXPORTER = InMemorySpanExporter()
_PROVIDER = TracerProvider()
_PROVIDER.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(_PROVIDER)


def tracer(nom="tests"):
    return trace.get_tracer(nom)


def vider():
    EXPORTER.clear()


def spans():
    return list(EXPORTER.get_finished_spans())


def par_nom(nom):
    trouves = [s for s in spans() if s.name == nom]
    if len(trouves) != 1:
        raise AssertionError("%d span(s) nomme(s) %r : %s" % (len(trouves), nom, [s.name for s in spans()]))
    return trouves[0]


def evenements(span, nom=None):
    return [e for e in span.events if nom is None or e.name == nom]
```

Deux points importants :

- OpenTelemetry n'accepte qu'**un seul** `TracerProvider` global par processus. `support.py` l'installe à l'import ; tous les tests partagent donc le même exportateur et le **vident avant chaque cas** (`support.vider()`).
- Les modules de l'application créent leurs tracers avec `trace.get_tracer(...)` au moment de l'import, avant l'installation du provider : cela fonctionne, car le tracer obtenu est un proxy qui se branche sur le provider dès qu'il existe.

Les tests n'appellent donc jamais `telemetry.setup_tracing` : ils testent le code métier avec leur propre provider.

### 8.3 Exemple

```python
def test_paiement_timeout_est_inattendu(self):
    with self.assertRaises(metier.PasserelleIndisponible):
        metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "timeout"})
    appel = support.par_nom("paiement.autoriser")
    self.assertEqual(appel.status.status_code, StatusCode.ERROR)
    self.assertEqual(len(support.evenements(appel, "paiement.nouvelle_tentative")), 1)
    self.assertEqual(len(support.evenements(appel, "exception")), 1)
```

Les spans lus sont des `ReadableSpan` : `name`, `kind`, `attributes`, `events` (chacun avec `name`, `attributes`, `timestamp`), `links`, `status.status_code`, `status.description`, `parent`, `context`.

### 8.4 Lancer les tests

```bash
python -m unittest discover -s tests -v
```

Les tests (`test_instrumentation.py`, `test_labs.py`, `test_metier.py`, `test_exercices.py`, `test_dashboard.py`) contrôlent le contenu des spans : statuts, événements dans l'ordre, masquage de la carte, nombre de tentatives, liens, parents, dashboard cohérent. Ils n'ont besoin ni de Docker ni d'un collecteur. **Résultat attendu** : `OK`.

---

## 9. Pile Docker, scénarios et Grafana

### 9.1 Démarrer la pile

Arrêtez d'abord la pile d'un atelier précédent (mêmes ports) :

```bash
cd ../atelier04-dashboard-grafana && bash scripts/arreter_pile.sh && cd ../atelier05-spans-evenements-exceptions
bash scripts/00_verifier_prerequis.sh
cd infra
docker compose up -d
docker compose ps
cd ..
bash scripts/02_verifier_pile.sh
```

**Contrôle** : `Pile operationnelle.` La configuration de Tempo est celle de l'atelier 04 : elle active les requêtes de métriques TraceQL (`overrides.defaults.metrics_generator.processors: [local-blocks]`), dont ce dashboard a besoin.

### 9.2 Lancer Flask en mode OTLP et jouer des scénarios

Terminal 1 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python -m app.flask_app
```

Terminal 2 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python scripts/03_generer_scenarios.py --scenario normal --duree 120
python scripts/03_generer_scenarios.py --scenario refus --duree 90
python scripts/03_generer_scenarios.py --scenario panne --duree 90
```

| Scénario | Contenu | Signature attendue |
|---|---|---|
| `normal` | Lectures, créations, paiements réussis, quelques erreurs métier | Très peu d'erreurs inattendues |
| `refus` | Beaucoup de paiements refusés et d'erreurs métier | Erreurs **attendues** nombreuses (402, 404, 409, 400), aucun statut `ERROR` |
| `panne` | Beaucoup de délais de la passerelle de paiement | Erreurs **inattendues** (503), appels sortants lents avec 2 tentatives |
| `mixte` | Un mélange | Les deux familles |

Chaque exécution affiche le décompte des réponses par code HTTP.

### 9.3 Vérifier dans Tempo par l'API

```bash
python scripts/04_verifier_traces_tempo.py --traceql '{ status = error }'
python scripts/04_verifier_traces_tempo.py --traceql '{ span.app.erreur.attendue = true }'
python scripts/04_verifier_traces_tempo.py --traceql '{ name = "paiement.autoriser" }'
```

Chaque commande affiche des identifiants de trace si Tempo en trouve. **Interpréter** : après le scénario `refus` joué seul (sans `panne` dans la fenêtre de recherche), la première ne renvoie rien, puisque ces erreurs ne sont pas des `ERROR` ; la deuxième renvoie des traces. C'est la politique du chapitre 5 vue de l'extérieur.

### 9.4 Explorer dans Grafana

Ouvrez `http://localhost:3000` (admin / admin), Explore, source `Tempo-Formation`, onglet TraceQL, période de 15 minutes.

| Objectif | Requête TraceQL |
|---|---|
| Requêtes en erreur inattendue | `{ kind = server && status = error }` |
| Requêtes avec erreur attendue | `{ kind = server && span.app.erreur.attendue = true }` |
| Paiements refusés | `{ span.app.erreur.code = "paiement_refuse" }` |
| Pannes de la passerelle | `{ name = "paiement.autoriser" && status = error }` |
| Paiements qui ont dû réessayer | `{ name = "paiement.autoriser" && span.paiement.tentatives = 2 }` |
| Appels sortants lents | `{ kind = client && duration > 100ms }` |
| Un type d'erreur précis | `{ span.error.type =~ ".*PasserelleIndisponible" }` |

Ouvrez une trace de panne. Dans la cascade, repérez le span `paiement.autoriser` (en erreur) et ouvrez son panneau de détails :

- les **attributs** : `peer.service`, `paiement.tentatives`, `error.type`, `paiement.carte` valant `[masque]` ;
- les **événements** : leur section dépend de la version de Grafana (souvent « Events » ou, pour Tempo, des journaux du span). Vous devez y voir `paiement.demande_envoyee`, `paiement.nouvelle_tentative` et `exception` avec la pile d'appels ;
- le statut : le span et ses ancêtres sont en erreur.

Les noms d'événements sont aussi consultables dans le JSON de la trace (menu **Inspect** ou **Export**).

### 9.5 Le dashboard

Le dashboard « Atelier 05 - Spans, événements et erreurs » s'affiche à la connexion (dossier **Atelier 05**). Il se génère avec `python -m dashboard.construire`. Il contient 12 panneaux.

| Section | Panneau | Requête (abrégée) |
|---|---|---|
| Vue d'ensemble | Requêtes en erreur inattendue / s | `{ kind = server && status = error } \| rate()` |
| | Requêtes avec erreur attendue / s | `{ kind = server && span.app.erreur.attendue = true } \| rate()` |
| | Requêtes totales / s | `{ kind = server } \| rate()` |
| | Appels sortants paiement / s | `{ kind = client && span.peer.service = "passerelle-paiement" } \| rate()` |
| Détail | Erreurs inattendues par type | `… \| rate() by (span.app.erreur.type)` |
| | Erreurs attendues par code | `… \| rate() by (span.app.erreur.code)` |
| | Latence p95 des appels de paiement, par nombre de tentatives | `\| quantile_over_time(duration, .95) by (span.paiement.tentatives)` |
| | Latence p95 par opération métier | `{ kind = internal } \| quantile_over_time(duration, .95) by (name)` |
| Traces | Traces avec erreur inattendue ; avec erreur attendue ; appels de paiement lents | Sélecteurs sans fonction (tableaux) |

**Pourquoi `kind = server` ?** Une erreur traverse plusieurs spans imbriqués (5.5). Compter les spans compterait la même requête plusieurs fois ; compter les spans serveur compte une requête une fois.

**Lecture par scénario**

| Scénario | Ce que vous devez voir |
|---|---|
| `refus` | « Erreurs attendues par code » dominé par `paiement_refuse` ; l'indicateur d'erreur inattendue reste à zéro |
| `panne` | « Erreurs inattendues par type » dominé par `PasserelleIndisponible` ; la latence p95 des appels de paiement monte ; la série à 2 tentatives apparaît |
| `normal` | Peu d'erreurs inattendues ; quelques erreurs attendues |

La fenêtre de temps des panneaux de métriques est limitée à 3 heures avec cette version de Tempo.

---

## 10. Diagnostic et dépannage

### 10.1 Un attribut manque dans Grafana

- **Symptôme** : `span.commande.note` introuvable, alors que le code l'a posé.
- **Cause** : valeur `None`, objet ou liste hétérogène ; le SDK l'ignore avec un simple avertissement dans les journaux.
- **Diagnostic** : chercher un avertissement `Invalid type` dans la sortie du programme ; afficher le span en mode console.
- **Correction** : poser l'attribut avec `ajouter_attributs`, qui convertit ou ignore explicitement.
- **Résultat attendu** : l'attribut apparaît (converti en texte si besoin).

### 10.2 Une erreur métier attendue apparaît en rouge

- **Symptôme** : un 404 ou un refus de paiement passe le span en `ERROR`.
- **Causes** : l'exception n'hérite pas de `ErreurMetier` ; ou son `attendue` vaut `False` ; ou l'exception est levée hors de `span_metier` (un `start_as_current_span` brut applique le comportement automatique).
- **Diagnostic** : `python -c "from app import metier; print(metier.RessourceIntrouvable.attendue)"` ; lire le code qui crée le span.
- **Correction** : déclarer `attendue = True` sur la classe, ou utiliser `span_metier`.
- **Résultat attendu** : statut `UNSET` et événement `erreur.attendue`.

### 10.3 L'événement `exception` est absent d'une panne

- **Symptôme** : le span est en `ERROR` mais sans pile d'appels.
- **Cause** : `set_status(ERROR)` posé seul, sans `record_exception` ; ou `record_exception=False` sans appel manuel.
- **Correction** : passer par `signaler_exception`, qui fait les deux gestes.
- **Résultat attendu** : un événement `exception` avec `exception.stacktrace`.

### 10.4 Le statut ne change pas après `set_status(ERROR)`

- **Symptôme** : le span reste `OK`.
- **Cause** : un `Status(OK)` a été posé avant ; il est final.
- **Correction** : ne poser `OK` qu'en connaissance de cause ; laisser `UNSET` par défaut.

### 10.5 Un traitement en thread produit une trace séparée

- **Symptôme** : une nouvelle trace apparaît pour chaque tâche en arrière-plan.
- **Cause** : le contexte n'est pas copié vers le thread (6.2).
- **Diagnostic** : `python -m labs.lab07_contexte` ; le span fautif a `parent_id: null`.
- **Correction** : `contextvars.copy_context().run` ou `context.attach`.
- **Résultat attendu** : les spans du thread ont pour parent le span de l'appelant.

### 10.6 `Overriding of current TracerProvider is not allowed`

- **Symptôme** : avertissement dans les tests ou au démarrage ; des spans n'arrivent pas où l'on les attend.
- **Cause** : deux initialisations du provider dans le même processus (par exemple un test qui appelle `telemetry.setup_tracing` alors que `support.py` en a installé un).
- **Correction** : dans les tests, n'utiliser que `support.py` ; dans l'application, un seul appel à `setup_tracing`.

### 10.7 Le test voit des spans d'un test précédent

- **Symptôme** : `AssertionError: 2 span(s) nomme(s) ...`.
- **Cause** : l'exportateur partagé n'a pas été vidé.
- **Correction** : appeler `support.vider()` dans `setUp`.

### 10.8 `ModuleNotFoundError` pour l'exportateur en mémoire

- **Symptôme** : `No module named 'opentelemetry.sdk.trace.export.in_memory_span_exporter'`.
- **Cause** : SDK absent du venv actif, ou version très ancienne.
- **Diagnostic** : `python scripts/01_verifier_installation.py`.
- **Correction** : `python -m pip install -r requirements.txt` dans le venv.

### 10.9 Un numéro de carte apparaît dans la télémétrie

- **Symptôme** : `grep` trouve un numéro dans la sortie console.
- **Cause** : la donnée est dans un attribut dont le nom ne figure pas dans la liste sensible (par exemple `paiement.numero`), ou posée avec `set_attribute` directement.
- **Correction** : passer par `ajouter_attributs`, ajouter le mot au tuple `MOTS_SENSIBLES`, et surtout ne pas exporter la donnée.
- **Résultat attendu** : `[masque]` ou absence de l'attribut.

### 10.10 Les panneaux d'erreurs sont vides dans Grafana

- **Symptôme** : « No data » sur les panneaux de ce dashboard.
- **Causes** : Flask lancé depuis le dossier d'un autre atelier (les attributs `app.erreur.*` n'existent pas) ; pas de trafic ; mode console ; `localblocks processor not found`.
- **Diagnostic** : `python scripts/04_verifier_traces_tempo.py --traceql '{ span.app.erreur.attendue = true }'` ; `docker compose logs tempo | tail`.
- **Correction** : lancer Flask depuis ce projet avec `source scripts/env_otlp.sh`, jouer un scénario, vérifier que `overrides` est actif dans `infra/tempo/tempo.yaml`.

### 10.11 Les liens ne s'affichent pas dans Grafana

- **Symptôme** : le span du lot n'indique aucune référence.
- **Cause** : le lien a été ajouté après la création du span (non pris en charge par `start_as_current_span`) ou la version de Grafana l'affiche ailleurs.
- **Correction** : passer `links=` à la création ; chercher « Links » ou « References » dans les détails du span, ou le JSON de la trace.

### 10.12 Trop d'événements : certains manquent

- **Symptôme** : un span en boucle ne montre que les premiers événements.
- **Cause** : limite du nombre d'événements par span (128 par défaut).
- **Correction** : ne poser des événements que pour les faits marquants ; résumer une boucle par un compteur d'attribut.

### 10.13 Ports déjà utilisés

- **Symptôme** : `docker compose up` signale un port occupé.
- **Diagnostic** : `bash scripts/00_verifier_prerequis.sh`.
- **Correction** : arrêter la pile de l'atelier précédent (`bash scripts/arreter_pile.sh` dans son dossier) et les services natifs (`sudo systemctl stop grafana-server loki-formation alloy`).

---

## 11. Exercices

### Exercice 1 — Attributs d'une commande imbriquée

**Objectif** : exporter une commande complexe sans objet imbriqué, sans secret et sans `None`.

**Consignes** : à partir du dictionnaire `COMMANDE` du corrigé (client imbriqué, liste de lignes, mot de passe, note vide), écrire `attributs_commande(commande)` qui retourne des attributs plats : identifiants, segment, liste des références, nombre de lignes, montant, indicateur express, et le mot de passe (qui doit sortir masqué).

**Étapes** : aplatir ; utiliser `ajouter_attributs` ; afficher le bilan.

**Résultat attendu** : `commande.produits` est une liste de textes ; `client.mot_de_passe` vaut `[masque]` ; `commande.note` est absent.

### Exercice 2 — Jalons d'un remboursement

**Objectif** : tracer un remboursement avec des événements et un span enfant.

**Consignes** : écrire `rembourser(tracer, commande_id, montant)` qui pose cinq jalons (`remboursement.demande`, `droits.verifies`, `banque.reponse_recue`, `ecriture.comptable_creee`, `remboursement.termine`) et appelle la banque dans un span enfant, car cette étape a une durée.

**Résultat attendu** : un span parent avec cinq événements dans cet ordre, et un enfant `ex02.appeler_banque`.

### Exercice 3 — Qualifier deux erreurs

**Objectif** : appliquer la politique d'erreurs à un nouveau cas.

**Consignes** : une comptabilisation peut échouer de deux façons : commande déjà remboursée (attendue) ou service comptable injoignable (inattendue, avec une nouvelle tentative). Créer les deux classes d'exception, la fonction `comptabiliser(tracer, mode)` avec `span_metier`, et tester les modes `ok`, `refus`, `panne`.

**Résultat attendu** : `refus` : span `UNSET` avec `erreur.attendue` ; `panne` : span `ERROR` avec un événement `comptabilite.nouvelle_tentative` et un événement `exception`.

### Exercice 4 — Liens pour un lot d'expédition

**Objectif** : relier un lot à quatre commandes traitées dans des traces différentes.

**Consignes** : créer quatre spans de commande (`SERVER`, traces distinctes), puis un span `ex04.expedier_lot` (`CONSUMER`) avec quatre liens portant l'identifiant de commande.

**Résultat attendu** : le lot a quatre liens ; ses attributs de lien contiennent `commande.id` ; il n'a pas de parent.

### Exercice 5 — Contexte et pool de threads

**Objectif** : écrire un exécuteur parallèle qui conserve la trace.

**Consignes** : écrire `executer_en_parallele(fonctions)` qui soumet chaque fonction à un `ThreadPoolExecutor` dans une copie du contexte de l'appelant. Vérifier que trois tâches ont pour parent le span de l'appelant.

**Résultat attendu** : `toutes_les_taches_ont_le_bon_parent: true`.

### Exercice 6 — Annuler une commande

**Objectif** : ajouter une opération métier et sa route Flask avec la politique d'erreurs.

**Consignes** : écrire `annuler_commande(commande_id)` avec `span_metier`, deux jalons (`annulation.demandee`, `annulation.effectuee`) et deux erreurs attendues : commande introuvable (404), commande non annulable car déjà payée ou validée (409). Ajouter `POST /commandes/<id>/annuler`.

**Résultat attendu** : annuler 1002 réussit ; annuler 1001 (validée) répond 409 ; annuler 9999 répond 404 ; aucun span en `ERROR`.

---

## 12. Corrections

Les corrigés exécutables sont dans `exercices/corriges/`. Chacun s'exécute avec `python -m exercices.corriges.<nom>` (mode console par défaut) et est vérifié par `tests/test_exercices.py`.

### Correction de l'exercice 1

```python
def attributs_commande(commande):
    return {
        "commande.id": commande["id"],
        "client.id": commande["client"]["id"],
        "client.segment": commande["client"]["segment"],
        "commande.produits": [ligne["produit"] for ligne in commande["lignes"]],
        "commande.nombre_lignes": len(commande["lignes"]),
        "commande.montant": commande["montant"],
        "commande.express": commande["express"],
        "client.mot_de_passe": commande["mot_de_passe_client"],
        "commande.note": commande["note"],
    }
```

```bash
python -m exercices.corriges.ex01_attributs
```

**Explication** : l'aplatissement transforme chaque donnée en type primitif ou en liste homogène ; `ajouter_attributs` masque le mot de passe (nom contenant `password`... ici `mot_de_passe`) et ignore `note`, qui vaut `None`.

### Correction de l'exercice 2

```python
with tracer.start_as_current_span("ex02.rembourser") as span:
    jalon(span, "remboursement.demande", {"remboursement.montant": montant})
    jalon(span, "droits.verifies", {"droits.ok": True})
    with tracer.start_as_current_span("ex02.appeler_banque"):
        time.sleep(0.01)
    jalon(span, "banque.reponse_recue", {"banque.statut": "accepte"})
    jalon(span, "ecriture.comptable_creee", {"ecriture.numero": "EC-2026-001"})
    jalon(span, "remboursement.termine", {"remboursement.montant": montant})
```

**Explication** : l'appel à la banque est un span car il a une durée à analyser ; les autres étapes sont instantanées. Les cinq événements restent attachés au parent.

### Correction de l'exercice 3

Les classes `RemboursementImpossible` (`attendue = True`) et `ServiceComptableIndisponible` (sans l'attribut), puis :

```python
with span_metier(tracer, "ex03.comptabiliser", attributs={"comptabilite.mode_simule": mode}) as span:
    for tentative in range(1, tentatives + 1):
        jalon(span, "comptabilite.tentative", {"comptabilite.tentative": tentative})
        if mode == "refus":
            raise RemboursementImpossible("commande deja remboursee")
        if mode == "panne":
            if tentative < tentatives:
                jalon(span, "comptabilite.nouvelle_tentative", {"raison": "delai_depasse"})
                continue
            raise ServiceComptableIndisponible("service comptable injoignable apres %d tentatives" % tentatives)
        return "ok"
```

**Explication** : la classe décide du traitement ; `span_metier` n'a pas à connaître les cas. Seule la dernière tentative échoue réellement ; les précédentes sont des événements.

### Correction de l'exercice 4

```python
liens = [Link(contexte, attributes={"commande.id": commande}) for commande, contexte in contextes]
with tracer.start_as_current_span("ex04.expedier_lot", kind=SpanKind.CONSUMER, links=liens) as lot:
    ajouter_attributs(lot, {"lot.taille": len(commandes)})
```

**Explication** : les liens sont donnés à la création. Le lot démarre sa propre trace : aucun parent.

### Correction de l'exercice 5

```python
def executer_en_parallele(fonctions, max_workers=3):
    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futurs = [pool.submit(contextvars.copy_context().run, fonction) for fonction in fonctions]
        return [futur.result() for futur in futurs]
```

**Explication** : `contextvars.copy_context()` est évalué dans le thread appelant, au moment de `submit` ; chaque tâche reçoit sa propre copie. Une copie est utilisée une seule fois : réutiliser la même pour deux tâches simultanées provoquerait une erreur.

### Correction de l'exercice 6

```python
def annuler_commande(commande_id):
    with span_metier(tracer, "annuler_commande", attributs={"commande.id": commande_id}) as span:
        jalon(span, "annulation.demandee", {"commande.id": commande_id})
        commande = metier._rechercher_commande(commande_id)
        if commande["statut"] != "en_attente":
            raise metier.ConflitMetier("Seule une commande en attente peut etre annulee", {"statut": commande["statut"]})
        with metier.DEPOT.verrou:
            metier.DEPOT.commandes[commande_id]["statut"] = "annulee"
        ajouter_attributs(span, {"commande.statut": "annulee"})
        jalon(span, "annulation.effectuee", {"commande.id": commande_id})
        return {"commande_id": commande_id, "statut": "annulee"}
```

```bash
export OTEL_EXPORTER=console
python -m exercices.corriges.ex06_annulation
curl -X POST http://127.0.0.1:5000/commandes/1002/annuler
curl -i -X POST http://127.0.0.1:5000/commandes/1001/annuler
curl -i -X POST http://127.0.0.1:5000/commandes/9999/annuler
```

**Explication** : le gestionnaire d'erreurs de `flask_app` traite `ConflitMetier` et `RessourceIntrouvable` sans modification : la politique est portée par les classes d'exception. Les trois réponses sont 200, 409 et 404, sans aucun span en `ERROR`.

---

## 13. Vérifications effectuées lors de la rédaction

### 13.1 Exécuté

| Vérification | Résultat |
|---|---|
| Compilation de tous les fichiers Python | Réussie |
| 40 tests (`tests/`) exécutés avec des **substituts** du SDK OpenTelemetry (écrits pour le test, non livrés) qui reproduisent les règles décrites : valeurs invalides ignorées, événements, liens, parents, statut `OK` final, exportateur en mémoire | 40 réussis |
| Sept laboratoires et cinq corrigés exécutés en ligne de commande avec ces substituts | Code retour 0, bilans conformes |
| Génération du dashboard et contrôle du fichier fourni (identifiants uniques, absence de chevauchement, accolades et parenthèses équilibrées, `metricsQueryType`) | Conforme |
| Analyse YAML des cinq fichiers YAML ; cohérence de Compose (volumes, fichiers montés, ports distincts) | Conformes |
| Syntaxe Bash des scripts et des blocs Bash du support | Conforme |
| `scripts/03_generer_scenarios.py` contre un serveur HTTP simulé | Scénarios `mixte` et `panne` exécutés, codes 200, 201, 400, 402, 404, 409, 503 comptés ; arrêt propre si le service est injoignable |

### 13.2 Non exécuté

| Élément | Risque principal |
|---|---|
| Le **vrai** SDK OpenTelemetry : les tests n'ont pas tourné contre lui | Écarts de comportement : format exact de `exception.type`, de la description du statut, chemins d'import |
| Flask et `FlaskInstrumentor` : gestionnaires d'erreurs, route de paiement, hook d'attributs | Erreur d'exécution non détectée |
| Docker et les images (existence des tags de `infra/.env`) | Image introuvable |
| Acceptation de `tempo.yaml` par Tempo 2.9.0 | Tempo refuse de démarrer |
| Réponse de Tempo aux requêtes de métriques et aux filtres sur un attribut booléen (`span.app.erreur.attendue = true`) | Panneau vide |
| Rendu du JSON par Grafana 12 : champ `metricsQueryType`, tableaux de traces | Panneaux vides ou ignorés |
| Affichage des événements et des liens dans l'interface de Grafana | Libellés différents selon la version |

### 13.3 À consigner lors de votre première exécution

`pip list | grep -i -E 'opentelemetry|flask'`, `docker compose images`, et le résultat de `python -m unittest discover -s tests -v` dans votre venv : c'est la première exécution des tests contre le vrai SDK. Tout écart est à corriger dans les tests ou dans `app/instrumentation.py`, pas à ignorer.

---

## 14. Références et glossaire

- Spécification OpenTelemetry, API de traçage (événements, statut, liens) : https://opentelemetry.io/docs/specs/otel/trace/api/
- Spécification, enregistrement des exceptions : https://opentelemetry.io/docs/specs/otel/trace/exceptions/
- Conventions sémantiques, enregistrement des erreurs : https://opentelemetry.io/docs/specs/semconv/general/recording-errors/
- Spécification, types et limites des attributs : https://opentelemetry.io/docs/specs/otel/common/
- OpenTelemetry Python, instrumentation (attributs, événements, statut, exceptions) : https://opentelemetry.io/docs/languages/python/instrumentation/
- Référence de l'API Python (`Span`, `Status`, `record_exception`) : https://opentelemetry-python.readthedocs.io/en/latest/api/trace.html
- Tempo, requêtes de métriques TraceQL (version 2.9) : https://grafana.com/docs/tempo/v2.9.x/metrics-from-traces/metrics-queries/configure-traceql-metrics/

| Terme | Définition |
|---|---|
| Span | Opération mesurée, avec nom, durée, attributs, événements, liens, statut |
| `SpanKind` | Rôle du span : `INTERNAL`, `SERVER`, `CLIENT`, `PRODUCER`, `CONSUMER` |
| Attribut | Paire clé-valeur d'un type primitif ou d'un tableau homogène |
| Événement | Point daté dans un span, avec attributs |
| Lien | Référence à un span d'une autre trace |
| Statut | `UNSET`, `OK` (final) ou `ERROR` |
| Erreur attendue | Réponse normale du service (validation, absence, conflit, refus) : span sans `ERROR` |
| Erreur inattendue | Panne ou bug : span en `ERROR` avec événement `exception` |
| Cardinalité | Nombre de valeurs distinctes d'un attribut |
| `InMemorySpanExporter` | Exportateur du SDK qui garde les spans en mémoire, pour les tests |
