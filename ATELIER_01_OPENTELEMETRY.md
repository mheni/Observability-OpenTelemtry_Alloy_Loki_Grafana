# Atelier 01 — OpenTelemetry : installer Alloy, Loki et Grafana, puis tester un pipeline OTLP

> Ubuntu 24.04 LTS — installation native.
> Parcours principal : HTTP local, sans certificat ni authentification applicative.
> Cet atelier reprend uniquement la partie Grafana, Loki et Alloy de l'Atelier 01. Elasticsearch, Kibana et Logstash ne sont pas installés.

## 1. Objectif et schéma

À la fin de l'atelier, une application, une commande `curl` et un script Python envoient des logs au format OpenTelemetry (OTLP) à Alloy. Alloy les transmet à Loki, et vous les lisez dans Grafana Explore.

```text
curl / script Python
   (OTLP/HTTP, JSON)
          │
          ▼
┌──────────────── Alloy ─────────────────┐
│ otelcol.receiver.otlp   127.0.0.1:4317 │  gRPC
│                         127.0.0.1:4318 │  HTTP
│        ▼                               │
│ otelcol.processor.batch                │
│        ▼                               │
│ otelcol.exporter.otlphttp              │
└────────┬───────────────────────────────┘
         │  http://127.0.0.1:3100/otlp
         ▼
       Loki ───────────► Grafana (Explore)
```

Alloy sait recevoir des logs au format OpenTelemetry, les batcher puis les envoyer à l'endpoint OTLP natif de Loki, avec un exporteur `otlphttp` dont l'endpoint se termine par `/otlp`. Loki ajoute lui-même le chemin `/v1/logs`.

Ce que vous allez valider :

- Grafana, Loki et Alloy installés et démarrés comme services systemd.
- Loki accessible sur `127.0.0.1:3100`, Grafana sur `127.0.0.1:3000`.
- Alloy à l'écoute des ports OTLP `4317` (gRPC) et `4318` (HTTP), uniquement sur la boucle locale.
- Un log envoyé par `curl`, puis vingt logs envoyés par un script Python, retrouvés dans Loki puis Grafana.
- La différence entre les labels d'index et les métadonnées structurées d'OpenTelemetry.

## 2. Prérequis et sécurité du laboratoire

VM Ubuntu neuve dédiée, `sudo` et accès Internet. Proposition pédagogique : 2 vCPU, 4 Go de RAM et 10 Go libres, à valider sur votre infrastructure.

> Cette configuration sans contrôle d'accès applicatif est réservée à une VM personnelle temporaire, sans utilisateurs locaux non fiables. Les services écoutent sur `127.0.0.1`. Ne pas exposer leurs ports publiquement ni remplacer `127.0.0.1` par `0.0.0.0`. L'accès distant passe par SSH, qui conserve sa propre authentification.

Les remplacements de configuration supposent une installation neuve, pas une migration de services existants.

### Préparer le dossier de travail

```bash
mkdir -p ~/tp01-otel
cd ~/tp01-otel
sudo apt update
sudo apt install -y curl wget gnupg ca-certificates python3 jq
python3 --version
```

`jq` sert à lire proprement les réponses JSON de Loki. Toutes les commandes s'exécutent dans la VM, sauf le tunnel SSH et le navigateur, qui s'exécutent sur votre poste.

### Accès au navigateur depuis un poste distant

```bash
ssh -N \
  -L 3000:127.0.0.1:3000 \
  utilisateur@ADRESSE_VM
```

Conserver le tunnel ouvert, puis ouvrir `http://localhost:3000` dans le navigateur de votre poste.

---

# A — Installer Grafana, Loki et Alloy

## A1 — Ajouter le dépôt Grafana et installer les trois paquets

```bash
sudo install -d -m 755 /etc/apt/keyrings
sudo wget -O /etc/apt/keyrings/grafana.asc https://apt.grafana.com/gpg-full.key
sudo chmod 644 /etc/apt/keyrings/grafana.asc

echo 'deb [signed-by=/etc/apt/keyrings/grafana.asc] https://apt.grafana.com stable main' \
  | sudo tee /etc/apt/sources.list.d/grafana.list
sudo apt update
sudo apt install -y grafana loki alloy
```

Alloy, Loki et Grafana viennent du même dépôt. Si un paquet manque pour l'architecture retenue, faire préparer une variante officielle, sans téléchargement non vérifié.

Vérifier les versions installées :

```bash
grafana-server --version
loki --version
alloy --version
```

Noter les trois versions. La documentation Grafana indique que Loki gère l'ingestion native OpenTelemetry depuis la version 3.0 ; une version de Loki inférieure à 3.0 ne convient pas à cet atelier.

## A2 — Configurer Loki en local

Le paquet peut déjà fournir un service `loki`. Le laboratoire utilise un service séparé, `loki-formation`, avec sa propre configuration et ses propres données, pour éviter un conflit de port.

```bash
if systemctl cat loki.service >/dev/null 2>&1; then
  sudo systemctl disable --now loki.service
fi

if ! id loki >/dev/null 2>&1; then
  sudo useradd --system --user-group --home /var/lib/loki --shell /usr/sbin/nologin loki
fi

sudo install -d -m 750 -o root -g loki /etc/loki-formation
sudo install -d -m 750 -o loki -g loki /var/lib/loki-formation

sudo tee /etc/loki-formation/loki.yml > /dev/null <<'YAML'
auth_enabled: false
server:
  http_listen_address: 127.0.0.1
  http_listen_port: 3100
  grpc_listen_address: 127.0.0.1
common:
  instance_addr: 127.0.0.1
  path_prefix: /var/lib/loki-formation
  storage:
    filesystem:
      chunks_directory: /var/lib/loki-formation/chunks
      rules_directory: /var/lib/loki-formation/rules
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
YAML

sudo chown root:loki /etc/loki-formation/loki.yml
sudo chmod 640 /etc/loki-formation/loki.yml
```

| Élément | Rôle |
|---|---|
| `auth_enabled: false` | Un seul tenant, sans en-tête de tenant : mode laboratoire |
| `http_listen_address: 127.0.0.1` | Loki n'écoute que sur la boucle locale |
| `schema: v13` et `store: tsdb` | Schéma et index requis pour l'ingestion OpenTelemetry native |
| `allow_structured_metadata: true` | Obligatoire pour OTLP : sans lui, Loki rejette les logs OpenTelemetry. Cette option est active par défaut depuis Loki 3.0 ; elle est écrite ici pour être explicite |
| `from: 2024-01-01` | Date de début du schéma, pas la date des logs |

Le stockage filesystem et l'instance unique sont des choix de laboratoire.

## A3 — Créer le service systemd de Loki

Vérifier que la commande affiche un chemin avant de poursuivre :

```bash
LOKI_BIN=$(command -v loki)
echo "$LOKI_BIN"
```

```bash
sudo tee /etc/systemd/system/loki-formation.service > /dev/null <<EOF
[Unit]
Description=Loki local de formation
After=network-online.target
Wants=network-online.target
[Service]
User=loki
Group=loki
WorkingDirectory=/var/lib/loki-formation
ExecStart=$LOKI_BIN -config.file=/etc/loki-formation/loki.yml
Restart=on-failure
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF

sudo -u loki "$LOKI_BIN" -config.file=/etc/loki-formation/loki.yml -verify-config=true
sudo systemctl daemon-reload
sudo systemctl enable --now loki-formation
sleep 15
curl 'http://127.0.0.1:3100/ready'
```

Attendre la réponse `ready` : Loki peut demander une quinzaine de secondes après son démarrage. L'unité à diagnostiquer est `loki-formation`, pas `loki`.

Si la vérification de configuration échoue, lire le message avant de modifier quoi que ce soit : une indentation YAML incorrecte est la cause la plus fréquente.

## A4 — Configurer et démarrer Grafana

> Cette configuration donne le rôle Admin à toute personne qui atteint l'interface. Elle est réservée à une VM personnelle et temporaire. Si ce mode n'est pas autorisé, utiliser l'option de réactivation du login décrite en annexe.

```bash
sudo cp -n /etc/grafana/grafana.ini /etc/grafana/grafana.ini.avant-tp01
sudo tee /etc/grafana/grafana.ini > /dev/null <<'INI'
[server]
http_addr = 127.0.0.1
http_port = 3000
protocol = http
[auth]
disable_login_form = true
[auth.anonymous]
enabled = true
org_name = Main Org.
org_role = Admin
INI

sudo systemctl enable --now grafana-server
sudo systemctl restart grafana-server
sleep 10
curl 'http://127.0.0.1:3000/api/health'
```

La réponse doit indiquer que la base de données est `ok`. `Main Org.` est l'organisation d'une installation neuve. Le rôle Admin est celui de l'organisation, pas une administration globale de l'instance.

## A5 — Premier test de Loki, sans OpenTelemetry

Ce test valide Loki et Grafana avant d'ajouter Alloy :

```bash
TS=$(python3 -c 'import time; print(time.time_ns())')
curl -i -X POST 'http://127.0.0.1:3100/loki/api/v1/push' \
  -H 'Content-Type: application/json' \
  --data-raw "{\"streams\":[{\"stream\":{\"job\":\"atelier01-test\"},\"values\":[[\"$TS\",\"Premier test Loki\"]]}]}"
```

Résultat attendu : `HTTP/1.1 204 No Content`, sans corps.

Dans Grafana :

1. Ouvrir `http://localhost:3000`.
2. Aller dans Connections → Data sources → Add data source → Loki.
3. Nom : `Loki-Formation`. URL : `http://127.0.0.1:3100`. Ni certificat ni authentification.
4. Cliquer Save & test. Un message de réussite doit apparaître.
5. Ouvrir Explore, choisir `Loki-Formation`, puis une période de quinze minutes.
6. Passer en mode Code et saisir :

```logql
{job="atelier01-test"}
```

L'URL de la source de données est la racine de Loki, pas `/loki/api/v1/push`. Si votre version ou votre politique interdit d'ajouter une source en session anonyme, réactiver le login avec l'annexe.

---

# B — Configurer Alloy pour recevoir OpenTelemetry

## B1 — Comprendre les trois composants

| Composant | Rôle dans ce pipeline |
|---|---|
| `otelcol.receiver.otlp` | Reçoit les logs OTLP en HTTP (`4318`) et en gRPC (`4317`) |
| `otelcol.processor.batch` | Regroupe les enregistrements avant l'envoi |
| `otelcol.exporter.otlphttp` | Envoie les lots à Loki sur son endpoint natif `/otlp` |

Les composants `otelcol.*` forment une famille à part. Les composants `loki.source.*` et `loki.write` de l'Atelier 01 ne se branchent pas directement sur eux : la famille `loki` et la famille `otelcol` ont des formats internes différents. Ce document n'utilise que la famille `otelcol`.

## B2 — Écrire la configuration

```bash
sudo systemctl stop alloy
sudo cp -n /etc/alloy/config.alloy /etc/alloy/config.alloy.avant-tp01

sudo tee /etc/alloy/config.alloy > /dev/null <<'ALLOY'
otelcol.receiver.otlp "default" {
  grpc {
    endpoint = "127.0.0.1:4317"
  }
  http {
    endpoint = "127.0.0.1:4318"
  }
  output {
    logs = [otelcol.processor.batch.default.input]
  }
}

otelcol.processor.batch "default" {
  output {
    logs = [otelcol.exporter.otlphttp.loki.input]
  }
}

otelcol.exporter.otlphttp "loki" {
  client {
    endpoint = "http://127.0.0.1:3100/otlp"
  }
}
ALLOY

sudo alloy fmt /etc/alloy/config.alloy > /dev/null && echo "syntaxe OK"
```

Explication :

| Élément | Rôle |
|---|---|
| `grpc` / `http` | Deux entrées OTLP. Les adresses sont explicitement sur `127.0.0.1` |
| `output { logs = [...] }` | Relie le récepteur au processeur ; seuls les logs sont routés dans cet atelier |
| `batch` | Réduit le nombre de requêtes vers Loki |
| `endpoint = ".../otlp"` | Racine OTLP de Loki. Ne pas ajouter `/v1/logs` : l'exporteur le fait |

Des métriques ou des traces envoyées à ce récepteur ne sont pas routées vers une sortie : ce pipeline traite les logs uniquement.

## B3 — Valider et démarrer

```bash
sudo -u alloy alloy validate /etc/alloy/config.alloy
sudo systemctl enable --now alloy
sudo systemctl status alloy --no-pager
sudo journalctl -u alloy -n 50 --no-pager
```

Si la sous-commande `validate` n'existe pas dans votre version d'Alloy, le contrôle de syntaxe de l'étape B2 (`alloy fmt`) et la lecture du journal après le démarrage suffisent. Dans ce cas, noter la version d'Alloy.

Vérifier que les ports OTLP sont ouverts uniquement en local :

```bash
sudo ss -ltnp | grep -E ':(4317|4318)\b'
```

Les deux lignes doivent afficher `127.0.0.1:4317` et `127.0.0.1:4318`. Si l'adresse est `0.0.0.0` ou `*`, arrêter : la configuration chargée n'est pas celle de l'atelier.

---

# C — Tester le pipeline OpenTelemetry

## C1 — Test 1 : un log OTLP envoyé avec curl

Créer un fichier de payload OTLP/JSON, avec l'heure courante :

```bash
cd ~/tp01-otel
TS=$(python3 -c 'import time; print(time.time_ns())')
MARKER="otel-$(date +%s)"

cat > log-otlp-test.json <<EOF
{
  "resourceLogs": [
    {
      "resource": {
        "attributes": [
          {"key": "service.name", "value": {"stringValue": "atelier01-otel-curl"}},
          {"key": "deployment.environment.name", "value": {"stringValue": "formation"}},
          {"key": "host.name", "value": {"stringValue": "vm-atelier01"}}
        ]
      },
      "scopeLogs": [
        {
          "scope": {"name": "atelier01.curl", "version": "1.0"},
          "logRecords": [
            {
              "timeUnixNano": "$TS",
              "severityNumber": 9,
              "severityText": "INFO",
              "body": {"stringValue": "Premier log OpenTelemetry $MARKER"},
              "attributes": [
                {"key": "http.method", "value": {"stringValue": "GET"}},
                {"key": "http.status_code", "value": {"intValue": "200"}}
              ]
            }
          ]
        }
      ]
    }
  ]
}
EOF

python3 -m json.tool log-otlp-test.json > /dev/null && echo "JSON valide"

curl -i -X POST 'http://127.0.0.1:4318/v1/logs' \
  -H 'Content-Type: application/json' \
  --data @log-otlp-test.json

echo
echo "$MARKER"
```

Résultat attendu : `HTTP/1.1 200 OK`. Le corps de la réponse est généralement `{"partialSuccess":{}}`.

Les nombres entiers 64 bits (`timeUnixNano`, `intValue`) sont écrits comme des chaînes en OTLP/JSON : c'est voulu.

Si la réponse est une erreur, lire la section de dépannage avant de renvoyer le message.

## C2 — Vérifier l'arrivée dans Loki par l'API

Attendre quelques secondes, puis :

```bash
curl -s -G 'http://127.0.0.1:3100/loki/api/v1/query_range' \
  --data-urlencode 'query={service_name="atelier01-otel-curl"}' \
  --data-urlencode 'limit=5' \
  | jq '.data.result[] | {stream: .stream, values: .values}'
```

Résultat attendu : un flux dont les labels contiennent `service_name` égal à `atelier01-otel-curl`, et une valeur dont le texte contient votre marqueur.

La requête interroge par défaut la dernière heure. Pour lister les labels connus de Loki :

```bash
curl -s 'http://127.0.0.1:3100/loki/api/v1/labels' | jq .
```

Le label `service_name` doit apparaître. Le point de l'attribut OpenTelemetry `service.name` est remplacé par un souligné pour former un label LogQL.

## C3 — Lire le résultat dans Grafana Explore

1. Ouvrir Explore, source `Loki-Formation`, période de quinze minutes, mode Code.
2. Saisir :

```logql
{service_name="atelier01-otel-curl"}
```

3. Cliquer Run query.
4. Développer la ligne et repérer les champs affichés avec elle.

Ce que vous devez distinguer dans la ligne développée :

| Famille | Exemple dans cet atelier | Où elle se trouve |
|---|---|---|
| Label d'index | `service_name`, `deployment_environment_name` | Dans le sélecteur `{...}` |
| Métadonnée structurée | Les attributs du log et les ressources non indexées, comme `host_name` ou `http_method` | Affichée avec la ligne, filtrable après le sélecteur |
| Corps du log | « Premier log OpenTelemetry … » | La ligne elle-même |

Par défaut, Loki promeut un petit ensemble d'attributs de ressource, dont `service.name` et `deployment.environment.name`, en labels d'index ; les autres attributs deviennent des métadonnées structurées. Les noms exacts affichés dans votre version font foi : lisez-les dans la ligne développée avant de les utiliser dans un filtre.

## C4 — Test 2 : vingt logs avec un script Python sans dépendance

Ce script joue le rôle d'une application instrumentée : il envoie vingt logs, avec plusieurs niveaux de gravité, des attributs HTTP et un identifiant de trace pour certains logs. Il utilise uniquement la bibliothèque standard de Python.

```bash
cd ~/tp01-otel
cat > envoyer_logs_otlp.py <<'PY'
import argparse
import json
import secrets
import time
import urllib.error
import urllib.request

parser = argparse.ArgumentParser(description="Envoyer des logs OTLP/HTTP JSON a Alloy")
parser.add_argument("--url", default="http://127.0.0.1:4318/v1/logs")
parser.add_argument("--service", default="atelier01-otel-python")
parser.add_argument("--count", type=int, default=20)
args = parser.parse_args()
if not 1 <= args.count <= 1000:
    parser.error("--count doit etre compris entre 1 et 1000")

levels = [(9, "INFO"), (9, "INFO"), (13, "WARN"), (17, "ERROR")]
routes = ["/accueil", "/docs", "/api/films", "/api/notes"]
statuses = [200, 200, 404, 500]
now = time.time_ns()
records = []
for i in range(args.count):
    number, text = levels[i % len(levels)]
    status = statuses[i % len(statuses)]
    route = routes[i % len(routes)]
    record = {
        "timeUnixNano": str(now - (args.count - i) * 1_000_000_000),
        "severityNumber": number,
        "severityText": text,
        "body": {"stringValue": "GET " + route + " -> " + str(status) + " (record " + str(i + 1) + ")"},
        "attributes": [
            {"key": "http.method", "value": {"stringValue": "GET"}},
            {"key": "http.route", "value": {"stringValue": route}},
            {"key": "http.status_code", "value": {"intValue": str(status)}},
        ],
    }
    if text == "ERROR":
        record["traceId"] = secrets.token_hex(16)
        record["spanId"] = secrets.token_hex(8)
    records.append(record)

payload = {
    "resourceLogs": [
        {
            "resource": {
                "attributes": [
                    {"key": "service.name", "value": {"stringValue": args.service}},
                    {"key": "deployment.environment.name", "value": {"stringValue": "formation"}},
                    {"key": "host.name", "value": {"stringValue": "vm-atelier01"}},
                ]
            },
            "scopeLogs": [{"scope": {"name": "atelier01.python", "version": "1.0"}, "logRecords": records}],
        }
    ]
}

request = urllib.request.Request(
    args.url,
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
try:
    with urllib.request.urlopen(request, timeout=10) as response:
        print("HTTP", response.status, response.read().decode("utf-8", "replace"))
        print("Envoyes :", args.count, "logs pour le service", args.service)
except urllib.error.HTTPError as error:
    raise SystemExit("Refus HTTP " + str(error.code) + " : " + error.read().decode("utf-8", "replace"))
except urllib.error.URLError as error:
    raise SystemExit("Connexion impossible : " + str(error.reason))
PY

python3 envoyer_logs_otlp.py
```

Exécuter ce script une seule fois : chaque exécution ajoute vingt nouveaux logs à Loki, et les comptages ci-dessous supposent une exécution unique. Résultat attendu : `HTTP 200` puis `Envoyes : 20 logs pour le service atelier01-otel-python`.

## C5 — Compter et filtrer dans Explore

Dans Explore, période de quinze minutes.

Compter les logs du script, en mode Instant :

```logql
sum(count_over_time({service_name="atelier01-otel-python"}[15m]))
```

Résultat attendu : `20`, si le script n'a été exécuté qu'une fois et si la période couvre les logs.

Lire les lignes :

```logql
{service_name="atelier01-otel-python"}
```

Filtrer sur un texte du corps :

```logql
{service_name="atelier01-otel-python"} |= "500"
```

Filtrer sur un attribut devenu métadonnée structurée. Après avoir vérifié son nom dans une ligne développée, il doit s'appeler `http_status_code` :

```logql
{service_name="atelier01-otel-python"} | http_status_code="500"
```

Attendu : cinq lignes, car un statut sur quatre vaut 500 parmi vingt logs. Si le filtre ne retourne rien, lire le nom exact dans la ligne développée avant de conclure à une perte.

Compter par niveau de gravité si le nom du champ est confirmé dans la ligne développée :

```logql
sum by (severity_text) (count_over_time({service_name="atelier01-otel-python"}[15m]))
```

Attendu avec vingt logs et le cycle de niveaux fourni : INFO 10, WARN 5, ERROR 5. Si `severity_text` n'existe pas sous ce nom dans votre version, utiliser le nom affiché dans la ligne développée.

## C6 — Tableau de contrôle

| Contrôle | Attendu |
|---|---|
| `curl http://127.0.0.1:3100/ready` | `ready` |
| `curl http://127.0.0.1:3000/api/health` | base de données `ok` |
| Test curl OTLP | HTTP 200 |
| `{service_name="atelier01-otel-curl"}` | 1 log avec le marqueur |
| Script Python | HTTP 200, 20 logs envoyés |
| `sum(count_over_time({service_name="atelier01-otel-python"}[15m]))` | 20 |
| Filtre `http_status_code="500"` | 5 lignes |
| Ports OTLP | `127.0.0.1:4317` et `127.0.0.1:4318` uniquement |

---

# D — Vérifier les services et dépanner

## D1 — Vérifier les trois services

```bash
sudo systemctl status loki-formation grafana-server alloy --no-pager
sudo ss -ltnp | grep -E ':(3000|3100|9095|12345|4317|4318)\b'
```

Toutes les écoutes applicatives doivent rester sur la boucle locale. Le port `12345` est l'interface de diagnostic d'Alloy et ne doit pas être exposé publiquement.

## D2 — Dépannage rapide

| Symptôme | Vérification |
|---|---|
| `Connection refused` sur le port 4318 | `systemctl status alloy`, configuration chargée, `ss -ltnp` |
| Alloy démarre puis s'arrête | `journalctl -u alloy -n 80` : erreur de syntaxe ou port occupé |
| HTTP 200 mais rien dans Loki | `journalctl -u alloy`, puis `curl http://127.0.0.1:3100/ready`, puis période d'Explore |
| Alloy signale un refus de Loki | Version de Loki ≥ 3.0, `allow_structured_metadata: true`, schéma v13 et `tsdb` |
| HTTP 400 à l'envoi | Payload JSON invalide : tester avec `python3 -m json.tool` ; les entiers 64 bits doivent être des chaînes |
| Le label `service_name` est absent | L'attribut `service.name` manque dans la ressource du payload |
| Un filtre sur un attribut ne retourne rien | Lire le nom réel dans la ligne développée d'Explore |
| Comptage supérieur à 20 | Le script a été exécuté plusieurs fois |
| Port 3100 occupé | L'unité `loki` du paquet est encore active : `systemctl status loki` |
| Grafana demande un login | Voir l'annexe sur le mode anonyme |

Commandes de diagnostic :

```bash
sudo journalctl -u loki-formation -n 40 --no-pager
sudo journalctl -u alloy -n 40 --no-pager
sudo journalctl -u grafana-server -n 40 --no-pager
```

Ne pas supprimer de données, ni appliquer `chmod 777`, pour masquer une erreur.

## D3 — Arrêter et reprendre

Arrêt, en option :

```bash
sudo systemctl stop alloy grafana-server loki-formation
```

Reprise :

```bash
sudo systemctl start loki-formation
curl 'http://127.0.0.1:3100/ready'
sudo systemctl start grafana-server alloy
```

Démarrer Loki avant Alloy évite que celui-ci n'essaie d'envoyer des logs vers une destination absente.

---

# Annexe — Réactiver le login Grafana

Modifier les sections existantes de `grafana.ini` :

```ini
[auth]
disable_login_form = false
[auth.anonymous]
enabled = false
```

Redémarrer `grafana-server`. Sur une installation neuve, utiliser les identifiants initiaux prévus par le paquet, généralement `admin` / `admin`, puis changer immédiatement le mot de passe.

---

# Portée de ce document

Ce support a été construit à partir de l'Atelier 01, dont il reprend les étapes Grafana, Loki et Alloy, en retirant Elasticsearch, Kibana et Logstash. Dans l'Atelier 01 d'origine, la section Alloy est écrite pour lire un fichier `access_log` ; elle est remplacée ici par un pipeline OpenTelemetry.

Les commandes d'installation, la configuration d'Alloy, les payloads OTLP et le script Python n'ont pas été exécutés sur une VM Ubuntu pendant la rédaction. Le script Python et le JSON ont été contrôlés syntaxiquement. Les noms de métadonnées structurées et les valeurs de comptage doivent être confirmés sur votre propre installation, car ils dépendent des versions de Loki et d'Alloy.
