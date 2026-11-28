# Atelier 03 — Première instrumentation OpenTelemetry avec Python, Flask et Grafana Alloy

> **Participants : commencez ici, puis ouvrez `ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md`.**
> Ce README est le plan de route. Le support pédagogique (`ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md`) contient les explications, les résultats attendus et les exercices. Ne lancez pas les commandes sans lire le chapitre correspondant.

## 1. Par quel fichier commencer

| Ordre | Fichier | Pourquoi |
|---|---|---|
| 1 | `README.md` (ce fichier) | Vue d'ensemble, objectifs, étapes et rôle des 35 fichiers |
| 2 | `ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md` | Le support : concepts, code expliqué, commandes, résultats attendus, exercices et corrigés |
| 3 | `scripts/00_verifier_prerequis.sh` | Premier fichier à **exécuter**, il ne modifie rien |

À ne pas ouvrir avant d'avoir tenté les exercices : le dossier `exercices/corriges/` et le chapitre 14 du support (corrections).

## 2. Ce que l'atelier vous apprend

À la fin, vous saurez :

1. Expliquer les notions de Resource, TracerProvider, Tracer, Span et SpanProcessor.
2. Installer le SDK OpenTelemetry dans un environnement virtuel Python, et expliquer pourquoi Ubuntu 24.04 l'impose (PEP 668).
3. Centraliser l'initialisation de la télémétrie dans un module réutilisable (`app/telemetry.py`).
4. Créer des spans et des spans enfants, leur ajouter des attributs, et lire leur hiérarchie, leurs identifiants et leurs durées.
5. Comprendre la propagation du contexte entre spans et entre services (en-tête `traceparent`).
6. Afficher les spans dans le terminal avec `ConsoleSpanExporter` et comprendre `BatchSpanProcessor`.
7. Configurer un exporteur OTLP/gRPC.
8. Instrumenter une application Flask de façon automatique et manuelle.
9. Transmettre les traces à Grafana Alloy, qui les envoie à Tempo, puis les lire dans Grafana.
10. Expliquer pourquoi Loki (logs) ne reçoit pas les spans et en quoi traces et logs se complètent.

## 3. Prérequis et durée

| | |
|---|---|
| Système | Ubuntu 24.04, Python 3.12, accès Internet, droits `sudo` |
| À installer pendant l'atelier | `python3-venv`, `python3-pip`, Docker Engine, Docker Compose V2 |
| Ressources conseillées | 2 vCPU, 4 Go de RAM, 10 Go libres (à valider sur votre VM) |
| Ports libres | 3000, 3100, 3200, 4317, 4318, 12345 (pile Docker) et 5000 (Flask) |
| Durée | 5 à 6 heures avec les exercices |

Si vous avez réalisé l'atelier 01 sur la même VM, Grafana, Loki et Alloy tournent peut-être en services natifs sur les mêmes ports : l'étape 1 vous fait vérifier cela.

## 4. Étapes pas à pas

Toutes les commandes s'exécutent **depuis la racine du projet** (le dossier qui contient ce README), sauf `docker compose` qui s'exécute dans `infra/`. Chaque étape se termine par un contrôle : ne passez à la suivante que s'il est réussi.

### Étape 0 — Extraire et se placer dans le projet

```bash
unzip atelier03-opentelemetry.zip
cd atelier03-opentelemetry
ls
```

**Contrôle** : `ls` affiche `README.md`, `app`, `infra`, `scripts`, `tests`, `requirements.txt`.

### Étape 1 — Vérifier les prérequis (support, chapitre 3)

```bash
bash scripts/00_verifier_prerequis.sh
```

Corrigez chaque ligne `[ERR]`. Si Docker est absent, suivez le chapitre 3.7 du support. Si des services natifs occupent les ports :

```bash
sudo systemctl stop grafana-server loki-formation alloy
```

**Contrôle** : le script se termine par `Prerequis satisfaits.`

### Étape 2 — Créer l'environnement virtuel (chapitre 3)

```bash
python3 --version
sudo apt update
sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
```

**Contrôle** : `which python` pointe vers `.venv/bin/python`. En cas d'erreur `ensurepip` ou `externally-managed-environment`, voir 3.4 et 3.5 du support.

### Étape 3 — Installer les bibliothèques OpenTelemetry (chapitre 4)

Les cinq commandes des diapositives :

```bash
python -m pip install opentelemetry-api
python -m pip install opentelemetry-sdk
python -m pip install opentelemetry-exporter-otlp-proto-grpc
python -m pip install opentelemetry-instrumentation-flask
python -m pip install Flask
```

Puis, pour obtenir un jeu de versions cohérent en une seule résolution :

```bash
python -m pip install -r requirements.txt
pip list
python scripts/02_verifier_installation.py
```

**Contrôle** : `pip list` montre les cinq paquets ; le script se termine par `Installation conforme.`

### Étape 4 — Comprendre `telemetry.py` (chapitre 5)

1. Lisez `docs/reference/telemetry_formateur.py` : c'est le code du formateur, non modifié.
2. Lisez `app/telemetry.py` : la version améliorée.
3. Lisez le tableau des différences au 5.5 du support.

```bash
python -m unittest discover -s tests -v
```

**Contrôle** : les 16 tests se terminent par `OK`.

### Étape 5 — Premier programme instrumenté, mode console (chapitre 6)

```bash
export OTEL_EXPORTER=console
python -m app.demo
python -m app.demo --type express --quantite 3
python -m app.demo --echec-stock
echo "code retour : $?"
```

**Contrôle** : vous retrouvez cinq spans de même `trace_id` (un parent `commande_traitement`, quatre enfants). Le dernier appel retourne le code `2` et marque des spans en `ERROR`. Interprétez la sortie avec le 6.6 du support.

### Étape 6 — Application Flask, mode console (chapitre 7)

Terminal 1 :

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console
python -m app.flask_app
```

Terminal 2 :

```bash
bash scripts/03_tester_flask.sh
```

Pour tester la propagation de contexte :

```bash
curl -H "traceparent: 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01" http://127.0.0.1:5000/health
```

**Contrôle** : le terminal 1 affiche, pour `GET /commandes/1001`, un span `GET /commandes/<int:commande_id>` parent de `recuperer_commande`, lui-même parent de `rechercher_commande`, `verifier_statut` et `calculer_montant`. Arrêtez Flask avec Ctrl+C.

### Étape 7 — Démarrer Alloy, Tempo, Loki et Grafana (chapitre 8)

```bash
cd infra
docker compose up -d
docker compose ps
docker compose logs -f alloy
```

Ctrl+C pour quitter l'affichage des journaux, puis :

```bash
docker compose logs -f tempo
```

```bash
cd ..
bash scripts/05_verifier_pile.sh
```

**Contrôle** : le script se termine par `Pile operationnelle.` Si Tempo n'est pas prêt, attendez 15 secondes et relancez. Interface d'Alloy : `http://127.0.0.1:12345`.

| Composant | Accès |
|---|---|
| Alloy UI | `http://127.0.0.1:12345` |
| Alloy OTLP gRPC / HTTP | `127.0.0.1:4317` / `127.0.0.1:4318` |
| Tempo | `http://127.0.0.1:3200` |
| Loki | `http://127.0.0.1:3100` |
| Grafana | `http://localhost:3000` (admin / admin) |

### Étape 8 — Envoyer les traces en OTLP (chapitre 9)

```bash
export OTEL_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317

python -m app.demo
python scripts/04_verifier_traces_tempo.py --service atelier03-demo
```

Puis Flask en mode OTLP (terminal 1) et trafic (terminal 2) :

```bash
python -m app.flask_app
```

```bash
bash scripts/03_tester_flask.sh
python scripts/04_verifier_traces_tempo.py --service atelier03-flask
```

**Contrôle** : le script `04` affiche au moins une trace par service. Expérience facultative sur la perte de spans : `python -m app.demo --id CMD-SANS-ARRET --sans-arret-propre` (9.4 du support).

Pour revenir au mode console : `source scripts/env_console.sh`.

### Étape 9 — Lire les traces dans Grafana (chapitre 10 et 11)

1. Ouvrez `http://localhost:3000`, connectez-vous avec `admin` / `admin`.
2. Connections, Data sources : vérifiez `Tempo-Formation` (Save & test).
3. Explore, source `Tempo-Formation`, période Last 1 hour.
4. Recherchez le service `atelier03-demo`, puis `atelier03-flask`. En TraceQL : `{ resource.service.name = "atelier03-flask" }`.
5. Ouvrez une trace : lisez la hiérarchie, les durées, les attributs de span et de Resource.
6. Explore, source `Loki-Formation` : `{service_name="atelier03-demo"}` ne retourne rien. C'est attendu : les spans ne vont jamais dans Loki.

**Contrôle** : vous retrouvez les deux services Python et Flask et vous savez expliquer pourquoi Loki est vide.

### Étape 10 — Exercices (chapitre 13, corrections au chapitre 14)

| N° | Exercice | Corrigé exécutable |
|---|---|---|
| 1 | Créer un nouveau span métier | `exercices/corriges/ex01_03_demo_etendu.py` |
| 2 | Ajouter des attributs personnalisés | idem |
| 3 | Construire une hiérarchie sur plusieurs niveaux | idem |
| 4 | Modifier les informations de Resource | `exercices/corriges/ex04_resource.py` |
| 5 | Instrumenter une nouvelle route Flask | `exercices/corriges/ex05_flask_route.py` |
| 6 | Suivre une requête de Flask jusqu'à Grafana | commandes du chapitre 14 |

Essayez chaque exercice avant d'ouvrir son corrigé :

```bash
python -m exercices.corriges.ex01_03_demo_etendu
python -m exercices.corriges.ex04_resource
python -m exercices.corriges.ex05_flask_route
```

### Étape 11 — Arrêter et nettoyer

```bash
bash scripts/arreter_pile.sh
```

Pour supprimer aussi les traces, logs et données Grafana : `bash scripts/arreter_pile.sh --supprimer-donnees`. Redémarrez ensuite vos services natifs si nécessaire : `sudo systemctl start loki-formation grafana-server alloy`.

Pour figer les versions installées : `bash scripts/geler_versions.sh` (venv actif) produit `requirements.lock.txt`.

## 5. Les 35 fichiers de l'archive

### À la racine (5)

| Fichier | Rôle |
|---|---|
| `README.md` | Ce plan de route |
| `ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md` | Support pédagogique complet |
| `requirements.txt` | Les cinq paquets Python |
| `SHA256SUMS.txt` | Empreintes de contrôle de l'archive |
| `.gitignore` | Exclut `.venv/`, `__pycache__/` et `requirements.lock.txt` du dépôt Git |

### Code de l'application (`app/`, 5)

| Fichier | Rôle |
|---|---|
| `app/__init__.py` | Déclare le paquet Python `app` |
| `app/telemetry.py` | Module central : `setup_tracing`, `flush`, `shutdown`, validation de la configuration |
| `app/demo.py` | Programme autonome, traitement de commande en cinq spans |
| `app/metier.py` | Logique métier clients et commandes, avec spans manuels |
| `app/flask_app.py` | API REST Flask, instrumentation automatique et gestion d'erreurs JSON |

### Référence et rapport (`docs/`, 2)

| Fichier | Rôle |
|---|---|
| `docs/reference/telemetry_formateur.py` | Code du formateur, conservé sans modification |
| `docs/RAPPORT_VERIFICATION.md` | Ce qui a été exécuté et ce qui ne l'a pas été |

### Infrastructure (`infra/`, 6)

| Fichier | Rôle |
|---|---|
| `infra/docker-compose.yml` | Alloy, Tempo, Loki, Grafana et l'initialisation des droits de Tempo |
| `infra/.env` | Versions des images Docker |
| `infra/alloy/config.alloy` | Réception OTLP, regroupement, export vers Tempo (traces) et Loki (logs) |
| `infra/tempo/tempo.yaml` | Tempo en mode monolithique, stockage local |
| `infra/loki/loki-config.yaml` | Loki local, prêt pour les ateliers sur les logs |
| `infra/grafana/provisioning/datasources/datasources.yaml` | Datasources `Tempo-Formation` et `Loki-Formation` |

### Scripts (`scripts/`, 10)

| Fichier | Rôle | Quand |
|---|---|---|
| `00_verifier_prerequis.sh` | Contrôle Python, Docker, ports, services natifs | Étape 1 |
| `01_creer_venv.sh` | Raccourci : crée `.venv` et installe les dépendances | Étapes 2 et 3, facultatif |
| `02_verifier_installation.py` | Vérifie venv, paquets, versions, imports et `pip check` | Étape 3 |
| `03_tester_flask.sh` | Joue les requêtes `curl` et affiche `X-Trace-Id` | Étapes 6 et 8 |
| `04_verifier_traces_tempo.py` | Interroge Tempo par service ou par identifiant de trace | Étape 8 |
| `05_verifier_pile.sh` | Contrôle Grafana, Tempo, Loki, Alloy et les ports OTLP | Étape 7 |
| `env_console.sh` | Charge le mode console (`source`) | Retour au mode console |
| `env_otlp.sh` | Charge le mode OTLP (`source`) | Étape 8 |
| `geler_versions.sh` | Écrit `requirements.lock.txt` | Après l'installation |
| `arreter_pile.sh` | Arrête la pile Docker | Étape 11 |

### Tests (`tests/`, 2)

| Fichier | Rôle |
|---|---|
| `tests/test_metier.py` | 9 tests de la logique métier, sans Flask |
| `tests/test_telemetry.py` | 7 tests du module de télémétrie |

### Exercices (`exercices/`, 5)

| Fichier | Rôle |
|---|---|
| `exercices/__init__.py`, `exercices/corriges/__init__.py` | Déclarent les paquets pour `python -m` |
| `exercices/corriges/ex01_03_demo_etendu.py` | Corrigé des exercices 1 à 3 |
| `exercices/corriges/ex04_resource.py` | Corrigé de l'exercice 4 |
| `exercices/corriges/ex05_flask_route.py` | Corrigé de l'exercice 5 |

## 6. Dépannage rapide

| Symptôme | Où chercher |
|---|---|
| `ensurepip is not available` | Support 3.4 et 12.1 |
| `externally-managed-environment` | Support 3.5 et 12.3 |
| `No module named 'opentelemetry'` | Support 12.4 : le venv n'est pas actif |
| `StatusCode.UNAVAILABLE` sur 4317 | Support 12.7 : Alloy n'est pas joignable |
| Conteneur `alloy` qui redémarre | Support 12.8 : `docker compose logs alloy` |
| Aucune trace dans Grafana | Support 12.10 : `python scripts/04_verifier_traces_tempo.py --service atelier03-demo` |
| `Address already in use` sur 5000 | Support 12.13 : `PORT=5001 python -m app.flask_app` |
| Ports 3000, 3100 ou 12345 pris | Support 12.14 : arrêter les services natifs |
| `permission denied` Docker | Support 12.15 |

## 7. Ce qui a été vérifié

Exécuté lors de la génération : compilation de tous les fichiers Python, 16 tests unitaires et exécution de `app.demo` avec des modules OpenTelemetry factices, analyse YAML et cohérence de Docker Compose, syntaxe Bash, scripts `00` et `02`, scripts `03` et `04` contre un serveur HTTP simulé.

**Non exécuté** : installation réelle d'OpenTelemetry et de Flask, démarrage de Flask, Docker, Alloy, Tempo, Loki, Grafana, test de bout en bout, existence des tags d'images de `infra/.env`. Votre première exécution complète tient lieu de test de bout en bout ; notez vos versions (`pip list`, `docker compose images`). Détails dans `docs/RAPPORT_VERIFICATION.md`.

Après avoir remplacé le README de l'archive par celui-ci, régénérez les empreintes :

```bash
find . -type f ! -name SHA256SUMS.txt ! -path './.venv/*' -print0 | sort -z | xargs -0 sha256sum > SHA256SUMS.txt
```
