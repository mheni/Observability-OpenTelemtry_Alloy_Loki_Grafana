# Atelier 06 — Logs corrélés aux traces

> **Participants : commencez par ce README, puis ouvrez `ATELIER_06_LOGS_CORRELES.md`.**
> Le README est le plan de route ; le support contient les explications, les résultats attendus, le dépannage, les exercices et les corrections.

## 1. Par quel fichier commencer

| Ordre | Fichier | Rôle |
|---|---|---|
| 1 | `README.md` | Ce plan de route |
| 2 | `ATELIER_06_LOGS_CORRELES.md` | Support complet |
| 3 | `scripts/00_verifier_prerequis.sh` | Premier fichier à exécuter (il ne modifie rien) |
| 4 | `app/journal.py` et `app/otel_logs.py` | Le cœur de l'atelier, à lire avec les chapitres 2 et 5 |

À ne pas ouvrir avant d'avoir tenté les exercices : `exercices/corriges/` et le chapitre 12 du support.

## 2. Objectifs

À la fin de l'atelier, vous saurez :

1. Décrire un log OpenTelemetry et le distinguer d'un événement de span et d'un attribut.
2. Brancher `logging` sur OpenTelemetry pour que chaque log émis dans un span porte son `trace_id` et son `span_id`.
3. Envoyer les logs en OTLP à Alloy puis à Loki (chemin A) et écrire des logs JSON collectés par fichier (chemin B).
4. Choisir niveaux et champs, sans fuite de données sensibles ; journaliser une erreur une seule fois, avec sa pile d'appels.
5. Naviguer de Tempo vers Loki et de Loki vers Tempo dans Grafana, et diagnostiquer les liens qui échouent.
6. Tester les logs et leur corrélation en mémoire.
7. Mener un diagnostic : alerte, trace en erreur, logs de la trace.

## 3. Prérequis et durée

| | |
|---|---|
| Acquis | Ateliers 03 à 05 (traces Python et Flask, Tempo, Grafana, politique d'erreurs) |
| Système | Ubuntu 24.04, Python 3.12 ; Docker Engine et Compose V2 à partir de l'étape 10 |
| Ports libres (étape 10) | 3000, 3100, 3200, 4317, 4318, 12345 et 5000 |
| Durée | 6 heures avec les exercices |

Les étapes 1 à 9 ne demandent pas Docker.

## 4. Étapes pas à pas

Toutes les commandes s'exécutent depuis la racine du projet. Chaque étape se termine par un contrôle.

### Étape 0 — Extraire

```bash
unzip atelier06-logs-correles.zip
cd atelier06-logs-correles
ls
```

**Contrôle** : `ls` affiche `README.md`, `app`, `labs`, `logs`, `tests`, `infra`, `scripts`, `exercices`.

### Étape 1 — Prérequis Python

```bash
bash scripts/00_verifier_prerequis.sh --python-seulement
```

**Contrôle** : `Prerequis satisfaits.`

### Étape 2 — Environnement Python

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/01_verifier_installation.py
python -m pip freeze | grep -i -E 'opentelemetry|flask|grpc|protobuf' > requirements.lock.txt
```

**Contrôle** : `Installation conforme.`, avec la ligne « exportateur de logs en memoire » : notez le nom de la classe. Si un import du signal logs échoue, voir le chapitre 10.6 du support.

### Étape 3 — Un log dans un span (chapitre 3)

```bash
source scripts/env_console.sh
python -m labs.lab01_log_dans_span
```

**Contrôle** : le premier log n'a ni `trace` ni `span` ; les trois suivants ont la même `trace` ; le log de l'enfant a le `span` de l'enfant.

### Étape 4 — Niveaux, exceptions, champs (chapitre 3)

```bash
python -m labs.lab02_niveaux_exceptions
python -m labs.lab03_attributs_log
```

**Contrôle** : le `DEBUG` est ignoré ; le log `ERROR` porte une pile d'appels ; `carte` vaut `[masque]` et `note` est absent.

### Étape 5 — Le chemin B et les threads (chapitres 3 et 5)

```bash
python -m labs.lab04_chemins
python -m labs.lab05_threads
```

**Contrôle** : les `trace_id` du chemin A et du chemin B sont identiques ; le log du thread naïf n'a pas d'identifiants, celui du thread avec copie du contexte a ceux du parent.

### Étape 6 — Lire les fichiers clés (chapitres 2 et 4)

Ouvrez `app/otel_logs.py`, `app/journal.py`, puis les gestionnaires d'erreurs de `app/flask_app.py`.

**Contrôle** : vous savez dire pourquoi les handlers sont sur le logger `atelier06` et pas sur le logger racine.

### Étape 7 — L'API Flask journalisée (chapitre 4)

Terminal 1 :

```bash
source .venv/bin/activate
source scripts/env_console.sh
python -m app.flask_app
```

Terminal 2 : manipulations M1 à M5 du chapitre 4.4.

```bash
curl -i -X POST http://127.0.0.1:5000/commandes -H "Content-Type: application/json" -d '{"client_id":42,"montant":250.50}'
curl -i -X POST http://127.0.0.1:5000/commandes/1003/payer -H "Content-Type: application/json" -d '{"carte":"4242424242424242","simuler":"ok"}'
```

**Contrôle** : l'identifiant de l'en-tête `X-Trace-Id` apparaît dans les logs de la requête ; aucun numéro de carte dans la sortie ; un paiement refusé produit un `WARNING`, une panne un `ERROR` avec pile d'appels.

### Étape 8 — Tests (chapitre 9)

```bash
python -m unittest discover -s tests -v
```

**Contrôle** : 34 tests `OK`. C'est la première exécution contre le vrai SDK : consignez toute différence.

### Étape 9 — Exercices 1 à 6 (chapitres 11 et 12)

| N° | Exercice | Corrigé |
|---|---|---|
| 1 | Journaliser un remboursement | `python -m exercices.corriges.ex01_journaliser_remboursement` |
| 2 | Log, événement ou attribut ? | `python -m exercices.corriges.ex02_log_evenement_attribut` |
| 3 | Retrouver les logs d'une trace | `python -m exercices.corriges.ex03_logs_d_une_trace` |
| 4 | Les champs dérivés | `python -m exercices.corriges.ex04_champ_derive` |
| 5 | Panneau « logs de la trace saisie » | `python -m exercices.corriges.ex05_panneau_logs_trace` |
| 6 | Diagnostiquer un incident | `python -m exercices.corriges.ex06_diagnostic` |

Les exercices 4 et 5 se terminent par la comparaison avec la datasource et le dashboard fournis ; faites-les avant l'étape 10 si vous voulez vous en servir.

### Étape 10 — Pile Docker, scénarios, Grafana (chapitres 6 à 8)

```bash
bash scripts/00_verifier_prerequis.sh
cd infra && docker compose up -d && cd ..
bash scripts/02_verifier_pile.sh
```

Terminal 1 (Flask, chemins A et B) :

```bash
source scripts/env_otlp.sh
export APP_LOGS=otlp,fichier
python -m app.flask_app
```

Terminal 2 :

```bash
source scripts/env_otlp.sh
python scripts/03_generer_scenarios.py --scenario mixte --duree 90
python scripts/03_generer_scenarios.py --scenario panne --duree 60
python scripts/05_verifier_logs_loki.py --logql '{service_name="atelier06-flask"}'
python scripts/05_verifier_logs_loki.py --logql '{job="atelier06-fichier"}'
python scripts/04_verifier_traces_tempo.py --traceql '{ status = error }'
```

Puis, avec l'identifiant d'une trace en erreur :

```bash
python scripts/05_verifier_logs_loki.py --trace-id <identifiant a 32 caracteres>
```

Ouvrez `http://localhost:3000` (admin / admin) : dashboard « Atelier 06 », puis les manipulations 7.4 et 7.5 du support.

**Contrôle** : les deux commandes Loki affichent des lignes ; la recherche par `--trace-id` retourne les logs de cette requête ; dans Grafana, le lien de Tempo vers Loki affiche les logs du span, et le lien « Voir la trace » d'un log du chemin B ouvre la trace. Si le lien du chemin A reste vide, voir 7.3 et 10.4 du support.

### Étape 11 — Arrêter

```bash
bash scripts/arreter_pile.sh
```

`--supprimer-donnees` supprime aussi les traces, les logs et la base de Grafana.

## 5. Les 54 fichiers de l'archive

### Racine (6)

| Fichier | Rôle |
|---|---|
| `README.md` | Ce plan de route |
| `ATELIER_06_LOGS_CORRELES.md` | Support pédagogique complet |
| `requirements.txt` | Cinq paquets Python, identiques aux ateliers 03 à 05 |
| `SHA256SUMS.txt` | Empreintes de contrôle de l'archive |
| `.gitignore` | Exclut `.venv/`, `__pycache__/`, `requirements.lock.txt` et `logs/*.jsonl` |
| `logs/.gitkeep` | Garde le dossier `logs/`, monté dans Alloy et utilisé par le chemin B |

### Application (`app/`, 7)

| Fichier | Rôle |
|---|---|
| `app/__init__.py` | Déclare le paquet |
| `app/telemetry.py` | Traces (`setup_tracing`) et logs (`setup_logging`), arrêt propre |
| `app/otel_logs.py` | **Nouveau** : seul fichier qui importe le signal logs du SDK |
| `app/journal.py` | **Nouveau** : `journaliser`, chemin B (filtre, JSON), configuration des sorties |
| `app/instrumentation.py` | Spans, attributs sûrs, politique d'erreurs (inchangé, atelier 05) |
| `app/metier.py` | Clients, commandes et paiement, en spans et en logs |
| `app/flask_app.py` | API Flask, journalisation des requêtes et des erreurs |

### Laboratoires (`labs/`, 7)

| Fichier | Rôle | Étape |
|---|---|---|
| `labs/__init__.py`, `labs/commun.py` | Paquet ; initialisation, bilan et arrêt communs | — |
| `labs/lab01_log_dans_span.py` | Un log suit le span courant | 3 |
| `labs/lab02_niveaux_exceptions.py` | Niveaux, filtrage, exception avec pile | 4 |
| `labs/lab03_attributs_log.py` | Champs d'un log, secrets, valeurs ignorées | 4 |
| `labs/lab04_chemins.py` | Le même log par les chemins A et B | 5 |
| `labs/lab05_threads.py` | Logs et contexte dans un thread | 5 |

### Dashboard (`dashboard/`, 2)

| Fichier | Rôle |
|---|---|
| `dashboard/__init__.py` | Déclare le paquet |
| `dashboard/construire.py` | Générateur du dashboard « Logs corrélés aux traces » |

### Infrastructure (`infra/`, 8)

| Fichier | Rôle |
|---|---|
| `infra/docker-compose.yml` | Alloy, Tempo, Loki, Grafana ; Alloy monte `logs/` |
| `infra/.env` | Versions des images Docker |
| `infra/alloy/config.alloy` | Chemin A (OTLP vers Tempo et Loki) et chemin B (fichier JSON vers Loki) |
| `infra/tempo/tempo.yaml` | Tempo 2.9 (inchangé) |
| `infra/loki/loki-config.yaml` | Loki avec métadonnées structurées activées |
| `infra/grafana/provisioning/datasources/datasources.yaml` | Requête personnalisée Tempo vers Loki, champs dérivés Loki vers Tempo |
| `infra/grafana/provisioning/dashboards/dashboards.yaml` | Fournisseur de dashboards |
| `infra/grafana/dashboards/atelier06-logs.json` | Dashboard généré |

### Scripts (`scripts/`, 9)

| Fichier | Rôle | Étape |
|---|---|---|
| `00_verifier_prerequis.sh` | Python, dossier `logs`, Docker, ports, piles précédentes | 1, 10 |
| `01_verifier_installation.py` | Venv, paquets, imports (dont les logs), exportateur en mémoire | 2 |
| `02_verifier_pile.sh` | Composants, dashboard, champs dérivés | 10 |
| `03_generer_scenarios.py` | Scénarios `normal`, `refus`, `panne`, `mixte` | 10 |
| `04_verifier_traces_tempo.py` | Recherche de traces | 10 |
| `05_verifier_logs_loki.py` | **Nouveau** : recherche de logs, par LogQL ou par identifiant de trace | 10 |
| `env_console.sh`, `env_otlp.sh` | Modes console (`otlp,texte`) et OTLP | 3, 10 |
| `arreter_pile.sh` | Arrête la pile | 11 |

### Tests (`tests/`, 6) et exercices (`exercices/`, 8)

| Fichier | Rôle |
|---|---|
| `tests/support.py` | Traces et logs en mémoire partagés |
| `tests/test_journal.py` | Corrélation, filtrage, champs sûrs, chemin B, configuration |
| `tests/test_logs_labs.py` | Les cinq laboratoires |
| `tests/test_metier_logs.py` | Logs de l'API : spans, carte, réessais |
| `tests/test_exercices.py` | Les six corrigés |
| `tests/test_dashboard.py` | Dashboard et datasources provisionnées |
| `exercices/__init__.py`, `exercices/corriges/__init__.py` | Déclarent les paquets |
| `exercices/corriges/ex01_…` à `ex06_…` | Six corrigés exécutables |

### Documentation (`docs/`, 1)

| Fichier | Rôle |
|---|---|
| `docs/RAPPORT_VERIFICATION.md` | Ce qui a été exécuté et ce qui ne l'a pas été |

## 6. Dépannage rapide

| Symptôme | Chapitre du support |
|---|---|
| Aucun log dans Loki | 10.1 |
| Logs sans `trace_id` | 10.2 |
| Lien Tempo vers Loki vide | 10.3, 7.6 |
| Lien Loki vers Tempo vide | 10.4 |
| Modèle Grafana remplacé par une chaîne vide | 10.5 |
| `ImportError` du signal logs | 10.6 |
| Exportateur de logs en mémoire introuvable | 10.7 |
| Logs en double | 10.8 |
| Pas de pile d'appels | 10.9 |
| Donnée sensible dans un log | 10.10 |
| Le fichier JSON n'arrive pas dans Loki | 10.11 |
| Panneaux « No data » | 10.13 |
| Port occupé | 10.14 |

## 7. Ce qui a été vérifié

Exécuté lors de la génération : compilation, 34 tests, cinq laboratoires et six corrigés en ligne de commande, génération du dashboard, analyse YAML, protection des modèles Grafana dans le provisioning, syntaxe Bash. Les tests et les laboratoires ont tourné contre des **substituts** du SDK OpenTelemetry, pas contre le vrai SDK.

**Non exécuté** : le vrai SDK, Flask, Docker, Alloy, Loki, Tempo, Grafana. Points à confirmer à la première exécution : imports et nom de l'exportateur en mémoire du signal logs, syntaxe de la configuration Alloy du chemin B, stockage de `trace_id` en métadonnée structurée, champ `detected_level`, requête personnalisée et champs dérivés de Grafana. Détail dans `docs/RAPPORT_VERIFICATION.md` et au chapitre 13 du support.
