# Atelier 03 — Première instrumentation OpenTelemetry avec Python, Flask et Grafana Alloy

## 0. Fiche de l'atelier

| Élément | Contenu |
|---|---|
| Public | Développeurs, ingénieurs DevOps, ingénieurs exploitation, professionnels de la DSI |
| Durée proposée | 5 à 6 heures, pauses comprises (chapitres 1 à 7 : environ 3 heures ; chapitres 8 à 11 : environ 2 heures ; exercices : 1 heure) |
| Système | Ubuntu 24.04, Python 3.12, Docker Engine, Docker Compose V2 |
| Bibliothèques Python | OpenTelemetry API, SDK, exporteur OTLP/gRPC, instrumentation Flask, Flask |
| Pile d'observabilité | Grafana Alloy, Grafana Tempo, Loki, Grafana (conteneurs Docker) |
| Résultat | Des traces Python et Flask visibles dans Grafana, un module `telemetry.py` réutilisable dans les ateliers suivants |

### Ce que vous allez construire

Une entreprise développe plusieurs services Python. Elle veut une instrumentation de référence, identique pour tous les développeurs. Vous allez :

1. installer un environnement Python isolé et les bibliothèques OpenTelemetry ;
2. écrire un module central `telemetry.py` qui initialise la télémétrie en un seul endroit ;
3. instrumenter un programme autonome qui simule le traitement d'une commande client ;
4. instrumenter une application REST Flask de gestion de clients et de commandes ;
5. déployer Alloy, Tempo, Loki et Grafana avec Docker Compose ;
6. envoyer les traces en OTLP/gRPC à Alloy, qui les transmet à Tempo ;
7. lire et analyser les traces dans Grafana.

### Arborescence du projet

```text
atelier03-opentelemetry/
├── README.md                       démarrage rapide
├── ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md   ce support
├── requirements.txt                dépendances Python
├── app/
│   ├── __init__.py
│   ├── telemetry.py                module central réutilisable
│   ├── demo.py                     programme autonome (traitement de commande)
│   ├── metier.py                   logique métier clients et commandes
│   └── flask_app.py                API REST Flask
├── docs/reference/telemetry_formateur.py   code de référence du formateur, non modifié
├── infra/
│   ├── docker-compose.yml          Alloy, Tempo, Loki, Grafana
│   ├── .env                        versions des images
│   ├── alloy/config.alloy
│   ├── tempo/tempo.yaml
│   ├── loki/loki-config.yaml
│   └── grafana/provisioning/datasources/datasources.yaml
├── scripts/                        vérifications, tests curl, modes console et OTLP
├── tests/                          tests unitaires (métier et télémétrie)
└── exercices/corriges/             corrections codées des exercices
```

### Conventions de lecture

- Les commandes se copient directement dans un terminal Ubuntu. Un bloc `bash` s'exécute dans un terminal, un bloc `python` est un fichier, un bloc `yaml` ou `alloy` est un fichier de configuration.
- Toutes les commandes Python et Docker de l'atelier s'exécutent depuis la racine du projet `atelier03-opentelemetry/`, sauf indication contraire (les commandes `docker compose` s'exécutent dans `infra/`).
- Les sorties montrées sont des exemples illustratifs : les identifiants de trace, les dates et les durées seront différents chez vous.
- Un bloc **Interpréter** explique comment lire un résultat. Ne passez pas à l'étape suivante sans l'avoir lu.

### État des vérifications de ce support

Les fichiers ont été vérifiés syntaxiquement et par des tests partiels. L'installation réelle des bibliothèques OpenTelemetry, le démarrage de Docker et le test de bout en bout n'ont pas pu être exécutés lors de la rédaction. La liste exacte de ce qui a été exécuté et de ce qui ne l'a pas été se trouve au chapitre 15. Le test de bout en bout sera votre premier contrôle.

---

## 1. Les concepts à connaître avant de coder

### 1.1 Pourquoi instrumenter ?

Une application distribuée se comporte comme une boîte noire : une requête entre, une réponse sort, et on ignore ce qui s'est passé entre les deux. L'observabilité consiste à rendre cet intérieur visible grâce à trois types de signaux :

| Signal | Question à laquelle il répond | Backend de cet atelier |
|---|---|---|
| Traces | Que s'est-il passé pendant cette requête, dans quel ordre, en combien de temps ? | Tempo |
| Logs | Quel message l'application a-t-elle écrit à tel instant ? | Loki |
| Métriques | Combien, à quelle fréquence, avec quel taux d'erreur ? | Hors de cet atelier |

Cet atelier traite les **traces**. Loki est installé pour les ateliers suivants consacrés aux logs.

OpenTelemetry (OTel) est un standard ouvert qui définit comment produire et transporter ces signaux. Il sépare deux choses : instrumenter le code (l'API et le SDK, côté application) et choisir où envoyer les données (les exporteurs et les collecteurs). Changer de backend n'impose donc pas de modifier le code métier.

### 1.2 Trace et span

- Un **span** représente une opération : un nom, une heure de début, une durée, des attributs, un statut et éventuellement des événements.
- Une **trace** est l'ensemble des spans liés à une même requête ou à un même traitement. Tous partagent un `trace_id`.
- Les spans forment un arbre : chaque span (sauf la racine) possède un `parent_id` qui désigne son parent.

```text
trace_id = 7e7c…
commande_traitement            (racine, pas de parent)
├── reception_commande         (enfant)
├── verifier_stock             (enfant)
├── calculer_total             (enfant)
└── valider_commande           (enfant)
```

Un span a deux identifiants : `trace_id` (32 caractères hexadécimaux, commun à la trace) et `span_id` (16 caractères hexadécimaux, propre au span).

### 1.3 Les cinq objets du SDK

| Objet | Rôle | Analogie |
|---|---|---|
| **Resource** | Décrit qui émet la télémétrie : `service.name`, `service.version`, `deployment.environment`. Attachée à tous les spans du processus | La carte d'identité de l'application |
| **TracerProvider** | Fabrique de tracers, configurée une fois par processus avec une Resource et des processeurs de spans | L'usine |
| **Tracer** | Crée des spans. On en obtient un par module ou par composant avec `get_tracer` | Un atelier de l'usine |
| **Span** | Une opération mesurée | Une pièce produite |
| **SpanProcessor** | Reçoit chaque span terminé et le confie à un exporteur. `BatchSpanProcessor` les regroupe par lots dans un thread d'arrière-plan | Le service d'expédition |

L'**exporteur** (`ConsoleSpanExporter`, `OTLPSpanExporter`) sait comment envoyer un lot de spans à une destination.

### 1.4 Attributs, événements et statut

- Un **attribut** est une paire clé-valeur sur un span : `commande.id = "CMD-2026-0001"`. Les attributs permettent de filtrer et d'analyser les traces. Les clés suivent des noms à points ; les **conventions sémantiques** OpenTelemetry standardisent les noms courants (`http.route`, `http.response.status_code`, `service.name`). Pour vos propres notions métier, utilisez un préfixe stable (`commande.`, `client.`, `produit.`).
- Un **événement** est un point daté dans un span : `span.add_event("commande.recue")`.
- Le **statut** vaut `UNSET` (par défaut), `OK` ou `ERROR`. Une exception qui sort d'un bloc `with tracer.start_as_current_span(...)` est enregistrée sur le span et le statut passe à `ERROR`.

### 1.5 Contexte et propagation

Le **contexte** est l'information « dans quelle trace et quel span suis-je ? ». Python le stocke dans un mécanisme interne lié au thread ou à la tâche courante (`contextvars`).

- `start_as_current_span` crée un span **et** le rend courant. Un span créé tant qu'il est courant devient son enfant.
- Entre deux processus (deux services HTTP), le contexte voyage dans un en-tête HTTP standard W3C, `traceparent`, qui a la forme `00-<trace_id>-<span_id>-<drapeaux>`. L'instrumentation Flask lit cet en-tête à l'arrivée d'une requête : le span serveur devient alors l'enfant du span appelant.

### 1.6 OTLP

OTLP (OpenTelemetry Protocol) est le protocole standard de transport des signaux. Il existe en deux variantes : **gRPC** (port conventionnel 4317) et **HTTP** (port 4318). Cet atelier utilise OTLP/gRPC entre les applications Python et Alloy.

---

## 2. Les deux architectures

### 2.1 Architecture 1 — export Console

```text
Application Python ─► OpenTelemetry SDK ─► ConsoleSpanExporter ─► Terminal
```

Aucun serveur n'est nécessaire. Chaque span terminé est imprimé en JSON. C'est le mode des tests locaux : rapide, sans réseau, idéal pour comprendre la structure d'un span.

### 2.2 Architecture 2 — export OTLP

```text
                       OTLP/gRPC                OTLP/gRPC
 App Python / Flask ──────────────► Alloy ───────────────────► Tempo ◄──── Grafana
 (SDK OpenTelemetry)  127.0.0.1:4317  (collecteur)   tempo:4317   (traces)     (lecture)
                                         │
                                         └─ OTLP/HTTP, signal logs ─► Loki   (préparé pour les ateliers logs)
```

| Composant | Rôle | Ports (hôte) |
|---|---|---|
| Application Python / Flask | Produit les spans, les met en lots et les envoie | Flask : 5000 |
| Grafana Alloy | Collecteur : reçoit l'OTLP, regroupe, route les signaux. Il est le point d'entrée unique et peut changer de destination sans toucher aux applications | UI 12345 ; OTLP gRPC 4317 ; OTLP HTTP 4318 |
| Grafana Tempo | Stocke les traces et répond aux recherches | 3200 (API HTTP) |
| Loki | Stocke des logs. Il ne reçoit **aucun span** | 3100 |
| Grafana | Interface de lecture ; interroge Tempo et Loki | 3000 |

> **Loki est un backend de logs, pas de traces.** Les spans vont à Tempo, jamais à Loki. Dans ce pipeline, Alloy route le signal `traces` vers Tempo et le signal `logs` vers Loki : ce sont deux chemins séparés. Les applications de cet atelier n'émettent que des traces, donc Loki restera vide. Il est démarré pour être réutilisé dans les ateliers consacrés aux logs.

Les conteneurs se parlent par leurs noms de service Docker (`tempo`, `loki`, `alloy`, `grafana`) sur le réseau Compose. Les applications Python, qui tournent sur l'hôte, passent par les ports publiés sur `127.0.0.1`.

---

## 3. Préparation de l'environnement

### 3.1 Vérifier les prérequis

Depuis la racine du projet :

```bash
bash scripts/00_verifier_prerequis.sh
```

Le script ne modifie rien. Il signale Python, `ensurepip`, Docker, Compose V2, les ports occupés et les services natifs Grafana, Loki ou Alloy encore actifs.

> Si vous avez réalisé l'atelier 01 sur la même VM, Grafana, Loki et Alloy tournent peut-être en services natifs et occupent les ports 3000, 3100 et 12345. Arrêtez-les pour cet atelier : `sudo systemctl stop grafana-server loki-formation alloy`. Redémarrez-les après avoir arrêté la pile Docker.

### 3.2 Python et le venv

Reprenez les commandes suivantes une par une.

```bash
python3 --version
```

Affiche la version de l'interpréteur système. Sur Ubuntu 24.04, attendez-vous à `Python 3.12.x`. L'atelier fonctionne avec Python 3.10 et plus.

```bash
sudo apt update
```

Met à jour l'index des paquets Ubuntu. Sans cette étape, `apt` peut chercher d'anciennes versions.

```bash
sudo apt install -y python3-venv python3-pip
```

Installe deux paquets. `python3-venv` fournit le module `venv` complet (voir 3.4). `python3-pip` fournit l'installeur de paquets Python utilisable en dehors d'un venv ; c'est surtout utile pour diagnostiquer.

```bash
python3 -m venv .venv
```

Crée un environnement virtuel dans le dossier `.venv` : un interpréteur Python privé et un dossier de paquets propre à ce projet.

```bash
source .venv/bin/activate
```

Active l'environnement dans le shell courant : les commandes `python` et `pip` désignent désormais celles du venv. L'invite affiche `(.venv)`. À refaire dans chaque nouveau terminal.

```bash
python -m pip install --upgrade pip
```

Met à jour `pip` à l'intérieur du venv. `python -m pip` garantit que c'est le `pip` de **cet** interpréteur qui est utilisé.

Vérification :

```bash
which python
python -c "import sys; print(sys.prefix != sys.base_prefix)"
```

Résultat attendu : un chemin se terminant par `atelier03-opentelemetry/.venv/bin/python` et `True`. **Interpréter** : `True` prouve que Python tourne dans un venv ; avec `False`, les paquets s'installeraient dans le mauvais endroit.

### 3.3 Python système et Python du venv

| | Python système | Python du venv |
|---|---|---|
| Emplacement | `/usr/bin/python3` | `.venv/bin/python` |
| Paquets | Gérés par `apt`, partagés avec les outils du système | Propres au projet, gérés par `pip` |
| Modifier avec `pip install` | Refusé sur Ubuntu 24.04 (PEP 668) | Libre |
| Suppression | Risque de casser le système | `rm -rf .venv` suffit |

Le venv isole les dépendances d'un projet : deux projets peuvent utiliser des versions différentes d'OpenTelemetry sans conflit, et vous ne pouvez pas abîmer les outils Python d'Ubuntu.

### 3.4 Le rôle de `python3-venv` et le problème `ensurepip`

Sur Debian et Ubuntu, le module `venv` est séparé du paquet `python3`. Pour créer un venv avec `pip` dedans, Python utilise `ensurepip`, qui est livré par `python3-venv`. Sans ce paquet, la création échoue :

```text
The virtual environment was not created successfully because ensurepip is not
available.  On Debian/Ubuntu systems, you need to install the python3-venv
package using the following command.

    apt install python3.12-venv
```

Correction : `sudo apt install -y python3-venv`, puis supprimer le dossier partiellement créé (`rm -rf .venv`) et relancer `python3 -m venv .venv`. Un dossier `.venv` incomplet, sans `bin/activate` ni `bin/pip`, est la trace d'un échec antérieur.

### 3.5 PEP 668 : pourquoi `pip install` est refusé sur Ubuntu 24.04

La PEP 668 permet à une distribution de déclarer son Python « géré de l'extérieur » : les paquets du système appartiennent à `apt`, et `pip` ne doit pas les écraser. Ubuntu 24.04 pose pour cela le fichier `/usr/lib/python3.12/EXTERNALLY-MANAGED`. Un `pip install` hors venv produit :

```text
error: externally-managed-environment

× This environment is externally managed
╰─> To install Python packages system-wide, try apt install
    python3-xyz, where xyz is the package you are trying to install.
    ...
```

La bonne réponse est de créer un venv, pas de contourner avec `--break-system-packages` : cette option réintroduit le risque de casser des outils du système.

### 3.6 Erreurs classiques à la création du venv

| Symptôme | Cause | Correction |
|---|---|---|
| `ensurepip is not available` | `python3-venv` absent | `sudo apt install -y python3-venv` |
| `source: .venv/bin/activate: No such file or directory` | Le venv n'a pas été créé, ou créé dans un autre dossier | `pwd`, `ls -a`, recréer le venv à la racine du projet |
| `command not found: python` après activation | Venv cassé ou non activé | Réactiver, ou recréer le venv |
| `error: externally-managed-environment` | `pip` appelé hors venv | `source .venv/bin/activate` puis relancer |
| `pip` met du temps ou échoue | Réseau ou proxy | Tester `curl -I https://pypi.org`, configurer le proxy de la VM |

### 3.7 Installer Docker Engine et Docker Compose V2

Si `docker --version` et `docker compose version` répondent déjà, passez à la suite. Sinon, installation depuis le dépôt officiel Docker :

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
docker --version
docker compose version
```

Compose V2 est un plugin de la commande `docker` : on écrit `docker compose` (avec un espace), pas `docker-compose`.

Pour utiliser Docker sans `sudo` :

```bash
sudo usermod -aG docker "$USER"
```

Puis fermer et rouvrir la session. Appartenir au groupe `docker` équivaut à des droits administrateur sur la machine : réservez cette configuration à une VM de laboratoire. Test :

```bash
docker run --rm hello-world
```

---

## 4. Installation des bibliothèques OpenTelemetry

### 4.1 Les commandes des diapositives

Avec le venv actif, exécutez les cinq commandes du formateur.

```bash
python -m pip install opentelemetry-api
python -m pip install opentelemetry-sdk
python -m pip install opentelemetry-exporter-otlp-proto-grpc
python -m pip install opentelemetry-instrumentation-flask
python -m pip install Flask
```

Pour une installation reproductible, le projet fournit `requirements.txt` :

```bash
python -m pip install -r requirements.txt
```

`requirements.txt` contient les mêmes cinq paquets. En les installant dans **une seule** commande, `pip` résout un jeu de versions cohérent en une fois. Avec cinq commandes successives, la dernière peut modifier ce que les précédentes avaient installé ; c'est pourquoi la vérification du 4.3 est obligatoire.

Une fois l'installation validée, vous pouvez figer les versions exactes du jour :

```bash
bash scripts/geler_versions.sh
```

Le fichier `requirements.lock.txt` ainsi produit permet de reconstruire le même environnement plus tard avec `python -m pip install -r requirements.lock.txt`.

### 4.2 Le rôle de chaque bibliothèque

| Paquet | Rôle | Dépend notamment de |
|---|---|---|
| `opentelemetry-api` | Interfaces stables : `trace.get_tracer`, `Span`, `Status`. Utilisable seul, mais sans effet (implémentation vide) | `importlib-metadata`, `typing-extensions` |
| `opentelemetry-sdk` | Implémentation : `TracerProvider`, `Resource`, `BatchSpanProcessor`, `ConsoleSpanExporter` | `opentelemetry-api`, `opentelemetry-semantic-conventions` |
| `opentelemetry-exporter-otlp-proto-grpc` | Envoie les spans en OTLP/gRPC (`OTLPSpanExporter`) | `grpcio`, `protobuf`, `opentelemetry-proto`, SDK |
| `opentelemetry-instrumentation-flask` | Crée automatiquement un span par requête Flask (`FlaskInstrumentor`) | `opentelemetry-instrumentation`, `opentelemetry-instrumentation-wsgi`, `opentelemetry-semantic-conventions` |
| `Flask` | Framework web de l'application REST | `Werkzeug`, `Jinja2`, `click`, `itsdangerous` |

La liste exacte des dépendances indirectes dépend des versions résolues par `pip` ; elle s'affiche avec `python -m pip show <paquet>`.

### 4.3 Vérifier l'installation

```bash
pip list
```

Pour ne garder que les lignes utiles :

```bash
pip list | grep -Ei 'opentelemetry|flask'
```

Vous devez retrouver au minimum `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp-proto-grpc`, `opentelemetry-instrumentation-flask` et `Flask`. Le projet fournit un contrôle plus complet :

```bash
python scripts/02_verifier_installation.py
```

Il contrôle que le venv est actif, que les cinq paquets sont présents, que `opentelemetry-api` et `opentelemetry-sdk` ont **la même version**, que les imports du projet fonctionnent et que `pip check` ne signale aucune dépendance brisée.

**Interpréter** : la règle de cohérence est que `api` et `sdk` partagent la même version (par exemple `1.x.y`), tandis que les paquets d'instrumentation portent une version `0.zzb0` qui leur correspond. Vous n'avez pas à les assortir à la main : `pip` le fait en installant dans une seule commande, et `pip check` le contrôle.

### 4.4 Problèmes possibles

| Problème | Symptôme | Diagnostic | Correction |
|---|---|---|---|
| Faute de frappe dans un nom de paquet | `ERROR: No matching distribution found for opentelemetry-sdkk` | Relire la commande ; `pip index versions opentelemetry-sdk` | Corriger l'orthographe |
| Mauvais environnement Python | `ModuleNotFoundError` alors que `pip install` a réussi | `which python`, `which pip`, `pip -V` | Activer le venv ; utiliser `python -m pip` |
| Incompatibilité de versions | `pip check` signale `requires ... but you have ...` | `python -m pip check` | Réinstaller en une commande : `python -m pip install -r requirements.txt` |
| Réseau ou téléchargement | `Connection timed out`, `Could not fetch URL` | `curl -I https://pypi.org/simple/` | Réseau, proxy (`--proxy`), nouvelle tentative |
| Compilation d'une dépendance | Erreur de compilation de `grpcio` | Message d'erreur de `pip` | `python -m pip install --upgrade pip` puis réessayer ; des roues précompilées existent pour Python 3.12 |

---

## 5. Le module central `telemetry.py`

### 5.1 Pourquoi un module central ?

Sans module commun, chaque service recopie l'initialisation OpenTelemetry, avec le risque de divergences (noms de service différents, exporteurs mal configurés, double initialisation). Un module central impose une seule façon de faire : un service appelle `setup_tracing("mon-service")` et obtient un tracer prêt à l'emploi. Il sera réutilisé tel quel dans les ateliers suivants.

### 5.2 Le code de référence du formateur

Voici le code fourni par le formateur, conservé sans modification dans `docs/reference/telemetry_formateur.py`.

```python
import os
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor, ConsoleSpanExporter
)

def setup_tracing(service_name, version="1.0.0"):
    resource = Resource.create({
        "service.name": service_name,
        "service.version": version,
        "deployment.environment": "lab"
    })

    provider = TracerProvider(resource=resource)

    if os.getenv("OTEL_EXPORTER", "console") == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter
        )

        exporter = OTLPSpanExporter(
            endpoint="http://127.0.0.1:4317",
            insecure=True
        )
    else:
        exporter = ConsoleSpanExporter()

    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    return trace.get_tracer(service_name)
```

**Explication ligne à ligne**

| Élément | Explication |
|---|---|
| `Resource.create({...})` | Construit l'identité du processus. `Resource.create` fusionne vos attributs avec les attributs du SDK (`telemetry.sdk.name`, `telemetry.sdk.language`, `telemetry.sdk.version`) et avec la variable `OTEL_RESOURCE_ATTRIBUTES` |
| `service.name` | Nom logique du service. C'est **l'attribut le plus important** : Tempo et Grafana regroupent et recherchent les traces par service. Sans lui, le service apparaît comme `unknown_service` |
| `service.version` | Version déployée. Permet de comparer deux versions ou de relier un incident à un déploiement |
| `deployment.environment` | Environnement (`lab`, `dev`, `prod`). Permet de séparer les traces d'environnements différents |
| `TracerProvider(resource=...)` | Crée la fabrique de tracers et lui attache la Resource ; tous ses spans la portent |
| `OTEL_EXPORTER` | Variable propre à l'atelier (pas une variable standard OpenTelemetry) qui choisit l'exporteur |
| `OTLPSpanExporter(endpoint=..., insecure=True)` | Envoie en OTLP/gRPC. `insecure=True` désactive TLS : acceptable sur `127.0.0.1` en laboratoire |
| `ConsoleSpanExporter()` | Imprime chaque span en JSON sur la sortie standard |
| `BatchSpanProcessor(exporter)` | Met les spans terminés dans une file et les exporte par lots dans un thread d'arrière-plan, sans bloquer l'application. Par défaut, un lot part au plus toutes les 5 secondes ou quand la file est pleine |
| `provider.add_span_processor(...)` | Branche la chaîne processeur-exporteur sur le provider |
| `trace.set_tracer_provider(provider)` | Installe ce provider comme provider **global** du processus. Il ne peut être défini qu'une fois ; un second appel est ignoré avec un avertissement |
| `trace.get_tracer(service_name)` | Retourne un tracer lié au provider global. Le nom du tracer identifie la portée d'instrumentation (le module ou la bibliothèque qui crée les spans) |

### 5.3 Les limites de la version de référence

La version de référence convient pour un premier essai, mais elle présente des faiblesses en pratique :

1. Un second appel crée un second provider ; OpenTelemetry le refuse avec un avertissement et le premier reste actif, mais un second `BatchSpanProcessor` a déjà été créé, avec son thread.
2. Toute valeur de `OTEL_EXPORTER` autre que `otlp` (par exemple une faute de frappe `otpl`) bascule **silencieusement** sur la console : vous croyez envoyer à Alloy, il n'en est rien.
3. L'endpoint est codé en dur à `127.0.0.1:4317`.
4. Aucune fonction ne permet de forcer l'export ni d'arrêter le SDK : un programme court peut se terminer avant l'envoi du dernier lot.

### 5.4 La version améliorée

Le fichier `app/telemetry.py` conserve la même signature, `setup_tracing(service_name, version="1.0.0")`, et la même valeur de retour (un `Tracer`).

```python
"""Module central d'initialisation OpenTelemetry (traces) de l'atelier 03.

Ce module est la version amelioree du code de reference du formateur
(voir docs/reference/telemetry_formateur.py). Il reste compatible avec lui :
``setup_tracing(service_name, version="1.0.0")`` retourne un Tracer.

Variables d'environnement lues :
- OTEL_EXPORTER : ``console`` (defaut) ou ``otlp``. Toute autre valeur est refusee.
- OTEL_EXPORTER_OTLP_ENDPOINT : endpoint OTLP/gRPC (defaut http://127.0.0.1:4317).
- DEPLOYMENT_ENVIRONMENT : valeur de deployment.environment (defaut ``lab``).
"""
from __future__ import annotations

import atexit
import logging
import os
import threading
from urllib.parse import urlparse

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

LOGGER = logging.getLogger(__name__)

EXPORTEURS_VALIDES = ("console", "otlp")
ENDPOINT_OTLP_PAR_DEFAUT = "http://127.0.0.1:4317"

_verrou = threading.RLock()
_provider = None
_nom_service = None
_arrete = False
_atexit_enregistre = False


class ConfigurationTelemetrieError(ValueError):
    """Configuration OpenTelemetry invalide (variable d'environnement ou argument)."""


def _lire_exporteur():
    """Lit OTEL_EXPORTER et refuse explicitement une valeur inconnue."""
    brut = os.environ.get("OTEL_EXPORTER")
    if brut is None:
        return "console"
    valeur = brut.strip().lower()
    if valeur not in EXPORTEURS_VALIDES:
        raise ConfigurationTelemetrieError(
            "OTEL_EXPORTER=%r est invalide. Valeurs acceptees : %s."
            % (brut, ", ".join(EXPORTEURS_VALIDES))
        )
    return valeur


def _lire_endpoint():
    """Lit l'endpoint OTLP et indique si la connexion est non chiffree."""
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", ENDPOINT_OTLP_PAR_DEFAUT).strip()
    analyse = urlparse(endpoint)
    if analyse.scheme not in ("http", "https") or not analyse.hostname:
        raise ConfigurationTelemetrieError(
            "OTEL_EXPORTER_OTLP_ENDPOINT=%r est invalide. Exemple : %s"
            % (endpoint, ENDPOINT_OTLP_PAR_DEFAUT)
        )
    return endpoint, analyse.scheme == "http"


def _creer_exporteur(exporteur):
    """Retourne (exporteur de spans, description lisible)."""
    if exporteur == "otlp":
        try:
            from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        except ImportError as erreur:
            raise ConfigurationTelemetrieError(
                "Exporteur OTLP/gRPC indisponible : installer opentelemetry-exporter-otlp-proto-grpc "
                "dans le venv actif (%s)." % erreur
            ) from erreur
        endpoint, non_chiffre = _lire_endpoint()
        return OTLPSpanExporter(endpoint=endpoint, insecure=non_chiffre), "otlp/grpc -> " + endpoint
    return ConsoleSpanExporter(), "console"


def setup_tracing(service_name, version="1.0.0", environment=None):
    """Initialise une seule fois le TracerProvider et retourne un Tracer.

    Un second appel ne cree pas de nouveau provider : il retourne un tracer du
    provider deja installe, ce qui evite le message "Overriding of current
    TracerProvider is not allowed" et les doubles exports.
    """
    global _provider, _nom_service, _arrete, _atexit_enregistre
    if not isinstance(service_name, str) or not service_name.strip():
        raise ConfigurationTelemetrieError("service_name doit etre une chaine non vide")
    service_name = service_name.strip()

    with _verrou:
        if _provider is not None:
            if service_name != _nom_service:
                LOGGER.warning(
                    "TracerProvider deja initialise pour %r ; le Resource n'est pas modifie pour %r",
                    _nom_service, service_name,
                )
            return trace.get_tracer(service_name, version)

        exporteur_choisi = _lire_exporteur()
        exporteur, description = _creer_exporteur(exporteur_choisi)
        environnement = (environment or os.environ.get("DEPLOYMENT_ENVIRONMENT") or "lab").strip()

        resource = Resource.create({
            "service.name": service_name,
            "service.version": version,
            "deployment.environment": environnement,
            "deployment.environment.name": environnement,
        })
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(exporteur))
        trace.set_tracer_provider(provider)
        if trace.get_tracer_provider() is not provider:
            LOGGER.warning("Un autre TracerProvider etait deja installe ; verifier l'ordre d'initialisation")

        _provider = provider
        _nom_service = service_name
        _arrete = False
        if not _atexit_enregistre:
            atexit.register(shutdown)
            _atexit_enregistre = True
        LOGGER.info("OpenTelemetry initialise : service=%s exporteur=%s", service_name, description)
        return trace.get_tracer(service_name, version)


def get_tracer(nom):
    """Retourne un tracer nomme pour un module (apres setup_tracing)."""
    return trace.get_tracer(nom)


def est_initialise():
    """Indique si le TracerProvider de l'atelier est actif."""
    with _verrou:
        return _provider is not None and not _arrete


def flush(timeout_millis=5000):
    """Force l'export des spans en attente. Retourne True si l'export a abouti a temps."""
    with _verrou:
        provider = _provider if not _arrete else None
    if provider is None:
        return False
    return bool(provider.force_flush(timeout_millis))


def shutdown():
    """Arrete proprement le SDK : exporte les spans restants puis libere l'exporteur.

    Idempotent : peut etre appele plusieurs fois, et l'est automatiquement a la
    fin du processus par atexit.
    """
    global _arrete
    with _verrou:
        if _provider is None or _arrete:
            return
        _arrete = True
        provider = _provider
    provider.shutdown()
```

### 5.5 Différences entre la version initiale et la version améliorée

| Besoin | Version de référence | Version améliorée |
|---|---|---|
| Éviter une double initialisation | Aucune protection | Variable globale `_provider` protégée par un verrou : un second appel retourne un tracer du provider déjà installé et n'ajoute pas de processeur. Un avertissement est émis si le nom de service diffère |
| Endpoint configurable | Codé en dur | Lu dans `OTEL_EXPORTER_OTLP_ENDPOINT` (variable standard OpenTelemetry), avec la même valeur par défaut `http://127.0.0.1:4317`. Le schéma `http` ou `https` détermine `insecure` |
| Valeurs incorrectes de `OTEL_EXPORTER` | Repli silencieux sur la console | `ConfigurationTelemetrieError` avec la liste des valeurs acceptées (`console`, `otlp`), insensible à la casse et aux espaces |
| Export forcé | Absent | `flush(timeout_millis=5000)` appelle `provider.force_flush` et retourne un booléen |
| Arrêt propre | Absent | `shutdown()` exporte les spans restants puis libère l'exporteur ; idempotent |
| Fin du programme | Rien | `atexit.register(shutdown)` : l'arrêt est automatique même si le programme oublie de le faire |
| Réutilisation | Fonction unique | Fonctions `get_tracer`, `est_initialise`, erreurs typées, import paresseux de l'exporteur OTLP |
| Resource | 3 attributs | Mêmes attributs, plus `deployment.environment.name` (nom actuel dans les conventions sémantiques), valeur configurable par `DEPLOYMENT_ENVIRONMENT` |

Deux points méritent une explication :

- **Import paresseux.** `OTLPSpanExporter` n'est importé que si l'exporteur `otlp` est choisi, comme dans le code de référence : le mode console fonctionne même si le paquet gRPC n'est pas installé.
- **Un provider ne se réinitialise pas.** OpenTelemetry n'autorise qu'un seul provider global par processus. Après `shutdown()`, le provider ne peut plus exporter. Les tests de ce projet n'exercent donc qu'un cycle de vie par processus.

### 5.6 Vérifier le module

```bash
python -m unittest discover -s tests -v
```

Les tests contrôlent le refus d'une valeur `OTEL_EXPORTER` inconnue, l'endpoint par défaut et invalide, l'initialisation unique, `flush` et `shutdown`. Résultat attendu : `OK` en fin de sortie.

---

## 6. Premier programme instrumenté : traitement de commande

### 6.1 Objectif

Un programme autonome simule le traitement d'une commande client en quatre étapes. Il crée un span parent `commande_traitement` et quatre spans enfants, avec des attributs métier et des pauses simulées pour rendre les durées observables.

| Span | Rôle | Durée simulée |
|---|---|---|
| `commande_traitement` | Parent : l'ensemble du traitement | somme des enfants |
| `reception_commande` | Enregistre la commande reçue | 20 à 60 ms |
| `verifier_stock` | Contrôle la disponibilité du produit | 40 à 120 ms |
| `calculer_total` | Calcule le montant TTC | 15 à 50 ms |
| `valider_commande` | Valide la commande | 30 à 90 ms |

Attributs métier : `commande.id`, `commande.type`, `commande.montant`, `commande.devise`, `produit.reference`, `commande.statut`.

### 6.2 Le code

```python
"""Programme autonome : traitement d'une commande client avec spans manuels.

Lancement (depuis la racine du projet, venv actif) :
    export OTEL_EXPORTER=console
    python -m app.demo
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import time

from opentelemetry.trace import SpanKind

from app import telemetry

SERVICE_NAME = "atelier03-demo"
SERVICE_VERSION = "1.0.0"
DEVISE = "EUR"
TVA = 0.20
SUPPLEMENT_EXPRESS = 15.0

CATALOGUE = {
    "REF-CLAVIER-01": {"stock": 40, "prix": 89.9},
    "REF-ECRAN-24": {"stock": 12, "prix": 160.0},
    "REF-SOURIS-02": {"stock": 3, "prix": 16.5},
}


class ErreurTraitement(Exception):
    """Erreur metier du traitement de commande (stock, validation)."""


def pause(minimum_ms, maximum_ms):
    """Simule un traitement : la duree devient visible dans les spans."""
    time.sleep(random.uniform(minimum_ms, maximum_ms) / 1000.0)


def reception_commande(tracer, commande):
    with tracer.start_as_current_span("reception_commande") as span:
        span.set_attribute("commande.id", commande["id"])
        span.set_attribute("commande.type", commande["type"])
        span.set_attribute("commande.statut", "recue")
        pause(20, 60)
        span.add_event("commande.recue", {"commande.quantite": commande["quantite"]})


def verifier_stock(tracer, commande):
    with tracer.start_as_current_span("verifier_stock") as span:
        span.set_attribute("produit.reference", commande["produit"])
        span.set_attribute("commande.quantite", commande["quantite"])
        pause(40, 120)
        produit = CATALOGUE.get(commande["produit"])
        if produit is None:
            raise ErreurTraitement("Produit inconnu : " + commande["produit"])
        span.set_attribute("produit.stock_disponible", produit["stock"])
        if commande["quantite"] > produit["stock"]:
            span.set_attribute("commande.statut", "stock_insuffisant")
            raise ErreurTraitement(
                "Stock insuffisant pour %s : %d demande(s), %d disponible(s)"
                % (commande["produit"], commande["quantite"], produit["stock"])
            )
        span.set_attribute("commande.statut", "stock_verifie")


def calculer_total(tracer, commande):
    with tracer.start_as_current_span("calculer_total") as span:
        span.set_attribute("commande.devise", DEVISE)
        pause(15, 50)
        produit = CATALOGUE[commande["produit"]]
        total = produit["prix"] * commande["quantite"] * (1 + TVA)
        if commande["type"] == "express":
            total += SUPPLEMENT_EXPRESS
        total = round(total, 2)
        span.set_attribute("commande.montant", total)
        span.set_attribute("commande.statut", "calculee")
        return total


def valider_commande(tracer, commande, montant):
    with tracer.start_as_current_span("valider_commande") as span:
        span.set_attribute("commande.id", commande["id"])
        span.set_attribute("commande.montant", montant)
        pause(30, 90)
        span.set_attribute("commande.statut", "validee")


def traiter_commande(tracer, commande):
    """Span parent commande_traitement et quatre spans enfants."""
    with tracer.start_as_current_span("commande_traitement", kind=SpanKind.INTERNAL) as parent:
        parent.set_attribute("commande.id", commande["id"])
        parent.set_attribute("commande.type", commande["type"])
        parent.set_attribute("commande.devise", DEVISE)
        parent.set_attribute("produit.reference", commande["produit"])
        parent.set_attribute("commande.statut", "en_cours")
        trace_id = format(parent.get_span_context().trace_id, "032x")
        try:
            reception_commande(tracer, commande)
            verifier_stock(tracer, commande)
            montant = calculer_total(tracer, commande)
            parent.set_attribute("commande.montant", montant)
            valider_commande(tracer, commande, montant)
        except ErreurTraitement:
            parent.set_attribute("commande.statut", "refusee")
            raise
        parent.set_attribute("commande.statut", "validee")
        return {"commande": commande["id"], "montant": montant, "devise": DEVISE, "statut": "validee", "trace_id": trace_id}


def construire_arguments(argv=None):
    parser = argparse.ArgumentParser(description="Traitement de commande instrumente avec OpenTelemetry")
    parser.add_argument("--id", default="CMD-2026-0001", help="identifiant de commande")
    parser.add_argument("--type", choices=["standard", "express"], default="standard")
    parser.add_argument("--produit", default="REF-ECRAN-24", choices=sorted(CATALOGUE))
    parser.add_argument("--quantite", type=int, default=2)
    parser.add_argument("--graine", type=int, default=None, help="graine aleatoire pour des durees reproductibles")
    parser.add_argument("--echec-stock", action="store_true", help="demande une quantite superieure au stock")
    parser.add_argument("--repetitions", type=int, default=1, help="nombre de commandes traitees")
    parser.add_argument("--sans-arret-propre", action="store_true",
                        help="experience : termine le processus sans flush ni shutdown (os._exit)")
    arguments = parser.parse_args(argv)
    if arguments.quantite < 1 or arguments.repetitions < 1:
        parser.error("--quantite et --repetitions doivent etre superieurs a zero")
    return arguments


def main(argv=None):
    arguments = construire_arguments(argv)
    if arguments.graine is not None:
        random.seed(arguments.graine)
    try:
        tracer = telemetry.setup_tracing(SERVICE_NAME, SERVICE_VERSION)
    except telemetry.ConfigurationTelemetrieError as erreur:
        print("Configuration OpenTelemetry invalide : %s" % erreur, file=sys.stderr)
        return 1
    code_retour = 0
    try:
        for numero in range(arguments.repetitions):
            quantite = CATALOGUE[arguments.produit]["stock"] + 5 if arguments.echec_stock else arguments.quantite
            identifiant = arguments.id if arguments.repetitions == 1 else "%s-%d" % (arguments.id, numero + 1)
            commande = {"id": identifiant, "type": arguments.type, "produit": arguments.produit, "quantite": quantite}
            try:
                resultat = traiter_commande(tracer, commande)
                print("Commande %(commande)s validee : %(montant).2f %(devise)s (trace_id=%(trace_id)s)" % resultat,
                      file=sys.stderr)
            except ErreurTraitement as erreur:
                print("Commande %s refusee : %s" % (identifiant, erreur), file=sys.stderr)
                code_retour = 2
    finally:
        if not arguments.sans_arret_propre:
            # Un programme court se termine avant l'envoi du lot : forcer l'export puis arreter le SDK.
            telemetry.flush()
            telemetry.shutdown()
    if arguments.sans_arret_propre:
        sys.stderr.flush()
        os._exit(code_retour)  # contourne atexit : les spans encore en file sont perdus
    return code_retour


if __name__ == "__main__":
    raise SystemExit(main())
```

### 6.3 Explication du code

- `telemetry.setup_tracing(SERVICE_NAME, SERVICE_VERSION)` initialise la télémétrie et retourne le tracer. Le nom de service `atelier03-demo` est celui qui apparaîtra dans Grafana.
- `tracer.start_as_current_span("commande_traitement")` crée le span parent et le rend courant. Utilisé avec `with`, il se termine à la sortie du bloc et enregistre automatiquement une exception qui le traverserait.
- Les fonctions `reception_commande`, `verifier_stock`, `calculer_total` et `valider_commande` ouvrent chacune un span **pendant que le parent est courant**. Elles ne reçoivent aucun objet « parent » : le contexte est transmis implicitement. C'est la propagation de contexte au sein d'un processus.
- `span.set_attribute(clé, valeur)` ajoute un attribut. Les valeurs doivent être des chaînes, nombres ou booléens.
- `span.add_event("commande.recue", {...})` ajoute un événement daté dans le span.
- `--echec-stock` demande plus de quantité que le stock : `verifier_stock` lève `ErreurTraitement`. L'exception traverse les spans `verifier_stock` et `commande_traitement`, qui passent en `ERROR`.
- Le bloc `finally` appelle `telemetry.flush()` puis `telemetry.shutdown()`. Un programme court se termine avant que `BatchSpanProcessor` n'ait envoyé son lot : sans ces deux appels, les derniers spans seraient perdus.

### 6.4 Lancer le programme en mode console

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console

python -m app.demo
```

`python -m app.demo` exécute le module `demo` du paquet `app`. La commande doit être lancée **depuis la racine du projet** pour que Python trouve le dossier `app/`.

Options utiles :

```bash
python -m app.demo --type express --quantite 3
python -m app.demo --echec-stock
python -m app.demo --graine 42
```

### 6.5 Exemple de sortie console

Le programme affiche sur stderr un résumé (`Commande CMD-2026-0001 validee : 384.00 EUR (trace_id=...)`), et `ConsoleSpanExporter` écrit les spans en JSON sur stdout. Les spans apparaissent dans l'ordre de **fin** : les enfants d'abord, le parent en dernier. Voici deux des cinq spans, abrégés ; les identifiants et durées sont illustratifs.

```json
{
    "name": "verifier_stock",
    "context": {
        "trace_id": "0x7e7c9a2f4b1d4c3e8a5f6b0d9c1e2f34",
        "span_id": "0x3c5a1f09b2d4e687",
        "trace_state": "[]"
    },
    "kind": "SpanKind.INTERNAL",
    "parent_id": "0xa91b44c7d2e0f35a",
    "start_time": "2026-11-28T16:20:01.412093Z",
    "end_time": "2026-11-28T16:20:01.503518Z",
    "status": {
        "status_code": "UNSET"
    },
    "attributes": {
        "produit.reference": "REF-ECRAN-24",
        "commande.quantite": 2,
        "produit.stock_disponible": 12,
        "commande.statut": "stock_verifie"
    },
    "events": [],
    "links": [],
    "resource": {
        "attributes": {
            "telemetry.sdk.language": "python",
            "telemetry.sdk.name": "opentelemetry",
            "telemetry.sdk.version": "1.x.y",
            "service.name": "atelier03-demo",
            "service.version": "1.0.0",
            "deployment.environment": "lab",
            "deployment.environment.name": "lab"
        },
        "schema_url": ""
    }
}
{
    "name": "commande_traitement",
    "context": {
        "trace_id": "0x7e7c9a2f4b1d4c3e8a5f6b0d9c1e2f34",
        "span_id": "0xa91b44c7d2e0f35a",
        "trace_state": "[]"
    },
    "kind": "SpanKind.INTERNAL",
    "parent_id": null,
    "start_time": "2026-11-28T16:20:01.318744Z",
    "end_time": "2026-11-28T16:20:01.781205Z",
    "status": {
        "status_code": "UNSET"
    },
    "attributes": {
        "commande.id": "CMD-2026-0001",
        "commande.type": "standard",
        "commande.devise": "EUR",
        "produit.reference": "REF-ECRAN-24",
        "commande.statut": "validee",
        "commande.montant": 384.0
    },
    "events": [],
    "links": [],
    "resource": { "...": "identique" }
}
```

### 6.6 Interpréter la sortie

| Champ | Lecture |
|---|---|
| `name` | Nom de l'opération, tel qu'écrit dans `start_as_current_span` |
| `trace_id` | Identique pour **les cinq spans** : ils appartiennent à la même trace. Copiez-le, il sert à retrouver la trace dans Tempo |
| `span_id` | Propre à chaque span |
| `parent_id` | Pour `verifier_stock`, c'est le `span_id` de `commande_traitement`. Pour la racine : `null` |
| `kind` | `INTERNAL` : opération interne. Un span de requête HTTP reçue sera `SERVER` |
| `start_time`, `end_time` | Horodatages UTC. La **durée** est leur différence : ici environ 91 ms pour `verifier_stock`, 463 ms pour le traitement entier |
| `status` | `UNSET` : aucun problème signalé. `ERROR` en cas d'exception |
| `attributes` | Vos attributs métier. Remarquez que `commande.statut` du parent vaut `validee` (valeur finale), alors que celui de l'enfant reflète son étape |
| `events` | Liste vide ici ; le span `reception_commande` contient l'événement `commande.recue` |
| `resource` | Identité du processus : identique sur tous les spans |

La durée du parent est supérieure à la somme des enfants : elle inclut aussi le temps passé hors des spans enfants.

Testez le cas d'erreur :

```bash
python -m app.demo --echec-stock
echo "code retour : $?"
```

Le code retour est `2`. Dans la sortie, `verifier_stock` et `commande_traitement` ont `"status_code": "ERROR"` et un événement `exception` contenant le type, le message et la pile d'appels. **Interpréter** : OpenTelemetry a enregistré l'erreur sans que vous écriviez de code spécifique.

---

## 7. Application REST Flask

### 7.1 Le service

L'application simule un petit service métier en mémoire : clients et commandes, sans base de données.

| Méthode | Endpoint | Fonctionnalité |
|---|---|---|
| GET | `/` | Accueil |
| GET | `/health` | Santé du service |
| GET | `/clients` | Liste des clients |
| GET | `/clients/42` | Détail client |
| POST | `/clients` | Création client |
| GET | `/commandes` | Liste des commandes |
| GET | `/commandes/1001` | Détail commande |
| POST | `/commandes` | Création commande |

Données initiales : clients 42 (actif), 15 (actif), 7 (inactif) ; commandes 1001 (client 42, validée) et 1002 (client 15, en attente). Les identifiants créés commencent à 100 pour les clients et 1003 pour les commandes.

Règles : l'email d'un client est unique (409 sinon) ; une commande exige un client existant (404) et actif (409), un montant strictement positif plafonné à 10 000, et une devise parmi EUR, USD, MAD. La TVA est de 20 %.

### 7.2 Séparation en deux modules

- `app/metier.py` contient la logique (validation, recherche, calculs, création) et ses spans manuels. Il ne dépend pas de Flask et se teste seul.
- `app/flask_app.py` contient les routes HTTP, la traduction des erreurs métier en réponses JSON et l'instrumentation automatique.

Cette séparation est ce qui rend la propagation de contexte lisible : la route Flask n'ouvre aucun span métier, c'est le module `metier` qui le fait, dans le contexte déjà créé par l'instrumentation automatique.

### 7.3 Le code métier

```python
"""Logique metier de l'atelier 03 : clients et commandes en memoire.

Ce module ne depend pas de Flask. Les fonctions publiques creent des spans
metier (instrumentation manuelle) ; s'il n'y a pas de span HTTP actif, elles
creent des spans racines, ce qui permet de les tester sans serveur.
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
```

**Points à retenir dans `metier.py`**

- `tracer = trace.get_tracer("atelier03.metier")` est créé à l'import, avant l'initialisation de la télémétrie. C'est valide : OpenTelemetry fournit un tracer « proxy » qui se branche sur le vrai provider dès qu'il est défini.
- `_simuler_traitement` ajoute une pause aléatoire pour que les durées soient visibles. `APP_LATENCE_FACTEUR=0` la supprime (tests), `APP_LATENCE_FACTEUR=3` la triple (exercices sur les lenteurs).
- Les erreurs métier héritent d'`ErreurMetier` et portent un `code` applicatif et un `statut_http` : les routes n'ont pas à les connaître une par une.
- Quand `RessourceIntrouvable` est levée dans `rechercher_commande`, le span se termine en `ERROR` et enregistre l'exception : l'erreur est visible dans la trace.
- Les attributs `commande.*`, `client.*` et `app.*` sont des noms métier, avec un préfixe stable. Les attributs HTTP standards sont produits par l'instrumentation automatique.

### 7.4 Le code de l'application Flask

```python
"""Application REST Flask instrumentee (automatiquement et manuellement).

Lancement (depuis la racine du projet, venv actif) :
    export OTEL_EXPORTER=console
    python -m app.flask_app
"""
from __future__ import annotations

import os
import signal
import sys
import time

from flask import Flask, jsonify, request
from opentelemetry import trace
from opentelemetry.instrumentation.flask import FlaskInstrumentor
from opentelemetry.trace import Status, StatusCode
from werkzeug.exceptions import HTTPException

from app import metier, telemetry

SERVICE_NAME = "atelier03-flask"
SERVICE_VERSION = "1.0.0"
DEMARRAGE = time.time()


def reponse_erreur(statut, code, message, details=None):
    corps = {"erreur": {"code": code, "message": message, "details": details or {}}}
    return jsonify(corps), statut


def create_app():
    """Fabrique l'application : telemetrie d'abord, puis instrumentation Flask."""
    telemetry.setup_tracing(SERVICE_NAME, SERVICE_VERSION)
    app = Flask(__name__)
    app.json.sort_keys = False
    FlaskInstrumentor().instrument_app(app)

    @app.after_request
    def ajouter_identifiant_de_trace(reponse):
        contexte = trace.get_current_span().get_span_context()
        if contexte.is_valid:
            reponse.headers["X-Trace-Id"] = format(contexte.trace_id, "032x")
        return reponse

    @app.errorhandler(metier.ErreurMetier)
    def gerer_erreur_metier(erreur):
        return reponse_erreur(erreur.statut_http, erreur.code, erreur.message, erreur.details)

    @app.errorhandler(HTTPException)
    def gerer_erreur_http(erreur):
        return reponse_erreur(erreur.code or 500, erreur.name.lower().replace(" ", "_"), erreur.description)

    @app.errorhandler(Exception)
    def gerer_erreur_inattendue(erreur):
        span = trace.get_current_span()
        span.record_exception(erreur)
        span.set_status(Status(StatusCode.ERROR, "erreur inattendue"))
        return reponse_erreur(500, "erreur_interne", "Erreur interne du service")

    def corps_json():
        donnees = request.get_json(silent=True)
        if donnees is None:
            raise metier.ErreurValidation("Corps JSON requis (en-tete Content-Type: application/json)")
        return donnees

    @app.get("/")
    def accueil():
        return jsonify({
            "service": SERVICE_NAME,
            "version": SERVICE_VERSION,
            "endpoints": ["/health", "/clients", "/clients/<id>", "/commandes", "/commandes/<id>"],
        })

    @app.get("/health")
    def sante():
        return jsonify({"status": "ok", "service": SERVICE_NAME, "version": SERVICE_VERSION,
                        "uptime_s": round(time.time() - DEMARRAGE, 1)})

    @app.get("/clients")
    def liste_clients():
        clients = metier.lister_clients()
        return jsonify({"data": clients, "meta": {"total": len(clients)}})

    @app.get("/clients/<int:client_id>")
    def detail_client(client_id):
        # Enrichissement du span HTTP cree automatiquement par FlaskInstrumentor.
        trace.get_current_span().set_attribute("client.id", client_id)
        return jsonify({"data": metier.recuperer_client(client_id)})

    @app.post("/clients")
    def creation_client():
        client = metier.creer_client(corps_json())
        reponse = jsonify({"data": client})
        reponse.status_code = 201
        reponse.headers["Location"] = "/clients/%d" % client["id"]
        return reponse

    @app.get("/commandes")
    def liste_commandes():
        commandes = metier.lister_commandes()
        return jsonify({"data": commandes, "meta": {"total": len(commandes)}})

    @app.get("/commandes/<int:commande_id>")
    def detail_commande(commande_id):
        return jsonify({"data": metier.recuperer_commande(commande_id)})

    @app.post("/commandes")
    def creation_commande():
        commande = metier.creer_commande(corps_json())
        reponse = jsonify({"data": commande})
        reponse.status_code = 201
        reponse.headers["Location"] = "/commandes/%d" % commande["id"]
        return reponse

    return app


def main():
    hote = os.environ.get("HOST", "127.0.0.1")
    try:
        port = int(os.environ.get("PORT", "5000"))
    except ValueError:
        print("PORT doit etre un entier", file=sys.stderr)
        return 1
    try:
        application = create_app()
    except telemetry.ConfigurationTelemetrieError as erreur:
        print("Configuration OpenTelemetry invalide : %s" % erreur, file=sys.stderr)
        return 1
    signal.signal(signal.SIGTERM, lambda numero, cadre: sys.exit(0))
    try:
        application.run(host=hote, port=port, debug=False, use_reloader=False, threaded=True)
    except OSError as erreur:
        print("Impossible de demarrer sur %s:%d : %s" % (hote, port, erreur), file=sys.stderr)
        print("Port occupe ? Voir : ss -ltnp | grep :%d   ou lancer avec PORT=5001" % port, file=sys.stderr)
        return 1
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

### 7.5 Instrumentation automatique et manuelle

**Instrumentation automatique** : `FlaskInstrumentor().instrument_app(app)` enveloppe l'application. Pour chaque requête, elle crée un span `SERVER`, lit l'en-tête `traceparent` éventuel, renseigne les attributs HTTP et ferme le span à la fin de la requête. Aucun code n'est ajouté dans les routes.

**Instrumentation manuelle** : les spans de `metier.py` (`recuperer_commande`, `rechercher_commande`, ...) décrivent ce que fait le traitement métier, ce qu'aucune bibliothèque ne peut deviner.

| | Automatique | Manuelle |
|---|---|---|
| Effort | Une ligne | Du code dans chaque opération à observer |
| Contenu | Requête HTTP : méthode, route, statut, durée | Étapes métier, attributs métier |
| Adaptée à | Vue d'ensemble de tous les endpoints | Comprendre où le temps est passé dans un traitement |
| Risque | Peu d'information métier | Oublis, bruit si l'on crée trop de spans |

Les deux se complètent : l'instrumentation automatique crée la racine, la manuelle détaille l'intérieur.

**Ordre d'initialisation important.** `create_app()` appelle d'abord `setup_tracing`, puis crée l'application et l'instrumente : `instrument_app` utilise le provider global au moment de l'appel. Le serveur est lancé avec `debug=False` et `use_reloader=False` : le rechargeur de Flask relance un second processus qui initialiserait deux fois la télémétrie.

**Attributs HTTP standards.** Selon la version de l'instrumentation, les attributs du span serveur sont les anciens (`http.method`, `http.target`, `http.status_code`) ou les attributs stables des conventions sémantiques (`http.request.method`, `url.path`, `http.response.status_code`, `http.route`). Pour obtenir les noms stables, lancez Flask avec `OTEL_SEMCONV_STABILITY_OPT_IN=http`. Vérifiez dans votre sortie console lequel est utilisé par votre version.

**L'en-tête `X-Trace-Id`.** La fonction `ajouter_identifiant_de_trace` ajoute à chaque réponse l'identifiant de la trace du span courant. C'est un outil pédagogique : il permet de retrouver dans Tempo la trace de la requête que vous venez d'émettre.

### 7.6 Lancer l'application en mode console

Terminal 1 :

```bash
source .venv/bin/activate
export OTEL_EXPORTER=console

python -m app.flask_app
```

Flask affiche un avertissement `This is a development server`. C'est normal : le serveur intégré sert à la formation, pas à la production (on utiliserait un serveur WSGI comme gunicorn).

Terminal 2 :

```bash
curl http://127.0.0.1:5000/

curl http://127.0.0.1:5000/health

curl http://127.0.0.1:5000/clients

curl http://127.0.0.1:5000/clients/42

curl http://127.0.0.1:5000/commandes

curl http://127.0.0.1:5000/commandes/1001
```

Création d'un client :

```bash
curl -X POST http://127.0.0.1:5000/clients \
-H "Content-Type: application/json" \
-d '{"nom":"Ahmed","email":"ahmed@example.com"}'
```

Création d'une commande :

```bash
curl -X POST http://127.0.0.1:5000/commandes \
-H "Content-Type: application/json" \
-d '{"client_id":42,"montant":250.50}'
```

Pour jouer toute la série, y compris les cas d'erreur, avec l'affichage des codes HTTP et de `X-Trace-Id` :

```bash
bash scripts/03_tester_flask.sh
```

### 7.7 Réponses JSON attendues

`GET /health` :

```json
{"status": "ok", "service": "atelier03-flask", "version": "1.0.0", "uptime_s": 12.3}
```

`GET /commandes/1001` :

```json
{
  "data": {
    "id": 1001, "client_id": 42, "montant": 249.9, "devise": "EUR", "statut": "validee",
    "lignes": [
      {"produit": "REF-CLAVIER-01", "quantite": 1, "prix_unitaire": 89.9},
      {"produit": "REF-ECRAN-24", "quantite": 1, "prix_unitaire": 160.0}
    ],
    "modifiable": false,
    "montants": {"ht": 249.9, "tva": 49.98, "ttc": 299.88, "devise": "EUR"}
  }
}
```

`POST /clients` répond `201 Created`, avec l'en-tête `Location: /clients/100` :

```json
{"data": {"id": 100, "nom": "Ahmed", "email": "ahmed@example.com", "actif": true}}
```

`POST /commandes` avec `{"client_id":42,"montant":250.50}` répond `201` :

```json
{"data": {"id": 1003, "client_id": 42, "montant": 250.5, "devise": "EUR", "statut": "en_attente",
          "lignes": [], "montants": {"ht": 250.5, "tva": 50.1, "ttc": 300.6, "devise": "EUR"}}}
```

Cas d'erreur, format commun `{"erreur": {"code", "message", "details"}}` :

| Requête | Statut | Code applicatif |
|---|---|---|
| `GET /clients/9999` | 404 | `ressource_introuvable` |
| `POST /clients` avec `{"nom":"","email":"invalide"}` | 400 | `validation_invalide`, avec le détail des champs en défaut |
| `POST /clients` avec un email déjà utilisé | 409 | `conflit_metier` |
| `POST /commandes` avec `client_id` 7 (inactif) | 409 | `conflit_metier` |
| `GET /inconnu` | 404 | `not_found` |

### 7.8 Les spans générés pour une requête

Pour `GET /commandes/1001`, la console affiche les spans dans l'ordre de fin, donc de bas en haut de l'arbre :

```text
calculer_montant      (enfant de recuperer_commande)
verifier_statut       (enfant de recuperer_commande)
rechercher_commande   (enfant de recuperer_commande)
recuperer_commande    (enfant du span HTTP)
GET /commandes/<int:commande_id>   (SERVER, racine)
```

Arbre reconstitué :

```text
GET /commandes/<int:commande_id>      SERVER      créé automatiquement
 └── recuperer_commande               INTERNAL    créé par metier.py
      ├── rechercher_commande         INTERNAL
      ├── verifier_statut             INTERNAL
      └── calculer_montant            INTERNAL
```

Autres arbres à relever dans la console :

| Requête | Spans métier sous le span HTTP |
|---|---|
| `GET /clients/42` | `recuperer_client` > `rechercher_client` |
| `POST /clients` | `creer_client` > `valider_client`, `verifier_unicite_email`, `enregistrer_client` |
| `POST /commandes` | `creer_commande` > `valider_commande_entree`, `verifier_client_actif` (> `rechercher_client`), `calculer_montant`, `enregistrer_commande` |

**Interpréter** : le span `GET /commandes/<int:commande_id>` est le parent de `recuperer_commande`, bien que `metier.py` ne connaisse pas Flask. Le span serveur est le span **courant** pendant que la route s'exécute ; le tracer de `metier.py` crée donc ses spans comme enfants du span courant. C'est la propagation de contexte.

### 7.9 Manipulation : propagation du contexte entre services

Un autre service transmettrait le contexte dans l'en-tête `traceparent`. Simulez-le avec l'exemple d'identifiants de la spécification W3C :

```bash
curl -H "traceparent: 00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01" \
  http://127.0.0.1:5000/health
```

Dans la console, le span serveur de cette requête porte `"trace_id": "0x0af7651916cd43dd8448eb211c80319c"` et `"parent_id": "0xb7ad6b7169203331"`. **Interpréter** : l'instrumentation Flask a lu l'en-tête et rattaché le span à la trace de l'appelant. C'est ainsi qu'une requête qui traverse plusieurs services reste une seule trace.

### 7.10 Erreurs et statut des spans

Comparez `GET /clients/9999` (404) et une erreur interne. Le span HTTP d'une réponse 404 reste en statut `UNSET` avec les versions récentes de l'instrumentation : une erreur côté client n'est pas une erreur du serveur selon les conventions sémantiques. En revanche, le span `rechercher_client`, où l'exception métier a été levée, est en `ERROR`. Ces deux statuts coexistent dans la même trace ; la lecture dans Grafana (chapitre 10) montre cette différence.

---

## 8. Déployer Alloy, Tempo, Loki et Grafana

### 8.1 Vue d'ensemble

Le fichier `infra/docker-compose.yml` démarre cinq conteneurs, dont un éphémère (`tempo-init`).

```yaml
name: atelier03-otel

services:
  tempo-init:
    image: grafana/tempo:${TEMPO_VERSION:-2.9.0}
    user: root
    entrypoint: ["sh", "-c", "chown -R 10001:10001 /var/tempo"]
    volumes:
      - tempo-data:/var/tempo
    restart: "no"

  tempo:
    image: grafana/tempo:${TEMPO_VERSION:-2.9.0}
    command: ["-config.file=/etc/tempo/tempo.yaml"]
    volumes:
      - ./tempo/tempo.yaml:/etc/tempo/tempo.yaml:ro
      - tempo-data:/var/tempo
    ports:
      - "127.0.0.1:3200:3200"
    depends_on:
      tempo-init:
        condition: service_completed_successfully
    restart: unless-stopped

  loki:
    image: grafana/loki:${LOKI_VERSION:-3.5.0}
    command: ["-config.file=/etc/loki/loki-config.yaml"]
    volumes:
      - ./loki/loki-config.yaml:/etc/loki/loki-config.yaml:ro
      - loki-data:/loki
    ports:
      - "127.0.0.1:3100:3100"
    restart: unless-stopped

  alloy:
    image: grafana/alloy:${ALLOY_VERSION:-v1.9.0}
    command:
      - run
      - --server.http.listen-addr=0.0.0.0:12345
      - --storage.path=/var/lib/alloy/data
      - /etc/alloy/config.alloy
    volumes:
      - ./alloy/config.alloy:/etc/alloy/config.alloy:ro
      - alloy-data:/var/lib/alloy/data
    ports:
      - "127.0.0.1:12345:12345"
      - "127.0.0.1:4317:4317"
      - "127.0.0.1:4318:4318"
    depends_on:
      - tempo
      - loki
    restart: unless-stopped

  grafana:
    image: grafana/grafana:${GRAFANA_VERSION:-12.0.0}
    environment:
      GF_SECURITY_ADMIN_USER: admin
      GF_SECURITY_ADMIN_PASSWORD: admin
      GF_USERS_ALLOW_SIGN_UP: "false"
      GF_AUTH_ANONYMOUS_ENABLED: "false"
    volumes:
      - grafana-data:/var/lib/grafana
      - ./grafana/provisioning:/etc/grafana/provisioning:ro
    ports:
      - "127.0.0.1:3000:3000"
    depends_on:
      - tempo
      - loki
    restart: unless-stopped

volumes:
  tempo-data:
  loki-data:
  alloy-data:
  grafana-data:
```

| Service | Image | Rôle | Ports publiés sur l'hôte |
|---|---|---|---|
| `tempo-init` | `grafana/tempo` | Donne au dossier de données de Tempo les droits de l'utilisateur 10001 puis se termine | — |
| `tempo` | `grafana/tempo` | Stockage et recherche des traces | `127.0.0.1:3200` |
| `loki` | `grafana/loki` | Stockage de logs, préparé pour les ateliers suivants | `127.0.0.1:3100` |
| `alloy` | `grafana/alloy` | Collecteur OTLP | `127.0.0.1:12345` (UI), `4317` (gRPC), `4318` (HTTP) |
| `grafana` | `grafana/grafana` | Interface | `127.0.0.1:3000` |

Points de conception :

- Tous les ports sont liés à `127.0.0.1` : la pile n'est pas accessible depuis le réseau. Pour une VM distante, utilisez un tunnel SSH (`ssh -N -L 3000:127.0.0.1:3000 -L 12345:127.0.0.1:12345 utilisateur@VM`).
- Les ports 4317 et 4318 de Tempo ne sont **pas** publiés : seul Alloy les atteint, par le réseau Docker (`tempo:4317`). Aucun conflit avec Alloy sur l'hôte.
- Quatre volumes nommés (`tempo-data`, `loki-data`, `alloy-data`, `grafana-data`) rendent le stockage persistant : les traces survivent à `docker compose down`.
- Les versions des images sont dans `infra/.env`. Les valeurs fournies sont des versions choisies pour leur stabilité ; leur existence dans le registre n'a pas pu être vérifiée lors de la rédaction. Si `docker compose pull` signale une image introuvable, remplacez la valeur par une version publiée plus récente de la même famille (Alloy, Tempo, Loki, Grafana).

### 8.2 Configuration d'Alloy

La syntaxe de configuration d'Alloy s'appelait « River » à l'époque de Grafana Agent Flow ; la documentation actuelle l'appelle simplement la syntaxe de configuration d'Alloy. Elle décrit des **composants** (`type "étiquette" { ... }`) reliés entre eux par leurs sorties.

```alloy
// Grafana Alloy - atelier 03
// Chemin des donnees : application Python -> otelcol.receiver.otlp -> batch -> Tempo (traces) / Loki (logs).

logging {
  level  = "info"
  format = "logfmt"
}

// 1. Reception OTLP : gRPC sur 4317 et HTTP sur 4318.
otelcol.receiver.otlp "default" {
  grpc {
    endpoint = "0.0.0.0:4317"
  }

  http {
    endpoint = "0.0.0.0:4318"
  }

  output {
    traces = [otelcol.processor.batch.default.input]
    logs   = [otelcol.processor.batch.default.input]
  }
}

// 2. Regroupement des donnees avant l'envoi.
otelcol.processor.batch "default" {
  output {
    traces = [otelcol.exporter.otlp.tempo.input]
    logs   = [otelcol.exporter.otlphttp.loki.input]
  }
}

// 3a. Les traces vont a Tempo, en OTLP/gRPC, sur le reseau Docker.
otelcol.exporter.otlp "tempo" {
  client {
    endpoint = "tempo:4317"

    tls {
      insecure = true
    }
  }
}

// 3b. Les logs OTLP vont a l'endpoint natif de Loki (prepare pour les ateliers suivants).
otelcol.exporter.otlphttp "loki" {
  client {
    endpoint = "http://loki:3100/otlp"
  }
}
```

**Les composants**

| Composant | Rôle |
|---|---|
| `otelcol.receiver.otlp "default"` | Écoute les données OTLP. Un bloc `grpc` ouvre le port 4317, un bloc `http` ouvre le port 4318. `0.0.0.0` signifie « toutes les interfaces du conteneur » (indispensable pour que Docker puisse publier le port) ; l'exposition réelle est limitée à `127.0.0.1` par le `ports:` de Compose |
| `output { traces = [...] }` | Désigne vers quelles **entrées** (`.input`) de quels composants envoyer chaque signal. Un récepteur peut router `traces`, `logs` et `metrics` séparément |
| `otelcol.processor.batch "default"` | Regroupe les données avant l'envoi. Il réduit le nombre de requêtes sortantes |
| `otelcol.exporter.otlp "tempo"` | Exporteur OTLP/**gRPC**. `client` configure la connexion ; `endpoint = "tempo:4317"` utilise le nom DNS du service Docker |
| `tls { insecure = true }` | Désactive TLS pour cette connexion. Acceptable sur le réseau interne d'un laboratoire ; en production, utilisez TLS |
| `otelcol.exporter.otlphttp "loki"` | Exporteur OTLP/**HTTP**, utilisé pour le signal `logs` vers l'endpoint OTLP natif de Loki (`/otlp`). Aucune trace n'y est envoyée |

Le chemin des traces est donc : récepteur OTLP, puis batch, puis exporteur vers Tempo. Le chemin `logs` est séparé : il reste inactif tant qu'aucune application n'envoie de logs OTLP.

Les composants `otelcol.*` forment une famille d'Alloy qui reprend les composants du collecteur OpenTelemetry. Ils ne se branchent pas directement sur les composants `loki.*` ou `prometheus.*` d'Alloy.

### 8.3 Configuration de Tempo

```yaml
# Tempo en mode monolithique, stockage local : laboratoire uniquement.
stream_over_http_enabled: true

server:
  http_listen_port: 3200
  log_level: info

distributor:
  receivers:
    otlp:
      protocols:
        grpc:
          endpoint: 0.0.0.0:4317
        http:
          endpoint: 0.0.0.0:4318

ingester:
  max_block_duration: 5m

compactor:
  compaction:
    block_retention: 24h

storage:
  trace:
    backend: local
    wal:
      path: /var/tempo/wal
    local:
      path: /var/tempo/blocks

usage_report:
  reporting_enabled: false
```

- `distributor.receivers.otlp` : Tempo écoute lui aussi l'OTLP (4317 et 4318 **dans le conteneur**), ce qui permet à Alloy de lui envoyer les traces.
- `storage.trace.backend: local` : stockage sur disque dans `/var/tempo`. Ce mode est réservé aux tests et au laboratoire ; en production on utilise un stockage objet.
- `stream_over_http_enabled: true` permet à Grafana de recevoir les résultats de recherche au fil de l'eau.
- `block_retention: 24h` : les traces sont supprimées après 24 heures.

### 8.4 Configuration de Loki

```yaml
# Loki local pour les ateliers consacres aux logs. Aucun span n'y est envoye.
auth_enabled: false

server:
  http_listen_port: 3100
  grpc_listen_port: 9096

common:
  instance_addr: 127.0.0.1
  path_prefix: /loki
  storage:
    filesystem:
      chunks_directory: /loki/chunks
      rules_directory: /loki/rules
  replication_factor: 1
  ring:
    kvstore:
      store: inmemory

schema_config:
  configs:
    - from: 2024-01-01
      store: tsdb
      object_store: filesystem
      schema: v13
      index:
        prefix: index_
        period: 24h

limits_config:
  allow_structured_metadata: true

analytics:
  reporting_enabled: false
```

Cette configuration est celle d'un Loki mono-instance. `schema: v13` avec `tsdb` et `allow_structured_metadata: true` sont requis pour recevoir plus tard des logs OpenTelemetry. Loki est démarré pour le prochain atelier ; il ne participe pas au chemin des traces.

### 8.5 Provisionnement des datasources Grafana

```yaml
apiVersion: 1

datasources:
  - name: Tempo-Formation
    uid: tempo
    type: tempo
    access: proxy
    url: http://tempo:3200
    isDefault: true
    editable: false
    jsonData:
      nodeGraph:
        enabled: true
      tracesToLogsV2:
        datasourceUid: loki
        spanStartTimeShift: "-5m"
        spanEndTimeShift: "5m"
        filterByTraceID: false
        filterBySpanID: false
        tags:
          - key: service.name
            value: service_name

  - name: Loki-Formation
    uid: loki
    type: loki
    access: proxy
    url: http://loki:3100
    editable: false
```

Grafana lit ce fichier au démarrage et crée les deux sources sans manipulation dans l'interface. Les URL utilisent les noms de service Docker (`http://tempo:3200`, `http://loki:3100`), car la requête part du conteneur Grafana. Le lien `tracesToLogsV2` permettra, quand des logs existeront dans Loki, de passer d'un span aux logs correspondants : c'est la complémentarité traces-logs du chapitre 11.

### 8.6 Démarrer la pile

```bash
cd infra
docker compose up -d
```

`up -d` crée le réseau, les volumes et les conteneurs, puis rend la main (`-d` pour *detached*). Le premier lancement télécharge les images : prévoyez quelques minutes.

```bash
docker compose ps
```

Résultat attendu : `tempo`, `loki`, `alloy` et `grafana` à l'état `running` (ou `Up`). `tempo-init` n'apparaît pas dans la liste car il s'est terminé avec succès : `docker compose ps -a` le montre à l'état `exited (0)`.

```bash
docker compose logs -f alloy
```

Suit les journaux d'Alloy en continu (Ctrl+C pour quitter l'affichage sans arrêter le conteneur). Cherchez des lignes `level=info` indiquant le démarrage du serveur et des composants. Une ligne `level=error` signale un problème de configuration (voir chapitre 12).

```bash
docker compose logs -f tempo
```

Suit les journaux de Tempo. Cherchez la ligne indiquant que Tempo est prêt et les récepteurs OTLP démarrés.

Contrôle global depuis la racine du projet :

```bash
cd ..
bash scripts/05_verifier_pile.sh
```

Le script interroge Grafana (`/api/health`), Tempo (`/ready`), Loki (`/ready`), l'interface d'Alloy (`/-/ready`) et teste l'ouverture des ports 4317 et 4318. Tempo peut demander une quinzaine de secondes après le démarrage avant de répondre prêt : relancez le script si besoin.

L'interface d'Alloy est accessible à `http://127.0.0.1:12345`. Elle présente le graphe des composants et leur état de santé : les cinq composants de la configuration doivent apparaître en bonne santé.

---

## 9. Transmission des traces en OTLP

### 9.1 Passer en mode OTLP

Les commandes du formateur :

```bash
export OTEL_EXPORTER=otlp

export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
```

La première variable choisit l'exporteur OTLP dans `telemetry.py`. La seconde indique l'endpoint d'Alloy. Les deux commandes sont aussi rassemblées dans un fichier à charger avec `source` :

```bash
source scripts/env_otlp.sh
```

Exécutez ensuite le programme autonome :

```bash
python -m app.demo
```

Et lancez aussi l'application Flask en mode OTLP :

```bash
python -m app.flask_app
```

Dans un second terminal (avec les variables chargées), envoyez du trafic :

```bash
bash scripts/03_tester_flask.sh
```

En mode OTLP, la console ne reçoit plus de spans : ils partent vers Alloy.

### 9.2 Le parcours complet

```text
python -m app.demo
  │ start_as_current_span(...)            1. le code crée des spans
  ▼
Span terminé ──► BatchSpanProcessor        2. mise en file, lot d'au plus 5 s
  ▼
OTLPSpanExporter ── gRPC, 127.0.0.1:4317   3. envoi à l'hôte (port publié par Docker)
  ▼
Conteneur alloy : otelcol.receiver.otlp    4. réception
  ▼
otelcol.processor.batch                    5. regroupement
  ▼
otelcol.exporter.otlp "tempo" ── tempo:4317 6. envoi sur le réseau Docker
  ▼
Conteneur tempo : distributor ► stockage   7. écriture
  ▼
Grafana (datasource Tempo)                 8. lecture
```

### 9.3 Vérifier que les spans ont été reçus

**1. Côté application.** L'absence de message d'erreur sur la sortie du programme est le premier indice. Un exporteur qui ne joint pas Alloy affiche des avertissements du type `Transient error StatusCode.UNAVAILABLE encountered while exporting traces`.

**2. Côté Alloy : compteurs de l'interface.**

```bash
curl -s http://127.0.0.1:12345/metrics | grep -E 'otelcol_.*spans'
```

Cherchez les compteurs de spans acceptés par le récepteur et de spans envoyés par l'exporteur : leurs valeurs doivent augmenter après chaque exécution. Les noms exacts peuvent varier légèrement selon la version d'Alloy.

**3. Côté Tempo : l'API de recherche.**

```bash
python scripts/04_verifier_traces_tempo.py --service atelier03-demo
```

Le script interroge Tempo en TraceQL toutes les 3 secondes pendant 60 secondes au plus. Résultat attendu :

```text
1 trace(s) pour service.name=atelier03-demo
  7e7c9a2f4b1d4c3e8a5f6b0d9c1e2f34  racine=commande_traitement  duree=463 ms
```

Pour une trace précise, par exemple celle de l'en-tête `X-Trace-Id` d'une réponse Flask :

```bash
python scripts/04_verifier_traces_tempo.py --trace-id 7e7c9a2f4b1d4c3e8a5f6b0d9c1e2f34
```

Le script indique le nombre de spans de la trace (5 pour le programme autonome, un nombre plus élevé pour une requête Flask).

### 9.4 Pourquoi forcer l'export et arrêter proprement le SDK

`BatchSpanProcessor` garde les spans en mémoire jusqu'à 5 secondes avant de les envoyer. Un programme qui dure 0,5 seconde, comme `app.demo`, se termine avant : les spans sont perdus s'ils sont encore dans la file.

- `telemetry.flush()` demande au processeur d'exporter immédiatement tout ce qu'il a, en attendant au plus `timeout_millis`.
- `telemetry.shutdown()` fait un export final, arrête le thread d'arrière-plan et ferme la connexion gRPC.
- `atexit` appelle `shutdown()` en dernier recours, mais un processus tué par `kill -9` ne l'exécute pas. C'est pourquoi `flask_app.main()` convertit SIGTERM en sortie normale.

**Expérience : perdre des spans.** Avec la pile Docker démarrée et les variables OTLP chargées, lancez le programme sans arrêt propre :

```bash
python -m app.demo --id CMD-SANS-ARRET --sans-arret-propre
```

L'option termine le processus avec `os._exit`, qui contourne `atexit` : ni `flush()` ni `shutdown()` ne sont exécutés, comme lors d'un `kill -9`. Attendez 15 secondes, puis cherchez la trace :

```bash
python scripts/04_verifier_traces_tempo.py --service atelier03-demo --attente 20
```

Comparez avec un lancement normal (`python -m app.demo --id CMD-PROPRE`). **Interpréter** : le programme dure environ 0,3 seconde, moins que le délai de 5 secondes du `BatchSpanProcessor` ; les spans de la première exécution restent dans la file et sont perdus, ceux de la seconde doivent être dans Tempo. Si vous lancez l'expérience plusieurs fois de suite, comparez les identifiants pour savoir quelle exécution a produit quelle trace.

### 9.5 Revenir au mode console

```bash
source scripts/env_console.sh
```

ou, à la main :

```bash
export OTEL_EXPORTER=console
unset OTEL_EXPORTER_OTLP_ENDPOINT
```

Puis relancez l'application. Pour arrêter la pile Docker : `bash scripts/arreter_pile.sh` ; pour supprimer aussi les données stockées : `bash scripts/arreter_pile.sh --supprimer-donnees`.

---

## 10. Visualiser les traces dans Grafana

### 10.1 Se connecter

Ouvrez `http://localhost:3000` (via le tunnel SSH si la VM est distante). Identifiants initiaux : utilisateur `admin`, mot de passe `admin`. Grafana peut proposer de changer le mot de passe ; en laboratoire, vous pouvez passer cette étape (Skip).

### 10.2 Consulter les sources de données

1. Dans le menu de gauche, cliquer **Connections**, puis **Data sources**.
2. (Les libellés de menus varient légèrement selon la version de Grafana.) Deux sources existent déjà, créées par le provisionnement : `Tempo-Formation` et `Loki-Formation`.
3. Cliquer `Tempo-Formation`. L'URL est `http://tempo:3200`.
4. Descendre et cliquer **Save & test**. Un message vert confirme la connexion. Les champs sont en lecture seule : la source est gérée par fichier.

### 10.3 Rechercher des traces dans Explore

1. Cliquer **Explore** dans le menu.
2. En haut, choisir la source `Tempo-Formation`.
3. Choisir l'onglet **Search** (ou **Recherche**). Dans **Service Name**, sélectionner `atelier03-demo` ou `atelier03-flask`. Les noms de services proposés viennent des traces déjà reçues : si la liste est vide, aucune trace n'est arrivée (voir chapitre 12).
4. Fixer la période en haut à droite (par exemple **Last 1 hour**), puis cliquer **Run query**.
5. Une table liste les traces : identifiant, service racine, nom de la trace, durée.

Même recherche en **TraceQL**, le langage de requête de Tempo, via l'onglet **TraceQL** :

```text
{ resource.service.name = "atelier03-demo" }
```

Requêtes TraceQL utiles :

| Objectif | Requête |
|---|---|
| Toutes les traces du service Flask | `{ resource.service.name = "atelier03-flask" }` |
| Les spans nommés `verifier_stock` | `{ name = "verifier_stock" }` |
| Les commandes express | `{ span.commande.type = "express" }` |
| Les spans en erreur | `{ status = error }` |
| Les spans lents | `{ duration > 100ms }` |
| Les traces d'un service avec une erreur | `{ resource.service.name = "atelier03-flask" && status = error }` |

La syntaxe `resource.` désigne un attribut de Resource, `span.` un attribut de span.

### 10.4 Ouvrir et lire une trace

1. Cliquer l'identifiant d'une trace dans la table. La vue **Trace** s'ouvre à droite.
2. La vue présente une **cascade** : une ligne par span, indentée selon la hiérarchie, avec une barre dont la position et la longueur représentent le début et la durée.
3. Cliquer la ligne d'un span : un panneau déroulant affiche ses attributs. Distinguez **Span Attributes** (vos attributs métier, comme `commande.id`) et **Resource Attributes** (`service.name`, `service.version`, `deployment.environment`).
4. Survolez les barres pour lire les durées.

### 10.5 Analyser la hiérarchie, les durées et les attributs

Dans une trace du programme autonome :

| Question | Où lire la réponse |
|---|---|
| Quel est le span racine ? | La première ligne, `commande_traitement`, sans parent |
| Quelle étape est la plus lente ? | La barre la plus longue parmi les enfants ; durées simulées de 20 à 120 ms |
| Les étapes sont-elles séquentielles ? | Les barres se suivent sans chevauchement |
| Quel produit est concerné ? | L'attribut `produit.reference` du span racine |
| Y a-t-il une erreur ? | Un span en erreur est marqué en rouge ; relancer `python -m app.demo --echec-stock` pour en obtenir un |

Dans une trace Flask, par exemple `GET /commandes/<int:commande_id>` :

- Le span racine (type `server`) porte les attributs HTTP : route, méthode, code de réponse.
- Les spans `recuperer_commande`, `rechercher_commande`, `verifier_statut` et `calculer_montant` en sont les descendants.
- La durée du span racine est supérieure à celle de `recuperer_commande` : elle inclut le routage, la sérialisation JSON et l'ensemble de la requête.
- Pour `GET /clients/9999`, le span `rechercher_client` est en erreur avec un événement `exception`, alors que le span racine reste sans erreur (réponse 404).

Vous devez retrouver les deux services instrumentés, `atelier03-demo` et `atelier03-flask`, dans la liste des **Service Name**.

### 10.6 Chercher la trace d'une requête précise

Une réponse de l'API Flask contient l'en-tête `X-Trace-Id`. Copiez sa valeur, puis dans Explore, sur Tempo, choisissez l'onglet **TraceID** (ou le type de requête équivalent) et collez l'identifiant.

---

## 11. Traces et logs : deux backends complémentaires

| | Traces | Logs |
|---|---|---|
| Question | Où le temps est-il passé ? Quelle opération a échoué dans quelle requête ? | Quel message l'application a-t-elle émis, avec quels détails ? |
| Structure | Arbre de spans avec durées et attributs | Lignes de texte ou JSON horodatées |
| Backend | **Tempo** | **Loki** |
| Interrogation | TraceQL, recherche par identifiant | LogQL |

Un backend de logs comme Loki indexe des **labels** et stocke des **lignes** ; il n'a ni notion de hiérarchie, ni de durée de span, ni de modèle d'arbre. Un span n'est pas une ligne de log. Envoyer des spans à Loki ne produirait pas de trace exploitable : les spans doivent aller à Tempo, ce que fait la configuration d'Alloy (`traces = [otelcol.exporter.otlp.tempo.input]`).

Vérification pratique : dans Explore, source `Loki-Formation`, saisissez `{service_name="atelier03-demo"}`. Le résultat est vide : l'application n'a émis **aucun log**, et les spans ne sont jamais dans Loki. C'est le comportement attendu.

La complémentarité apparaît quand une application émet **aussi** des logs en y ajoutant l'identifiant de trace : on part d'un span lent ou en erreur dans Tempo, puis on retrouve les lignes de log de la même requête dans Loki. La datasource Tempo est déjà configurée pour ce rebond (`tracesToLogsV2`) ; il suffira, dans les ateliers suivants, d'émettre des logs corrélés. C'est la raison pour laquelle Alloy route déjà le signal `logs` vers Loki.

---

## 12. Diagnostic et dépannage

Chaque entrée suit le même format : symptôme, cause probable, commande de diagnostic, correction, résultat attendu.

### 12.1 `python3-venv` manquant

- **Symptôme** : `python3 -m venv .venv` échoue avec `ensurepip is not available`, ou bien `No module named venv`.
- **Cause** : le paquet `python3-venv` n'est pas installé.
- **Diagnostic** : `python3 -c "import ensurepip"` affiche `ModuleNotFoundError`, et `dpkg -s python3-venv` indique que le paquet n'est pas installé.
- **Correction** : `sudo apt install -y python3-venv`, puis `rm -rf .venv` pour supprimer le dossier incomplet, et `python3 -m venv .venv`.
- **Résultat attendu** : `ls .venv/bin/activate` existe, et `python3 -c "import ensurepip"` ne produit aucune erreur.

### 12.2 Erreur `ensurepip`

- **Symptôme** : `Error: Command '[...python', '-m', 'ensurepip', '--upgrade', '--default-pip']' returned non-zero exit status 1`.
- **Cause** : un `.venv` existe déjà mais a été créé sans `ensurepip`, ou l'interpréteur ne dispose pas du module.
- **Diagnostic** : `ls .venv/bin` ne contient pas `pip`.
- **Correction** : installer `python3-venv`, supprimer `.venv`, recréer le venv.
- **Résultat attendu** : `.venv/bin/pip` existe et `python -m pip --version` répond.

### 12.3 Mauvais environnement virtuel

- **Symptôme** : `pip install` réussit mais `import opentelemetry` échoue ; ou `error: externally-managed-environment`.
- **Cause** : le venv n'est pas activé dans ce terminal, ou `pip` appartient à un autre Python.
- **Diagnostic** : `which python`, `python -m pip --version`, `python -c "import sys; print(sys.prefix != sys.base_prefix)"`.
- **Correction** : `source .venv/bin/activate` à la racine du projet ; toujours utiliser `python -m pip`.
- **Résultat attendu** : `which python` pointe vers `.venv/bin/python` et le test affiche `True`.

### 12.4 Module OpenTelemetry introuvable

- **Symptôme** : `ModuleNotFoundError: No module named 'opentelemetry'`.
- **Cause** : paquet non installé dans le venv actif, ou programme lancé avec un autre interpréteur (`python3` du système, ou IDE mal configuré).
- **Diagnostic** : `python scripts/02_verifier_installation.py`, puis `python -m pip show opentelemetry-sdk`.
- **Correction** : activer le venv puis `python -m pip install -r requirements.txt`.
- **Résultat attendu** : le script de vérification se termine par `Installation conforme.`.

### 12.5 Import OTLP incorrect

- **Symptôme** : `ImportError: cannot import name 'OTLPSpanExporter'` ou `ModuleNotFoundError: No module named 'opentelemetry.exporter.otlp'`.
- **Cause** : paquet d'export absent, ou chemin d'import erroné (il existe un exporteur gRPC et un exporteur HTTP, de chemins différents).
- **Diagnostic** : `python -m pip show opentelemetry-exporter-otlp-proto-grpc` ; `python -c "from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter"`.
- **Correction** : installer le paquet `opentelemetry-exporter-otlp-proto-grpc` et conserver exactement l'import `opentelemetry.exporter.otlp.proto.grpc.trace_exporter`. `telemetry.py` transforme l'échec en `ConfigurationTelemetrieError` avec le nom du paquet à installer.
- **Résultat attendu** : la commande `python -c ...` n'affiche rien.

### 12.6 Versions incompatibles

- **Symptôme** : `ImportError` ou `AttributeError` au démarrage, ou `pip check` signale `opentelemetry-instrumentation-flask 0.x requires opentelemetry-api ~= 1.y, but you have ...`.
- **Cause** : paquets installés à des moments différents, avec des versions d'API/SDK et d'instrumentation qui ne se correspondent plus.
- **Diagnostic** : `python -m pip check` et `python -m pip list | grep -i opentelemetry`.
- **Correction** : dans un venv neuf, `python -m pip install -r requirements.txt` en une seule commande ; ou `python -m pip install --upgrade -r requirements.txt`.
- **Résultat attendu** : `pip check` affiche `No broken requirements found.` et `api` et `sdk` ont la même version.

### 12.7 Erreur de connexion sur 4317

- **Symptôme** : `Transient error StatusCode.UNAVAILABLE encountered while exporting traces to 127.0.0.1:4317` ; ou `failed to connect to all addresses`.
- **Cause** : Alloy n'est pas démarré, le port n'est pas publié, ou un autre programme occupe le port.
- **Diagnostic** : `docker compose -f infra/docker-compose.yml ps` ; `ss -ltnp | grep :4317` ; `bash scripts/05_verifier_pile.sh`.
- **Correction** : `cd infra && docker compose up -d alloy` ; si le conteneur redémarre en boucle, voir 12.8. Vérifier que `OTEL_EXPORTER_OTLP_ENDPOINT` vaut `http://127.0.0.1:4317` (avec `http://`, sans chemin).
- **Résultat attendu** : `[OK] Alloy OTLP/gRPC 127.0.0.1:4317` et disparition des avertissements.

### 12.8 Mauvaise configuration Alloy

- **Symptôme** : le conteneur `alloy` redémarre en boucle (`Restarting`) ; l'interface 12345 ne répond pas.
- **Cause** : erreur de syntaxe ou de référence dans `config.alloy` (accolade manquante, composant référencé inexistant, `.input` oublié).
- **Diagnostic** : `docker compose -f infra/docker-compose.yml logs alloy | tail -30` : le message indique la ligne et la nature de l'erreur.
- **Correction** : corriger `infra/alloy/config.alloy` d'après le message, puis `cd infra && docker compose restart alloy`. Comparer avec le fichier d'origine du projet.
- **Résultat attendu** : `docker compose ps` affiche `alloy` en `running` et l'interface 12345 présente les composants en bonne santé.

### 12.9 Erreur de communication avec Tempo

- **Symptôme** : dans `docker compose logs alloy`, des messages `connection refused`, `context deadline exceeded` ou `name resolution` concernant `tempo:4317`.
- **Cause** : Tempo n'est pas démarré ou pas encore prêt, ou `tempo-init` a échoué et Tempo ne démarre pas.
- **Diagnostic** : `docker compose ps -a` ; `docker compose logs tempo | tail -30` ; `curl -s http://127.0.0.1:3200/ready`.
- **Correction** : attendre une quinzaine de secondes après le démarrage ; en cas d'erreur de droits sur `/var/tempo`, `cd infra && docker compose down && docker compose up -d`. Si Tempo signale une erreur de configuration, comparer `tempo.yaml` avec le fichier d'origine.
- **Résultat attendu** : `curl` sur `/ready` répond `ready` et les erreurs d'Alloy cessent.

### 12.10 Absence de traces dans Grafana

- **Symptôme** : Explore ne retourne rien, ou le service n'apparaît pas dans **Service Name**.
- **Causes probables** : période trop courte, `OTEL_EXPORTER` resté sur `console`, exportation non terminée, mauvais nom de service, traces à peine envoyées.
- **Diagnostic** (dans l'ordre) :
  1. `echo $OTEL_EXPORTER` doit afficher `otlp`.
  2. `python scripts/04_verifier_traces_tempo.py --service atelier03-demo` interroge Tempo sans passer par Grafana.
  3. `curl -s http://127.0.0.1:12345/metrics | grep -E 'otelcol_.*spans'`.
  4. `docker compose -f infra/docker-compose.yml logs --tail 30 alloy tempo`.
- **Correction** : sélectionner **Last 1 hour** ; relancer le programme avec `OTEL_EXPORTER=otlp` ; patienter 10 à 30 secondes ; vérifier l'orthographe du nom de service.
- **Résultat attendu** : le script `04` affiche au moins une trace ; Explore la liste.

### 12.11 Problème de flush ou de shutdown

- **Symptôme** : un programme court n'envoie rien, ou seulement une partie des spans ; les derniers spans manquent.
- **Cause** : le processus se termine avant l'export du dernier lot (délai de 5 secondes de `BatchSpanProcessor`), ou est tué brutalement.
- **Diagnostic** : relancer avec `python -m app.demo` puis chercher immédiatement avec le script `04` ; tester avec `kill -9` sur Flask et comparer avec un arrêt par Ctrl+C.
- **Correction** : appeler `telemetry.flush()` puis `telemetry.shutdown()` avant la fin ; arrêter les serveurs avec Ctrl+C ou SIGTERM, pas `kill -9`.
- **Résultat attendu** : tous les spans d'une exécution (cinq pour `app.demo`) sont retrouvés dans Tempo.

### 12.12 Erreur de lancement Flask

- **Symptôme** : `ModuleNotFoundError: No module named 'app'` ; `No module named flask` ; ou `Configuration OpenTelemetry invalide`.
- **Causes** : commande lancée hors de la racine du projet, venv inactif, ou `OTEL_EXPORTER` incorrect.
- **Diagnostic** : `pwd` (doit se terminer par `atelier03-opentelemetry`), `ls app/flask_app.py`, `which python`, `echo $OTEL_EXPORTER`.
- **Correction** : `cd` vers la racine, `source .venv/bin/activate`, `export OTEL_EXPORTER=console`, puis `python -m app.flask_app`. Utiliser `python -m app.flask_app` et non `python app/flask_app.py`.
- **Résultat attendu** : Flask affiche `Running on http://127.0.0.1:5000`.

### 12.13 Port 5000 déjà utilisé

- **Symptôme** : `Address already in use` ; l'application affiche `Impossible de demarrer sur 127.0.0.1:5000`.
- **Cause** : une autre instance de l'application, ou un autre programme, occupe le port.
- **Diagnostic** : `ss -ltnp | grep :5000`.
- **Correction** : arrêter l'ancien processus (Ctrl+C dans son terminal), ou changer de port : `PORT=5001 python -m app.flask_app` puis `bash scripts/03_tester_flask.sh http://127.0.0.1:5001`.
- **Résultat attendu** : le serveur démarre et répond sur le nouveau port.

### 12.14 Ports de la pile déjà utilisés par des services natifs

- **Symptôme** : `docker compose up` signale `port is already allocated` ou `address already in use` pour 3000, 3100 ou 12345.
- **Cause** : Grafana, Loki ou Alloy installés nativement (atelier 01) occupent ces ports.
- **Diagnostic** : `bash scripts/00_verifier_prerequis.sh` ; `ss -ltnp | grep -E ':(3000|3100|12345)\b'`.
- **Correction** : `sudo systemctl stop grafana-server loki-formation alloy`, puis relancer `docker compose up -d`.
- **Résultat attendu** : les six ports de la pile sont libres avant le démarrage et `docker compose ps` montre quatre conteneurs `running`.

### 12.15 Docker : `permission denied`

- **Symptôme** : `permission denied while trying to connect to the Docker daemon socket`.
- **Cause** : l'utilisateur n'appartient pas au groupe `docker`, ou la session n'a pas été rouverte après `usermod`.
- **Diagnostic** : `id` ne contient pas `docker`.
- **Correction** : `sudo usermod -aG docker "$USER"` puis fermer et rouvrir la session, ou préfixer les commandes par `sudo`.
- **Résultat attendu** : `docker run --rm hello-world` réussit sans `sudo`.

---

## 13. Exercices pratiques

Les six exercices sont progressifs. Les corrections complètes se trouvent au chapitre 14 ; essayez avant de les lire. Les exercices 1 à 4 se font en mode console ; les exercices 5 et 6 peuvent se terminer par une vérification dans Grafana.

### Exercice 1 — Créer un nouveau span métier dans le programme Python

**Objectif** : ajouter une étape `appliquer_remise` au traitement de commande.

**Consignes** : dans `app/demo.py`, écrire une fonction `appliquer_remise(tracer, commande, montant)` qui crée un span, simule 10 à 30 ms de traitement et retourne un montant remisé de 10 % si le montant atteint 300. L'appeler entre `calculer_total` et `valider_commande`.

**Étapes**
1. Copier `app/demo.py` en `app/demo_exercice.py` pour garder l'original.
2. Écrire la fonction en suivant le modèle de `calculer_total`.
3. L'appeler dans `traiter_commande` et valider avec le montant remisé.
4. Lancer `python -m app.demo_exercice --type express --quantite 2` en mode console.

**Résultat attendu** : un sixième span, `appliquer_remise`, de même `trace_id` et de `parent_id` égal au `span_id` de `commande_traitement`.

### Exercice 2 — Ajouter des attributs personnalisés

**Objectif** : enrichir le span `appliquer_remise` avec des attributs exploitables en recherche.

**Consignes** : ajouter `commande.remise_pct` (entier), `commande.montant_apres_remise` (nombre) et `client.segment` (chaîne). Respecter le préfixe métier et n'utiliser que des types simples.

**Étapes**
1. Dans la fonction de l'exercice 1, appeler `span.set_attribute` trois fois.
2. Relancer avec `--quantite 1` puis `--quantite 3` pour obtenir des montants de part et d'autre du seuil de 300.
3. Comparer les valeurs de `commande.remise_pct` dans les deux sorties.

**Résultat attendu** : `commande.remise_pct` vaut `0` pour un petit montant et `10` pour un grand. Dans Grafana, `{ span.commande.remise_pct = 10 }` retrouve uniquement les traces remisées.

### Exercice 3 — Construire une hiérarchie sur plusieurs niveaux

**Objectif** : produire une trace de trois niveaux sous le span parent.

**Consignes** : après la validation, ajouter `preparer_expedition`, qui appelle `choisir_transporteur`, qui appelle `calculer_delai`. Chaque fonction ouvre son propre span. Attributs : `expedition.transporteur` et `expedition.delai_jours`.

**Étapes**
1. Écrire les trois fonctions, chacune appelant la suivante **dans** son bloc `with`.
2. Appeler `preparer_expedition` dans `traiter_commande`, après `valider_commande`.
3. Lancer en mode console et dessiner l'arbre à partir des `parent_id`.

**Résultat attendu** :

```text
commande_traitement
 ├── (reception_commande, verifier_stock, calculer_total, appliquer_remise, valider_commande)
 └── preparer_expedition
      └── choisir_transporteur
           └── calculer_delai
```

### Exercice 4 — Modifier les informations de Resource

**Objectif** : changer l'identité du service sans modifier `telemetry.py`.

**Consignes** : lancer un programme qui affiche la Resource, en changeant l'environnement, la version et en ajoutant des attributs d'équipe par variables d'environnement.

**Étapes**
1. Exécuter le programme du corrigé (`ex04_resource`) sans variable, puis noter les attributs.
2. Définir `DEPLOYMENT_ENVIRONMENT=formation` et `OTEL_RESOURCE_ATTRIBUTES="team.name=plateforme,service.namespace=atelier03"`.
3. Relancer et comparer.
4. Expliquer pourquoi `service.version` ne change pas avec une variable d'environnement.

**Résultat attendu** : `deployment.environment` et `deployment.environment.name` valent `formation` ; `team.name` et `service.namespace` apparaissent ; `service.version` reste `2.0.0`, car l'argument `version` de `setup_tracing` est prioritaire sur l'environnement.

### Exercice 5 — Instrumentation métier dans une route Flask

**Objectif** : ajouter la route `GET /clients/<id>/commandes` avec ses spans métier.

**Consignes** : retourner les commandes d'un client avec leur total HT. Créer les spans `commandes_du_client`, `filtrer_commandes` et `totaliser`, et réutiliser `metier.recuperer_client` pour vérifier l'existence du client (404 sinon).

**Étapes**
1. Créer `app/flask_exercice.py` : importer `create_app` de `app.flask_app`, enregistrer la route dans une nouvelle fonction `create_app`.
2. Écrire la fonction métier avec trois spans.
3. Lancer le serveur en mode console.
4. Tester `curl` sur les clients 42, 7 et 9999.

**Résultat attendu** (tant qu'aucune commande n'a été créée pour ces clients depuis le démarrage) : pour le client 42, une commande (1001) et `total_ht` à 249.9 ; pour le client 7, une liste vide ; pour 9999, une réponse 404. Dans la console, le span HTTP est le parent de `commandes_du_client`, qui est le parent de `recuperer_client`, `filtrer_commandes` et `totaliser`.

### Exercice 6 — Suivre une requête HTTP de Flask jusqu'à Grafana

**Objectif** : relier un appel `curl` à sa trace dans Grafana.

**Consignes** : avec la pile Docker démarrée, Flask en mode OTLP, émettre une requête, relever son identifiant de trace dans la réponse, retrouver la trace dans Tempo et décrire son arbre.

**Étapes**
1. Démarrer la pile (`cd infra && docker compose up -d`), puis `bash scripts/05_verifier_pile.sh`.
2. Charger `source scripts/env_otlp.sh` et lancer `python -m app.flask_app`.
3. Dans un second terminal : `curl -i http://127.0.0.1:5000/commandes/1001` et noter la valeur de `X-Trace-Id`.
4. Contrôler par l'API : `python scripts/04_verifier_traces_tempo.py --trace-id <identifiant>`.
5. Dans Grafana Explore (Tempo-Formation), rechercher cet identifiant et ouvrir la trace.
6. Relever l'arbre des spans, la durée de chacun et deux attributs de chaque niveau.

**Résultat attendu** : une trace de cinq spans (un `SERVER` et quatre `INTERNAL`) dont l'arbre est celui du 7.8.

---

## 14. Corrections

### Correction de l'exercice 1

```python
def appliquer_remise(tracer, commande, montant):
    with tracer.start_as_current_span("appliquer_remise") as span:
        pause(10, 30)
        pourcentage = 10 if montant >= 300 else 0
        montant_final = round(montant * (1 - pourcentage / 100.0), 2)
        return montant_final
```

Dans `traiter_commande`, après `montant = calculer_total(...)` :

```python
        montant = appliquer_remise(tracer, commande, montant)
        parent.set_attribute("commande.montant", montant)
        valider_commande(tracer, commande, montant)
```

**Explication** : `appliquer_remise` est appelée pendant que `commande_traitement` est le span courant. Elle n'a donc besoin d'aucun paramètre supplémentaire pour devenir son enfant.

### Correction de l'exercice 2

Dans `appliquer_remise`, avant le `return` :

```python
        span.set_attribute("commande.remise_pct", pourcentage)
        span.set_attribute("commande.montant_apres_remise", montant_final)
        span.set_attribute("client.segment", "professionnel")
```

Avec `--quantite 1` (160 × 1,2 = 192), `commande.remise_pct` vaut 0 ; avec `--quantite 3` (576), il vaut 10.

### Correction de l'exercice 3

```python
def calculer_delai(tracer, transporteur):
    with tracer.start_as_current_span("calculer_delai") as span:
        pause(5, 15)
        delai = 1 if transporteur == "express-24h" else 3
        span.set_attribute("expedition.delai_jours", delai)
        return delai


def choisir_transporteur(tracer, commande):
    with tracer.start_as_current_span("choisir_transporteur") as span:
        pause(10, 25)
        transporteur = "express-24h" if commande["type"] == "express" else "standard-72h"
        span.set_attribute("expedition.transporteur", transporteur)
        delai = calculer_delai(tracer, transporteur)
        return transporteur, delai


def preparer_expedition(tracer, commande):
    with tracer.start_as_current_span("preparer_expedition") as span:
        pause(10, 20)
        transporteur, delai = choisir_transporteur(tracer, commande)
        span.set_attribute("expedition.transporteur", transporteur)
        span.set_attribute("expedition.delai_jours", delai)
```

**Explication** : l'arbre est le reflet de l'imbrication des blocs `with`. `calculer_delai` est appelée dans le bloc de `choisir_transporteur`, elle-même appelée dans le bloc de `preparer_expedition`.

Les exercices 1 à 3 sont fournis réunis et exécutables dans le projet :

```bash
export OTEL_EXPORTER=console
python -m exercices.corriges.ex01_03_demo_etendu
```

Le programme traite une commande express de deux écrans : 2 × 160 × 1,2 + 15 de supplément = 399 ; la remise de 10 % donne 359,10 EUR.

### Correction de l'exercice 4

Fichier du corrigé : `exercices/corriges/ex04_resource.py`.

```bash
export OTEL_EXPORTER=console
python -m exercices.corriges.ex04_resource
```

Sortie sans variable (extrait) :

```text
deployment.environment             lab
deployment.environment.name        lab
service.name                       atelier03-resource
service.version                    2.0.0
telemetry.sdk.language             python
```

Avec les variables de l'exercice :

```bash
export DEPLOYMENT_ENVIRONMENT=formation
export OTEL_RESOURCE_ATTRIBUTES="team.name=plateforme,service.namespace=atelier03"
python -m exercices.corriges.ex04_resource
```

Les lignes `deployment.environment`, `deployment.environment.name`, `service.namespace` et `team.name` changent ou apparaissent. **Explication** : `Resource.create` fusionne, dans cet ordre, les attributs du SDK, ceux de `OTEL_RESOURCE_ATTRIBUTES`, puis ceux passés en argument ; les derniers l'emportent. `service.version` est passé en argument par `setup_tracing`, donc la variable d'environnement ne peut pas le remplacer. Pour changer le nom du service, passez un autre `service_name` à `setup_tracing`.

Pour désigner l'environnement de manière permanente, définissez `DEPLOYMENT_ENVIRONMENT` dans l'unité de déploiement de l'application, pas dans le code.

### Correction de l'exercice 5

Fichier du corrigé : `exercices/corriges/ex05_flask_route.py`.

```bash
export OTEL_EXPORTER=console
python -m exercices.corriges.ex05_flask_route
```

Dans un autre terminal :

```bash
curl http://127.0.0.1:5000/clients/42/commandes
curl http://127.0.0.1:5000/clients/7/commandes
curl -i http://127.0.0.1:5000/clients/9999/commandes
```

Fonction métier du corrigé :

```python
def commandes_du_client(client_id):
    with tracer.start_as_current_span("commandes_du_client") as span:
        span.set_attribute("client.id", client_id)
        metier.recuperer_client(client_id)
        with tracer.start_as_current_span("filtrer_commandes") as filtre:
            ...
            filtre.set_attribute("app.resultat.nombre", len(commandes))
        with tracer.start_as_current_span("totaliser") as totalisation:
            total = round(sum(c["montant"] for c in commandes), 2)
            totalisation.set_attribute("commande.montant_ht_total", total)
        return {"client_id": client_id, "commandes": commandes, "total_ht": total}
```

Arbre attendu pour le client 42 :

```text
GET /clients/<int:client_id>/commandes
 └── commandes_du_client
      ├── recuperer_client
      │    └── rechercher_client
      ├── filtrer_commandes
      └── totaliser
```

**Explication** : la route n'appelle pas `metier.recuperer_client` dans un span distinct : le span de ce dernier s'ajoute naturellement sous `commandes_du_client`. Pour le client 9999, `recuperer_client` lève `RessourceIntrouvable` ; le gestionnaire d'erreurs d'`app.flask_app` répond 404, et les spans `rechercher_client`, `recuperer_client` et `commandes_du_client` sont en erreur.

### Correction de l'exercice 6

Séquence de commandes complète :

```bash
cd infra && docker compose up -d && cd ..
bash scripts/05_verifier_pile.sh
source .venv/bin/activate
source scripts/env_otlp.sh
python -m app.flask_app
```

Second terminal :

```bash
curl -i http://127.0.0.1:5000/commandes/1001
```

La réponse contient `X-Trace-Id: <32 caractères hexadécimaux>`. Vérification par l'API :

```bash
python scripts/04_verifier_traces_tempo.py --trace-id <identifiant>
```

Attendu : `Trace <identifiant> trouvee : 5 span(s)`. Dans Grafana : Explore, `Tempo-Formation`, recherche par identifiant de trace (ou en TraceQL `{ trace:id = "<identifiant>" }` selon la version), puis clic sur la trace.

Lecture attendue :

| Niveau | Span | Type | Attributs à relever |
|---|---|---|---|
| 0 | `GET /commandes/<int:commande_id>` | server | route, méthode, code de réponse 200 |
| 1 | `recuperer_commande` | internal | `commande.id` = 1001, `commande.statut` = validee |
| 2 | `rechercher_commande` | internal | `commande.id`, `app.resultat` = trouve |
| 2 | `verifier_statut` | internal | `commande.statut` = validee |
| 2 | `calculer_montant` | internal | `commande.montant_ht` = 249.9, `commande.montant_ttc` = 299.88 |

Ordre de grandeur des durées : `rechercher_commande` 15 à 50 ms, `verifier_statut` 3 à 10 ms, `calculer_montant` 5 à 15 ms ; `recuperer_commande` dure leur somme, et le span HTTP un peu plus.

**Explication à donner** : le parcours est `curl` → Flask (span serveur automatique) → fonctions métier (spans manuels) → exporteur OTLP/gRPC → Alloy → Tempo → Grafana. L'en-tête `X-Trace-Id` est le fil qui relie la requête HTTP à la trace.

---

## 15. Livrables, vérifications et références

### 15.1 Contenu de l'archive

| Chemin | Rôle |
|---|---|
| `README.md` | Démarrage rapide |
| `ATELIER_03_OPENTELEMETRY_PYTHON_FLASK.md` | Ce support |
| `requirements.txt` | Dépendances Python |
| `app/` | Module `telemetry`, programme `demo`, `metier`, application Flask |
| `docs/reference/telemetry_formateur.py` | Code du formateur, non modifié |
| `infra/` | Docker Compose, Alloy, Tempo, Loki, Grafana |
| `scripts/` | Vérifications, tests curl, modes console et OTLP, arrêt de la pile |
| `tests/` | Tests unitaires |
| `exercices/corriges/` | Corrections exécutables des exercices |
| `docs/RAPPORT_VERIFICATION.md` | Rapport détaillé des vérifications |

### 15.2 Ce qui a été exécuté lors de la rédaction

| Vérification | Résultat |
|---|---|
| Compilation Python de tous les fichiers `.py` | Réussie |
| 16 tests unitaires (`tests/`) avec des **substituts minimaux** des bibliothèques OpenTelemetry (les vraies n'étaient pas installables dans l'environnement de rédaction) | 16 réussis. Ils valident la logique du projet, pas les bibliothèques |
| `python -m app.demo` et les exercices 1 à 3 avec les mêmes substituts | Hiérarchie des spans conforme (un parent, quatre enfants ; trois niveaux pour l'expédition), code retour 2 en cas de stock insuffisant, refus d'une valeur `OTEL_EXPORTER` inconnue |
| Analyse YAML de `docker-compose.yml`, `tempo.yaml`, `loki-config.yaml`, `datasources.yaml` | Syntaxe valide |
| Cohérence de Compose : fichiers montés présents, volumes déclarés, dépendances valides, ports hôte uniques | Conforme |
| Syntaxe Bash des scripts et des blocs Bash du support | Conforme |
| Scripts `00`, `02`, `03`, `04` | `00` et `02` détectent correctement Docker et les paquets absents ; `03` et `04` fonctionnent contre un serveur HTTP simulé |
| Cohérence des références : fichiers cités, ports, endpoints, variables | Conforme |

### 15.3 Ce qui n'a pas été exécuté

- L'installation réelle d'`opentelemetry-*` et de Flask (pas d'accès à PyPI dans l'environnement de rédaction) : l'application Flask et `FlaskInstrumentor` n'ont donc jamais tourné.
- L'envoi OTLP/gRPC réel.
- Docker : aucun conteneur n'a été démarré ; l'existence des tags d'images de `infra/.env` n'a pas été contrôlée.
- La validation des configurations par Alloy, Tempo, Loki et Grafana eux-mêmes.
- Le test de bout en bout, de Python à Grafana.

Les noms d'attributs HTTP, les libellés de menus Grafana, les noms de métriques d'Alloy et le contenu exact des sorties console dépendent des versions installées. Votre première exécution complète sert de test de bout en bout : consignez vos versions (`pip list`, `docker compose images`) dans votre compte rendu.

### 15.4 Glossaire

| Terme | Définition |
|---|---|
| Trace | Ensemble des spans d'une même requête, partageant un `trace_id` |
| Span | Opération mesurée : nom, début, durée, attributs, statut |
| Resource | Identité de l'émetteur de télémétrie |
| TracerProvider | Fabrique de tracers, une par processus |
| Tracer | Crée des spans pour un composant |
| SpanProcessor | Reçoit les spans terminés ; `BatchSpanProcessor` les envoie par lots |
| Exporteur | Envoie les spans à une destination (console, OTLP) |
| OTLP | Protocole standard OpenTelemetry (gRPC 4317, HTTP 4318) |
| Alloy | Collecteur de Grafana Labs, compatible OpenTelemetry |
| Tempo | Backend de stockage de traces |
| Loki | Backend de stockage de logs |
| TraceQL | Langage de requête des traces de Tempo |
| `traceparent` | En-tête W3C qui transporte le contexte de trace entre services |

### 15.5 Pour aller plus loin

Dans les ateliers suivants : instrumentation des logs corrélés aux traces, métriques OpenTelemetry, propagation entre deux services HTTP, échantillonnage et instrumentation de bibliothèques tierces. `app/telemetry.py` est conçu pour être étendu avec ces signaux sans changer la signature de `setup_tracing`.
