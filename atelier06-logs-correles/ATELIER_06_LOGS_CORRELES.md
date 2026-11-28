# Atelier 06 — Logs corrélés aux traces

## 0. Fiche de l'atelier

| Élément | Contenu |
|---|---|
| Public | Participants ayant suivi les ateliers 03 à 05 (traces Python et Flask, Alloy, Tempo, Loki, Grafana, politique d'erreurs) |
| Durée proposée | 6 heures, exercices compris. Les chapitres 1 à 5 et 9 se font sans Docker |
| Système | Ubuntu 24.04, Python 3.12 ; Docker Engine et Compose V2 à partir du chapitre 6 |
| Nouveauté | Deux chemins de corrélation (logs OTLP et fichier JSON), un module de journalisation, une pile reconfigurée pour naviguer entre Tempo et Loki dans les deux sens, un dashboard de logs, des tests sur les logs en mémoire |
| Résultat | Depuis un span en erreur dans Tempo, on retrouve ses logs dans Loki ; depuis une ligne de log, on ouvre sa trace |

### Objectifs

À la fin de l'atelier, vous saurez :

1. Décrire un log OpenTelemetry (horodatage, gravité, corps, attributs, `trace_id`, `span_id`) et le distinguer d'un événement de span et d'un attribut.
2. Brancher le module `logging` de Python sur OpenTelemetry pour que chaque log émis dans un span porte les identifiants de ce span.
3. Envoyer les logs en OTLP à Alloy puis à Loki, où `trace_id` et `span_id` sont stockés en **métadonnées structurées**.
4. Écrire les mêmes logs en JSON avec le `trace_id` dans le texte (chemin B) et les collecter par fichier.
5. Choisir les niveaux et les champs d'un log, sans fuite de données sensibles.
6. Configurer et diagnostiquer la navigation Tempo vers Loki et Loki vers Tempo dans Grafana.
7. Tester les logs et leurs identifiants de trace en mémoire.
8. Mener un diagnostic complet : alerte, trace en erreur, logs de la trace.

### Ce que cet atelier reprend

Le projet est autonome. Il reprend `app/instrumentation.py` de l'atelier 05 sans modification, l'API Flask (clients, commandes, paiement avec réessai) et la configuration de Tempo. Les points nouveaux sont signalés « NOUVEAU ».

### Arborescence

```text
atelier06-logs-correles/
├── README.md                                  plan de route
├── ATELIER_06_LOGS_CORRELES.md                ce support
├── requirements.txt                           mêmes cinq paquets Python
├── logs/                                      NOUVEAU : fichier JSON du chemin B (monté dans Alloy)
├── app/
│   ├── telemetry.py                           traces + setup_logging (NOUVEAU)
│   ├── otel_logs.py                           NOUVEAU : seul fichier qui importe le signal logs du SDK
│   ├── journal.py                             NOUVEAU : journaliser, chemins A et B, configuration
│   ├── instrumentation.py                     spans (inchangé, atelier 05)
│   ├── metier.py                              instrumenté en spans et en logs
│   └── flask_app.py                           journalisation des requêtes et des erreurs
├── labs/                                      cinq laboratoires
├── dashboard/construire.py                    dashboard « Logs corrélés aux traces »
├── infra/                                     Alloy (chemins A et B), Tempo, Loki, Grafana
├── scripts/                                   prérequis, pile, scénarios, vérification Tempo et Loki
├── tests/                                     tests des logs et des spans en mémoire
├── exercices/corriges/                        six corrections exécutables
└── docs/RAPPORT_VERIFICATION.md
```

### Conventions

- Les commandes s'exécutent depuis la racine du projet.
- Les sorties sont illustratives : identifiants et heures seront différents chez vous.
- **Interpréter** explique comment lire un résultat.

---

## 1. Le modèle d'un log OpenTelemetry

### 1.1 Qu'est-ce qui change par rapport à une ligne de log ?

Un log OpenTelemetry est un enregistrement structuré. Il contient :

| Champ | Rôle |
|---|---|
| Horodatage | Quand le fait s'est produit |
| Gravité | Niveau (`DEBUG`, `INFO`, `WARN`, `ERROR`...) en texte et en nombre |
| Corps | Le message |
| Attributs | Champs clé-valeur (`commande.id`, `http.status_code`) |
| `trace_id`, `span_id` | Le span en cours au moment de l'émission, s'il y en a un |
| Ressource | Le service émetteur (`service.name`, version, environnement) |

Le gain pratique est la **corrélation** : un log porte l'identifiant du span dans lequel il a été émis. Depuis Tempo, on retrouve les logs d'une requête précise ; depuis un log, on ouvre la trace. Sans ces identifiants, il faut rapprocher des horodatages à la main.

### 1.2 Log, événement ou attribut ?

| Information | Choix | Raison |
|---|---|---|
| État final recherchable (montant, statut) | Attribut de span | Une valeur par span, interrogeable en TraceQL |
| Jalon daté qui fait partie du récit de la trace | Événement de span | Visible dans la cascade, ordre garanti |
| Détail lisible par un humain, volumineux, ou à filtrer en volume | Log | Stocké et interrogé dans Loki, sans alourdir la trace |
| Erreur à diagnostiquer | Les deux : statut et événement dans le span, log avec pile d'appels | La trace dit où, le log dit pourquoi |

Règle pratique : si l'information doit **sélectionner des traces**, mettez-la en attribut. Si elle doit **expliquer** ce qui s'est passé, mettez-la en log.

### 1.3 Un signal encore en évolution

Le signal logs du SDK Python est moins stable que les traces : ses modules portent un préfixe `_` (`opentelemetry.sdk._logs`), et certains noms changent entre versions (classes d'exportateurs en mémoire, notamment). Le projet isole donc tous ces imports dans un seul fichier, `app/otel_logs.py`. Si un import casse après une mise à jour, c'est le seul fichier à adapter. Le support gèle les versions que vous installez avec `pip freeze` (chapitre 2).

---

## 2. Mettre en place les logs

### 2.1 Les trois fichiers

| Fichier | Rôle |
|---|---|
| `app/otel_logs.py` | Crée l'exportateur (console ou OTLP), le `LoggerProvider`, le `LoggingHandler` ; fournit l'exportateur en mémoire des tests |
| `app/journal.py` | Fonctions de journalisation (`obtenir_logger`, `journaliser`), chemin B (filtre, format JSON), configuration des sorties |
| `app/telemetry.py` | `setup_tracing` (inchangé) et `setup_logging`, qui délègue à `journal.configurer_journaux` |

```python
"""Isole les imports du signal « logs » du SDK OpenTelemetry Python.

Le signal logs du SDK Python est encore en developpement : les modules portent un prefixe ``_``
(``opentelemetry.sdk._logs``) et peuvent changer entre versions. Tout ce qui en depend est ici ;
si un import casse apres une mise a jour, c'est le seul fichier a adapter.
"""
from __future__ import annotations

import logging
import threading

from opentelemetry._logs import set_logger_provider
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor, ConsoleLogExporter, SimpleLogRecordProcessor

_verrou = threading.RLock()
_provider = None


def creer_exporteur(nom, endpoint=None):
    """Exportateur de logs : ``console`` (JSON sur la sortie standard) ou ``otlp`` (gRPC)."""
    if nom == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
        return OTLPLogExporter(endpoint=endpoint, insecure=endpoint.startswith("http://"))
    return ConsoleLogExporter()


def creer_provider(resource, exporteur, simple=False):
    """Cree le LoggerProvider et l'installe comme provider global (une seule fois par processus)."""
    global _provider
    provider = LoggerProvider(resource=resource)
    processeur = SimpleLogRecordProcessor(exporteur) if simple else BatchLogRecordProcessor(exporteur)
    provider.add_log_record_processor(processeur)
    with _verrou:
        set_logger_provider(provider)
        _provider = provider
    return provider


def creer_handler(provider, niveau=logging.INFO):
    """Handler ``logging`` qui convertit chaque enregistrement en log OpenTelemetry (avec trace_id et span_id)."""
    return LoggingHandler(level=niveau, logger_provider=provider)


def flush(timeout_millis=5000):
    with _verrou:
        provider = _provider
    return bool(provider.force_flush(timeout_millis)) if provider is not None else False


def arreter():
    global _provider
    with _verrou:
        provider, _provider = _provider, None
    if provider is not None:
        provider.shutdown()


def exporteur_memoire():
    """Exportateur de logs en memoire pour les tests. Le nom de la classe depend de la version du SDK."""
    try:
        from opentelemetry.sdk._logs.export import InMemoryLogExporter as classe
    except ImportError:
        from opentelemetry.sdk._logs.export import InMemoryLogRecordExporter as classe
    return classe()


def lire_enregistrements(exporteur):
    """Retourne les enregistrements termines, que le SDK expose un LogData (``.log_record``) ou l'enregistrement."""
    return [getattr(e, "log_record", e) for e in exporteur.get_finished_logs()]
```

**Points à retenir**

- Un `LoggerProvider` reçoit des `LogRecord` ; un **processeur** les passe à un **exportateur**. En production on utilise `BatchLogRecordProcessor` (envoi par lots) ; les tests utilisent `SimpleLogRecordProcessor` (envoi immédiat).
- Le `LoggingHandler` est un handler `logging` standard. Il lit le span courant au moment de l'émission pour renseigner `trace_id` et `span_id`, et recopie les champs `extra` en attributs.
- Le **resource** doit être le même que celui des traces : c'est `telemetry.get_resource()`. Ainsi le `service.name` d'un log est celui du span, ce qui rend possible la jointure par service.

### 2.2 Choisir les sorties : `APP_LOGS`

| Valeur | Effet |
|---|---|
| `otlp` (défaut) | Chemin A. Avec `OTEL_EXPORTER=console` : logs OpenTelemetry affichés en JSON sur la sortie standard. Avec `OTEL_EXPORTER=otlp` : envoi à Alloy |
| `fichier` | Chemin B. Une ligne JSON par log dans `APP_LOG_FICHIER` (défaut `logs/app.jsonl`) |
| `texte` | Format lisible sur la sortie d'erreur, avec `[trace=… span=…]` : pratique pour apprendre |
| `aucune` | Aucun handler |

Les valeurs se combinent avec des virgules (`otlp,fichier`). Une valeur inconnue arrête le programme avec un message explicite. `APP_LOG_NIVEAU` (défaut `INFO`) règle le niveau minimal.

`source scripts/env_console.sh` active `otlp,texte` en mode console ; `source scripts/env_otlp.sh` active `otlp` vers Alloy.

### 2.3 Pourquoi un logger `atelier06` et pas le logger racine

Tous les loggers de l'application s'appellent `atelier06.<module>`, et les handlers sont posés sur `atelier06`, avec `propagate = False`. Raisons :

- Les journaux internes du SDK, de gRPC et de Werkzeug ne sont pas envoyés dans le pipeline d'observabilité : un exportateur qui journalise ses propres erreurs vers lui-même créerait une boucle.
- Le bruit de bibliothèques n'envahit pas Loki.
- Les tests peuvent poser leur handler sans interférer avec le reste.

### 2.4 Arrêt propre

`telemetry.flush()` et `telemetry.shutdown()` exportent les spans **et** les logs restants. Les laboratoires et le serveur Flask les appellent à la sortie : sans cela, les derniers logs d'un programme court restent dans le tampon du processeur par lots.

### 2.5 Geler les versions

Une fois l'installation vérifiée :

```bash
python -m pip freeze | grep -i -E 'opentelemetry|flask|grpc|protobuf' > requirements.lock.txt
```

Conservez ce fichier : il décrit un état qui fonctionne, utile si une mise à jour modifie le signal logs.

---

## 3. Premier log corrélé

### 3.1 Laboratoire 1

```bash
source .venv/bin/activate
source scripts/env_console.sh
python -m labs.lab01_log_dans_span
```

Le laboratoire émet quatre logs : un hors de tout span, un dans le span parent, un dans le span enfant, puis un de nouveau dans le parent. Sur la sortie d'erreur (format `texte`) :

```text
2026-11-28 18:47:18,458 INFO    [trace= span=] atelier06.lab01: Log hors de tout span
2026-11-28 18:47:18,458 INFO    [trace=a748cd96d1d8d2e841f71505e6260606 span=32d7a320f8877f0b] atelier06.lab01: Log dans le span parent
2026-11-28 18:47:18,458 INFO    [trace=a748cd96d1d8d2e841f71505e6260606 span=d93f3d46fbf920c6] atelier06.lab01: Log dans le span enfant
2026-11-28 18:47:18,458 INFO    [trace=a748cd96d1d8d2e841f71505e6260606 span=32d7a320f8877f0b] atelier06.lab01: Log de nouveau dans le parent
```

**Interpréter** : le premier log n'a ni `trace` ni `span`. Les trois suivants partagent la **même trace**, et le `span` change selon le span en cours : celui de l'enfant pour le log de l'enfant, puis celui du parent de nouveau. Le log suit le span courant, pas le module qui l'émet. Sur la sortie standard, le chemin A affiche les mêmes identifiants dans les champs `trace_id` et `span_id` de chaque log OpenTelemetry (en JSON, `trace_id` y est écrit en hexadécimal ou en entier selon la version).

### 3.2 Laboratoire 2 : niveaux et exceptions

```bash
python -m labs.lab02_niveaux_exceptions
```

Le laboratoire émet un `DEBUG`, un `INFO`, un `WARNING` et un `ERROR` avec une exception. Le niveau du logger est `INFO` : le `DEBUG` est ignoré. Le log d'erreur porte `exception.type`, `exception.message` et `exception.stacktrace` (chemin A) ou un champ `exception` (chemin B).

**À retenir sur les exceptions.** Une exception ne porte une pile d'appels qu'**après avoir été levée**. Journalisez-la dans un `except`, ou dans un gestionnaire d'erreurs qui la reçoit, jamais sur une instance créée mais pas encore levée : le log contiendrait le type et le message, sans pile. C'est une erreur qui s'est produite lors de la rédaction de cet atelier (corrigé 1).

### 3.3 Laboratoire 3 : les champs d'un log

```bash
python -m labs.lab03_attributs_log
```

Les champs d'un log suivent les mêmes règles que les attributs de span (atelier 05), parce que `journaliser` réutilise `attributs_surs` :

| Champ fourni | Résultat |
|---|---|
| `"Commande ID": "CMD-2026-0007"` | Clé normalisée en `commande_id` |
| `"carte": "4111111111111111"` | Valeur remplacée par `[masque]` |
| `"produits": ["REF-A", "REF-B"]` | Liste homogène conservée |
| `"options": {"cadeau": True}` | Texte JSON |
| `"note": None` | Ignoré |
| Texte de 400 caractères | Tronqué à 256 |

**Attention** : le masquage s'applique aux **champs**, pas au **message**. `journaliser(LOG, INFO, "Paiement par carte %s" % carte)` écrit le numéro en clair. Mettez les données variables dans les champs, jamais dans le texte du message.

### 3.4 Laboratoire 5 : le contexte dans un thread

```bash
python -m labs.lab05_threads
```

Résultat : le log émis depuis un thread démarré sans précaution n'a **ni `trace_id` ni `span_id`** (`["", ""]`), tandis que celui d'un thread lancé avec `copy.run` (copie du contexte, atelier 05) reprend ceux du parent. C'est la même règle que pour les spans : le contexte de trace ne traverse pas un thread tout seul, et un log n'échappe pas à cette règle.

---

## 4. Journaliser l'API Flask

### 4.1 Où journalise-t-on, à quel niveau ?

Le principe : **un fait, un log, au bon endroit**. Les erreurs traversent plusieurs spans imbriqués ; si chaque couche les journalisait, on obtiendrait trois lignes pour une seule erreur.

| Situation | Niveau | Où | Contenu |
|---|---|---|---|
| Fait métier réussi (client créé, commande enregistrée, paiement autorisé) | `INFO` | `metier.py`, dans le span de l'opération | Identifiants et montants, jamais de secret |
| Anomalie récupérable (délai dépassé, nouvelle tentative) | `WARNING` | `metier.py`, à chaque réessai | Numéro de tentative |
| Erreur métier **attendue** (404, 400, 402, 409) | `WARNING` | `flask_app.py`, gestionnaire d'erreurs | Code applicatif, statut HTTP |
| Panne **inattendue** (délai épuisé, bug) | `ERROR` avec `exc_info` | `flask_app.py`, gestionnaire d'erreurs | Pile d'appels |
| Fin de requête | `INFO` | `flask_app.py`, `after_request` | Méthode, route-modèle, statut, durée |

La couche métier ne journalise donc **pas** les erreurs attendues ni les pannes : le test `test_erreurs_attendues_non_journalisees_par_le_metier` le vérifie. Elles remontent, et un seul gestionnaire les journalise, dans le span serveur encore actif.

### 4.2 Le helper `journaliser`

```python
def journaliser(logger, niveau, message, champs=None, exc_info=None):
    surs = {cle: valeur for cle, valeur in attributs_surs(champs).items() if cle not in RESERVES}
    logger.log(niveau, message, extra=surs, exc_info=exc_info, stacklevel=2)
```

- `attributs_surs` normalise les clés, masque les secrets, ignore `None`.
- `RESERVES` évite d'écraser un attribut interne de `logging` (`name`, `args`, `message`...) : un champ nommé `name` serait silencieusement refusé par le module standard.
- `stacklevel=2` fait pointer l'emplacement du log (`code.lineno`, `code.function`) sur l'appelant et non sur le helper.

### 4.3 Les gestionnaires d'erreurs

```python
    @app.errorhandler(metier.ErreurMetier)
    def gerer_erreur_metier(erreur):
        signaler_exception(trace.get_current_span(), erreur)
        journaliser(LOG, logging.WARNING, "Erreur metier attendue",
                    {"erreur.code": erreur.code, "erreur.message": erreur.message, "http.status_code": erreur.statut_http})
        return reponse_erreur(erreur.statut_http, erreur.code, erreur.message, erreur.details)

    @app.errorhandler(metier.PasserelleIndisponible)
    def gerer_passerelle(erreur):
        signaler_exception(trace.get_current_span(), erreur)
        journaliser(LOG, logging.ERROR, "Passerelle de paiement indisponible",
                    {"erreur.code": erreur.code, "http.status_code": 503}, exc_info=erreur)
        return reponse_erreur(503, erreur.code, "Service de paiement indisponible")
```

La même exception produit donc, en un seul geste, trois traces cohérentes : un statut et un événement dans le span (atelier 05), un log avec pile d'appels, et une réponse HTTP.

### 4.4 Manipulations en mode console

Terminal 1 :

```bash
source .venv/bin/activate
source scripts/env_console.sh
python -m app.flask_app
```

Terminal 2 :

```bash
curl -i -X POST http://127.0.0.1:5000/commandes -H "Content-Type: application/json" -d '{"client_id":42,"montant":250.50}'
curl -i -X POST http://127.0.0.1:5000/commandes/1003/payer -H "Content-Type: application/json" -d '{"carte":"4242424242424242","simuler":"ok"}'
```

**M1 — Une requête, plusieurs logs, une trace.** Dans la réponse HTTP, l'en-tête `X-Trace-Id` donne l'identifiant de la trace. Dans le terminal 1 (format texte, sortie d'erreur), cherchez cet identifiant : les logs « Creation de commande demandee », « Commande enregistree » et « Requete traitee » le portent, avec deux `span` différents : le span `creer_commande` pour les deux premiers, le span serveur Flask pour « Requete traitee ».

**M2 — Aucun numéro de carte.** Après le paiement :

```bash
python -m app.flask_app > sortie.txt 2>&1
```

(relancez le serveur ainsi, rejouez le paiement, arrêtez avec Ctrl+C) puis :

```bash
grep -c 4242424242424242 sortie.txt
grep -c derniers_chiffres sortie.txt
```

Résultat attendu : `0` pour le numéro complet ; au moins `1` pour les quatre derniers chiffres, présents dans les attributs des logs OpenTelemetry affichés en console.

**M3 — Paiement refusé (erreur attendue).** Créez une commande puis payez avec `"simuler":"refus"` : réponse 402. Un seul log de niveau `WARNING`, « Erreur metier attendue », avec `erreur.code=paiement_refuse` ; aucun `ERROR`, aucune pile d'appels.

**M4 — Panne de la passerelle.** Créez une commande puis payez avec `"simuler":"timeout"` : réponse 503. Dans l'ordre : deux « Demande d'autorisation envoyee », un `WARNING` « Delai depasse, nouvelle tentative », puis un `ERROR` « Passerelle de paiement indisponible » avec la pile d'appels. Tous partagent le même `trace`.

**M5 — Les lignes de départ.** « Application demarree » est émise à la création de l'application, hors de tout span : son `trace` est vide, c'est normal.

---

## 5. Le chemin B : le trace ID dans le texte

### 5.1 Principe

Au lieu de transmettre des logs OpenTelemetry, l'application écrit des lignes JSON qui contiennent elles-mêmes `trace_id` et `span_id`. Un collecteur lit le fichier. C'est le chemin le plus courant quand on ne peut pas modifier l'application pour parler OTLP, ou quand on veut conserver un fichier de logs local.

```python
class FiltreContexteTrace(logging.Filter):
    def filter(self, record):
        record.trace_id, record.span_id = contexte_courant()
        return True
```

Le filtre recopie les identifiants du span courant dans l'enregistrement ; `FormatteurJSON` produit une ligne par log :

```json
{"timestamp": "2026-11-28T18:47:18.458+00:00", "level": "info", "logger": "atelier06.lab01", "message": "Log dans le span parent", "service": "atelier06-lab01", "trace_id": "a748cd96d1d8d2e841f71505e6260606", "span_id": "32d7a320f8877f0b"}
```

Pour un log d'erreur, un champ `exception` contient la pile d'appels. Les champs fournis à `journaliser` sont ajoutés au niveau supérieur. Hors de tout span, `trace_id` et `span_id` valent `""`.

Le paquet `opentelemetry-instrumentation-logging` offre une injection équivalente (`otelTraceID`, `otelSpanID` dans le format de log, activable par `OTEL_PYTHON_LOG_CORRELATION=true`). Il est publié en version bêta ; l'atelier utilise un filtre de quelques lignes pour ne pas ajouter de dépendance.

### 5.2 Laboratoire 4 : le même log par les deux chemins

```bash
source scripts/env_console.sh
python -m labs.lab04_chemins
```

Le laboratoire émet un log dans un span, le capture sous forme JSON (chemin B) et laisse le chemin A s'afficher en console. **Interpréter** : le bilan donne `span.trace_id` et `chemin_b_ligne_json.trace_id` identiques ; le log OpenTelemetry en console porte les mêmes identifiants (en entier ou en hexadécimal selon la version). Les champs `commande.id` et `commande.montant_ttc` sont présents dans les deux représentations.

### 5.3 Collecte par Alloy

Dans `infra/alloy/config.alloy`, le chemin B tient en quatre blocs :

```text
local.file_match "journaux_app" {
  path_targets = [{
    "__path__"     = "/var/log/app/*.jsonl",
    "job"          = "atelier06-fichier",
    "service_name" = "atelier06-flask-fichier",
  }]
}

loki.source.file "journaux_app" {
  targets    = local.file_match.journaux_app.targets
  forward_to = [loki.process.journaux_app.receiver]
}

loki.process "journaux_app" {
  stage.json { expressions = { niveau = "level", trace_id = "trace_id", span_id = "span_id" } }
  stage.labels { values = { niveau = "" } }
  stage.structured_metadata { values = { trace_id = "", span_id = "" } }
  forward_to = [loki.write.local.receiver]
}

loki.write "local" {
  endpoint { url = "http://loki:3100/loki/api/v1/push" }
}
```

- Le dossier `logs/` du projet est monté en lecture seule dans le conteneur Alloy (`../logs:/var/log/app:ro`) : l'application, lancée **depuis la racine du projet**, écrit `logs/app.jsonl`.
- `stage.json` extrait `level`, `trace_id` et `span_id` de la ligne.
- Le niveau devient un **label** (peu de valeurs possibles). Le `trace_id` devient une **métadonnée structurée** : il a une cardinalité illimitée et ne doit jamais être un label.
- `service_name` vaut `atelier06-flask-fichier` : les logs du fichier restent séparés de ceux du chemin A, ce qui évite de compter deux fois les mêmes événements si vous activez les deux chemins.

### 5.4 Comparer les deux chemins

| | Chemin A : OTLP | Chemin B : fichier JSON |
|---|---|---|
| Modification de l'application | `LoggingHandler` du SDK | Filtre et formateur `logging` |
| Transport | Réseau (gRPC) vers Alloy | Fichier lu par Alloy |
| Perte en cas de panne du collecteur | Possible (tampon mémoire) | Le fichier reste ; Alloy reprend sa lecture |
| Où est le `trace_id` dans Loki | Métadonnée structurée `trace_id` | Métadonnée structurée extraite du JSON ; aussi dans le texte de la ligne |
| Lien Loki vers Tempo | Champ dérivé de type `label` | Champ dérivé de type `regex` sur la ligne |
| Corps du log | Le message | La ligne JSON complète |
| Dépendances Python | SDK logs (signal en évolution) | Bibliothèque standard |
| Format des niveaux | `severity_text` | `level` en minuscules |

Les deux chemins se complètent : le chemin A est plus riche (ressource, attributs typés, lien direct avec le contexte OpenTelemetry), le chemin B plus robuste et indépendant du SDK.

---

## 6. La pile Docker et les requêtes LogQL

### 6.1 Démarrer

Arrêtez la pile d'un atelier précédent (mêmes ports), puis :

```bash
bash scripts/00_verifier_prerequis.sh
cd infra && docker compose up -d && cd ..
docker compose -f infra/docker-compose.yml ps
bash scripts/02_verifier_pile.sh
```

**Contrôle** : `Pile operationnelle.` Le script vérifie aussi que le dashboard est provisionné et que la datasource Loki contient des champs dérivés.

### 6.2 Ce qui a changé par rapport à l'atelier 05

| Fichier | Changement |
|---|---|
| `infra/alloy/config.alloy` | Chemin B ajouté (`loki.source.file`, `loki.process`, `loki.write`) ; chemin A inchangé |
| `infra/docker-compose.yml` | Alloy monte `../logs` |
| `infra/grafana/provisioning/datasources/datasources.yaml` | Requête personnalisée Tempo vers Loki ; champs dérivés Loki vers Tempo |
| `infra/loki/loki-config.yaml` | `allow_structured_metadata: true` (nécessaire) ; âge maximal des échantillons étendu à 7 jours |
| `infra/tempo/tempo.yaml` | Inchangé |

### 6.3 Envoyer des logs et vérifier

Terminal 1 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
export APP_LOGS=otlp,fichier
python -m app.flask_app
```

Terminal 2 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python scripts/03_generer_scenarios.py --scenario mixte --duree 90
python scripts/05_verifier_logs_loki.py --logql '{service_name="atelier06-flask"}'
python scripts/05_verifier_logs_loki.py --logql '{job="atelier06-fichier"}'
```

**Contrôle** : chacune des deux commandes affiche des lignes. La première vient du chemin A, la seconde du chemin B.

### 6.4 Les requêtes à connaître

Le modèle de stockage de Loki explique ces requêtes : les **labels** sélectionnent le flux (peu de valeurs), les **métadonnées structurées** sont filtrées ensuite, sans créer de flux par valeur.

| Objectif | LogQL |
|---|---|
| Tous les logs du service (chemin A) | `{service_name="atelier06-flask"}` |
| Logs d'une trace (chemin A) | `{service_name="atelier06-flask"} \| trace_id="<id>"` |
| Logs d'une trace (chemin B) | `{job="atelier06-fichier"} \|= "<id>"` |
| Erreurs et avertissements | `{service_name="atelier06-flask"} \| detected_level=~"error\|warn"` |
| Logs d'un paiement refusé | `{service_name="atelier06-flask"} \|= "paiement_refuse"` |
| Volume par niveau | `sum by (detected_level) (count_over_time({service_name="atelier06-flask"} [1m]))` |
| Erreurs par seconde | `sum(rate({service_name="atelier06-flask"} \| detected_level="error" [1m]))` |

`detected_level` est un champ que Loki ajoute lui-même à partir de la gravité ; si votre version ne le propose pas, utilisez `severity_text` (métadonnée envoyée par OTLP) ou un filtre de texte. Le script `scripts/05_verifier_logs_loki.py --trace-id <id>` construit pour vous la première requête avec identifiant (ou la seconde avec `--flux '{job="atelier06-fichier"}'`).

**Pourquoi ne pas faire de `trace_id` un label ?** Chaque valeur distincte d'un label crée un flux séparé dans Loki. Avec un identifiant par requête, on obtiendrait un flux par requête : l'index grossirait sans mesure. Les métadonnées structurées existent précisément pour ces valeurs à forte cardinalité.

### 6.5 Récupérer un identifiant de trace

Trois façons :

- L'en-tête `X-Trace-Id` de la réponse HTTP (`curl -i`).
- Une recherche TraceQL : `python scripts/04_verifier_traces_tempo.py --traceql '{ status = error }'` affiche des identifiants.
- Grafana, onglet Explore, source Tempo.

Puis : `python scripts/05_verifier_logs_loki.py --trace-id <id>`.

---

## 7. Naviguer entre Tempo et Loki dans Grafana

### 7.1 De Tempo vers Loki

La datasource Tempo contient un bloc `tracesToLogsV2`. Par défaut, Grafana construit une requête qui cherche l'identifiant de trace **dans le texte** de la ligne ; elle ne fonctionne donc pas avec les logs OTLP, où `trace_id` est une métadonnée. L'atelier utilise une **requête personnalisée** :

```yaml
tracesToLogsV2:
  datasourceUid: loki
  spanStartTimeShift: "-5m"
  spanEndTimeShift: "5m"
  filterByTraceID: false
  filterBySpanID: false
  customQuery: true
  query: '{$${__tags}} | trace_id="$${__span.traceId}"'
  tags:
    - key: service.name
      value: service_name
```

- `tags` convertit l'attribut `service.name` du span en label Loki `service_name` : `{$${__tags}}` devient `{service_name="atelier06-flask"}`.
- `filterByTraceID: false` et `customQuery: true` : c'est notre requête qui filtre sur `trace_id`.
- Les décalages de ±5 minutes élargissent la fenêtre : les logs peuvent arriver après le span (envoi par lots).

### 7.2 Le double dollar

Grafana remplace `$VARIABLE` et `${VARIABLE}` par des variables d'environnement lorsqu'il lit les fichiers de provisioning. Un modèle Grafana comme `${__span.traceId}` serait donc remplacé par une chaîne vide avant même d'être lu. Pour le conserver, on écrit **deux signes dollar** devant l'accolade : `$${__span.traceId}`. Le test `test_modeles_grafana_proteges_du_provisioning` vérifie qu'aucun modèle n'est resté non protégé. Si vous saisissez la même requête dans l'interface, un seul dollar suffit.

### 7.3 De Loki vers Tempo : les champs dérivés

Deux champs dérivés dans la datasource Loki :

| Champ | Type | Extraction | Pour quel chemin |
|---|---|---|---|
| `trace_id_otlp` | `label` | La métadonnée `trace_id` | Chemin A (le corps du log n'est que le message) |
| `trace_id_fichier` | `regex` | `"trace_id":\s*"([0-9a-f]{32})"` dans la ligne JSON | Chemin B |

Chacun a pour URL `$${__value.raw}` et pour cible la datasource `tempo` : Grafana affiche un lien « Voir la trace » dans le détail de la ligne.

Un retour d'expérience publié signale qu'un champ dérivé de type `label` peut ne pas résoudre la valeur d'une métadonnée structurée OTLP dans certaines interfaces, et qu'un type `regex` appliqué au contenu JSON de la ligne fonctionne. Cette réserve concerne le chemin A : **testez-le avec votre version de Grafana**. Si le lien du chemin A est vide, le chemin B reste fonctionnel.

### 7.4 Manipulation : de la trace aux logs

1. Jouez le scénario `panne` : `python scripts/03_generer_scenarios.py --scenario panne --duree 60`.
2. Grafana, Explore, source `Tempo-Formation`, requête TraceQL `{ name = "paiement.autoriser" && status = error }`.
3. Ouvrez une trace, puis le span `paiement.autoriser`.
4. Dans les détails du span, cherchez l'icône ou le lien **Logs for this span** (selon la version).
5. Grafana ouvre Loki avec `{service_name="atelier06-flask"} | trace_id="<id>"`.

**Résultat attendu** : les logs de la requête : deux « Demande d'autorisation envoyee », un `WARNING` de nouvelle tentative, un `ERROR` avec pile d'appels, « Requete traitee ». Pas de log d'une autre requête.

### 7.5 Manipulation : du log à la trace

1. Explore, source `Loki-Formation`, requête `{service_name="atelier06-flask"} | detected_level="error"`.
2. Cliquez sur une ligne pour la déplier.
3. Dans la section des champs dérivés (ou « Links »), cliquez sur **Voir la trace**.
4. Grafana ouvre la trace dans Tempo.

### 7.6 Si le lien ne fonctionne pas : la configuration manuelle

1. Connections, Data sources, `Tempo-Formation`, section **Trace to logs**.
2. Choisissez la datasource Loki, ajoutez la balise `service.name` mappée sur `service_name`, activez **Use custom query** et saisissez `{${__tags}} | trace_id="${__span.traceId}"` (un seul dollar dans l'interface).
3. Pour Loki : `Loki-Formation`, section **Derived fields**, ajoutez un champ de type Regex ou Label, URL `${__value.raw}`, **Internal link** vers Tempo.
4. Sauvegardez et testez : cette manipulation est la référence ; le provisionnement la reproduit.

---

## 8. Le dashboard

Le dashboard « Atelier 06 - Logs corrélés aux traces » s'ouvre par défaut (dossier **Atelier 06**). Il se génère avec `python -m dashboard.construire`.

| Section | Panneau | Source |
|---|---|---|
| Guide | Étapes de lecture | Texte |
| Vue d'ensemble | Logs par seconde ; avertissements par seconde ; erreurs par seconde | Loki |
| | Requêtes en erreur (traces) par seconde | Tempo |
| Logs | Logs par niveau (barres empilées) | Loki |
| | Erreurs et avertissements récents | Loki, panneau « logs » |
| | Logs de la trace saisie (variable `trace_id`) | Loki, panneau « logs » |
| | Logs du fichier JSON (chemin B) | Loki, panneau « logs » |
| Traces | Traces avec erreur inattendue ; paiements en erreur | Tempo, tableaux |

**La variable `trace_id`** est une zone de texte dont la valeur par défaut est `.+` (toutes les traces). La requête `{service_name="atelier06-flask"} | trace_id=~"$trace_id"` filtre sur une expression régulière : collez un identifiant de 32 caractères pour ne voir que les logs de cette trace.

**Lecture par scénario**

| Scénario | Ce que vous devez voir |
|---|---|
| `refus` | Beaucoup d'avertissements (`Erreur metier attendue`), aucune erreur |
| `panne` | Avertissements de nouvelle tentative, puis erreurs avec pile d'appels ; la requête en erreur des traces monte en même temps |
| `mixte` | Les deux familles, les deux compteurs de gauche et le compteur Tempo cohérents |

**Cohérence** : le nombre d'erreurs de logs doit être proche du nombre de requêtes en erreur des traces, car une panne produit une seule ligne `ERROR` (gestionnaire d'erreurs) et un seul span serveur en erreur. Un écart important indique un log manquant ou dupliqué.

---

## 9. Tester les logs

### 9.1 Principe

Comme pour les spans (atelier 05), on lit les logs produits par le code dans un exportateur en mémoire, sans collecteur. Le point nouveau est la **corrélation** : un test peut vérifier que le log est bien dans le bon span.

### 9.2 Le support de tests

```python
"""Fournisseurs de traces et de logs en memoire, partages par les tests (un seul provider par processus).

- Traces : TracerProvider + SimpleSpanProcessor + InMemorySpanExporter.
- Logs : LoggerProvider + SimpleLogRecordProcessor + exportateur de logs en memoire (voir app/otel_logs.py :
  le nom de la classe depend de la version du SDK) ; un LoggingHandler est pose sur le logger ``atelier06``.
Les tests videntent les deux exportateurs avant chaque cas (``vider()``).
"""
import logging
import os

os.environ.setdefault("APP_LATENCE_FACTEUR", "0")

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from app import journal, otel_logs

EXPORTER = InMemorySpanExporter()
_PROVIDER = TracerProvider()
_PROVIDER.add_span_processor(SimpleSpanProcessor(EXPORTER))
trace.set_tracer_provider(_PROVIDER)

LOG_EXPORTER = otel_logs.exporteur_memoire()
_LOGGER_PROVIDER = otel_logs.creer_provider(Resource.create({"service.name": "tests"}), LOG_EXPORTER, simple=True)
_RACINE = logging.getLogger(journal.RACINE)
_RACINE.setLevel(logging.INFO)
_RACINE.propagate = False
# Handler pose sans marque : configurer_journaux() et retirer_handlers() ne le retirent pas.
_RACINE.addHandler(otel_logs.creer_handler(_LOGGER_PROVIDER, logging.DEBUG))


def tracer(nom="tests"):
    return trace.get_tracer(nom)


def vider():
    EXPORTER.clear()
    LOG_EXPORTER.clear()


def spans():
    return list(EXPORTER.get_finished_spans())


def par_nom(nom):
    trouves = [s for s in spans() if s.name == nom]
    if len(trouves) != 1:
        raise AssertionError("%d span(s) nomme(s) %r : %s" % (len(trouves), nom, [s.name for s in spans()]))
    return trouves[0]


def evenements(span, nom=None):
    return [e for e in span.events if nom is None or e.name == nom]


def logs():
    return otel_logs.lire_enregistrements(LOG_EXPORTER)


def logs_de(message):
    return [e for e in logs() if e.body == message]


def trace_hex(enregistrement):
    identifiant = getattr(enregistrement, "trace_id", 0) or 0
    return format(identifiant, "032x") if identifiant else ""


def span_hex(enregistrement):
    identifiant = getattr(enregistrement, "span_id", 0) or 0
    return format(identifiant, "016x") if identifiant else ""
```

Points importants :

- Le nom de la classe d'exportateur en mémoire dépend de la version du SDK. `otel_logs.exporteur_memoire()` essaie les deux noms connus ; `scripts/01_verifier_installation.py` affiche celui qui a été trouvé.
- Un enregistrement lu peut être un objet « données de log » dont l'enregistrement se trouve dans `.log_record`, ou l'enregistrement lui-même, selon la version : `lire_enregistrements` s'en occupe.
- Le handler des tests est posé **sans la marque** du projet, de sorte que `configurer_journaux` et `retirer_handlers` ne le retirent pas.
- `trace_hex` et `span_hex` convertissent les identifiants entiers en hexadécimal et traitent « absent » (0 ou `None`) comme la chaîne vide.

### 9.3 Exemple : le log est dans le bon span

```python
def test_paiement_ok_ne_fuit_pas_la_carte(self):
    metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "ok"})
    demande = support.logs_de("Demande d'autorisation envoyee")[0]
    self.assertEqual(demande.attributes["paiement.carte"], "[masque]")
    self.assertEqual(demande.attributes["paiement.derniers_chiffres"], "4242")
    self.assertNotIn("4242424242424242", str([dict(e.attributes) for e in support.logs()]))
    self.assertEqual(support.span_hex(demande), format(support.par_nom("paiement.autoriser").context.span_id, "016x"))
```

Un test plus général, `assert_logs_dans_des_spans`, vérifie que **chaque** log de l'opération porte l'identifiant d'un span réellement exporté et d'une trace réellement exportée.

### 9.4 Lancer les tests

```bash
python -m unittest discover -s tests -v
```

34 tests (`test_journal.py`, `test_logs_labs.py`, `test_metier_logs.py`, `test_exercices.py`, `test_dashboard.py`). **Résultat attendu** : `OK`. Si un import du signal logs échoue chez vous, c'est la première exécution contre le vrai SDK : adaptez `app/otel_logs.py` (chapitre 10, fiche 10.6).

---

## 10. Diagnostic et dépannage

### 10.1 Aucun log dans Loki (chemin A)

- **Symptôme** : `scripts/05_verifier_logs_loki.py` répond « Aucun log ».
- **Causes** : `OTEL_EXPORTER=console` (rien n'est envoyé) ; `APP_LOGS` ne contient pas `otlp` ; le processus a été tué avant l'envoi du dernier lot ; Alloy ne reçoit rien.
- **Diagnostic** : `echo $OTEL_EXPORTER $APP_LOGS` ; démarrage de Flask : la ligne « Application demarree » doit apparaître ; `docker compose -f infra/docker-compose.yml logs alloy | tail -30`.
- **Correction** : `source scripts/env_otlp.sh`, relancer, arrêter Flask avec Ctrl+C (pas `kill -9`) pour déclencher `flush`.
- **Résultat attendu** : des lignes pour `{service_name="atelier06-flask"}`.

### 10.2 Les logs n'ont pas de `trace_id`

- **Symptôme** : `trace_id` vide ou absent.
- **Causes** : log émis hors de tout span (démarrage, thread sans copie du contexte) ; logger qui n'est pas sous `atelier06` ; handler absent.
- **Diagnostic** : `python -m labs.lab01_log_dans_span` ; comparer avec `lab05_threads`.
- **Correction** : émettre le log dans un `span_metier` ; copier le contexte vers le thread.

### 10.3 Le lien Tempo vers Loki ouvre une recherche vide

- **Causes** : requête personnalisée absente (Grafana cherche l'identifiant dans le texte) ; `$${` écrit avec un seul dollar dans le fichier de provisioning ; correspondance `service.name` vers `service_name` absente ; fenêtre de temps trop courte.
- **Diagnostic** : dans Loki, lancer à la main `{service_name="atelier06-flask"} | trace_id="<id>"` avec l'identifiant de la trace ; si cela fonctionne, le problème est dans le lien.
- **Correction** : section 7.6.

### 10.4 Le lien Loki vers Tempo est vide ou absent

- **Causes** : champ dérivé de type `label` non résolu pour une métadonnée structurée ; expression régulière qui ne correspond pas ; la valeur n'est pas dans la ligne (chemin A : le corps du log est seulement le message).
- **Diagnostic** : pour le chemin B, afficher la ligne et tester l'expression régulière sur son contenu ; pour le chemin A, tester avec le type `regex` sur une autre source, ou passer par le chemin B.
- **Correction** : utiliser le champ `trace_id_fichier` sur les logs du chemin B ; sinon copier le `trace_id` affiché et le coller dans Tempo.

### 10.5 Un modèle Grafana a disparu des datasources

- **Symptôme** : la requête personnalisée est `{} | trace_id=""`.
- **Cause** : `${__span.traceId}` écrit avec un seul dollar : remplacé par une chaîne vide au chargement.
- **Correction** : `$${__...}` dans le fichier de provisioning ; `docker compose restart grafana`.

### 10.6 `ImportError` sur `opentelemetry.sdk._logs`

- **Symptôme** : échec d'import au démarrage ou dans `scripts/01_verifier_installation.py`.
- **Causes** : version du SDK différente de celle attendue ; paquet gRPC manquant (`_log_exporter`).
- **Diagnostic** : `pip list | grep -i opentelemetry` ; `python scripts/01_verifier_installation.py`.
- **Correction** : mêmes versions pour `api`, `sdk` et l'exportateur ; sinon adapter les imports dans `app/otel_logs.py` (c'est le seul fichier concerné).

### 10.7 Les tests ne trouvent pas l'exportateur de logs en mémoire

- **Symptôme** : `ImportError` dans `otel_logs.exporteur_memoire()`.
- **Cause** : la classe porte un autre nom dans votre version.
- **Correction** : ajouter le nom dans le `try` de `exporteur_memoire` ; vérifier avec `python -c "import opentelemetry.sdk._logs.export as m; print([n for n in dir(m) if 'Memory' in n])"`.

### 10.8 Des logs en double

- **Symptôme** : chaque log apparaît deux fois en console.
- **Causes** : `APP_LOGS=otlp,texte` (deux formats vers deux sorties, normal) ; un handler posé sur le logger racine en plus de `atelier06`.
- **Correction** : choisir une seule sortie ; ne pas ajouter de handler racine.
- Dans Loki : si `APP_LOGS=otlp,fichier`, les deux chemins coexistent mais avec des `service_name` différents ; filtrez par flux.

### 10.9 Une pile d'appels absente ou réduite à une ligne

- **Symptôme** : le log `ERROR` a `exception.type` et `exception.message` mais pas de lignes `File ...`.
- **Cause** : l'exception a été journalisée avant d'être levée.
- **Correction** : journaliser dans un `except` ou dans un gestionnaire qui reçoit l'exception levée (corrigé 1).

### 10.10 Une donnée sensible apparaît dans un log

- **Cause 1** : la donnée est dans le message (`"carte %s" % numero`) : le masquage ne s'applique qu'aux champs.
- **Cause 2** : le nom du champ n'est pas dans la liste sensible.
- **Correction** : données variables dans les champs ; compléter `MOTS_SENSIBLES` ; surtout, ne pas journaliser la donnée.

### 10.11 Le fichier `logs/app.jsonl` n'apparaît pas dans Loki

- **Causes** : Flask lancé hors de la racine du projet (le chemin relatif `logs/app.jsonl` pointe ailleurs) ; `APP_LOGS` sans `fichier` ; dossier `logs/` absent au démarrage de Docker (il est alors créé par Docker, propriétaire `root`).
- **Diagnostic** : `ls -l logs/` ; `docker compose -f infra/docker-compose.yml exec alloy ls /var/log/app`.
- **Correction** : créer `logs/` avant `docker compose up` (il est fourni avec le projet) ; lancer depuis la racine ; `APP_LOG_FICHIER` avec un chemin absolu si besoin.

### 10.12 Loki refuse des lignes anciennes

- **Symptôme** : `entry too far behind` dans les journaux de Loki ou d'Alloy.
- **Cause** : Alloy relit un fichier dont les horodatages dépassent l'âge accepté.
- **Correction** : `reject_old_samples_max_age` est déjà porté à 168 h ; supprimer le fichier de test ancien ou supprimer les données (`bash scripts/arreter_pile.sh --supprimer-donnees`).

### 10.13 Les panneaux de logs sont vides

- **Causes** : pas de trafic ; `detected_level` indisponible dans votre version de Loki ; mauvais `service_name` ; fenêtre de temps.
- **Diagnostic** : Explore, Loki, `{service_name="atelier06-flask"}` ; si des lignes apparaissent, essayer la requête du panneau, puis remplacer `detected_level` par `severity_text`.
- **Correction** : jouer un scénario ; adapter la requête du panneau et `dashboard/construire.py`.

### 10.14 Ports occupés

- **Diagnostic** : `bash scripts/00_verifier_prerequis.sh`.
- **Correction** : arrêter la pile de l'atelier précédent (`bash scripts/arreter_pile.sh` dans son dossier) et les services natifs.

---

## 11. Exercices

### Exercice 1 — Journaliser un remboursement

**Objectif** : journaliser une nouvelle opération avec les bons niveaux et sans fuite.

**Consignes** : écrire `rembourser(tracer, commande_id, montant, carte, panne=False)` avec `span_metier`. Trois logs au plus : `INFO` « Remboursement demande » (avec la carte en champ), `WARNING` « Remboursement important » au-dessus de 500, `INFO` « Remboursement termine ». En cas de panne, un unique `ERROR` avec pile d'appels, puis relancer l'exception.

**Résultat attendu** : la carte est `[masque]` dans tous les logs ; la panne produit un seul `ERROR` contenant `Traceback`.

### Exercice 2 — Log, événement ou attribut ?

**Objectif** : placer trois informations au bon endroit.

**Consignes** : pour un contrôle antifraude, placer le montant de la commande, le fait que le contrôle ait été passé, et le score de risque détaillé avec les règles déclenchées. Justifier chaque choix dans un dictionnaire `REPONSES`.

**Résultat attendu** : montant en attribut, passage du contrôle en événement, score et règles en log.

### Exercice 3 — Retrouver les logs d'une trace

**Objectif** : écrire la requête LogQL et la fonction équivalente côté Python.

**Consignes** : écrire `requete_logql(trace_id, chemin)` qui retourne la requête du chemin A ou du chemin B après avoir validé l'identifiant, et `logs_de_la_trace(enregistrements, trace_id)` qui retourne les messages dans l'ordre chronologique.

**Résultat attendu** : un identifiant invalide lève `ValueError` ; les logs d'une autre trace sont exclus.

### Exercice 4 — Les champs dérivés

**Objectif** : écrire les deux champs dérivés pour un fichier de provisioning.

**Consignes** : produire deux dictionnaires (types `label` et `regex`), avec l'URL protégée du provisionnement. Comparer avec la datasource fournie.

**Résultat attendu** : les dictionnaires sont égaux à ceux de `datasources.yaml`.

### Exercice 5 — Un panneau « logs de la trace saisie »

**Objectif** : écrire le panneau et sa variable.

**Consignes** : `panneau_logs_trace()` retourne un panneau Loki de type « logs » filtrant sur `trace_id=~"$trace_id"` ; `variable_trace_id()` retourne la variable de type zone de texte, valeur par défaut `.+`.

**Résultat attendu** : la requête est identique à celle du dashboard fourni.

### Exercice 6 — Diagnostiquer un incident

**Objectif** : partir d'une trace en erreur et retrouver sa cause et ses logs.

**Consignes** : écrire `diagnostiquer(spans, enregistrements)` qui, pour chaque trace contenant un span en `ERROR`, désigne le span le plus profond en erreur (la cause), le type d'erreur, le nombre de tentatives de paiement, et les logs de la trace dans l'ordre. Rejouer ensuite une panne de passerelle.

**Résultat attendu** : une trace, cause `paiement.autoriser`, type `PasserelleIndisponible`, 2 tentatives, logs incluant l'avertissement de nouvelle tentative.

---

## 12. Corrections

Les corrigés exécutables sont dans `exercices/corriges/` et sont contrôlés par `tests/test_exercices.py`. Commandes : `python -m exercices.corriges.<nom>`.

### Correction de l'exercice 1

```python
with span_metier(tracer, "ex01.rembourser", attributs={"commande.id": commande_id}) as span:
    ajouter_attributs(span, {"remboursement.montant": montant})
    journaliser(LOG, logging.INFO, "Remboursement demande",
                {"commande.id": commande_id, "remboursement.montant": montant, "paiement.carte": carte})
    if montant > SEUIL_IMPORTANT:
        journaliser(LOG, logging.WARNING, "Remboursement important", {"commande.id": commande_id, "remboursement.montant": montant})
    try:
        if panne:
            raise ServiceComptableIndisponible("service comptable injoignable")
    except ServiceComptableIndisponible as erreur:
        journaliser(LOG, logging.ERROR, "Remboursement impossible", {"commande.id": commande_id}, exc_info=erreur)
        raise
    journaliser(LOG, logging.INFO, "Remboursement termine", {"commande.id": commande_id})
```

**Explication** : le champ `paiement.carte` est masqué par `journaliser`. L'exception est levée **puis** journalisée dans le `except` : elle porte alors sa pile d'appels. Le `raise` la relaie : le statut `ERROR` du span est posé par `span_metier`.

### Correction de l'exercice 2

```python
REPONSES = {
    "montant de la commande": "attribut",
    "controle antifraude passe": "evenement",
    "score de risque detaille et regles declenchees": "log",
}
```

**Explication** : le montant sélectionne des traces (attribut) ; le passage du contrôle fait partie du récit (événement) ; le détail du score et des règles est volumineux et sert à comprendre, pas à sélectionner (log).

### Correction de l'exercice 3

```python
def requete_logql(trace_id, flux='{service_name="atelier06-flask"}', chemin="a"):
    if not re.fullmatch(r"[0-9a-fA-F]{32}", trace_id):
        raise ValueError("trace_id attendu : 32 caracteres hexadecimaux")
    if chemin == "a":
        return '%s | trace_id="%s"' % (flux, trace_id.lower())
    ...
```

**Explication** : valider l'identifiant évite d'envoyer à Loki une requête construite à partir d'une saisie libre. Le chemin A filtre sur la métadonnée (`| trace_id="..."`), le chemin B cherche le texte (`|= "..."`).

### Correction de l'exercice 4

Les deux dictionnaires de `ex04_champ_derive.py` : `label` avec `matcherRegex: trace_id` pour le chemin A, `regex` avec `"trace_id":\s*"([0-9a-f]{32})"` pour le chemin B, URL `$${__value.raw}`, `datasourceUid: tempo`. `champs_provisionnes()` relit `datasources.yaml` et le test compare.

### Correction de l'exercice 5

```python
"expr": '%s | trace_id=~"$%s"' % (flux, variable)
```

La variable `trace_id` vaut `.+` par défaut : l'expression régulière accepte toutes les traces tant qu'aucun identifiant n'est saisi, et ne retient qu'une trace une fois l'identifiant collé.

### Correction de l'exercice 6

La cause est le span en erreur qui n'est le parent d'aucun autre span en erreur :

```python
parents = {s.parent.span_id for s in en_erreur if s.parent is not None}
causes = [s for s in en_erreur if s.context.span_id not in parents]
```

Les logs sont ceux dont le `trace_id` est celui de la trace, triés par horodatage. `python -m exercices.corriges.ex06_diagnostic` rejoue une panne et affiche :

```text
Trace 5b1f… - cause : paiement.autoriser - app.metier.PasserelleIndisponible - tentatives : 2
   INFO     Demande d'autorisation envoyee
   WARNING  Delai depasse, nouvelle tentative
   INFO     Demande d'autorisation envoyee
```

Le log `ERROR` avec pile d'appels n'y figure pas, car il est émis par le gestionnaire d'erreurs de Flask, absent de ce script : dans le serveur, il est la dernière ligne de la trace.

---

## 13. Vérifications effectuées lors de la rédaction

### 13.1 Exécuté

| Vérification | Résultat |
|---|---|
| Compilation de tous les fichiers Python | Réussie |
| 34 tests avec des **substituts** du SDK OpenTelemetry (traces et logs), écrits pour le test et non livrés : span courant, valeurs invalides ignorées, événements, parent, exportateurs en mémoire, `LoggingHandler` qui lit le span courant et copie les champs | 34 réussis. Ils valident la logique du projet, pas le SDK |
| Cinq laboratoires et six corrigés exécutés avec `python -m` contre les substituts, dont les sorties `fichier` et `texte` réelles et le rejet d'un `APP_LOGS` invalide | Code retour 0 (sauf le rejet volontaire, code 1) |
| Génération du dashboard et contrôle du fichier fourni ; analyse YAML de la configuration | Conformes |
| Protection des modèles Grafana dans le provisioning (aucun `${__` non doublé) | Contrôlée par test |
| Syntaxe Bash des scripts et des blocs Bash du support | Conforme |
| Les scripts de scénarios, de vérification Tempo et de vérification Loki : compilation | Réussie |

Une erreur a été trouvée par un test pendant la rédaction : journaliser une exception **avant** de la lever ne produit aucune pile d'appels. Le corrigé 1 et la fiche 10.9 en tiennent compte.

### 13.2 Non exécuté

| Élément | Risque principal |
|---|---|
| Le **vrai** SDK OpenTelemetry (traces et logs) | Imports du signal logs, nom de l'exportateur en mémoire, forme des enregistrements, valeurs de `severity_text` |
| `app/flask_app.py` : gestionnaires d'erreurs, journalisation des requêtes | Erreur d'exécution non détectée |
| Docker et tags d'images | Image introuvable |
| Configuration Alloy du chemin B (`loki.source.file`, `stage.structured_metadata`) | Erreur de syntaxe ou de comportement (valeurs vides) |
| Réception OTLP des logs par Loki, stockage de `trace_id` en métadonnée structurée, champ `detected_level` | Requêtes sans résultat |
| Datasources provisionnées : requête personnalisée, champs dérivés, double dollar | Liens vides |
| Rendu du dashboard dans Grafana 12 | Panneaux vides |

### 13.3 À consigner lors de votre première exécution

`pip list | grep -i -E 'opentelemetry|flask'`, `docker compose -f infra/docker-compose.yml images`, la sortie de `python scripts/01_verifier_installation.py` et le résultat de `python -m unittest discover -s tests -v`. Ce sont les premiers essais contre le vrai SDK : tout écart se corrige dans `app/otel_logs.py` ou dans les tests, pas en les ignorant.

---

## 14. Références et glossaire

- OpenTelemetry Python, instrumentation de `logging` (injection du contexte de trace, `otelTraceID`, `otelSpanID`) : https://opentelemetry-python-contrib.readthedocs.io/en/latest/instrumentation/logging/logging.html
- OpenTelemetry Python, exemple d'auto-instrumentation des logs : https://opentelemetry.io/docs/zero-code/python/logs-example/
- Configuration de l'agent Python (`OTEL_PYTHON_LOG_CORRELATION`) : https://opentelemetry.io/docs/zero-code/python/configuration/
- Grafana, trace vers logs (Tempo vers Loki, champs dérivés) : https://grafana.com/docs/grafana-cloud/observe-and-act/connect-externally-hosted/data-sources/tempo/configure-tempo-data-source/configure-trace-to-logs/
- Loki, métadonnées structurées : https://grafana.com/docs/loki/latest/get-started/labels/structured-metadata/
- Grafana, requête personnalisée « trace to logs » avec les logs OTLP : https://github.com/grafana/grafana/issues/90335
- Retour d'expérience sur le lien Loki vers Tempo à vide : https://github.com/digitalis-io/terraform-k8s-monitoring/issues/12

| Terme | Définition |
|---|---|
| Log OpenTelemetry | Enregistrement structuré : horodatage, gravité, corps, attributs, identifiants de trace et de span |
| `LoggingHandler` | Handler `logging` du SDK qui convertit les logs Python en logs OpenTelemetry |
| Corrélation | Lien entre un log et la trace dans laquelle il a été émis, par `trace_id` et `span_id` |
| Métadonnée structurée | Donnée attachée à une ligne de log dans Loki, filtrable sans créer de flux |
| Label | Étiquette qui définit un flux Loki ; à faible cardinalité |
| Champ dérivé | Extraction d'une valeur d'une ligne de log pour construire un lien (vers Tempo) |
| Chemin A / chemin B | Logs envoyés en OTLP / logs JSON avec le trace ID dans le texte, collectés par fichier |
| `detected_level` | Niveau de log déterminé par Loki |
