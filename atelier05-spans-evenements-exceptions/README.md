# Atelier 05 — Maîtriser spans, attributs, événements et exceptions

> **Participants : commencez par ce README, puis ouvrez `ATELIER_05_SPANS_EVENEMENTS_EXCEPTIONS.md`.**
> Le README est le plan de route ; le support contient les explications, les résultats attendus, le dépannage, les exercices et les corrections.

## 1. Par quel fichier commencer

| Ordre | Fichier | Rôle |
|---|---|---|
| 1 | `README.md` | Ce plan de route |
| 2 | `ATELIER_05_SPANS_EVENEMENTS_EXCEPTIONS.md` | Support complet |
| 3 | `scripts/00_verifier_prerequis.sh` | Premier fichier à exécuter (il ne modifie rien) |
| 4 | `app/instrumentation.py` | Le module de référence de l'atelier, à lire après le chapitre 4 |

À ne pas ouvrir avant d'avoir tenté les exercices : `exercices/corriges/` et le chapitre 12 du support.

## 2. Objectifs

À la fin de l'atelier, vous saurez :

1. Décrire l'anatomie d'un span (nom, genre, contexte, parent, attributs, événements, liens, statut) et distinguer span courant, `start_span` et `use_span`.
2. Choisir types, noms et contenu des **attributs** ; éviter les valeurs invalides, les secrets et l'explosion de cardinalité.
3. Poser des **événements** utiles et choisir entre événement, attribut et span enfant.
4. Maîtriser le **statut** (`UNSET`, `OK`, `ERROR`) et l'enregistrement des **exceptions**.
5. Appliquer une **politique d'erreurs** : attendues (métier) contre inattendues (pannes).
6. Utiliser les **liens**, les genres de span et la propagation du contexte vers des threads.
7. **Tester** des spans en mémoire, sans collecteur.
8. Lire erreurs et événements dans Grafana et dans un dashboard.

## 3. Prérequis et durée

| | |
|---|---|
| Acquis | Ateliers 03 et 04 (instrumentation Python et Flask, Tempo, Grafana) |
| Système | Ubuntu 24.04, Python 3.12 ; Docker Engine et Compose V2 pour l'étape 11 seulement |
| Ports libres (étape 11) | 3000, 3100, 3200, 4317, 4318, 12345 et 5000 |
| Durée | 5 à 6 heures avec les exercices |

Les étapes 1 à 10 ne demandent pas Docker.

## 4. Étapes pas à pas

Toutes les commandes s'exécutent depuis la racine du projet. Chaque étape se termine par un contrôle.

### Étape 0 — Extraire

```bash
unzip atelier05-spans-evenements-exceptions.zip
cd atelier05-spans-evenements-exceptions
ls
```

**Contrôle** : `ls` affiche `README.md`, `app`, `labs`, `tests`, `infra`, `scripts`, `exercices`.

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
```

**Contrôle** : `Installation conforme.` (mêmes cinq paquets qu'aux ateliers 03 et 04).

### Étape 3 — Anatomie d'un span (chapitre 1)

```bash
export OTEL_EXPORTER=console
python -m labs.lab01_anatomie
```

**Contrôle** : le bilan affiche `true` pour chaque ligne et `apres_la_sortie: false`.

### Étape 4 — Attributs (chapitre 2)

```bash
python -m labs.lab02_attributs
```

**Contrôle** : `lab.carte` vaut `[masque]`, `lab.options` est un texte JSON, `longueur_message` vaut 256.

### Étape 5 — Événements (chapitre 3)

```bash
python -m labs.lab03_evenements
```

**Contrôle** : six événements sur `lab03.traitement_de_lot`, et `lab03.etape_longue` est un span enfant.

### Étape 6 — Statut et exceptions (chapitre 4)

```bash
python -m labs.lab04_exceptions
```

**Contrôle** : cinq spans `lab04.a_...` à `lab04.e_...` avec les comportements du tableau du 4.3.

### Étape 7 — Politique d'erreurs (chapitre 5)

Lisez `app/instrumentation.py` avec le chapitre 5, puis :

```bash
python -m labs.lab05_erreurs_attendues
```

**Contrôle** : spans `UNSET` avec événement `erreur.attendue` pour `StockEpuise` ; spans `ERROR` avec événement `exception` pour `BaseInjoignable`.

### Étape 8 — Liens et contexte (chapitre 6)

```bash
python -m labs.lab06_liens
python -m labs.lab07_contexte
```

**Contrôle** : `liens: 3`, puis `naif_est_une_racine: true` et trois `true` pour les techniques qui gardent le parent.

### Étape 9 — API Flask instrumentée (chapitre 7)

Terminal 1 :

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console
python -m app.flask_app
```

Terminal 2 : jouez les manipulations M1 à M5 du chapitre 7.4 :

```bash
curl -X POST http://127.0.0.1:5000/commandes -H "Content-Type: application/json" -d '{"client_id":42,"montant":250.50}'
curl -X POST http://127.0.0.1:5000/commandes/1003/payer -H "Content-Type: application/json" -d '{"carte":"4242424242424242","simuler":"ok"}'
```

**Contrôle** : l'arbre de spans du M1 ; aucun numéro de carte dans la sortie (M2) ; paiement refusé sans statut `ERROR` (M3) ; panne de la passerelle avec statut `ERROR` et événement `exception` (M4).

### Étape 10 — Tests (chapitre 8)

```bash
python -m unittest discover -s tests -v
```

**Contrôle** : 40 tests `OK`. C'est la première exécution des tests contre le vrai SDK : consignez toute différence.

### Étape 11 — Pile Docker, scénarios et Grafana (chapitre 9)

```bash
bash scripts/00_verifier_prerequis.sh
cd infra && docker compose up -d && cd ..
bash scripts/02_verifier_pile.sh
```

Terminal 1 (Flask en OTLP) et terminal 2 (scénarios) :

```bash
source scripts/env_otlp.sh
python -m app.flask_app
```

```bash
source scripts/env_otlp.sh
python scripts/03_generer_scenarios.py --scenario normal --duree 120
python scripts/03_generer_scenarios.py --scenario refus --duree 90
python scripts/03_generer_scenarios.py --scenario panne --duree 90
python scripts/04_verifier_traces_tempo.py --traceql '{ status = error }'
python scripts/04_verifier_traces_tempo.py --traceql '{ span.app.erreur.attendue = true }'
```

Puis ouvrez `http://localhost:3000` (admin / admin) : dashboard « Atelier 05 », puis Explore avec les requêtes TraceQL du 9.4.

**Contrôle** : après `refus`, erreurs attendues nombreuses et aucune erreur inattendue ; après `panne`, erreurs inattendues de type `PasserelleIndisponible` et latence de paiement en hausse.

### Étape 12 — Exercices (chapitres 11 et 12)

| N° | Exercice | Corrigé |
|---|---|---|
| 1 | Attributs d'une commande imbriquée | `python -m exercices.corriges.ex01_attributs` |
| 2 | Jalons d'un remboursement | `python -m exercices.corriges.ex02_evenements` |
| 3 | Qualifier deux erreurs | `python -m exercices.corriges.ex03_exceptions` |
| 4 | Liens pour un lot d'expédition | `python -m exercices.corriges.ex04_liens` |
| 5 | Contexte et pool de threads | `python -m exercices.corriges.ex05_contexte` |
| 6 | Annuler une commande (route Flask) | `python -m exercices.corriges.ex06_annulation` |

### Étape 13 — Arrêter

```bash
bash scripts/arreter_pile.sh
```

`--supprimer-donnees` supprime aussi les traces et la base de Grafana.

## 5. Les 52 fichiers de l'archive

### Racine (5)

| Fichier | Rôle |
|---|---|
| `README.md` | Ce plan de route |
| `ATELIER_05_SPANS_EVENEMENTS_EXCEPTIONS.md` | Support pédagogique complet |
| `requirements.txt` | Cinq paquets Python, identiques aux ateliers 03 et 04 |
| `SHA256SUMS.txt` | Empreintes de contrôle de l'archive |
| `.gitignore` | Exclut `.venv/`, `__pycache__/` et `requirements.lock.txt` |

### Application (`app/`, 5)

| Fichier | Rôle |
|---|---|
| `app/__init__.py` | Déclare le paquet |
| `app/telemetry.py` | Module central OpenTelemetry (inchangé) |
| `app/instrumentation.py` | **Nouveau** : attributs sûrs, jalons, politique d'erreurs, `span_metier` |
| `app/metier.py` | Logique clients, commandes et paiement, instrumentée |
| `app/flask_app.py` | API Flask, gestionnaires d'erreurs selon la politique |

### Laboratoires (`labs/`, 9)

| Fichier | Rôle | Étape |
|---|---|---|
| `labs/__init__.py` | Déclare le paquet | — |
| `labs/commun.py` | Initialisation, bilan et arrêt propre communs | — |
| `labs/lab01_anatomie.py` | Span courant, `start_span`, `use_span`, nom, statut | 3 |
| `labs/lab02_attributs.py` | Types, clés, secrets, valeurs invalides | 4 |
| `labs/lab03_evenements.py` | Jalons, horodatage explicite, span enfant | 5 |
| `labs/lab04_exceptions.py` | Cinq comportements d'exception et de statut | 6 |
| `labs/lab05_erreurs_attendues.py` | Politique d'erreurs en spans imbriqués | 7 |
| `labs/lab06_liens.py` | Liens entre spans pour un lot | 8 |
| `labs/lab07_contexte.py` | Contexte et threads | 8 |

### Dashboard (`dashboard/`, 2)

| Fichier | Rôle |
|---|---|
| `dashboard/__init__.py` | Déclare le paquet |
| `dashboard/construire.py` | Générateur du dashboard « Spans, événements et erreurs » |

### Infrastructure (`infra/`, 8)

| Fichier | Rôle |
|---|---|
| `infra/docker-compose.yml` | Alloy, Tempo, Loki, Grafana |
| `infra/.env` | Versions des images Docker |
| `infra/alloy/config.alloy` | Réception OTLP, export vers Tempo et Loki |
| `infra/tempo/tempo.yaml` | Tempo 2.9 avec métriques TraceQL activées |
| `infra/loki/loki-config.yaml` | Loki local |
| `infra/grafana/provisioning/datasources/datasources.yaml` | Datasources `Tempo-Formation` (uid `tempo`) et `Loki-Formation` |
| `infra/grafana/provisioning/dashboards/dashboards.yaml` | Fournisseur de dashboards |
| `infra/grafana/dashboards/atelier05-erreurs.json` | Dashboard généré |

### Scripts (`scripts/`, 8)

| Fichier | Rôle | Étape |
|---|---|---|
| `00_verifier_prerequis.sh` | Python, Docker, ports, piles précédentes | 1, 11 |
| `01_verifier_installation.py` | Venv, paquets, versions, imports, `pip check` | 2 |
| `02_verifier_pile.sh` | Composants de la pile et dashboard provisionné | 11 |
| `03_generer_scenarios.py` | Scénarios `normal`, `refus`, `panne`, `mixte` | 11 |
| `04_verifier_traces_tempo.py` | Recherche dans Tempo par service, TraceQL ou identifiant | 11 |
| `env_console.sh`, `env_otlp.sh` | Chargent le mode console ou OTLP (`source`) | 3, 11 |
| `arreter_pile.sh` | Arrête la pile | 13 |

### Tests (`tests/`, 6)

| Fichier | Rôle |
|---|---|
| `tests/support.py` | Fournisseur de traces en mémoire partagé par les tests |
| `tests/test_instrumentation.py` | Attributs sûrs, jalons, politique d'erreurs, `span_metier` |
| `tests/test_labs.py` | Contenu des spans de chaque laboratoire |
| `tests/test_metier.py` | Jalons, erreurs attendues et inattendues, paiement |
| `tests/test_exercices.py` | Corrigés des exercices |
| `tests/test_dashboard.py` | Cohérence du dashboard généré |

### Exercices (`exercices/`, 8) et documentation (`docs/`, 1)

| Fichier | Rôle |
|---|---|
| `exercices/__init__.py`, `exercices/corriges/__init__.py` | Déclarent les paquets pour `python -m` |
| `exercices/corriges/ex01_attributs.py` … `ex06_annulation.py` | Six corrigés exécutables |
| `docs/RAPPORT_VERIFICATION.md` | Ce qui a été exécuté et ce qui ne l'a pas été |

## 6. Dépannage rapide

| Symptôme | Chapitre du support |
|---|---|
| Attribut absent dans Grafana | 10.1 |
| Une erreur métier apparaît en rouge | 10.2 |
| Pas d'événement `exception` sur une panne | 10.3 |
| Le statut ne passe pas en `ERROR` | 10.4 |
| Trace séparée pour une tâche en arrière-plan | 10.5 |
| `Overriding of current TracerProvider` | 10.6 |
| Spans d'un test précédent | 10.7 |
| Numéro de carte visible | 10.9 |
| Panneaux « No data » | 10.10 |
| Port occupé | 10.13 |

## 7. Ce qui a été vérifié

Exécuté lors de la génération : compilation, 40 tests, sept laboratoires et cinq corrigés en ligne de commande, génération et contrôle du dashboard, analyse YAML et cohérence de Compose, syntaxe Bash, générateur de scénarios contre un serveur HTTP simulé. Les tests et les laboratoires ont tourné contre des **substituts** du SDK OpenTelemetry, pas contre le vrai SDK.

**Non exécuté** : le vrai SDK, Flask, Docker, Tempo, Alloy, Grafana. Points à confirmer à la première exécution : comportement exact du SDK (format de `exception.type`, description du statut), acceptation de `tempo.yaml`, rendu du dashboard, existence des tags d'images. Détail dans `docs/RAPPORT_VERIFICATION.md` et au chapitre 13 du support.
