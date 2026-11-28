# Atelier 04 — Construire un dashboard Grafana dynamique à partir des traces de l'atelier 03

## 0. Fiche de l'atelier

| Élément | Contenu |
|---|---|
| Public | Participants ayant réalisé l'atelier 03 (instrumentation OpenTelemetry de Python et Flask, Alloy, Tempo, Grafana) |
| Durée proposée | 4 à 5 heures, exercices compris |
| Système | Ubuntu 24.04, Python 3.12, Docker Engine, Docker Compose V2 |
| Pile | Grafana Alloy, Tempo 2.9, Loki, Grafana 12 (conteneurs), mêmes versions que l'atelier 03 |
| Résultat | Un dashboard Grafana provisionné par fichier, avec 7 variables, 20 panneaux, un panneau répété, des tableaux de traces et un panneau d'investigation |

### Objectifs

À la fin de l'atelier, vous saurez :

1. Calculer des métriques (débit, erreurs, latences) **à partir de traces**, avec les requêtes de métriques TraceQL de Tempo.
2. Activer cette fonctionnalité dans Tempo et la vérifier par l'API.
3. Construire un panneau de métriques à la main dans Grafana, puis comprendre sa définition JSON.
4. Écrire un dashboard **comme du code** (générateur Python), le valider et le provisionner automatiquement.
5. Rendre un dashboard dynamique : variables à choix multiple, valeur « All », variable texte, panneau répété, tableaux de traces, lien vers le détail d'une trace.
6. Injecter volontairement un incident (erreurs, lenteurs) et le diagnostiquer du dashboard jusqu'au span fautif.
7. Connaître les limites de cette approche et les alternatives (Prometheus, Tempo récent).

### Ce que cet atelier reprend de l'atelier 03

L'atelier 04 est un projet autonome : il contient une copie du code applicatif de l'atelier 03 et de la pile Docker, avec **trois changements** (chapitre 4). Vous n'avez pas besoin du dossier de l'atelier 03, mais vous devez avoir arrêté sa pile Docker, car les ports sont les mêmes.

### Arborescence

```text
atelier04-dashboard-grafana/
├── README.md                                    plan de route
├── ATELIER_04_DASHBOARD_GRAFANA_TEMPO.md        ce support
├── requirements.txt                             mêmes cinq paquets Python qu'à l'atelier 03
├── app/                                         code de l'atelier 03 (telemetry, metier, demo, flask_app)
├── dashboard/
│   ├── construire.py                            générateur du dashboard (dashboard as code)
│   └── valider.py                               validateur statique
├── infra/
│   ├── docker-compose.yml
│   ├── .env
│   ├── alloy/config.alloy
│   ├── tempo/tempo.yaml                         NOUVEAU : métriques TraceQL activées
│   ├── loki/loki-config.yaml
│   └── grafana/
│       ├── provisioning/datasources/datasources.yaml
│       ├── provisioning/dashboards/dashboards.yaml     NOUVEAU : fournisseur de dashboards
│       └── dashboards/atelier04-python-flask.json      NOUVEAU : dashboard généré
├── scripts/                                     prérequis, pile, trafic, vérification des métriques
├── tests/                                       tests du générateur, du validateur et des corrigés
├── docs/RAPPORT_VERIFICATION.md                 ce qui a été exécuté et ce qui ne l'a pas été
└── exercices/corriges/                          corrections exécutables
```

### Conventions

- Les commandes s'exécutent depuis la racine du projet ; `docker compose` s'exécute dans `infra/`.
- Les sorties montrées sont illustratives. Les valeurs de votre dashboard dépendent du trafic que vous générez.
- Un bloc **Interpréter** explique comment lire un résultat.

---

## 1. Concepts

### 1.1 Pourquoi calculer des métriques à partir de traces ?

Un dashboard répond à des questions de santé : le service est-il sollicité ? échoue-t-il ? est-il lent ? On les résume par la méthode **RED** :

| Lettre | Question | Dans cet atelier |
|---|---|---|
| **R**ate | Combien de requêtes par seconde ? | `rate()` sur les spans serveur Flask |
| **E**rrors | Combien échouent ? | `rate()` filtré sur le code HTTP ou sur `status = error` |
| **D**uration | En combien de temps ? | `quantile_over_time(duration, .95)` |

Habituellement, ces nombres viennent de métriques (Prometheus). Ici, il n'y en a pas : Tempo les **calcule à la volée** à partir des spans reçus. Avantage : un seul signal à instrumenter, et chaque point d'une courbe renvoie à de vraies traces. La documentation de Tempo présente cette fonction comme l'équivalent, côté traces, des requêtes de métriques de LogQL.

### 1.2 Les requêtes de métriques TraceQL

Une requête de métriques est un **sélecteur de spans** suivi d'une fonction :

```text
{ resource.service.name = "atelier03-flask" && kind = server } | rate() by (span.app.http.route)
```

| Partie | Rôle |
|---|---|
| `{ ... }` | Sélecteur : quels spans prendre en compte |
| `rate()` | Fonction : nombre de spans par seconde |
| `by (attribut)` | Regroupement : une série par valeur de l'attribut |

Fonctions disponibles dans la version de Tempo de l'atelier : `rate`, `count_over_time`, `sum_over_time`, `min_over_time`, `max_over_time`, `avg_over_time`, `quantile_over_time`, `histogram_over_time` et `compare`, ainsi que `topk` et `bottomk` en post-traitement.

Trois contraintes à connaître :

1. **Activation côté Tempo.** Il faut activer le processeur `local-blocks` du metrics-generator. Sans cela, les requêtes échouent avec `localblocks processor not found`.
2. **Fenêtre de temps.** Avec Tempo 2.9, une requête de métriques ne peut pas couvrir plus de 3 heures par défaut (paramètre `query_frontend.metrics.max_duration`). Les versions récentes de la documentation indiquent 24 heures.
3. **Pas de rapport entre deux requêtes en 2.9.** La documentation récente décrit des expressions arithmétiques, comme un taux d'erreur `100 * ({status=error} | count_over_time()) / ({} | count_over_time())`, mais la page de la version 2.9 ne les mentionne pas. Le dashboard affiche donc des taux d'erreurs absolus, pas des pourcentages. Voir le chapitre 9.

Côté Grafana, ces requêtes demandent Grafana 10.4 ou plus et une datasource Tempo qui pointe vers un Tempo où la fonctionnalité est activée. Dans Explore, l'option **Metrics options** de l'éditeur TraceQL ou Search permet de régler le pas (`step`) des séries.

### 1.3 Les variables de dashboard

Une variable est un paramètre nommé que l'utilisateur change en haut du dashboard ; Grafana remplace `${nom}` dans les requêtes avant de les envoyer.

| Notion | Utilisation dans l'atelier |
|---|---|
| Variable **custom** | Liste de valeurs écrite à la main : `service`, `route`, `operation`, `type_commande`, `statut_min`, `duree_min` |
| Variable **textbox** | Zone de saisie libre : `trace_id` |
| **Multi-value** | Plusieurs valeurs cochées en même temps |
| **Include All** et `allValue` | Case « All » ; avec `allValue = ".*"`, All devient l'expression régulière `.*` qui accepte tout |
| Format `${var:pipe}` | Joint les valeurs choisies avec `|`, ce qui donne une alternative d'expression régulière : `a|b` |
| **Répétition** | Un panneau est dupliqué pour chaque valeur d'une variable multiple |

Dans une requête TraceQL, `resource.service.name =~ "${service:pipe}"` signifie : le service est l'un des services cochés. Avec All, l'expression est `.*`. La documentation de la syntaxe des variables décrit les formats de variable.

> Point à confirmer à la première exécution : l'interpolation de `${service:pipe}` quand « All » est sélectionné. La manipulation M1 du chapitre 7 la vérifie.

### 1.4 Dashboard as code et provisionnement

Un dashboard Grafana est un document JSON. Le construire à la main dans l'interface convient pour explorer ; pour le partager, le versionner et le rejouer à l'identique, on le **génère par du code** et on le fait charger par Grafana au démarrage :

- un fichier de **fournisseur** (`provisioning/dashboards/dashboards.yaml`) indique à Grafana le dossier à surveiller ;
- Grafana charge ou met à jour tous les JSON de ce dossier au démarrage, puis à intervalle régulier ;
- avec `allowUiUpdates: false`, le bouton d'enregistrement de l'interface ne remplace pas le dashboard provisionné : pour garder une modification, on modifie le générateur, ou on enregistre une copie.

Les dashboards font référence à leur datasource par son **uid** : l'uid `tempo` fixé dans le fichier de provisionnement des datasources doit donc être le même dans tous les panneaux.

### 1.5 Une note sur les versions

La documentation actuelle de Tempo décrit une architecture récente (composant `live-store`, flux Kafka) où l'activation des métriques TraceQL ne passe plus par `local-blocks`. L'atelier 04 reste sur **Tempo 2.9.0**, comme l'atelier 03, avec la configuration documentée pour cette famille de versions. Si vous passez à une version plus récente de Tempo, relisez la page de configuration correspondante avant de réutiliser `tempo.yaml`.

---

## 2. Architecture

```text
 App Python / Flask ──OTLP/gRPC──► Alloy ──OTLP/gRPC──► Tempo ◄──── Grafana
 (spans)              :4317       (collecteur) tempo:4317   │  (stockage + metrics-generator local-blocks)
                                                            │         ▲
 scripts/03_generer_trafic.py ──HTTP──► Flask :5000         └─ requêtes TraceQL : recherche de traces
                                                               et requêtes de métriques (rate, quantile...)

 dashboard/construire.py ──► infra/grafana/dashboards/*.json ──(provisionnement)──► Grafana
```

| Composant | Rôle dans l'atelier 04 |
|---|---|
| Flask et `app.demo` | Produisent les spans (inchangé, hormis deux attributs ajoutés, chapitre 4) |
| Alloy | Reçoit l'OTLP et transmet les traces à Tempo (inchangé) |
| Tempo | Stocke les traces **et calcule les métriques** grâce au processeur `local-blocks` (nouveau) |
| Loki | Prêt pour les ateliers sur les logs ; reçoit toujours zéro span |
| Grafana | Charge le dashboard provisionné et interroge Tempo |
| `scripts/03_generer_trafic.py` | Simule des utilisateurs, des erreurs et des lenteurs pour alimenter les panneaux |

---

## 3. Préparation

### 3.1 Arrêter la pile de l'atelier 03

Les deux ateliers utilisent les mêmes ports (3000, 3100, 3200, 4317, 4318, 12345). Si la pile de l'atelier 03 tourne encore :

```bash
cd ../atelier03-opentelemetry
bash scripts/arreter_pile.sh
cd ../atelier04-dashboard-grafana
```

Si vous avez aussi des services natifs de l'atelier 01 :

```bash
sudo systemctl stop grafana-server loki-formation alloy
```

### 3.2 Vérifier les prérequis

```bash
bash scripts/00_verifier_prerequis.sh
```

Le script contrôle Python, `ensurepip`, Docker, Compose V2, les ports et la présence éventuelle de la pile de l'atelier 03. Corrigez chaque ligne `[ERR]` avant de continuer. Les installations de Docker et de `python3-venv` sont décrites au chapitre 3 de l'atelier 03.

### 3.3 Environnement Python

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python scripts/01_verifier_installation.py
```

**Contrôle** : le script se termine par `Installation conforme.` Les cinq paquets sont ceux de l'atelier 03 : l'atelier 04 n'ajoute aucune dépendance Python.

### 3.4 Vérifier que le générateur et ses tests fonctionnent

Ces commandes n'utilisent ni OpenTelemetry ni Docker :

```bash
python -m unittest discover -s tests -v
python -m dashboard.valider
```

**Contrôle** : `OK` pour les tests et `Dashboard conforme : 20 panneaux, 7 variables`.

---

## 4. Ce qui change par rapport à l'atelier 03

| Fichier | Changement | Pourquoi |
|---|---|---|
| `infra/tempo/tempo.yaml` | Ajout des blocs `metrics_generator` et `overrides` | Activer les requêtes de métriques TraceQL |
| `infra/docker-compose.yml` | Nom de projet `atelier04-otel` ; Grafana monte le dossier des dashboards ; dashboard d'accueil défini | Provisionner le dashboard et l'afficher dès la connexion |
| `infra/grafana/provisioning/dashboards/dashboards.yaml` | Nouveau | Dire à Grafana où chercher les JSON |
| `app/flask_app.py` | Hook `enrichir_span_http` : deux attributs ; deux routes de simulation | Filtrer de façon stable ; provoquer des incidents |
| `dashboard/`, `scripts/03…04`, `tests/`, `exercices/` | Nouveaux | Générer, valider, alimenter, vérifier |

### 4.1 Tempo : activer les métriques TraceQL

```yaml
# Tempo 2.9 en mode monolithique, stockage local : laboratoire uniquement.
# Nouveau par rapport a l'atelier 03 : les blocs "metrics_generator" et "overrides", qui activent les
# requetes de metriques TraceQL (rate, quantile_over_time, ...) utilisees par le dashboard.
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

metrics_generator:
  processor:
    local_blocks:
      filter_server_spans: false   # inclure aussi les spans internes (metier), pas seulement les spans serveur
      flush_to_storage: true       # permet d'interroger aussi un peu d'historique
  storage:
    path: /var/tempo/generator/wal
  traces_storage:
    path: /var/tempo/generator/traces

storage:
  trace:
    backend: local
    wal:
      path: /var/tempo/wal
    local:
      path: /var/tempo/blocks

overrides:
  defaults:
    metrics_generator:
      processors: [local-blocks]

usage_report:
  reporting_enabled: false
```

Les trois ajouts :

- `metrics_generator.processor.local_blocks.filter_server_spans: false` : par défaut, les métriques ne portent que sur les spans de type serveur. Le dashboard a aussi besoin des spans internes (opérations métier), donc le filtre est désactivé.
- `flush_to_storage: true` : écrit les blocs du processeur dans le stockage, ce qui permet d'interroger un peu d'historique.
- `overrides.defaults.metrics_generator.processors: [local-blocks]` : active le processeur pour tous les locataires. C'est ce bloc qui fait disparaître l'erreur `localblocks processor not found`.

`storage.path` et `traces_storage.path` indiquent au générateur où écrire ses fichiers de travail, dans le volume persistant de Tempo.

### 4.2 Grafana : montage des dashboards

```yaml
name: atelier04-otel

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
      GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH: /var/lib/grafana/dashboards/atelier04-python-flask.json
    volumes:
      - grafana-data:/var/lib/grafana
      - ./grafana/provisioning:/etc/grafana/provisioning:ro
      - ./grafana/dashboards:/var/lib/grafana/dashboards:ro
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

Dans le service `grafana`, deux lignes sont nouvelles : le montage `./grafana/dashboards:/var/lib/grafana/dashboards:ro` et la variable `GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH`, qui fait afficher le dashboard de l'atelier à la connexion. Le fournisseur de dashboards déclare ce même chemin :

```yaml
apiVersion: 1

providers:
  - name: atelier04
    orgId: 1
    folder: Atelier 04
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    allowUiUpdates: false
    options:
      path: /var/lib/grafana/dashboards
```

`folder: Atelier 04` range les dashboards dans un dossier Grafana du même nom, et `updateIntervalSeconds: 10` relit le dossier toutes les 10 secondes : un JSON modifié est repris sans redémarrer Grafana.

### 4.3 Flask : deux attributs stables et des routes de simulation

Le dashboard filtre et regroupe les spans HTTP par route et par code de réponse. Les attributs produits par l'instrumentation automatique pour cela (`http.route`, `http.status_code`, ou leurs noms plus récents) varient selon la version de la bibliothèque. Plutôt que de dépendre de cette version, `app/flask_app.py` ajoute deux attributs dont le nom est fixé par le projet :

```python
    @app.after_request
    def enrichir_span_http(reponse):
        span = trace.get_current_span()
        contexte = span.get_span_context()
        if contexte.is_valid:
            reponse.headers["X-Trace-Id"] = format(contexte.trace_id, "032x")
            route = request.url_rule.rule if request.url_rule is not None else "inconnue"
            span.set_attribute("app.http.route", route)
            span.set_attribute("app.http.status_code", reponse.status_code)
        return reponse
```

- `app.http.route` contient le **modèle** de la route (`/commandes/<int:commande_id>`), pas l'URL réelle : toutes les requêtes `/commandes/1001`, `/commandes/1002`... sont regroupées. Un attribut contenant l'URL réelle créerait une série par commande (explosion de cardinalité).
- `app.http.status_code` est un entier : les comparaisons `>= 400` fonctionnent.
- Une URL qui ne correspond à aucune route reçoit la valeur `inconnue`.

Le hook s'exécute pendant que le span serveur créé par `FlaskInstrumentor` est encore actif, comme pour l'en-tête `X-Trace-Id` de l'atelier 03.

Deux routes de laboratoire servent à provoquer des incidents (actives si `APP_SIMULATION=1`, valeur par défaut) :

| Route | Effet | Visible dans le dashboard |
|---|---|---|
| `GET /simuler/erreur` | Lève une exception : réponse HTTP 500 | Panneaux « Erreurs serveur (5xx) », « Traces en erreur » |
| `GET /simuler/lent?ms=800` | Attend `ms` millisecondes (0 à 2000) | Panneaux de latence p95 |

> Ces routes sont réservées au laboratoire. Elles ne doivent pas exister en production : désactivez-les avec `APP_SIMULATION=0`.

---

## 5. Démarrer la pile et vérifier les métriques TraceQL

### 5.1 Démarrer

```bash
cd infra
docker compose up -d
docker compose ps
cd ..
bash scripts/02_verifier_pile.sh
```

**Contrôle** : le script contrôle Grafana, Tempo, Loki, l'interface d'Alloy, les ports OTLP, et que le dashboard d'uid `atelier04-python-flask` est bien provisionné. Se termine par `Pile operationnelle.` Si Tempo n'est pas prêt, attendez 15 secondes et relancez. Si Tempo ne démarre pas, lisez `docker compose logs tempo` : une erreur de configuration y est signalée (chapitre 10).

### 5.2 Lancer Flask en mode OTLP

Terminal 1 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python -m app.flask_app
```

### 5.3 Générer du trafic

Terminal 2 :

```bash
source .venv/bin/activate
source scripts/env_otlp.sh
python scripts/03_generer_trafic.py --scenario normal --duree 180 --rps 3 --avec-demo
```

Le script envoie environ 3 requêtes par seconde à l'API pendant 3 minutes, mélange lectures, créations et erreurs courantes (404, 400, 409), et lance `app.demo` toutes les 10 secondes pour alimenter le service `atelier03-demo`. Il affiche à la fin le nombre de réponses par code HTTP.

### 5.4 Vérifier que Tempo calcule des métriques

Pendant ou juste après le trafic :

```bash
python scripts/04_verifier_metriques_tempo.py --service atelier03-flask
python scripts/04_verifier_metriques_tempo.py --service atelier03-demo
```

Le script interroge l'API de métriques de Tempo (`/api/metrics/query_range`) avec trois requêtes : débit global, débit par nom de span, latence p95. Résultat attendu :

```text
  [OK ] debit global           1 serie(s), 20 point(s), 18 point(s) non nuls
  [OK ] debit par nom de span  9 serie(s), 180 point(s), 120 point(s) non nuls
  [OK ] latence p95            1 serie(s), 20 point(s), 18 point(s) non nuls

Les metriques TraceQL fonctionnent pour le service atelier03-flask.
```

(Nombres illustratifs.) Si Tempo répond `localblocks processor not found`, le script le signale et indique le bloc `overrides` à vérifier.

### 5.5 Construire un panneau à la main dans Explore

Avant d'ouvrir le dashboard, produisez une requête de métriques vous-même :

1. Ouvrez `http://localhost:3000` (admin / admin), puis **Explore**.
2. Choisissez la source `Tempo-Formation`, onglet **TraceQL**.
3. Saisissez :

```text
{ resource.service.name = "atelier03-flask" && kind = server } | rate() by (span.app.http.route)
```

4. Réglez la période sur **Last 15 minutes** et cliquez **Run query**.
5. Ouvrez **Metrics options** : vous y trouvez le pas (`Step`) des séries et le type de requête (plage ou instantanée). Laissez la plage.
6. Vous obtenez une courbe par route. Remplacez ensuite `rate()` par `quantile_over_time(duration, .95)` et relancez : l'unité devient la seconde.
7. Cliquez **Add to dashboard** (ou le bouton équivalent) pour envoyer cette requête dans un panneau d'un dashboard nouveau.

**Interpréter** : vous venez de faire à la main ce que le générateur fera pour 20 panneaux. Dans le panneau, ouvrez **Edit** puis **Inspect > Panel JSON** : vous voyez le JSON de la cible, avec `queryType`, `query` et le type de métriques. Comparez-le avec le JSON généré (6.3) : les champs doivent être semblables. Si le nom d'un champ diffère dans votre version de Grafana, le générateur est à adapter à ce nom (chapitre 10).

---

## 6. Le dashboard comme du code

### 6.1 Le générateur

`dashboard/construire.py` produit le JSON du dashboard. Lisez-le en entier une première fois, puis suivez les explications.

```python
"""Generateur du dashboard Grafana « Atelier 04 - Observabilite Python / Flask ».

Le dashboard est du code : ce module produit le fichier JSON charge par Grafana au demarrage
(provisionnement). Utilisation, depuis la racine du projet :

    python -m dashboard.construire            # ecrit infra/grafana/dashboards/atelier04-python-flask.json
    python -m dashboard.construire --stdout   # affiche le JSON sans ecrire

Toutes les requetes sont du TraceQL envoye a la datasource Tempo (uid ``tempo``). Les requetes de
metriques (rate, quantile_over_time, ...) exigent l'option ``local-blocks`` de Tempo (voir tempo.yaml).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DS = {"type": "tempo", "uid": "tempo"}
UID = "atelier04-python-flask"
TITRE = "Atelier 04 - Observabilite Python / Flask (Tempo)"
SORTIE = Path(__file__).resolve().parent.parent / "infra" / "grafana" / "dashboards" / "atelier04-python-flask.json"
LARGEUR = 24

SERVICES = ["atelier03-flask", "atelier03-demo"]
ROUTES = ["/", "/health", "/clients", "/clients/<int:client_id>", "/commandes",
          "/commandes/<int:commande_id>", "/simuler/erreur", "/simuler/lent", "inconnue"]
OPERATIONS = [
    "lister_clients", "recuperer_client", "rechercher_client", "creer_client", "valider_client",
    "verifier_unicite_email", "enregistrer_client", "lister_commandes", "recuperer_commande",
    "rechercher_commande", "verifier_statut", "calculer_montant", "creer_commande",
    "valider_commande_entree", "verifier_client_actif", "enregistrer_commande",
    "commande_traitement", "reception_commande", "verifier_stock", "calculer_total", "valider_commande",
]
TYPES_COMMANDE = ["standard", "express"]

# ------------------------------------------------------------------ conditions TraceQL reutilisables
SERVICE = 'resource.service.name =~ "${service:pipe}"'
ROUTE = 'span.app.http.route =~ "${route:pipe}"'
OPERATION = 'name =~ "${operation:pipe}"'
TYPE_COMMANDE = 'span.commande.type =~ "${type_commande:pipe}"'
DUREE_MIN = "duration >= ${duree_min}"
STATUT_MIN = "span.app.http.status_code >= ${statut_min}"
SERVEUR = "kind = server"
INTERNE = "kind = internal"
SERVICE_DEMO = 'resource.service.name = "atelier03-demo"'

HTTP_BASE = [SERVICE, SERVEUR, ROUTE]
HTTP_FILTRE = HTTP_BASE + [STATUT_MIN, DUREE_MIN]


def selecteur(conditions):
    """Assemble des conditions en un selecteur TraceQL : { a && b }."""
    return "{ " + " && ".join(conditions) + " }"


# ------------------------------------------------------------------ cibles (requetes)
def cible_metrique(requete, ref="A"):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete,
            "metricsQueryType": "range", "limit": 20, "filters": []}


def cible_table(requete, genre="traces", ref="A", limite=20):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete,
            "tableType": genre, "limit": limite, "filters": []}


def cible_trace(requete="${trace_id}", ref="A"):
    return {"datasource": DS, "refId": ref, "queryType": "traceql", "query": requete, "limit": 20, "filters": []}


# ------------------------------------------------------------------ panneaux
def _seuils(etapes):
    return {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in etapes]}


def stat(titre, requete, unite="short", decimales=None, calcul="mean", seuils=None, description=""):
    defauts = {"unit": unite, "color": {"mode": "thresholds"},
               "thresholds": _seuils(seuils or [("green", None)])}
    if decimales is not None:
        defauts["decimals"] = decimales
    return {"type": "stat", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_metrique(requete)],
            "fieldConfig": {"defaults": defauts, "overrides": []},
            "options": {"reduceOptions": {"calcs": [calcul], "fields": "", "values": False},
                        "colorMode": "value", "graphMode": "area", "textMode": "auto", "justifyMode": "auto"}}


def serie(titre, requete, unite="short", style="line", empile=False, description="", repeter=None):
    panneau = {"type": "timeseries", "title": titre, "description": description, "datasource": DS,
               "targets": [cible_metrique(requete)],
               "fieldConfig": {"defaults": {"unit": unite, "color": {"mode": "palette-classic"},
                                            "custom": {"drawStyle": style, "lineWidth": 1, "fillOpacity": 40 if style == "bars" else 10,
                                                       "showPoints": "never", "spanNulls": False,
                                                       "stacking": {"mode": "normal" if empile else "none", "group": "A"}}},
                               "overrides": []},
               "options": {"legend": {"displayMode": "table", "placement": "bottom", "showLegend": True, "calcs": ["mean", "max"]},
                           "tooltip": {"mode": "multi", "sort": "desc"}}}
    if repeter:
        panneau.update({"repeat": repeter, "repeatDirection": "h", "maxPerRow": 2})
    return panneau


def tableau(titre, requete, genre="traces", description=""):
    return {"type": "table", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_table(requete, genre)],
            "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}, "inspect": False}}, "overrides": []},
            "options": {"showHeader": True, "cellHeight": "sm"}}


def panneau_trace(titre, description=""):
    return {"type": "traces", "title": titre, "description": description, "datasource": DS,
            "targets": [cible_trace()], "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}


def texte(titre, markdown):
    return {"type": "text", "title": titre, "options": {"mode": "markdown", "content": markdown},
            "fieldConfig": {"defaults": {}, "overrides": []}}


# ------------------------------------------------------------------ variables
def variable_custom(nom, label, valeurs, defaut=None, multi=False, tout=False, description=""):
    options = []
    if tout:
        options.append({"selected": defaut is None, "text": "All", "value": "$__all"})
    for valeur in valeurs:
        choisi = (valeur == defaut) if defaut is not None else (not tout and valeur == valeurs[0])
        options.append({"selected": choisi, "text": valeur, "value": valeur})
    if defaut is None and tout:
        courant = {"selected": True, "text": ["All"] if multi else "All", "value": ["$__all"] if multi else "$__all"}
    else:
        valeur = defaut if defaut is not None else valeurs[0]
        courant = {"selected": True, "text": [valeur] if multi else valeur, "value": [valeur] if multi else valeur}
    variable = {"type": "custom", "name": nom, "label": label, "description": description, "hide": 0,
                "query": ",".join(valeurs), "multi": multi, "includeAll": tout, "current": courant,
                "options": options, "skipUrlSync": False}
    if tout:
        variable["allValue"] = ".*"
    return variable


def variable_texte(nom, label, description=""):
    return {"type": "textbox", "name": nom, "label": label, "description": description, "hide": 0, "query": "",
            "current": {"selected": False, "text": "", "value": ""},
            "options": [{"selected": True, "text": "", "value": ""}], "skipUrlSync": False}


def variables():
    return [
        variable_custom("service", "Service", SERVICES, multi=True, tout=True,
                        description="Services instrumentes. Plusieurs choix possibles ; All = tous."),
        variable_custom("route", "Route HTTP", ROUTES, multi=True, tout=True,
                        description="Route Flask (attribut app.http.route). Concerne les panneaux HTTP."),
        variable_custom("operation", "Operation metier", OPERATIONS, multi=True, tout=True,
                        description="Nom du span metier. Concerne les panneaux de la section metier."),
        variable_custom("type_commande", "Type de commande", TYPES_COMMANDE, multi=True, tout=True,
                        description="Attribut commande.type du programme de traitement de commande."),
        variable_custom("statut_min", "Code HTTP minimal", ["0", "400", "500"], defaut="0",
                        description="0 = toutes les reponses ; 400 = erreurs client et serveur ; 500 = erreurs serveur."),
        variable_custom("duree_min", "Duree minimale", ["0ms", "50ms", "100ms", "200ms", "500ms"], defaut="0ms",
                        description="Ne garde que les spans plus longs que cette duree."),
        variable_texte("trace_id", "Trace ID", "Coller un identifiant de trace (en-tete X-Trace-Id) pour l'afficher en bas du dashboard."),
    ]


# ------------------------------------------------------------------ mise en page
GUIDE = """**Comment lire ce dashboard**

- Les **variables** en haut filtrent les requetes : service, route, operation metier, type de commande, code HTTP minimal, duree minimale.
- Les panneaux de **debit, d'erreurs et de latence** sont des *metriques calculees a la volee a partir des traces* (TraceQL metrics) : `rate()`, `quantile_over_time()`...
- Le panneau **Latence p95 par operation** est *repete* pour chaque service selectionne.
- Les **tableaux de traces** listent des traces reelles : cliquer un identifiant ouvre la trace.
- Pour examiner une trace ici meme, coller son identifiant (en-tete `X-Trace-Id`) dans la variable **Trace ID**.
- Fenetre de temps : 3 heures au maximum pour les panneaux de metriques.
"""


def construire():
    ligne = []

    def rang(titre, panneaux):
        ligne.append((titre, panneaux))

    rang("Guide", [(texte("Guide de lecture", GUIDE), 24, 5)])
    rang("Vue d'ensemble HTTP (service Flask)", [
        (stat("Requetes HTTP / s", selecteur(HTTP_FILTRE) + " | rate()", "reqps", 2,
              description="Debit de spans serveur correspondant aux filtres."), 4, 4),
        (stat("Erreurs serveur (5xx) / s", selecteur(HTTP_BASE + ["span.app.http.status_code >= 500"]) + " | rate()", "reqps", 2,
              seuils=[("green", None), ("red", 0.001)]), 4, 4),
        (stat("Erreurs client (4xx) / s", selecteur(HTTP_BASE + ["span.app.http.status_code >= 400", "span.app.http.status_code < 500"]) + " | rate()", "reqps", 2,
              seuils=[("green", None), ("orange", 0.05)]), 4, 4),
        (stat("Latence p50", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .5)", "s", 3), 4, 4),
        (stat("Latence p95", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .95)", "s", 3,
              seuils=[("green", None), ("orange", 0.2), ("red", 0.5)]), 4, 4),
        (stat("Latence max", selecteur(HTTP_FILTRE) + " | max_over_time(duration)", "s", 3, calcul="max"), 4, 4),
    ])
    rang("Trafic HTTP par route et par code", [
        (serie("Debit par route (req/s)", selecteur(HTTP_FILTRE) + " | rate() by (span.app.http.route)", "reqps"), 12, 8),
        (serie("Debit par code HTTP (req/s)", selecteur(HTTP_FILTRE) + " | rate() by (span.app.http.status_code)", "reqps",
               style="bars", empile=True), 12, 8),
        (serie("Latence p95 par route", selecteur(HTTP_FILTRE) + " | quantile_over_time(duration, .95) by (span.app.http.route)", "s"), 12, 8),
        (serie("Erreurs (code >= 400) par route (req/s)", selecteur(HTTP_BASE + ["span.app.http.status_code >= 400"]) + " | rate() by (span.app.http.route)", "reqps",
               style="bars", empile=True), 12, 8),
    ])
    rang("Traitements metier (spans internes)", [
        (serie("Latence p95 par operation - ${service}",
               selecteur([SERVICE, INTERNE, OPERATION, DUREE_MIN]) + " | quantile_over_time(duration, .95) by (name)", "s",
               description="Panneau repete pour chaque service selectionne.", repeter="service"), 12, 8),
    ])
    rang("Operations et commandes", [
        (serie("Appels par operation (par seconde)", selecteur([SERVICE, INTERNE, OPERATION]) + " | rate() by (name)", "ops"), 12, 8),
        (serie("Commandes traitees par type (programme demo)",
               selecteur([SERVICE_DEMO, 'name = "commande_traitement"', TYPE_COMMANDE]) + " | count_over_time() by (span.commande.type)", "short",
               style="bars", empile=True), 12, 8),
        (serie("Montant moyen par type de commande",
               selecteur([SERVICE_DEMO, 'name = "commande_traitement"', TYPE_COMMANDE]) + " | avg_over_time(span.commande.montant) by (span.commande.type)",
               "currencyEUR"), 16, 8),
        (stat("Commandes refusees (stock)",
              selecteur([SERVICE_DEMO, 'name = "commande_traitement"', "status = error"]) + " | count_over_time()", "short", 0, calcul="sum",
              seuils=[("green", None), ("red", 1)]), 8, 8),
    ])
    rang("Traces a examiner", [
        (tableau("Traces recentes", selecteur([SERVICE, DUREE_MIN]), "traces",
                 "Cliquer l'identifiant pour ouvrir la trace."), 24, 8),
        (tableau("Traces en erreur", selecteur([SERVICE, "status = error"]), "traces"), 12, 8),
        (tableau("Spans metier les plus lents (> 100 ms)", selecteur([SERVICE, INTERNE, "duration > 100ms"]), "spans"), 12, 8),
    ])
    rang("Investigation d'une trace", [
        (panneau_trace("Trace selectionnee (variable Trace ID)",
                       "Renseigner la variable Trace ID avec l'identifiant d'une trace, par exemple celui de l'en-tete X-Trace-Id."), 24, 14),
    ])

    panneaux = []
    ident = 1
    y = 0
    for titre, contenu in ligne:
        panneaux.append({"id": ident, "type": "row", "title": titre, "collapsed": False, "panels": [],
                         "gridPos": {"x": 0, "y": y, "w": LARGEUR, "h": 1}})
        ident += 1
        y += 1
        x = 0
        hauteur_ligne = 0
        for panneau, largeur, hauteur in contenu:
            if x + largeur > LARGEUR:
                x = 0
                y += hauteur_ligne
                hauteur_ligne = 0
            panneau = dict(panneau)
            panneau["id"] = ident
            panneau["gridPos"] = {"x": x, "y": y, "w": largeur, "h": hauteur}
            panneaux.append(panneau)
            ident += 1
            x += largeur
            hauteur_ligne = max(hauteur_ligne, hauteur)
        y += hauteur_ligne

    return {
        "uid": UID, "title": TITRE, "tags": ["atelier04", "opentelemetry", "tempo", "traceql"],
        "timezone": "browser", "editable": True, "graphTooltip": 1, "schemaVersion": 39, "version": 1,
        "refresh": "30s", "time": {"from": "now-30m", "to": "now"},
        "description": "Dashboard dynamique construit depuis les traces de l'atelier 03 (Python, Flask, Tempo).",
        "annotations": {"list": []},
        "links": [{"title": "Explore (Tempo)", "type": "link", "icon": "external link", "url": "/explore", "targetBlank": True}],
        "templating": {"list": variables()},
        "panels": panneaux,
    }


def ajouter_en_bas(dashboard, panneau, largeur=LARGEUR, hauteur=8, x=0):
    """Ajoute un panneau sous tous les autres (utile aux exercices). Retourne le panneau ajoute."""
    panneau = dict(panneau)
    panneau["id"] = max(p["id"] for p in dashboard["panels"]) + 1 if dashboard["panels"] else 1
    bas = max((p["gridPos"]["y"] + p["gridPos"]["h"] for p in dashboard["panels"]), default=0)
    panneau["gridPos"] = {"x": x, "y": bas, "w": largeur, "h": hauteur}
    dashboard["panels"].append(panneau)
    return panneau


def dashboard_vide(uid, titre, liste_variables=None, depuis="now-30m"):
    """Squelette de dashboard provisionnable, avec les memes reglages que le dashboard principal."""
    return {"uid": uid, "title": titre, "tags": ["atelier04", "exercice"], "timezone": "browser", "editable": True,
            "graphTooltip": 1, "schemaVersion": 39, "version": 1, "refresh": "30s",
            "time": {"from": depuis, "to": "now"}, "annotations": {"list": []}, "links": [],
            "templating": {"list": liste_variables or []}, "panels": []}


def serialiser(dashboard):
    return json.dumps(dashboard, indent=2, ensure_ascii=False) + "\n"


def ecrire(chemin=SORTIE):
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(serialiser(construire()), encoding="utf-8")
    return chemin


def main(argv=None):
    parser = argparse.ArgumentParser(description="Genere le dashboard Grafana de l'atelier 04")
    parser.add_argument("--stdout", action="store_true", help="affiche le JSON au lieu d'ecrire le fichier")
    parser.add_argument("--sortie", default=str(SORTIE), help="fichier de sortie")
    arguments = parser.parse_args(argv)
    if arguments.stdout:
        sys.stdout.write(serialiser(construire()))
        return 0
    chemin = ecrire(arguments.sortie)
    print("Dashboard ecrit :", chemin)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

### 6.2 Explication du générateur

**Les conditions réutilisables** (`SERVICE`, `ROUTE`, `OPERATION`, `TYPE_COMMANDE`, `DUREE_MIN`, `STATUT_MIN`) sont des morceaux de sélecteur TraceQL qui contiennent des variables. La fonction `selecteur([...])` les assemble avec `&&`. Une condition est écrite une seule fois : modifier `SERVICE` modifie tous les panneaux.

**Les cibles** (`cible_metrique`, `cible_table`, `cible_trace`) décrivent une requête envoyée à Tempo :

| Type | Champs particuliers | Panneaux |
|---|---|---|
| Métriques | `metricsQueryType: "range"` : série temporelle | `stat` et `timeseries` |
| Table | `tableType: "traces"` ou `"spans"` : liste de traces ou de spans | `table` |
| Trace | requête `${trace_id}` : une trace par son identifiant | `traces` |

**Les panneaux** : `stat` (un nombre, avec seuils de couleur), `serie` (courbe ou barres), `tableau`, `panneau_trace` et `texte`. La fonction `serie` accepte `repeter="service"`, qui ajoute `repeat` et `maxPerRow` : c'est la répétition de panneau.

**Les variables** : `variable_custom` génère la liste `options` à partir des valeurs et marque la valeur courante. Avec `tout=True`, elle ajoute l'option « All » et la valeur `allValue: ".*"`.

**La mise en page** : `construire()` déclare les rangées (`rang`) puis calcule les positions. Chaque panneau reçoit sa largeur (sur 24 colonnes) et sa hauteur ; le code range les panneaux de gauche à droite, passe à la ligne quand 24 colonnes sont atteintes, et insère un panneau de type `row` avant chaque section.

### 6.3 Les requêtes du dashboard

| Panneau | Requête (conditions abrégées) |
|---|---|
| Requêtes HTTP / s | `{ service && kind = server && route && code >= $statut_min && duration >= $duree_min } \| rate()` |
| Erreurs serveur (5xx) / s | `{ service && kind = server && route && span.app.http.status_code >= 500 } \| rate()` |
| Latence p95 | `{ …mêmes filtres… } \| quantile_over_time(duration, .95)` |
| Débit par route | `… \| rate() by (span.app.http.route)` |
| Débit par code HTTP | `… \| rate() by (span.app.http.status_code)` |
| Latence p95 par opération — service | `{ service && kind = internal && name =~ operation && duration >= … } \| quantile_over_time(duration, .95) by (name)` |
| Commandes traitées par type | `{ service = "atelier03-demo" && name = "commande_traitement" && type } \| count_over_time() by (span.commande.type)` |
| Montant moyen par type | `… \| avg_over_time(span.commande.montant) by (span.commande.type)` |
| Commandes refusées (stock) | `{ … && status = error } \| count_over_time()` |
| Traces récentes, en erreur, spans lents | Sélecteur seul, sans fonction : résultat sous forme de table |

Pourquoi `kind = server` et `kind = internal` ? Le premier désigne les spans de requête HTTP créés par Flask, le second les spans métier de `metier.py` et de `demo.py`. Ils ne se mélangent donc pas : un débit de requêtes ne compte pas les opérations internes.

### 6.4 Générer, valider, régénérer

```bash
python -m dashboard.construire
python -m dashboard.valider
```

La première commande réécrit `infra/grafana/dashboards/atelier04-python-flask.json`. Grafana le reprend en moins de 10 secondes. La seconde vérifie le fichier sans Grafana :

| Contrôle | Exemple d'erreur détectée |
|---|---|
| Champs obligatoires, identifiants de panneaux uniques | Deux panneaux avec le même `id` |
| Mise en page dans la grille de 24 colonnes, sans chevauchement | Deux panneaux au même endroit |
| Toute variable utilisée est définie, toute variable définie est utilisée | `${inconnue}` ou variable orpheline |
| Variables custom cohérentes (options = valeurs, `allValue` avec All) | Options différentes de la requête |
| Datasource connue du provisionnement | `uid` autre que `tempo` |
| Syntaxe de base TraceQL : accolades, parenthèses, guillemets | Accolade manquante |
| `status = error` et non `status = "error"` | Mot clé entre guillemets |
| Panneaux de métriques : une fonction de métriques ; tableaux : aucune | Tableau avec `rate()` |
| Répétition sur une variable à choix multiple | `repeat` sur une variable simple |
| Fenêtre de temps par défaut ≤ 3 heures | `now-12h` |

**Ce que le validateur ne fait pas** : il n'analyse pas la grammaire complète de TraceQL et ne parle pas à Tempo. Une requête peut être acceptée par le validateur et refusée par Tempo. Les tests du projet vérifient que chaque règle détecte bien sa faute :

```bash
python -m unittest discover -s tests -v
```

---

## 7. Utiliser le dashboard

### 7.1 Ouvrir le dashboard

Avec Flask et le trafic actifs (étapes 5.2 et 5.3), ouvrez `http://localhost:3000`. Le dashboard s'affiche comme page d'accueil. Sinon, **Dashboards** puis le dossier **Atelier 04**.

Réglez en haut à droite la période sur **Last 15 minutes** et laissez le rafraîchissement automatique de 30 secondes.

### 7.2 Les sections

| Section | Contenu | Lecture |
|---|---|---|
| Guide | Rappel d'utilisation | — |
| Vue d'ensemble HTTP | 6 indicateurs : débit, erreurs 5xx et 4xx par seconde, latences p50, p95, max | État global du service Flask |
| Trafic HTTP par route et par code | 4 courbes | Quelle route est sollicitée, lente, en erreur |
| Traitements métier | Latence p95 par opération, **répétée par service** | Quelle étape métier ralentit |
| Opérations et commandes | Appels par opération ; commandes par type ; montant moyen ; commandes refusées | Activité métier |
| Traces à examiner | Traces récentes, traces en erreur, spans lents | Passer de la métrique à des traces réelles |
| Investigation | Une trace complète, choisie par la variable Trace ID | Cascade de spans |

### 7.3 Les variables en action

| Variable | Type | Effet |
|---|---|---|
| Service | Choix multiple, All | Limite tous les panneaux aux services cochés ; répète le panneau « Latence p95 par opération » |
| Route HTTP | Choix multiple, All | Limite les panneaux HTTP à des routes précises |
| Opération métier | Choix multiple, All | Limite les panneaux de la section métier |
| Type de commande | Choix multiple, All | Limite les panneaux sur les commandes du programme demo |
| Code HTTP minimal | Choix unique : 0, 400, 500 | Ne garde que les réponses au-dessus de ce code |
| Durée minimale | Choix unique : 0 ms à 500 ms | Ne garde que les spans plus longs |
| Trace ID | Texte libre | Affiche la trace dans le dernier panneau |

### 7.4 Manipulations guidées

**M1 — Le choix « All » et la sélection multiple.** Laissez Service sur All : vérifiez que le panneau « Latence p95 par opération » est répété deux fois (`atelier03-flask` et `atelier03-demo`). Décochez All et cochez seulement `atelier03-flask` : un seul panneau reste, et les autres panneaux changent de valeur. **Interpréter** : si les panneaux affichent « No data » avec All, la substitution de `${service:pipe}` par `.*` ne fonctionne pas dans votre version de Grafana : voir le chapitre 10.

**M2 — Filtrer une route.** Dans Route HTTP, décochez All et choisissez `/commandes/<int:commande_id>`. Le panneau « Débit par route » ne montre plus qu'une courbe ; les indicateurs du haut se recalculent sur cette route.

**M3 — Ne garder que les erreurs.** Réglez Code HTTP minimal sur 400. Le panneau « Débit par code HTTP » ne montre plus que 404, 400 et 409 ; le panneau « Requêtes HTTP / s » compte uniquement les réponses d'erreur.

**M4 — Ne garder que les lenteurs.** Réglez Durée minimale sur 100ms. Comparez avec 0ms : les latences p50 et p95 remontent, car les spans courts sont exclus du calcul. **Interpréter** : un filtre de durée change la population mesurée, pas seulement l'affichage ; ne comparez pas des percentiles calculés avec des filtres différents.

**M5 — Les opérations métier.** Dans Opération métier, ne gardez que `rechercher_commande`, `verifier_statut` et `calculer_montant`. Les panneaux « Latence p95 par opération » et « Appels par opération » se limitent à ces spans.

**M6 — Du chiffre à la trace.** Dans « Traces en erreur », cliquez l'identifiant d'une trace : elle s'ouvre. Copiez l'identifiant, collez-le dans la variable Trace ID : le dernier panneau affiche la cascade des spans dans le dashboard. **Interpréter** : une requête à `/clients/9999` produit une trace où le span `rechercher_client` est en erreur alors que le span HTTP reste sans erreur : la réponse 404 est une erreur client, pas serveur.

### 7.5 Injecter un incident

Les scénarios du générateur de trafic produisent des signatures différentes :

```bash
python scripts/03_generer_trafic.py --scenario erreurs --duree 120 --rps 4
python scripts/03_generer_trafic.py --scenario lent --duree 120 --rps 3
python scripts/03_generer_trafic.py --scenario mixte --duree 180 --rps 4 --avec-demo
```

| Scénario | Signature attendue dans le dashboard |
|---|---|
| `normal` | Débit stable ; p95 de quelques dizaines de millisecondes ; quelques 404, 400, 409 |
| `erreurs` | Les débits 4xx montent ; des 5xx apparaissent (`/simuler/erreur`) ; l'indicateur 5xx passe au rouge |
| `lent` | La route `/simuler/lent` domine la latence p95 ; l'indicateur p95 passe à l'orange ou au rouge (seuils 0,2 s et 0,5 s) |
| `mixte` | Un mélange des trois |

### 7.6 Arrêter

```bash
bash scripts/arreter_pile.sh
```

Ajoutez `--supprimer-donnees` pour supprimer aussi les traces et la base de Grafana.

---

## 8. Lire le dashboard : du symptôme à la cause

Le chemin d'investigation type, que vous rejouez avec le scénario `mixte` :

1. **Constater.** L'indicateur « Latence p95 » est rouge. Il dit qu'une partie des requêtes dépasse 0,5 s, pas laquelle.
2. **Localiser.** « Latence p95 par route » montre quelle route porte le pic : `/simuler/lent`.
3. **Vérifier le périmètre.** « Débit par route » indique si cette route est fréquente. Une route lente mais rare pèse peu sur l'expérience.
4. **Chercher la cause métier.** « Latence p95 par opération » du service Flask indique si une opération interne ralentit. Pour `/simuler/lent`, aucune opération métier n'est concernée : la lenteur est dans la route elle-même. Une lenteur de `/commandes/<id>` serait au contraire visible dans `rechercher_commande`.
5. **Prendre un exemple.** Réglez Durée minimale sur 500ms. Le tableau « Traces récentes » ne contient plus que des traces lentes. Ouvrez-en une.
6. **Confirmer.** Dans la cascade, repérez le span le plus long et ses attributs (`app.http.route`, `app.http.status_code`).

Même démarche pour les erreurs : indicateur 5xx, route concernée, tableau « Traces en erreur », span en erreur, événement `exception` du span.

---

## 9. Limites et prolongements

- **Pas de pourcentage d'erreurs.** Avec Tempo 2.9, aucune expression ne divise une requête par une autre. Le dashboard affiche des débits d'erreurs (par seconde) à côté du débit total. Les versions récentes de Tempo documentent des expressions arithmétiques de la forme `100 * ({status=error} | count_over_time()) / ({} | count_over_time())`. Avec une telle version, un panneau « Taux d'erreurs (%) » devient possible.
- **Fenêtre de 3 heures.** Les panneaux de métriques refusent des périodes plus longues avec cette version. Pour de l'historique, on utilise des métriques stockées (Prometheus ou Mimir) alimentées par le metrics-generator de Tempo (processeur `span-metrics`).
- **Calcul coûteux.** Chaque panneau lance une requête sur les blocs de traces. Beaucoup de panneaux et un rafraîchissement court chargent Tempo : le rafraîchissement du dashboard est de 30 secondes.
- **Variables custom.** Les listes de services, routes et opérations sont écrites dans le générateur. Un nouveau service n'apparaît pas tout seul. Selon votre version de Grafana, l'éditeur de variables peut proposer pour Tempo un type de requête qui lit les valeurs d'un attribut ; à vérifier dans l'éditeur, car le générateur de l'atelier n'en dépend pas.
- **Pas d'alerte.** Le dashboard n'alerte personne. L'alerte sur une requête de métriques est une extension naturelle.
- **Pas de heatmap.** `histogram_over_time` existe mais sa visualisation demande un réglage de panneau propre à votre version de Grafana ; elle n'est pas fournie.
- **Exemplars.** Les requêtes de métriques peuvent rattacher des traces exemplaires aux points d'une courbe, avec un réglage côté Tempo. Non utilisé ici.

---

## 10. Diagnostic et dépannage

Format : symptôme, cause probable, diagnostic, correction, résultat attendu.

### 10.1 `localblocks processor not found`

- **Symptôme** : les panneaux de métriques affichent une erreur ; le script `04` signale `localblocks processor not found`.
- **Cause** : le bloc `overrides` de `tempo.yaml` n'est pas pris en compte.
- **Diagnostic** : `docker compose -f infra/docker-compose.yml exec tempo cat /etc/tempo/tempo.yaml | grep -A4 overrides` ; `docker compose logs tempo | tail`.
- **Correction** : vérifier `overrides.defaults.metrics_generator.processors: [local-blocks]`, puis `cd infra && docker compose up -d --force-recreate tempo`.
- **Résultat attendu** : `python scripts/04_verifier_metriques_tempo.py --service atelier03-flask` affiche `[OK ]`.

### 10.2 Tempo ne démarre pas après la modification

- **Symptôme** : le conteneur `tempo` redémarre ; `docker compose ps` indique `Restarting`.
- **Cause** : option de configuration refusée par votre version (nom de clé, indentation).
- **Diagnostic** : `docker compose logs tempo | head -30` : l'erreur de lecture de configuration nomme la clé.
- **Correction** : corriger la clé ; en dernier recours, retirer `traces_storage` puis `storage` du bloc `metrics_generator` et relancer, en gardant `processor` et `overrides`.
- **Résultat attendu** : `curl http://127.0.0.1:3200/ready` répond `ready`.

### 10.3 Dashboard absent dans Grafana

- **Symptôme** : le dossier « Atelier 04 » n'existe pas ou est vide.
- **Cause** : fournisseur non lu, chemin erroné, JSON invalide.
- **Diagnostic** : `docker compose logs grafana | grep -i -E 'provision|dashboard'` ; `ls infra/grafana/dashboards` ; `python -m dashboard.valider`.
- **Correction** : régénérer (`python -m dashboard.construire`) ; vérifier que `dashboards.yaml` et le montage ciblent `/var/lib/grafana/dashboards`.
- **Résultat attendu** : `bash scripts/02_verifier_pile.sh` affiche `[OK]` pour le dashboard.

### 10.4 Panneaux « No data »

- **Symptôme** : tous les panneaux de métriques sont vides.
- **Causes** : pas de trafic, mauvaise période, Flask en mode console, trafic trop récent.
- **Diagnostic** : `echo $OTEL_EXPORTER` dans le terminal de Flask ; `python scripts/04_verifier_metriques_tempo.py --service atelier03-flask` ; recherche du service dans Explore (Tempo) ; période de 15 minutes.
- **Correction** : relancer Flask avec `source scripts/env_otlp.sh`, générer du trafic, patienter 30 secondes.
- **Résultat attendu** : les panneaux se remplissent au prochain rafraîchissement.

### 10.5 « No data » seulement avec la sélection « All »

- **Symptôme** : les panneaux fonctionnent avec une valeur cochée, mais pas avec All.
- **Cause** : la valeur `.*` n'est pas substituée comme prévu avec le format `:pipe`.
- **Diagnostic** : ouvrir un panneau, **Inspect > Query** : lire la requête réellement envoyée.
- **Correction** : dans `dashboard/construire.py`, remplacer `${service:pipe}` par `${service:regex}` (ou `${service}`) dans les conditions concernées, régénérer et valider.
- **Résultat attendu** : la requête envoyée contient `=~ ".*"` ou la liste des valeurs, et les données reviennent.

### 10.6 Les séries sont absentes pour un panneau qui filtre sur un attribut

- **Symptôme** : panneaux HTTP vides alors que d'autres fonctionnent.
- **Cause** : les attributs `app.http.route` et `app.http.status_code` sont absents des spans (Flask lancé avec l'ancien code de l'atelier 03).
- **Diagnostic** : dans Explore, requête `{ resource.service.name = "atelier03-flask" && kind = server }` ; ouvrir une trace et chercher `app.http.route`.
- **Correction** : lancer Flask depuis le dossier de l'atelier 04, venv actif.
- **Résultat attendu** : les attributs apparaissent sur le span serveur.

### 10.7 Erreur « time range too long » ou équivalente

- **Symptôme** : les panneaux de métriques échouent quand la période dépasse 3 heures.
- **Cause** : limite `query_frontend.metrics.max_duration` de Tempo 2.9.
- **Correction** : réduire la période, ou relever la limite dans `tempo.yaml` (`query_frontend: metrics: max_duration: 6h`) en acceptant le coût des requêtes.
- **Résultat attendu** : les panneaux répondent pour la période choisie.

### 10.8 Le champ de requête de métriques n'est pas reconnu

- **Symptôme** : un panneau de métriques affiche une liste de traces au lieu d'une courbe, ou une erreur sur le type de requête.
- **Cause** : le nom de champ `metricsQueryType` du JSON diffère dans votre version de Grafana.
- **Diagnostic** : créer un panneau de métriques à la main (5.5), **Inspect > Panel JSON**, lire le nom du champ.
- **Correction** : adapter `cible_metrique` dans `dashboard/construire.py`, puis régénérer.
- **Résultat attendu** : les panneaux affichent des courbes.

### 10.9 Variable vide ou valeur par défaut incorrecte

- **Symptôme** : une liste déroulante est vide ou la valeur affichée n'est pas celle attendue.
- **Cause** : variable custom mal formée (valeur contenant une virgule, option courante hors liste).
- **Diagnostic** : `python -m dashboard.valider` signale `options différentes de la requête` ou `valeur courante hors options`.
- **Correction** : corriger la liste dans le générateur ; une valeur de variable ne peut pas contenir de virgule.
- **Résultat attendu** : le validateur répond `Dashboard conforme`.

### 10.10 Le panneau répété n'apparaît qu'une fois

- **Symptôme** : « Latence p95 par opération » n'est pas dupliqué.
- **Cause** : un seul service coché, ou variable non multiple.
- **Correction** : cocher plusieurs services ou All.
- **Résultat attendu** : un panneau par service.

### 10.11 Le panneau Trace n'affiche rien ou une erreur

- **Symptôme** : le dernier panneau est vide ou signale une requête invalide.
- **Causes** : variable Trace ID vide ; identifiant incorrect ; trace pas encore stockée ; version de Grafana qui attend un autre type de requête pour un identifiant.
- **Diagnostic** : tester l'identifiant dans Explore (Tempo, requête par identifiant de trace) ; `curl -s http://127.0.0.1:3200/api/traces/<identifiant>` : une réponse non vide prouve que Tempo possède la trace.
- **Correction** : coller un identifiant valide (32 caractères hexadécimaux) ; patienter quelques secondes.
- **Résultat attendu** : la cascade s'affiche.

### 10.12 Modification dans l'interface non enregistrée

- **Symptôme** : « Cannot save provisioned dashboard » ou perte des modifications au rechargement.
- **Cause** : `allowUiUpdates: false`.
- **Correction** : modifier le générateur, ou **Save as** pour enregistrer une copie, ou exporter le JSON du dashboard.
- **Résultat attendu** : la copie apparaît dans la liste des dashboards.

### 10.13 Ports déjà utilisés ou pile de l'atelier 03 active

- **Symptôme** : `docker compose up` signale un port occupé.
- **Diagnostic** : `bash scripts/00_verifier_prerequis.sh`.
- **Correction** : `bash scripts/arreter_pile.sh` dans l'atelier 03 ; `sudo systemctl stop grafana-server loki-formation alloy` pour les services natifs.
- **Résultat attendu** : tous les ports de la pile sont libres.

### 10.14 Le générateur de trafic ne joint pas Flask

- **Symptôme** : `Service injoignable`.
- **Cause** : Flask n'est pas lancé, ou écoute sur un autre port.
- **Correction** : `python -m app.flask_app` dans un autre terminal ; `--url http://127.0.0.1:5001` si `PORT=5001`.
- **Résultat attendu** : le script affiche le décompte des réponses.

---

## 11. Exercices

Les exercices 1 à 4 et 6 modifient le dashboard par le code ; l'exercice 5 est un diagnostic. Chaque exercice dispose d'une correction exécutable au chapitre 12.

### Exercice 1 — Ajouter un panneau

**Objectif** : ajouter un indicateur « Commandes express traitées ».

**Consignes** : dans `dashboard/construire.py`, ajouter à la rangée « Operations et commandes » un panneau `stat` qui compte les spans `commande_traitement` du service demo dont `span.commande.type` vaut `express`. Largeur 8, hauteur 4.

**Étapes**
1. Repérer la fonction `stat` et les conditions `SERVICE_DEMO`.
2. Écrire la requête avec `selecteur([...])` et `| count_over_time()`.
3. Ajouter le panneau à la liste de la rangée.
4. Régénérer et valider : `python -m dashboard.construire` puis `python -m dashboard.valider`.
5. Lancer `python -m app.demo --type express` plusieurs fois (OTLP) et regarder la valeur.

**Résultat attendu** : le validateur répond `Dashboard conforme` avec un panneau de plus ; l'indicateur augmente à chaque commande express. Si la rangée devient trop large, le panneau passe à la ligne suivante.

### Exercice 2 — Ajouter une variable

**Objectif** : filtrer les recherches par résultat (`trouve` ou `introuvable`).

**Consignes** : ajouter une variable custom `resultat` à choix multiple avec All, puis un panneau en barres empilées « Recherches par résultat », qui compte les spans dont le nom commence par `rechercher_` regroupés par `span.app.resultat`.

**Étapes**
1. Dans `variables()`, ajouter `variable_custom("resultat", ...)`.
2. Écrire la requête : `{ service && name =~ "rechercher_.*" && span.app.resultat =~ "${resultat:pipe}" } | count_over_time() by (span.app.resultat)`.
3. Ajouter le panneau et valider.
4. Générer du trafic avec le scénario `erreurs`.

**Résultat attendu** : le validateur n'indique aucune variable orpheline ni inconnue ; le panneau montre une série `trouve` et une série `introuvable`, et le filtre les isole.

### Exercice 3 — Répéter un panneau

**Objectif** : afficher un panneau de latence p95 par route sélectionnée.

**Consignes** : créer un panneau « Latence p95 - route ${route} » répété sur la variable `route`, avec trois panneaux par ligne.

**Étapes**
1. Utiliser `serie(..., repeter="route")` et la condition `ROUTE`.
2. Fixer `maxPerRow` à 3.
3. Sélectionner trois routes dans la variable Route HTTP.

**Résultat attendu** : trois panneaux, un par route, chacun avec son titre complété par le nom de la route.

### Exercice 4 — Lier un tableau à l'investigation

**Objectif** : passer d'un clic de la table « Traces en erreur » au panneau d'investigation.

**Consignes** : ajouter à la colonne d'identifiant de trace un lien de données vers `/d/atelier04-python-flask?var-trace_id=<identifiant>`.

**Étapes**
1. Ouvrir le panneau en mode édition et repérer le nom de la colonne d'identifiant (**Inspect > Data**).
2. Ajouter un *override* sur ce champ avec une propriété `links`.
3. Dans l'URL, utiliser la valeur de la cellule : `${__value.raw}`.

**Résultat attendu** : un clic sur l'identifiant propose le lien ; la variable Trace ID est renseignée et la cascade s'affiche en bas du dashboard.

### Exercice 5 — Diagnostiquer un incident

**Objectif** : retrouver la cause d'un incident à partir du seul dashboard.

**Consignes** : un collègue lance ce trafic sans vous dire lequel :

```bash
python scripts/03_generer_trafic.py --scenario mixte --duree 180 --rps 4 --avec-demo
```

Remplissez un court compte rendu : quels signaux sont anormaux, depuis quand, sur quelle route, quelle opération, quelle trace le prouve.

**Étapes**
1. Fixer la période sur 15 minutes.
2. Parcourir les indicateurs puis les courbes (chapitre 8).
3. Utiliser la durée minimale et le code HTTP minimal pour isoler les anomalies.
4. Ouvrir une trace de chaque famille et noter ses attributs.

**Résultat attendu** : un compte rendu qui nomme la route lente, la route en erreur serveur, le rapport entre erreurs client et erreurs serveur, et deux identifiants de trace.

### Exercice 6 — Dashboard d'investigation

**Objectif** : créer un second dashboard dédié à l'examen d'une trace.

**Consignes** : un dashboard avec deux variables (`service` et `trace_id`), une table de traces récentes et un panneau Trace.

**Étapes**
1. Utiliser `dashboard_vide` et `ajouter_en_bas` de `dashboard/construire.py`.
2. Lui donner l'uid `atelier04-investigation`.
3. L'écrire dans `infra/grafana/dashboards/` pour que Grafana le provisionne.

**Résultat attendu** : un second dashboard « Atelier 04 - Investigation d'une trace » dans le dossier Atelier 04, valide pour le validateur.

---

## 12. Corrections

Les corrigés exécutables sont dans `exercices/corriges/`. Ils écrivent un dashboard d'exercice dans `infra/grafana/dashboards/exercices/`, avec son propre uid, sans toucher au dashboard principal. Grafana les charge en quelques secondes (dossier « Atelier 04 »). Option `--stdout` pour afficher le JSON au lieu d'écrire le fichier.

### Correction de l'exercice 1

```python
requete = c.selecteur([c.SERVICE_DEMO, 'name = "commande_traitement"', 'span.commande.type = "express"']) + " | count_over_time()"
panneau = c.stat("Commandes express traitees", requete, "short", 0, calcul="sum")
```

Pour l'ajouter au dashboard principal, insérer `(panneau, 8, 4)` dans la liste de la rangée « Operations et commandes » de `construire()`. Exécution du corrigé :

```bash
python -m exercices.corriges.ex01_panneau
python -m dashboard.valider infra/grafana/dashboards/exercices/ex01-panneau.json
```

**Explication** : `calcul="sum"` additionne les points de la courbe : chaque point est le nombre de commandes express par pas de temps, la somme sur la fenêtre est donc le total.

### Correction de l'exercice 2

```python
dashboard["templating"]["list"].append(
    c.variable_custom("resultat", "Resultat de recherche", ["trouve", "introuvable"], multi=True, tout=True))
requete = (c.selecteur([c.SERVICE, 'name =~ "rechercher_.*"', 'span.app.resultat =~ "${resultat:pipe}"'])
           + " | count_over_time() by (span.app.resultat)")
panneau = c.serie("Recherches par resultat", requete, "short", style="bars", empile=True)
```

```bash
python -m exercices.corriges.ex02_variable
```

**Explication** : la variable et le panneau doivent être ajoutés ensemble. Une variable sans panneau est signalée par le validateur comme jamais utilisée ; un panneau sans variable est signalé comme variable utilisée mais non définie.

### Correction de l'exercice 3

```python
requete = c.selecteur([c.SERVICE, c.SERVEUR, c.ROUTE]) + " | quantile_over_time(duration, .95)"
panneau = c.serie("Latence p95 - route ${route}", requete, "s", repeter="route")
panneau["maxPerRow"] = 3
```

```bash
python -m exercices.corriges.ex03_repetition
```

**Explication** : dans un panneau répété, `${route:pipe}` ne contient que la valeur de ce panneau : chaque exemplaire interroge une seule route. Le validateur exige que la variable de répétition soit à choix multiple.

### Correction de l'exercice 4

```python
LIEN = {"title": "Examiner dans le dashboard",
        "url": "/d/atelier04-python-flask?var-trace_id=${__value.raw}&from=${__from}&to=${__to}"}
tableau["fieldConfig"]["overrides"].append({
    "matcher": {"id": "byRegexp", "options": "/trace.?id/i"},
    "properties": [{"id": "links", "value": [LIEN]}]})
```

```bash
python -m exercices.corriges.ex04_lien
```

**Explication** : `var-trace_id=...` renseigne la variable du dashboard cible par l'URL ; `from` et `to` conservent la période. Le sélecteur de colonne est une expression régulière car le nom exact de la colonne dépend de la version : si le lien n'apparaît pas, lisez le nom dans **Inspect > Data** et remplacez le sélecteur par `{"id": "byName", "options": "<nom>"}`.

### Correction de l'exercice 5

Avec le scénario `mixte`, le compte rendu attendu :

| Signal | Où le lire | Interprétation |
|---|---|---|
| Latence p95 élevée, indicateur orange ou rouge | Indicateurs du haut | Une partie des requêtes dépasse 0,2 à 0,5 s |
| Route `/simuler/lent` au sommet de « Latence p95 par route » | Section trafic | La lenteur vient de cette route |
| Aucune opération métier ne ralentit | « Latence p95 par opération » | La lenteur n'est pas dans la logique métier |
| Indicateur 5xx non nul | Indicateurs du haut | Des erreurs serveur existent |
| Route `/simuler/erreur` dans « Erreurs par route » | Section trafic | C'est la source des 5xx |
| 404, 400, 409 | « Débit par code HTTP » | Erreurs client, plus nombreuses que les 5xx |
| Commandes refusées du programme demo | Section métier | Des commandes demo échouent au contrôle de stock |

Pour prouver chaque point, ouvrir dans « Traces en erreur » une trace 5xx (span serveur en erreur avec un événement `exception`) et une trace 404 (span `rechercher_client` ou `rechercher_commande` en erreur, span HTTP sans erreur), et dans « Traces récentes » une trace dont la durée dépasse 500 ms (Durée minimale 500ms). Noter les identifiants.

### Correction de l'exercice 6

```bash
python -m exercices.corriges.ex06_investigation
```

```python
variables = [c.variable_custom("service", "Service", c.SERVICES, multi=True, tout=True),
             c.variable_texte("trace_id", "Trace ID")]
dashboard = c.dashboard_vide("atelier04-investigation", "Atelier 04 - Investigation d'une trace", variables, "now-1h")
c.ajouter_en_bas(dashboard, c.tableau("Traces recentes du service", c.selecteur([c.SERVICE]), "traces"), hauteur=8)
c.ajouter_en_bas(dashboard, c.panneau_trace("Trace examinee"), hauteur=16)
```

**Explication** : `dashboard_vide` fournit le squelette (schéma, période, rafraîchissement) ; `ajouter_en_bas` calcule la position pour empiler les panneaux.

---

## 13. Vérifications effectuées lors de la rédaction

### 13.1 Exécuté

| Vérification | Résultat |
|---|---|
| Compilation de tous les fichiers Python | Réussie |
| 23 tests unitaires (`tests/` : générateur, validateur, corrigés) | 23 réussis. Ils n'utilisent ni OpenTelemetry, ni Flask, ni Docker |
| Génération du dashboard, puis validation | 20 panneaux, 7 variables, conforme |
| Fichier JSON fourni identique à la sortie du générateur | Identique (test automatique) |
| Chaque règle du validateur détecte sa faute (11 cas de fautes injectées) | Détectée |
| Les cinq corrigés d'exercices produisent des dashboards valides | Valides |
| Analyse YAML des cinq fichiers YAML ; cohérence de Compose (montages, volumes, ports distincts) | Conformes |
| Syntaxe Bash des scripts et des blocs Bash du support | Conforme |
| `scripts/03_generer_trafic.py` contre un serveur HTTP simulé | 90 requêtes en 3 s, répartition par code conforme ; arrêt propre si le service est injoignable |
| `scripts/04_verifier_metriques_tempo.py` contre une API simulée | Les trois cas (données, vide, `localblocks processor not found`) sont diagnostiqués |
| `scripts/00_verifier_prerequis.sh` | Détecte l'absence de Docker et de `.venv` |

### 13.2 Non exécuté

| Élément | Risque principal |
|---|---|
| Installation d'OpenTelemetry et de Flask ; exécution de `app/flask_app.py` modifié | Le hook `enrichir_span_http` et les routes de simulation n'ont jamais tourné |
| Docker et les images (existence des tags de `infra/.env`) | Image introuvable |
| Acceptation de `tempo.yaml` par Tempo 2.9.0 | Clé refusée au démarrage (chapitre 10.2) |
| Réponse de Tempo aux requêtes de métriques ; format réel de l'API `/api/metrics/query_range` | Le script `04` suppose des séries avec des échantillons (`samples`) |
| Rendu du JSON par Grafana 12 : champ `metricsQueryType`, panneau Trace, répétition, lien de données | Panneau vide ou ignoré (chapitres 5.5 et 10) |
| Interpolation de `${var:pipe}` avec la valeur All | Panneaux vides avec All (chapitre 10.5) |
| Syntaxe TraceQL complète des requêtes | Le validateur ne vérifie que la syntaxe de base |

### 13.3 À consigner lors de votre première exécution

`docker compose images`, `pip list | grep -i -E 'opentelemetry|flask'`, et pour chaque panneau vide la requête lue dans **Inspect > Query**. Ces éléments permettent d'ajuster le générateur à vos versions.

---

## 14. Références

- Tempo, requêtes de métriques TraceQL : https://grafana.com/docs/tempo/latest/metrics-from-traces/metrics-queries/
- Tempo 2.9, configuration des métriques TraceQL : https://grafana.com/docs/tempo/v2.9.x/metrics-from-traces/metrics-queries/configure-traceql-metrics/
- Tempo 2.9, fonctions de métriques : https://grafana.com/docs/tempo/v2.9.x/metrics-from-traces/metrics-queries/functions/
- Tempo, fonctions de métriques (version récente, expressions arithmétiques) : https://grafana.com/docs/tempo/latest/metrics-from-traces/metrics-queries/functions/
- Grafana, syntaxe des variables : https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/variable-syntax/
- Grafana, provisionnement des datasources et des dashboards : https://grafana.com/docs/grafana/latest/administration/provisioning/
- Grafana, exemples de requêtes TraceQL : https://grafana.com/docs/grafana/latest/datasources/tempo/query-editor/traceql-query-examples/

## Glossaire

| Terme | Définition |
|---|---|
| RED | Rate, Errors, Duration : trois indicateurs de santé d'un service |
| TraceQL metrics | Requêtes de Tempo qui calculent des séries temporelles à partir des spans |
| `local-blocks` | Processeur du metrics-generator de Tempo qui permet ces requêtes |
| Variable custom | Variable Grafana dont la liste de valeurs est écrite à la main |
| `allValue` | Valeur substituée quand « All » est choisi |
| Provisionnement | Chargement automatique de dashboards et de datasources depuis des fichiers |
| Dashboard as code | Dashboard produit par un programme plutôt que dessiné à la main |
| Cardinalité | Nombre de valeurs distinctes d'un attribut ; une cardinalité élevée multiplie les séries |
