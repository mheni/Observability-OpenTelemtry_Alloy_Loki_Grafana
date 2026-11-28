# Atelier 04 — Dashboard Grafana dynamique à partir des traces de l'atelier 03

> **Participants : commencez par ce README, puis ouvrez `ATELIER_04_DASHBOARD_GRAFANA_TEMPO.md`.**
> Le README est le plan de route ; le support contient les explications, les résultats attendus, le dépannage et les exercices.

## 1. Par quel fichier commencer

| Ordre | Fichier | Rôle |
|---|---|---|
| 1 | `README.md` | Ce plan de route |
| 2 | `ATELIER_04_DASHBOARD_GRAFANA_TEMPO.md` | Support complet : concepts, code expliqué, manipulations, dépannage, exercices et corrections |
| 3 | `scripts/00_verifier_prerequis.sh` | Premier fichier à exécuter (il ne modifie rien) |

À ne pas ouvrir avant d'avoir tenté les exercices : `exercices/corriges/` et le chapitre 12 du support.

## 2. Objectifs

À la fin de l'atelier, vous saurez :

1. Calculer débit, erreurs et latences **à partir de traces** avec les requêtes de métriques TraceQL de Tempo, et activer cette fonction dans Tempo.
2. Construire un panneau de métriques à la main dans Grafana Explore, puis lire sa définition JSON.
3. Écrire un dashboard **comme du code** (générateur Python), le valider sans Grafana et le faire charger automatiquement (provisionnement).
4. Le rendre dynamique : sept variables (choix multiple, « All », liste à valeur unique, zone de saisie), un panneau répété par service, des tableaux de traces et un panneau d'investigation.
5. Provoquer un incident (erreurs, lenteurs) et le diagnostiquer, du dashboard jusqu'au span fautif.
6. Connaître les limites de cette approche : pas de pourcentage d'erreurs avec Tempo 2.9, fenêtre de 3 heures, listes de valeurs écrites à la main.

## 3. Prérequis et durée

| | |
|---|---|
| Acquis | Atelier 03 réalisé (instrumentation Python et Flask, pile Alloy, Tempo, Grafana) |
| Système | Ubuntu 24.04, Python 3.12, Docker Engine, Docker Compose V2 |
| Ressources conseillées | 2 vCPU, 4 Go de RAM, 10 Go libres (à valider sur votre VM) |
| Ports libres | 3000, 3100, 3200, 4317, 4318, 12345 (pile) et 5000 (Flask) |
| Durée | 4 à 5 heures avec les exercices |

L'atelier 04 est un projet autonome : il contient une copie du code de l'atelier 03 et de la pile Docker. Il utilise les mêmes ports : **arrêtez la pile de l'atelier 03 avant de commencer** (étape 1).

## 4. Étapes pas à pas

Toutes les commandes s'exécutent depuis la racine du projet, sauf `docker compose` (dans `infra/`). Chaque étape se termine par un contrôle ; ne passez à la suivante que s'il est réussi.

### Étape 0 — Extraire et se placer dans le projet

```bash
unzip atelier04-dashboard-grafana.zip
cd atelier04-dashboard-grafana
ls
```

**Contrôle** : `ls` affiche `README.md`, `app`, `dashboard`, `infra`, `scripts`, `tests`, `exercices`.

### Étape 1 — Arrêter l'atelier 03 et vérifier les prérequis (support, chapitre 3)

```bash
cd ../atelier03-opentelemetry && bash scripts/arreter_pile.sh && cd ../atelier04-dashboard-grafana
bash scripts/00_verifier_prerequis.sh
```

La première ligne n'est utile que si la pile de l'atelier 03 tourne. Si des services natifs de l'atelier 01 occupent les ports : `sudo systemctl stop grafana-server loki-formation alloy`.

**Contrôle** : le script se termine par `Prerequis satisfaits.`

### Étape 2 — Environnement Python (chapitre 3.3)

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/01_verifier_installation.py
```

**Contrôle** : `Installation conforme.` (mêmes cinq paquets qu'à l'atelier 03). En cas d'erreur `ensurepip` ou `externally-managed-environment`, voir l'atelier 03, chapitres 3.4 et 3.5.

### Étape 3 — Tester le générateur de dashboard (chapitre 3.4)

Ces commandes n'ont besoin ni de Docker, ni d'OpenTelemetry :

```bash
python -m unittest discover -s tests -v
python -m dashboard.valider
```

**Contrôle** : 23 tests `OK`, puis `Dashboard conforme : 20 panneaux, 7 variables`.

### Étape 4 — Lire ce qui change par rapport à l'atelier 03 (chapitre 4)

Ouvrez, dans cet ordre : `infra/tempo/tempo.yaml` (blocs `metrics_generator` et `overrides`), `infra/docker-compose.yml` (montage des dashboards), `infra/grafana/provisioning/dashboards/dashboards.yaml`, puis `app/flask_app.py` (hook `enrichir_span_http` et routes `/simuler/...`).

**Contrôle** : vous savez expliquer pourquoi `filter_server_spans: false` est nécessaire et pourquoi `app.http.route` contient le modèle de route et non l'URL.

### Étape 5 — Démarrer la pile et vérifier les métriques TraceQL (chapitre 5)

```bash
cd infra
docker compose up -d
docker compose ps
cd ..
bash scripts/02_verifier_pile.sh
```

Terminal 1 : Flask en mode OTLP.

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python -m app.flask_app
```

Terminal 2 : trafic, puis vérification.

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python scripts/03_generer_trafic.py --scenario normal --duree 180 --rps 3 --avec-demo
python scripts/04_verifier_metriques_tempo.py --service atelier03-flask
python scripts/04_verifier_metriques_tempo.py --service atelier03-demo
```

**Contrôle** : `Pile operationnelle.` puis `Les metriques TraceQL fonctionnent pour le service ...` pour les deux services. Si Tempo répond `localblocks processor not found`, voir le chapitre 10.1.

| Composant | Accès |
|---|---|
| Grafana | http://localhost:3000 (admin / admin) |
| Alloy UI | http://127.0.0.1:12345 |
| Alloy OTLP gRPC / HTTP | 127.0.0.1:4317 / 127.0.0.1:4318 |
| Tempo | http://127.0.0.1:3200 |
| Loki | http://127.0.0.1:3100 |

### Étape 6 — Construire une requête de métriques à la main (chapitre 5.5)

Dans Grafana, Explore, source `Tempo-Formation`, onglet TraceQL :

```text
{ resource.service.name = "atelier03-flask" && kind = server } | rate() by (span.app.http.route)
```

**Contrôle** : une courbe par route. Remplacez `rate()` par `quantile_over_time(duration, .95)` et constatez le changement d'unité.

### Étape 7 — Comprendre le dashboard as code (chapitre 6)

Lisez `dashboard/construire.py` avec les explications du chapitre 6, puis régénérez et validez :

```bash
python -m dashboard.construire
python -m dashboard.valider
```

**Contrôle** : `Dashboard conforme`. Le fichier `infra/grafana/dashboards/atelier04-python-flask.json` est rechargé par Grafana en moins de 10 secondes.

### Étape 8 — Utiliser le dashboard (chapitre 7)

1. Ouvrez http://localhost:3000 : le dashboard s'affiche à la connexion (sinon dossier **Atelier 04**).
2. Période : Last 15 minutes.
3. Jouez les manipulations M1 à M6 du chapitre 7.4 (All et choix multiple, filtre de route, code HTTP minimal, durée minimale, opérations métier, de la métrique à la trace).
4. Injectez des incidents (chapitre 7.5) :

```bash
python scripts/03_generer_trafic.py --scenario erreurs --duree 120 --rps 4
python scripts/03_generer_trafic.py --scenario lent --duree 120 --rps 3
python scripts/03_generer_trafic.py --scenario mixte --duree 180 --rps 4 --avec-demo
```

**Contrôle** : vous reconnaissez la signature de chaque scénario (tableau du 7.5).

### Étape 9 — Diagnostiquer (chapitre 8)

Rejouez le chemin symptôme, route, opération, trace, span avec le scénario `mixte`.

### Étape 10 — Exercices (chapitre 11, corrections au chapitre 12)

| N° | Exercice | Corrigé |
|---|---|---|
| 1 | Ajouter un panneau Stat | `python -m exercices.corriges.ex01_panneau` |
| 2 | Ajouter une variable et son panneau | `python -m exercices.corriges.ex02_variable` |
| 3 | Répéter un panneau par route | `python -m exercices.corriges.ex03_repetition` |
| 4 | Lier un tableau à l'investigation | `python -m exercices.corriges.ex04_lien` |
| 5 | Diagnostiquer un incident | Tableau du chapitre 12 (pas de script) |
| 6 | Dashboard d'investigation | `python -m exercices.corriges.ex06_investigation` |

Les corrigés écrivent dans `infra/grafana/dashboards/exercices/`, avec des uid distincts : Grafana les charge sans toucher au dashboard principal. `--stdout` affiche le JSON sans écrire.

### Étape 11 — Arrêter

```bash
bash scripts/arreter_pile.sh
```

`--supprimer-donnees` supprime aussi les traces et la base de Grafana.

## 5. Les 39 fichiers de l'archive

### Racine (5)

| Fichier | Rôle |
|---|---|
| `README.md` | Ce plan de route |
| `ATELIER_04_DASHBOARD_GRAFANA_TEMPO.md` | Support pédagogique complet |
| `requirements.txt` | Cinq paquets Python, identiques à l'atelier 03 |
| `SHA256SUMS.txt` | Empreintes de contrôle de l'archive |
| `.gitignore` | Exclut `.venv/`, `__pycache__/` et `requirements.lock.txt` |

### Code applicatif repris de l'atelier 03 (`app/`, 5)

| Fichier | Rôle |
|---|---|
| `app/__init__.py` | Déclare le paquet |
| `app/telemetry.py` | Module central OpenTelemetry (inchangé) |
| `app/metier.py` | Logique clients et commandes (inchangée) |
| `app/demo.py` | Traitement de commande (inchangé) |
| `app/flask_app.py` | API Flask, **modifiée** : attributs `app.http.route` et `app.http.status_code`, routes `/simuler/...` |

### Dashboard as code (`dashboard/`, 3)

| Fichier | Rôle |
|---|---|
| `dashboard/__init__.py` | Déclare le paquet |
| `dashboard/construire.py` | Générateur du dashboard (variables, panneaux, mise en page) |
| `dashboard/valider.py` | Validation statique sans Grafana |

### Infrastructure (`infra/`, 9)

| Fichier | Rôle |
|---|---|
| `infra/docker-compose.yml` | Alloy, Tempo, Loki, Grafana (montage des dashboards) |
| `infra/.env` | Versions des images Docker |
| `infra/alloy/config.alloy` | Réception OTLP et export vers Tempo et Loki (inchangé) |
| `infra/tempo/tempo.yaml` | **Nouveau** : métriques TraceQL activées |
| `infra/loki/loki-config.yaml` | Loki local (inchangé) |
| `infra/grafana/provisioning/datasources/datasources.yaml` | Datasources `Tempo-Formation` (uid `tempo`) et `Loki-Formation` |
| `infra/grafana/provisioning/dashboards/dashboards.yaml` | **Nouveau** : fournisseur de dashboards |
| `infra/grafana/dashboards/atelier04-python-flask.json` | **Nouveau** : dashboard généré |

### Scripts (`scripts/`, 7)

| Fichier | Rôle | Étape |
|---|---|---|
| `00_verifier_prerequis.sh` | Python, Docker, ports, pile de l'atelier 03 | 1 |
| `01_verifier_installation.py` | Venv, paquets, versions, imports, `pip check` | 2 |
| `02_verifier_pile.sh` | Composants de la pile et dashboard provisionné | 5 |
| `03_generer_trafic.py` | Trafic réaliste : scénarios `normal`, `erreurs`, `lent`, `mixte` | 5, 8, 9 |
| `04_verifier_metriques_tempo.py` | Vérifie les métriques TraceQL par l'API de Tempo | 5 |
| `env_otlp.sh` | Charge le mode OTLP (`source`) | 5 |
| `arreter_pile.sh` | Arrête la pile | 11 |

### Tests (`tests/`, 2)

| Fichier | Rôle |
|---|---|
| `tests/test_dashboard.py` | 18 tests : générateur et 11 fautes injectées pour le validateur |
| `tests/test_exercices.py` | 5 tests : les corrigés produisent des dashboards valides |

### Exercices (`exercices/`, 7) et documentation (`docs/`, 1)

| Fichier | Rôle |
|---|---|
| `exercices/__init__.py`, `exercices/corriges/__init__.py` | Déclarent les paquets pour `python -m` |
| `exercices/corriges/sortie.py` | Utilitaire commun : valide puis écrit le dashboard d'exercice |
| `exercices/corriges/ex01_panneau.py` | Corrigé de l'exercice 1 |
| `exercices/corriges/ex02_variable.py` | Corrigé de l'exercice 2 |
| `exercices/corriges/ex03_repetition.py` | Corrigé de l'exercice 3 |
| `exercices/corriges/ex04_lien.py` | Corrigé de l'exercice 4 |
| `exercices/corriges/ex06_investigation.py` | Corrigé de l'exercice 6 |
| `docs/RAPPORT_VERIFICATION.md` | Ce qui a été exécuté et ce qui ne l'a pas été |

## 6. Dépannage rapide

| Symptôme | Chapitre du support |
|---|---|
| `localblocks processor not found` | 10.1 |
| Le conteneur `tempo` redémarre | 10.2 |
| Dashboard absent de Grafana | 10.3 |
| Panneaux « No data » | 10.4 |
| « No data » seulement avec All | 10.5 |
| Panneaux HTTP vides | 10.6 |
| Panneau de métriques qui affiche des traces ou une erreur de type | 10.8 |
| Modification non enregistrée | 10.12 |
| Port occupé, pile de l'atelier 03 active | 10.13 |

## 7. Ce qui a été vérifié

Exécuté lors de la génération : compilation, 23 tests (générateur, validateur, corrigés), génération et validation du dashboard, analyse YAML et cohérence de Compose, syntaxe Bash, générateur de trafic et vérificateur de métriques contre des serveurs HTTP simulés.

**Non exécuté** : Docker, Tempo, Alloy, Grafana, OpenTelemetry, Flask, et donc le rendu réel du dashboard. Points à confirmer à la première exécution : acceptation de `tempo.yaml` par Tempo 2.9.0, nom du champ de requête de métriques dans le JSON, substitution de `${var:pipe}` avec « All », existence des tags d'images. Détail dans `docs/RAPPORT_VERIFICATION.md` et au chapitre 13 du support.
