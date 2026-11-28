# Atelier 03 — Première instrumentation OpenTelemetry avec Python, Flask et Grafana Alloy

Support complet : [`ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md`](ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md). Ce README donne le chemin le plus court ; chaque étape y est expliquée en détail.

Environnement : Ubuntu 24.04, Python 3.12, Docker Engine, Docker Compose V2.

> Le projet n'a pas été exécuté de bout en bout lors de sa rédaction. Voir la section « Ce qui a été vérifié » à la fin et le chapitre 15 du support.

## 1. Prérequis

```bash
bash scripts/00_verifier_prerequis.sh
```

Corriger les lignes `[ERR]`. Installer Docker : chapitre 3.7 du support. Si Grafana, Loki ou Alloy tournent en services natifs (atelier 01) :

```bash
sudo systemctl stop grafana-server loki-formation alloy
```

## 2. Environnement Python

```bash
python3 --version
sudo apt update
sudo apt install -y python3-venv python3-pip
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/02_verifier_installation.py
pip list
```

`requirements.txt` regroupe les cinq paquets des diapositives : `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-grpc`, `opentelemetry-instrumentation-flask` et `Flask`. Raccourci équivalent : `bash scripts/01_creer_venv.sh`.

## 3. Mode console

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console

python -m app.demo
python -m app.demo --echec-stock
```

Application Flask (terminal 1) :

```bash
python -m app.flask_app
```

Requêtes (terminal 2) :

```bash
bash scripts/03_tester_flask.sh
```

Tests unitaires :

```bash
python -m unittest discover -s tests -v
```

## 4. Pile Alloy, Tempo, Loki et Grafana

```bash
cd infra
docker compose up -d
docker compose ps
docker compose logs -f alloy
docker compose logs -f tempo
cd ..
bash scripts/05_verifier_pile.sh
```

| Composant | URL / port (hôte) |
|---|---|
| Alloy UI | http://127.0.0.1:12345 |
| Alloy OTLP gRPC / HTTP | 127.0.0.1:4317 / 127.0.0.1:4318 |
| Tempo HTTP | http://127.0.0.1:3200 |
| Loki HTTP | http://127.0.0.1:3100 |
| Grafana | http://localhost:3000 (admin / admin) |

## 5. Mode OTLP

```bash
export OTEL_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317

python -m app.demo
python -m app.flask_app
python scripts/04_verifier_traces_tempo.py --service atelier03-demo
```

Dans Grafana : Explore, source `Tempo-Formation`, Service Name `atelier03-demo` ou `atelier03-flask`.

Retour au mode console : `source scripts/env_console.sh`. Arrêt de la pile : `bash scripts/arreter_pile.sh` (`--supprimer-donnees` pour effacer aussi les volumes).

## 6. Contenu

| Chemin | Rôle |
|---|---|
| `app/telemetry.py` | Module central réutilisable (version améliorée) |
| `docs/reference/telemetry_formateur.py` | Code du formateur, non modifié |
| `app/demo.py` | Programme autonome : traitement de commande |
| `app/metier.py`, `app/flask_app.py` | Service REST Flask |
| `infra/` | Compose, Alloy, Tempo, Loki, provisionnement Grafana |
| `scripts/` | Vérifications, tests curl, modes console et OTLP |
| `tests/` | Tests unitaires |
| `exercices/corriges/` | Corrections exécutables : `python -m exercices.corriges.ex01_03_demo_etendu` |

## 7. Ce qui a été vérifié

Exécuté : compilation Python, 16 tests unitaires avec des substituts minimaux d'OpenTelemetry, exécution de `app.demo` et des exercices 1 à 3 avec ces substituts, analyse YAML et cohérence de Compose, syntaxe Bash, scripts `00`, `02`, `03`, `04` (ces deux derniers contre un serveur HTTP simulé).

Non exécuté : installation réelle des paquets OpenTelemetry et de Flask, démarrage de Flask, Docker, Alloy, Tempo, Loki, Grafana, test de bout en bout. Détail dans `docs/RAPPORT_VERIFICATION.md`.
