# Atelier 04 bis — Construire pas à pas un dashboard Grafana à partir des traces

## 0. Fiche de l'atelier

| Élément | Contenu |
|---|---|
| Public | Participants ayant réalisé l'atelier 03 (instrumentation OpenTelemetry de Python et Flask, Alloy, Tempo, Grafana) et disposant de l'archive de l'atelier 04 |
| Durée proposée | 6 à 7 heures, exercices compris (le dashboard se construit à la main : prévoir 3 heures pour les chapitres 6 et 7) |
| Système | Ubuntu 24.04, Python 3.12, Docker Engine, Docker Compose V2 |
| Pile | Grafana Alloy, Tempo 2.9, Loki, Grafana 12 (conteneurs), mêmes versions que les ateliers 03 et 04 |
| Résultat | Un dashboard Grafana **construit par vous dans l'interface** : 8 variables, 20 panneaux, un panneau répété, des tableaux de traces et un panneau d'investigation |
| Différence avec l'atelier 04 | L'atelier 04 générait le dashboard par un programme Python et le provisionnait automatiquement. L'atelier 04 bis supprime ce programme : vous créez les variables et les panneaux **un par un**, dans Grafana |

### Objectifs

À la fin de l'atelier, vous saurez :

1. Calculer des métriques (débit, erreurs, latences) **à partir de traces**, avec les requêtes de métriques TraceQL de Tempo.
2. Activer cette fonctionnalité dans Tempo et la vérifier par l'API.
3. Créer un dashboard et ses variables (source de données, listes à choix multiple, valeur « All », zone de texte) dans l'interface de Grafana.
4. Construire **à la main** 20 panneaux : indicateurs, courbes, barres empilées, panneau répété, tableaux de traces, panneau d'une trace.
5. Contrôler chaque panneau avec le **Query inspector** et avec Explore.
6. Injecter volontairement un incident (erreurs, lenteurs) et le diagnostiquer du dashboard jusqu'au span fautif.
7. Sauvegarder, exporter et réimporter un dashboard, et mesurer la différence avec l'approche « dashboard as code ».

### Ce que cet atelier reprend de l'atelier 04

L'atelier 04 bis repart de l'**archive de l'atelier 04** (code Flask modifié, scripts de trafic et de vérification, pile Docker avec métriques TraceQL). Il en retire tout ce qui concernait la génération du dashboard (chapitre 4) et remplace la partie « dashboard comme du code » par les chapitres 6 et 7.

### Arborescence utile

```text
atelier04-dashboard-grafana/          (dossier de l'atelier 04, conservé)
├── app/                              code Flask de l'atelier 04 (attributs app.http.route et app.http.status_code)
├── infra/
│   ├── docker-compose.yml            modifié (4.2)
│   ├── tempo/tempo.yaml              métriques TraceQL activées
│   └── grafana/provisioning/datasources/datasources.yaml
├── scripts/
│   ├── 00_verifier_prerequis.sh
│   ├── 01_verifier_installation.py
│   ├── 02bis_verifier_pile.sh        NOUVEAU (5.1), remplace 02_verifier_pile.sh
│   ├── 03_generer_trafic.py          génère le trafic des chapitres 5 à 9
│   └── 04_verifier_metriques_tempo.py
└── (dashboard/, tests/ du générateur, exercices/corriges/ : inutiles dans cet atelier)
```

### Conventions

- Les commandes s'exécutent depuis la racine du projet ; `docker compose` s'exécute dans `infra/`.
- Les actions dans Grafana sont écrites en **gras** (noms de menus, d'options et de boutons), en anglais avec le terme français quand il existe. Les libellés peuvent varier d'une version de Grafana 12 à l'autre : suivez l'intention de l'étape et notez l'écart.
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
3. **Pas de rapport entre deux requêtes en 2.9.** La documentation récente décrit des expressions arithmétiques, comme un taux d'erreur `100 * ({status=error} | count_over_time()) / ({} | count_over_time())`, mais la page de la version 2.9 ne les mentionne pas. Le dashboard affiche donc des taux d'erreurs absolus, pas des pourcentages. Voir le chapitre 10.

Côté Grafana, ces requêtes demandent Grafana 10.4 ou plus et une datasource Tempo qui pointe vers un Tempo où la fonctionnalité est activée. Dans Explore, l'option **Metrics options** de l'éditeur TraceQL ou Search permet de régler le pas (`step`) des séries.

### 1.3 Les variables de dashboard

Une variable est un paramètre nommé que l'utilisateur change en haut du dashboard ; Grafana remplace `${nom}` dans les requêtes avant de les envoyer.

| Notion | Utilisation dans l'atelier |
|---|---|
| Variable **data source** | Choix de la source Tempo : `tempo_ds` |
| Variable **custom** | Liste de valeurs écrite à la main : `service`, `route`, `operation`, `type_commande`, `statut_min`, `duree_min` |
| Variable **textbox** | Zone de saisie libre : `trace_id` |
| **Multi-value** | Plusieurs valeurs cochées en même temps |
| **Include All** et `allValue` | Case « All » ; avec `allValue = ".*"`, All devient l'expression régulière `.*` qui accepte tout |
| Format `${var:pipe}` | Joint les valeurs choisies avec `|`, ce qui donne une alternative d'expression régulière : `a|b` |
| **Répétition** | Un panneau est dupliqué pour chaque valeur d'une variable multiple |

Dans une requête TraceQL, `resource.service.name =~ "${service:pipe}"` signifie : le service est l'un des services cochés. Avec All, l'expression est `.*`. La documentation de la syntaxe des variables décrit les formats de variable.

> Point à confirmer à la première exécution : l'interpolation de `${service:pipe}` quand « All » est sélectionné. La manipulation M1 du chapitre 8 la vérifie.

### 1.4 Construire à la main, sauvegarder, exporter

Un dashboard Grafana est un document JSON, que l'interface construit pour vous : chaque panneau que vous créez est l'assemblage d'une **requête**, d'une **visualisation** et d'**options**. Dans cet atelier vous le construisez directement dans le navigateur.

| Notion | À retenir |
|---|---|
| Dashboard | Un document enregistré dans la base de Grafana (volume `grafana-data`), dans un dossier |
| Enregistrer | **Save dashboard** après chaque panneau : ce qui n'est pas enregistré est perdu au rechargement |
| Mode édition | **Edit / Modifier** : permet d'ajouter, déplacer et redimensionner des panneaux |
| Query inspector | **Inspect → Query** : montre la requête réellement envoyée, variables remplacées |
| Panel JSON | **Inspect → Panel JSON** : montre la définition d'un panneau, utile pour comprendre ce que l'interface produit |
| Export | **Export → Export as JSON** : fichier à conserver et à versionner |
| Import | **Dashboards → New → Import** : recharge un dashboard exporté |

**Conséquence importante** : sans provisionnement, un dashboard vit dans le volume de Grafana. `docker compose down --volumes` (ou `scripts/arreter_pile.sh --supprimer-donnees`) le supprime. **Exportez votre dashboard en JSON avant** (chapitre 7, 7.22).

L'atelier 04 montrait l'autre approche : un générateur produit le JSON, que Grafana charge au démarrage. Elle est reproductible et versionnable, mais cache le travail de construction ; l'approche manuelle fait comprendre chaque champ avant de l'automatiser.

### 1.5 Une note sur les versions

La documentation actuelle de Tempo décrit une architecture récente (composant `live-store`, flux Kafka) où l'activation des métriques TraceQL ne passe plus par `local-blocks`. L'atelier 04 reste sur **Tempo 2.9.0**, comme l'atelier 03, avec la configuration documentée pour cette famille de versions. Si vous passez à une version plus récente de Tempo, relisez la page de configuration correspondante avant de réutiliser `tempo.yaml`.

---


---

## 2. Architecture

```text
 App Python / Flask ──OTLP/gRPC──► Alloy ──OTLP/gRPC──► Tempo ◄──── Grafana
 (spans)              :4317       (collecteur) tempo:4317   │  (stockage + metrics-generator local-blocks)
                                                            │         ▲
 scripts/03_generer_trafic.py ──HTTP──► Flask :5000         └─ requêtes TraceQL : recherche de traces
                                                               et requêtes de métriques (rate, quantile...)

 Vous (navigateur) ──► Grafana : dashboard construit pas à pas (chapitres 6 et 7)
```

| Composant | Rôle dans l'atelier 04 |
|---|---|
| Flask et `app.demo` | Produisent les spans (inchangé, hormis deux attributs ajoutés, chapitre 4) |
| Alloy | Reçoit l'OTLP et transmet les traces à Tempo (inchangé) |
| Tempo | Stocke les traces **et calcule les métriques** grâce au processeur `local-blocks` (nouveau) |
| Loki | Prêt pour les ateliers sur les logs ; reçoit toujours zéro span |
| Grafana | Héberge le dashboard que vous construisez et interroge Tempo |
| `scripts/03_generer_trafic.py` | Simule des utilisateurs, des erreurs et des lenteurs pour alimenter les panneaux |

---


---

## 3. Préparation

### 3.1 Arrêter les piles des ateliers 03 et 04

Les ateliers 03 et 04 utilisent les mêmes ports (3000, 3100, 3200, 4317, 4318, 12345). Si la pile de l'atelier 03 tourne encore :

```bash
cd ../atelier03-opentelemetry
bash scripts/arreter_pile.sh
cd ../atelier04-dashboard-grafana
bash scripts/arreter_pile.sh   # si la pile de l'atelier 04 tourne aussi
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

### 3.4 Travailler dans le dossier de l'atelier 04

Toutes les commandes de cet atelier s'exécutent depuis le dossier de l'atelier 04 (`atelier04-dashboard-grafana`), après les modifications du chapitre 4. Le dossier `dashboard/`, les tests du générateur et les corrigés de l'atelier 04 ne servent pas ici : laissez-les de côté, ou supprimez-les si vous voulez éviter toute confusion.

---

## 4. Ce qui change par rapport à l'atelier 04

L'atelier 04 bis réutilise l'archive de l'atelier 04 ; seuls trois points changent, tous liés au fait que le dashboard n'est plus fourni.

| Fichier | Changement | Pourquoi |
|---|---|---|
| `infra/docker-compose.yml` | Nom de projet `atelier04bis-otel` ; suppression du montage des dashboards et de la variable de dashboard d'accueil | Plus aucun dashboard n'est chargé depuis un fichier |
| `infra/grafana/provisioning/dashboards/dashboards.yaml` | À **supprimer** (ou à laisser sans effet si le dossier `infra/grafana/dashboards/` n'existe plus) | Il ne reste rien à provisionner |
| `infra/grafana/dashboards/atelier04-python-flask.json` | À **supprimer** | Sinon Grafana le chargerait et vous auriez deux dashboards |
| `scripts/02bis_verifier_pile.sh` | Nouveau (5.1) | Le script 02 de l'atelier 04 exige le dashboard provisionné |
| `dashboard/`, `tests/` du générateur | Inutiles | Plus de génération par code |
| `infra/tempo/tempo.yaml`, `app/flask_app.py`, `scripts/03`, `scripts/04` | **Inchangés** | Tempo calcule toujours les métriques ; Flask porte toujours les deux attributs |

Pour appliquer les changements :

```bash
rm -f infra/grafana/dashboards/atelier04-python-flask.json
rm -f infra/grafana/provisioning/dashboards/dashboards.yaml
rmdir infra/grafana/dashboards 2>/dev/null || true
```

La datasource `Tempo-Formation` (uid `tempo`) reste provisionnée par `infra/grafana/provisioning/datasources/datasources.yaml` : les panneaux la désignent par son nom.

### 4.1 Tempo : activer les métriques TraceQL (inchangé)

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

### 4.2 Docker Compose : plus de dashboard provisionné

Dans `infra/docker-compose.yml`, trois modifications : le nom de projet, la suppression du montage `./grafana/dashboards:/var/lib/grafana/dashboards:ro` et la suppression de la variable `GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH`. Le fichier complet devient :

```yaml
name: atelier04bis-otel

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

Grafana n'a plus de dashboard d'accueil imposé : vous ouvrirez le vôtre depuis **Dashboards**. Les quatre volumes nommés restent : le dashboard que vous construisez est enregistré dans `grafana-data`.

### 4.3 Flask : deux attributs stables et des routes de simulation (inchangé)

Vos panneaux filtrent et regroupent les spans HTTP par route et par code de réponse. Les attributs produits par l'instrumentation automatique pour cela (`http.route`, `http.status_code`, ou leurs noms plus récents) varient selon la version de la bibliothèque. Plutôt que de dépendre de cette version, `app/flask_app.py` ajoute deux attributs dont le nom est fixé par le projet :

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

| Route | Effet | Visible dans vos panneaux |
|---|---|---|
| `GET /simuler/erreur` | Lève une exception : réponse HTTP 500 | Panneaux « Erreurs serveur (5xx) », « Traces en erreur » |
| `GET /simuler/lent?ms=800` | Attend `ms` millisecondes (0 à 2000) | Panneaux de latence p95 |

> Ces routes sont réservées au laboratoire. Elles ne doivent pas exister en production : désactivez-les avec `APP_SIMULATION=0`.

---


---

## 5. Démarrer la pile et vérifier les métriques TraceQL

### 5.1 Démarrer

```bash
cd infra
docker compose up -d
docker compose ps
cd ..
bash scripts/02bis_verifier_pile.sh
```

Le script `02bis_verifier_pile.sh` remplace le script 02 de l'atelier 04, qui exigeait un dashboard provisionné. Créez-le avec ce contenu :

```bash
#!/usr/bin/env bash
# Verifie que les composants de la pile repondent et que la datasource Tempo est provisionnee.
set -u
ERREURS=0
controle() {
  local nom="$1" url="$2"
  if curl -fsS --max-time 5 "$url" >/dev/null 2>&1; then printf '  [OK]  %-22s %s\n' "$nom" "$url"; else printf '  [ERR] %-22s %s\n' "$nom" "$url"; ERREURS=$((ERREURS + 1)); fi
}
port_ouvert() {
  local nom="$1" port="$2"
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then printf '  [OK]  %-22s 127.0.0.1:%s\n' "$nom" "$port"; else printf '  [ERR] %-22s 127.0.0.1:%s\n' "$nom" "$port"; ERREURS=$((ERREURS + 1)); fi
}
controle "Grafana"  "http://127.0.0.1:3000/api/health"
controle "Tempo"    "http://127.0.0.1:3200/ready"
controle "Loki"     "http://127.0.0.1:3100/ready"
controle "Alloy UI" "http://127.0.0.1:12345/-/ready"
port_ouvert "Alloy OTLP/gRPC" 4317
port_ouvert "Alloy OTLP/HTTP" 4318
if curl -fsS --max-time 5 -u admin:admin "http://127.0.0.1:3000/api/datasources/uid/tempo" >/dev/null 2>&1; then
  printf '  [OK]  %-22s %s\n' "Datasource Tempo" "uid tempo"
else
  printf '  [ERR] %-22s %s\n' "Datasource Tempo" "uid tempo introuvable (docker compose logs grafana)"; ERREURS=$((ERREURS + 1))
fi
echo
if [[ $ERREURS -eq 0 ]]; then echo "Pile operationnelle."; else echo "$ERREURS composant(s) en erreur : docker compose logs <service>"; exit 1; fi
```

```bash
chmod +x scripts/02bis_verifier_pile.sh
```

**Contrôle** : le script contrôle Grafana, Tempo, Loki, l'interface d'Alloy, les ports OTLP et la datasource Tempo. Il se termine par `Pile operationnelle.` Si Tempo n'est pas prêt, attendez 15 secondes et relancez. Si Tempo ne démarre pas, lisez `docker compose logs tempo` (chapitre 11).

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

### 5.5 Construire un panneau de métriques à la main dans Explore

Avant de créer le dashboard, produisez une requête de métriques vous-même :

1. Ouvrez `http://localhost:3000` (admin / admin), puis **Explore**.
2. Choisissez la source `Tempo-Formation`, onglet **TraceQL**.
3. Saisissez :

```text
{ resource.service.name = "atelier03-flask" && kind = server } | rate() by (span.app.http.route)
```

4. Réglez la période sur **Last 15 minutes** et cliquez **Run query**.
5. Ouvrez **Metrics options** : vous y trouvez le pas (`Step`) des séries et le type de requête (plage ou instantanée). Laissez la plage.
6. Vous obtenez une courbe par route. Remplacez ensuite `rate()` par `quantile_over_time(duration, .95)` et relancez : l'unité devient la seconde.

**Interpréter** : cette requête, que vous venez de faire fonctionner dans Explore, est exactement ce que les panneaux des chapitres 6 et 7 envoient. Un panneau n'est qu'une requête, une visualisation et des options. Gardez Explore ouvert dans un second onglet : c'est l'outil de comparaison quand un panneau reste vide.

---

---

## 6. Créer le dashboard et ses huit variables

Ce chapitre prépare le dashboard vide et ses variables. Le chapitre 7 y ajoute les 20 panneaux, un par un. Enregistrez après chaque bloc : une erreur de manipulation ne vous fera perdre que quelques minutes de travail.

**Avant de commencer**

- La pile Docker, Flask (mode OTLP) et le générateur de trafic doivent tourner (chapitre 5) : sans trafic récent, vous ne pourrez pas contrôler vos panneaux.
- Les libellés de l'interface sont ceux de Grafana 12 en anglais et en français. Si un libellé diffère dans votre version, suivez l'intention de l'étape et notez l'écart.
- Cet atelier n'utilise aucun code pour le dashboard : tout se fait dans le navigateur, sur `http://localhost:3000`.

### 6.1 Créer le dossier, le dashboard et sa configuration

**A. Créer le dossier**

1. Dans la navigation, cliquer **Dashboards**.
2. Cliquer **New → New folder**.
3. Saisir le nom `Atelier 04 bis` puis confirmer.

**B. Créer et enregistrer le dashboard**

1. Dans la navigation, cliquer **Dashboards**.
2. Cliquer **New → New dashboard**.
3. Cliquer **Save dashboard / Enregistrer** et saisir le titre `[A04bis] Observabilité Python / Flask (Tempo)` ; choisir le dossier `Atelier 04 bis`.
4. Ouvrir **Settings / Paramètres**. Dans **General**, ajouter la description `Dashboard construit à la main depuis les traces de l'atelier 03 (Python, Flask, Tempo).` et les étiquettes (**Tags**) `atelier04bis`, `opentelemetry`, `tempo`, `traceql`.
5. Laisser le fuseau horaire sur **Browser** ; dans **Graph tooltip**, choisir **Shared crosshair**, qui aligne les curseurs de tous les graphiques.
6. Régler la période sur **Last 30 minutes** (sélecteur en haut à droite) et le rafraîchissement automatique sur **30s**. Les panneaux de métriques refusent une période de plus de 3 heures avec Tempo 2.9.
7. Enregistrer le dashboard.

### 6.2 Les huit variables

Une variable est un paramètre nommé en haut du dashboard. Chaque requête de panneau la référence par `${nom}` : Grafana remplace ce texte par la valeur choisie avant d'envoyer la requête à Tempo. Une variable n'applique pas de filtre magique : **chaque requête doit la citer dans son sélecteur**.

Les listes à choix multiple utilisent le format `${nom:pipe}`, qui joint les valeurs cochées par `|`, ce qui donne une alternative d'expression régulière : `a|b`. Avec **All** et la valeur personnalisée `.*`, la requête reçoit `.*`.

**A. Variable de source de données**

1. Dans le dashboard, ouvrir **Settings → Variables → Add variable**.
2. **Name** : `tempo_ds` ; **Label** : Source Tempo.
3. **Type** : **Data source** ; **Type** de source recherché : **Tempo**.
4. Choisir **Tempo-Formation** comme valeur courante, confirmer la variable puis revenir au dashboard.
5. Enregistrer le dashboard.

**B. Variable de service**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `service` ; **Label** : Service.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
atelier03-flask,atelier03-demo
```

5. Cocher **Multi-value**.
6. Cocher **Include All option**.
7. Dans **Custom all value**, saisir `.*` (point, étoile) : avec **All**, la variable vaut alors l'expression régulière qui accepte tout.
8. Dans **Selection options**, laisser **All** comme valeur par défaut.
9. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

Elle limite tous les panneaux aux services cochés et répète le panneau P12.

**C. Variable de route**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `route` ; **Label** : Route HTTP.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
/,/health,/clients,/clients/<int:client_id>,/commandes,/commandes/<int:commande_id>,/simuler/erreur,/simuler/lent,inconnue
```

5. Cocher **Multi-value**.
6. Cocher **Include All option**.
7. Dans **Custom all value**, saisir `.*` (point, étoile) : avec **All**, la variable vaut alors l'expression régulière qui accepte tout.
8. Laisser **All** comme valeur par défaut.
9. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

Les routes sont les **modèles** de route Flask (attribut `app.http.route`). `inconnue` désigne une URL qui ne correspond à aucune route.

**D. Variable d'opération métier**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `operation` ; **Label** : Opération métier.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
lister_clients,recuperer_client,rechercher_client,creer_client,valider_client,verifier_unicite_email,enregistrer_client,lister_commandes,recuperer_commande,rechercher_commande,verifier_statut,calculer_montant,creer_commande,valider_commande_entree,verifier_client_actif,enregistrer_commande,commande_traitement,reception_commande,verifier_stock,calculer_total,valider_commande
```

5. Cocher **Multi-value**.
6. Cocher **Include All option**.
7. Dans **Custom all value**, saisir `.*` (point, étoile) : avec **All**, la variable vaut alors l'expression régulière qui accepte tout.
8. Laisser **All** comme valeur par défaut.
9. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

Les noms sont ceux des spans créés par `metier.py` et `demo.py`.

**E. Variable de type de commande**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `type_commande` ; **Label** : Type de commande.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
standard,express
```

5. Cocher **Multi-value**.
6. Cocher **Include All option**.
7. Dans **Custom all value**, saisir `.*` (point, étoile) : avec **All**, la variable vaut alors l'expression régulière qui accepte tout.
8. Laisser **All** comme valeur par défaut.
9. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

**F. Variable de code HTTP minimal**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `statut_min` ; **Label** : Code HTTP minimal.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
0,400,500
```

5. Laisser **Multi-value** et **Include All option** décochés : ce filtre n'accepte qu'une valeur à la fois.
6. Choisir **0** comme valeur courante : 0 = toutes les réponses ; 400 = erreurs client et serveur ; 500 = erreurs serveur.
7. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

Cette variable est utilisée dans une comparaison numérique : `span.app.http.status_code >= ${statut_min}`.

**G. Variable de durée minimale**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `duree_min` ; **Label** : Durée minimale.
3. **Type** : **Custom**.
4. **Values separated by comma** : saisir la liste ci-dessous, sans espace après les virgules.

```text
0ms,50ms,100ms,200ms,500ms
```

5. Laisser **Multi-value** et **Include All option** décochés : ce filtre n'accepte qu'une valeur à la fois.
6. Choisir **0ms** comme valeur courante. Elle ne garde que les spans plus longs que cette durée.
7. Confirmer (**Back to list / Retour à la liste**), revenir au dashboard et enregistrer.

Une durée minimale change la **population mesurée** : ne comparez pas des percentiles calculés avec des durées minimales différentes.

**H. Variable d'identifiant de trace**

1. Retourner dans **Settings → Variables → Add variable**.
2. **Name** : `trace_id` ; **Label** : Trace ID.
3. **Type** : **Text box**.
4. Laisser la valeur par défaut **vide**.
5. Dans la description, saisir : Coller un identifiant de trace (en-tête X-Trace-Id) pour l'afficher en bas du dashboard.
6. Confirmer, revenir au dashboard et enregistrer.

### 6.3 Contrôler les variables

1. Revenir au dashboard : les huit variables apparaissent en haut (la source de données, puis les sept autres).
2. Ouvrir la liste **Service** : **All**, `atelier03-flask`, `atelier03-demo`, avec des cases à cocher.
3. Ouvrir **Code HTTP minimal** : `0`, `400`, `500` ; une seule valeur est choisie.
4. Ouvrir **Settings → Variables** : la liste affiche les huit variables dans l'ordre `tempo_ds`, `service`, `route`, `operation`, `type_commande`, `statut_min`, `duree_min`, `trace_id`.
5. Enregistrer.

**Interpréter** : dans Settings → Variables, une icône ou un indicateur signale les variables qu'aucun panneau n'utilise encore : c'est normal à ce stade. Elles seront utilisées au chapitre 7.

---

## 7. Construire les panneaux un par un

Vérifier toute la période, les valeurs des variables et l'absence de filtre temporaire avant chaque contrôle. Une même section regroupe plusieurs panneaux ; les rangées (**Row**) sont facultatives, elles ne servent qu'à ranger.

**Règles valables pour tous les panneaux**

- **Un panneau à la fois.** Après chaque panneau : **Apply**, placement, **Save**. Ne jamais cliquer **Edit** sur un panneau existant pour en créer un autre : vous le remplaceriez.
- **TraceQL, pas Search.** Dans l'éditeur Tempo, l'onglet **TraceQL** accepte les requêtes de métriques ; **Search** ne les accepte pas.
- **Range pour les courbes et les indicateurs.** Une requête de métriques est une série dans le temps ; un indicateur la résume avec un calcul (Mean, Max, Sum).
- **Contrôler dans Query inspector.** La requête envoyée à Tempo est la vérité ; le texte saisi n'est qu'un modèle.

**Créer les rangées (facultatif)**

1. Cliquer **Edit / Modifier**.
2. Cliquer **Add / Ajouter → Row**.
3. Renommer la rangée (crayon ou engrenage de la rangée) avec le nom de la section ci-dessous.
4. Placer la rangée au-dessus des panneaux de la section. Si l'interface de votre version ne propose pas les rangées, ignorez cette étape.

Sections : Guide ; Vue d'ensemble HTTP (service Flask) ; Trafic HTTP par route et par code ; Traitements métier (spans internes) ; Operations et commandes ; Traces à examiner ; Investigation d'une trace.


#### Section : Guide

### 7.1 P01 — Guide de lecture

**Question et limite :** Un panneau de texte qui rappelle comment lire le dashboard.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**.
4. Choisir n'importe quelle source si elle est demandée : ce panneau n'interroge rien.
5. Dans le sélecteur de visualisation à droite, choisir **Text**.

**B. Saisir le contenu**

1. Dans les options du panneau, choisir **Mode = Markdown**.
2. Dans **Content**, remplacer le texte initial par le bloc ci-dessous.

```text
**Comment lire ce dashboard**

- Les **variables** en haut filtrent les requetes : service, route, operation metier, type de commande, code HTTP minimal, duree minimale.
- Les panneaux de **debit, d'erreurs et de latence** sont des *metriques calculees a la volee a partir des traces* (TraceQL metrics) : `rate()`, `quantile_over_time()`...
- Le panneau **Latence p95 par operation** est *repete* pour chaque service selectionne.
- Les **tableaux de traces** listent des traces reelles : cliquer un identifiant ouvre la trace.
- Pour examiner une trace ici meme, coller son identifiant (en-tete `X-Trace-Id`) dans la variable **Trace ID**.
- Fenetre de temps : 3 heures au maximum pour les panneaux de metriques.
```

**C. Vérifier avant de sauvegarder**

1. Le texte s'affiche en Markdown : liste à puces, mots en gras, noms de variables en code.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P01 — Guide de lecture**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **24 colonnes de large sur 24** et **5 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Vue d'ensemble HTTP (service Flask)

### 7.2 P02 — Requêtes HTTP / s

**Question et limite :** Débit des spans serveur (`kind = server`) qui respectent tous les filtres des variables. Les opérations internes ne sont pas comptées.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | rate()
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Mean** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
6. Régler **Decimals** sur **2**.
7. Dans **Thresholds**, ne garder que la base **Green** : ce panneau n'a pas de seuil d'alerte.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Une valeur de l'ordre du débit demandé au générateur (`--rps`) tant que le trafic est actif.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P02 — Requêtes HTTP / s**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.3 P03 — Erreurs serveur (5xx) / s

**Question et limite :** Réponses dont le code est supérieur ou égal à 500. Ce panneau ignore volontairement Code HTTP minimal et Durée minimale.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= 500 } | rate()
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Mean** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
6. Régler **Decimals** sur **2**.
7. Dans **Thresholds**, conserver la base **Green** et ajouter un seuil **Red** à **0.001**.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Zéro (vert) avec le scénario `normal` ; non nul (rouge) avec `erreurs` ou `mixte`, à cause de `/simuler/erreur`.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P03 — Erreurs serveur (5xx) / s**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.4 P04 — Erreurs client (4xx) / s

**Question et limite :** Réponses 404, 400 et 409 : erreurs de l'appelant, pas pannes du service.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= 400 && span.app.http.status_code < 500 } | rate()
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Mean** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
6. Régler **Decimals** sur **2**.
7. Dans **Thresholds**, conserver la base **Green** et ajouter un seuil **Orange** à **0.05**.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Une petite valeur non nulle, même avec le scénario `normal`.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P04 — Erreurs client (4xx) / s**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.5 P05 — Latence p50

**Question et limite :** Médiane de la durée des spans serveur filtrés. Un filtre de durée change la population mesurée.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | quantile_over_time(duration, .5)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Mean** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **seconds (s)**.
6. Régler **Decimals** sur **3**.
7. Dans **Thresholds**, ne garder que la base **Green** : ce panneau n'a pas de seuil d'alerte.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Quelques millisecondes à quelques dizaines de millisecondes.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P05 — Latence p50**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.6 P06 — Latence p95

**Question et limite :** 95 % des requêtes sont plus rapides que cette valeur.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | quantile_over_time(duration, .95)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Mean** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **seconds (s)**.
6. Régler **Decimals** sur **3**.
7. Dans **Thresholds**, conserver la base **Green** et ajouter un seuil **Orange** à **0.2** puis un seuil **Red** à **0.5**.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Vert avec `normal` ; orange ou rouge avec `lent` (route `/simuler/lent`).
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P06 — Latence p95**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.7 P07 — Latence max

**Question et limite :** Durée maximale observée : un seul span lent suffit à la faire monter. Le calcul est Max, pas Mean.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | max_over_time(duration)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Max** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **seconds (s)**.
6. Régler **Decimals** sur **3**.
7. Dans **Thresholds**, ne garder que la base **Green** : ce panneau n'a pas de seuil d'alerte.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Supérieure ou égale à la latence p95.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P07 — Latence max**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **4 colonnes de large sur 24** et **4 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Trafic HTTP par route et par code

### 7.8 P08 — Débit par route (req/s)

**Question et limite :** Une série par route Flask (modèle de route, pas URL réelle : pas d'explosion de cardinalité).

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | rate() by (span.app.http.route)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
5. Dans **Graph styles**, choisir **Style = Lines** ; laisser **Stack series = Off**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Une courbe par route sollicitée par le générateur.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P08 — Débit par route (req/s)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.9 P09 — Débit par code HTTP (req/s)

**Question et limite :** Une série par code de réponse, en barres empilées.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | rate() by (span.app.http.status_code)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
5. Dans **Graph styles**, choisir **Style = Bars** et **Stack series = Normal**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Surtout 200 et 201, avec un peu de 404, 400 et 409.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P09 — Débit par code HTTP (req/s)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.10 P10 — Latence p95 par route

**Question et limite :** Une série par route ; permet de repérer la route lente.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= ${statut_min} && duration >= ${duree_min} } | quantile_over_time(duration, .95) by (span.app.http.route)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **seconds (s)**.
5. Dans **Graph styles**, choisir **Style = Lines** ; laisser **Stack series = Off**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Avec `lent`, la courbe de `/simuler/lent` domine.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P10 — Latence p95 par route**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.11 P11 — Erreurs (code >= 400) par route (req/s)

**Question et limite :** Erreurs client et serveur confondues, par route.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" && span.app.http.status_code >= 400 } | rate() by (span.app.http.route)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **requests/sec (rps)**.
5. Dans **Graph styles**, choisir **Style = Bars** et **Stack series = Normal**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Avec `erreurs`, `/simuler/erreur` et les routes à 404 apparaissent.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P11 — Erreurs (code >= 400) par route (req/s)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Traitements métier (spans internes)

### 7.12 P12 — Latence p95 par opération - ${service}

**Question et limite :** Une série par opération métier. Le panneau est **répété** : un exemplaire par service coché dans la variable Service.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = internal && name =~ "${operation:pipe}" && duration >= ${duree_min} } | quantile_over_time(duration, .95) by (name)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **seconds (s)**.
5. Dans **Graph styles**, choisir **Style = Lines** ; laisser **Stack series = Off**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.
8. Dans **Panel options → Repeat options**, choisir **Repeat by variable = service**, **Direction = Horizontal** et **Max per row = 2**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Avec Service = All : deux exemplaires, `atelier03-flask` et `atelier03-demo`.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P12 — Latence p95 par opération - ${service}**, en gardant `${service}` tel quel : Grafana le remplace par le service de chaque exemplaire. La variable Service doit être à choix multiple.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Opérations et commandes

### 7.13 P13 — Appels par opération (par seconde)

**Question et limite :** Débit des spans internes par nom d'opération.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = internal && name =~ "${operation:pipe}" } | rate() by (name)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **ops/sec (ops)**.
5. Dans **Graph styles**, choisir **Style = Lines** ; laisser **Stack series = Off**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Une courbe par opération métier appelée.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P13 — Appels par opération (par seconde)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.14 P14 — Commandes traitées par type (programme demo)

**Question et limite :** Nombre de commandes traitées par `app.demo`, par type (`standard` ou `express`). Demande que `--avec-demo` ait été utilisé.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name = "atelier03-demo" && name = "commande_traitement" && span.commande.type =~ "${type_commande:pipe}" } | count_over_time() by (span.commande.type)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **short**.
5. Dans **Graph styles**, choisir **Style = Bars** et **Stack series = Normal**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Des barres `standard` et `express`.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P14 — Commandes traitées par type (programme demo)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.15 P15 — Montant moyen par type de commande

**Question et limite :** Moyenne de l'attribut `commande.montant` par type.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name = "atelier03-demo" && name = "commande_traitement" && span.commande.type =~ "${type_commande:pipe}" } | avg_over_time(span.commande.montant) by (span.commande.type)
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Time series**.
4. Dans **Standard options → Unit**, choisir **Euro (€)**.
5. Dans **Graph styles**, choisir **Style = Lines** ; laisser **Stack series = Off**.
6. Dans **Legend**, choisir **Mode = Table**, **Placement = Bottom**, et cocher les valeurs **Mean** et **Max**.
7. Dans **Tooltip**, choisir **Mode = All** et **Sort order = Descending**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Deux courbes, `standard` et `express` (le supplément express relève le montant).
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P15 — Montant moyen par type de commande**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **16 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.16 P16 — Commandes refusées (stock)

**Question et limite :** Commandes du programme demo dont le span est en erreur (stock insuffisant). Le calcul est Sum : chaque point est un nombre par pas de temps.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name = "atelier03-demo" && name = "commande_traitement" && status = error } | count_over_time()
```

**B. Configurer le calcul et la visualisation**

1. Sous la requête, ouvrir **Metrics options** et choisir **Type = Range** (une série dans le temps). Laisser **Step** sur sa valeur automatique.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Stat**.
4. Dans **Value options → Calculation**, choisir **Sum** : la requête renvoie une courbe, le calcul la résume en un nombre.
5. Dans **Standard options → Unit**, choisir **short**.
6. Régler **Decimals** sur **0**.
7. Dans **Thresholds**, conserver la base **Green** et ajouter un seuil **Red** à **1**.
8. Laisser **Graph mode = Area** : la courbe en fond montre l'évolution de la série renvoyée (requête Range).
9. Laisser le champ **No value** vide : ne pas transformer toute absence de données en zéro rassurant.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Zéro tant qu'aucune commande n'est refusée.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P16 — Commandes refusées (stock)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **8 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Traces à examiner

### 7.17 P17 — Traces récentes

**Question et limite :** Traces réelles du ou des services choisis, plus longues que la durée minimale.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && duration >= ${duree_min} }
```

**B. Configurer la visualisation**

1. Dans l'éditeur de requête, repérer **Table format** et choisir **Traces**.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Table**.
4. Laisser les colonnes par défaut : l'identifiant de trace est cliquable et ouvre la trace.
5. Laisser **No value** vide : un tableau vide est une information, pas une erreur.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Une liste de traces ; cliquer un identifiant ouvre la trace.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P17 — Traces récentes**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **24 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.18 P18 — Traces en erreur

**Question et limite :** Traces dont au moins un span est en erreur. Un 404 n'y figure pas : le span HTTP reste sans erreur.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && status = error }
```

**B. Configurer la visualisation**

1. Dans l'éditeur de requête, repérer **Table format** et choisir **Traces**.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Table**.
4. Laisser les colonnes par défaut : l'identifiant de trace est cliquable et ouvre la trace.
5. Laisser **No value** vide : un tableau vide est une information, pas une erreur.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Vide avec `normal` ; des traces avec `erreurs`.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P18 — Traces en erreur**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.19 P19 — Spans métier les plus lents (> 100 ms)

**Question et limite :** Des **spans** (et non des traces) internes de plus de 100 ms.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous.

```text
{ resource.service.name =~ "${service:pipe}" && kind = internal && duration > 100ms }
```

**B. Configurer la visualisation**

1. Dans l'éditeur de requête, repérer **Table format** et choisir **Spans**.
2. Cliquer **Run queries / Exécuter les requêtes**.
3. Ouvrir le sélecteur de visualisation à droite et choisir **Table**.
4. Laisser les colonnes par défaut : l'identifiant de trace est cliquable et ouvre la trace.
5. Laisser **No value** vide : un tableau vide est une information, pas une erreur.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Les opérations métier les plus longues.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P19 — Spans métier les plus lents (> 100 ms)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **12 colonnes de large sur 24** et **8 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

#### Section : Investigation d'une trace

### 7.20 P20 — Trace sélectionnée (variable Trace ID)

**Question et limite :** Affiche la cascade de spans de la trace dont l'identifiant est dans la variable Trace ID.

**A. Ajouter une nouvelle visualisation**

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)** dans Dashboards.
2. Cliquer **Edit / Modifier** si le dashboard n'est pas en édition.
3. Vérifier la période (**Last 15 minutes** pendant que le trafic tourne), les valeurs des variables (**All** pour Service, Route, Opération et Type de commande ; **0** pour Code HTTP minimal ; **0ms** pour Durée minimale) et que du trafic a été généré dans les dernières minutes.
4. Cliquer **Add / Ajouter → Visualization / Visualisation**, ou directement **Add visualization**. Ne pas ouvrir la modification du panneau précédent.
5. Choisir **Tempo-Formation** pour ouvrir l'éditeur.
6. Dans la liste des sources de l'éditeur, choisir **${tempo_ds}** si la variable est proposée ; sinon conserver **Tempo-Formation** et noter le choix fixe.
7. Dans l'éditeur de requête, ouvrir l'onglet **TraceQL** (pas **Search**), cliquer dans le champ de requête, sélectionner le texte initial et le remplacer par le bloc ci-dessous. Si votre version refuse un identifiant dans cet onglet, utiliser l'onglet de requête par identifiant de trace (voir 11.16).

```text
${trace_id}
```

**B. Configurer la visualisation**

1. Cliquer **Run queries / Exécuter les requêtes** : le panneau reste vide tant que la variable Trace ID est vide.
2. Ouvrir le sélecteur de visualisation à droite et choisir **Traces**.

**C. Vérifier avant de sauvegarder**

1. Résultat attendu : Vide tant que la variable est vide ; la cascade apparaît quand vous collez un identifiant.
2. Ouvrir **Query inspector → Query** (ou **Inspect → Query**) : la requête envoyée ne doit plus contenir `${`, car chaque variable a été remplacée par sa valeur (avec **All**, `.*`).
3. Si le panneau est vide, relancer la même requête dans **Explore** avec la source **Tempo-Formation** et la même période : si Explore répond, le défaut vient du panneau ; sinon, voir le chapitre 11.
4. Ces valeurs dépendent du trafic généré : il n'y a pas de valeur de référence exacte, seulement l'ordre de grandeur et la forme attendus.

**D. Placer et enregistrer**

1. Dans **Panel options / Options du panneau**, saisir le titre **P20 — Trace sélectionnée (variable Trace ID)**.
2. Cliquer **Back to dashboard / Apply / Appliquer** pour revenir au dashboard. Si l'interface utilise une autre action de retour qui conserve le panneau, l'utiliser.
3. Maintenir le clic sur l'en-tête ou la poignée du nouveau panneau, le glisser dans la bonne section et relâcher.
4. Tirer le coin inférieur du panneau pour obtenir environ **24 colonnes de large sur 24** et **14 unités de hauteur** ; les valeurs, axes et légendes doivent rester lisibles.
5. Cliquer **Save dashboard / Enregistrer** et confirmer la sauvegarde.
6. Vérifier que les panneaux déjà créés sont toujours présents et n'ont pas été remplacés.

### 7.21 Contrôle d'ensemble

1. Ouvrir **[A04bis] Observabilité Python / Flask (Tempo)**, période **Last 15 minutes**, trafic actif (`--scenario mixte`).
2. Compter les panneaux : 20 (P01 à P20), plus un exemplaire de P12 par service coché.
3. Vérifier qu'aucun panneau n'affiche un message d'erreur rouge dans son coin supérieur gauche.
4. Ouvrir **Settings → Variables** : les huit variables sont utilisées (aucun indicateur de variable orpheline).
5. Passer **Service** de **All** à `atelier03-flask` : les panneaux se recalculent et P12 n'a plus qu'un exemplaire. Revenir à **All**.
6. Enregistrer.

### 7.22 Sauvegarder et exporter

1. Dans le dashboard, cliquer **Export → Export as JSON**.
2. Laisser **Export the dashboard to use in another instance** décoché (le dashboard utilise la source par variable ou par nom).
3. Cliquer **Download file** et conserver le fichier `[A04bis] Observabilité Python / Flask (Tempo)-<date>.json` hors du volume Docker, par exemple dans `exports/`.
4. Pour le réimporter plus tard : **Dashboards → New → Import**, déposer le fichier, choisir le dossier `Atelier 04 bis`, cliquer **Import**. Si l'identifiant (uid) existe déjà, Grafana propose de le changer ou d'écraser.

**Pourquoi c'est important** : le dashboard vit dans la base de Grafana. Une suppression des volumes le détruit ; l'export JSON est votre copie de sauvegarde. Versionner ce fichier avec git, c'est la première étape vers l'approche « dashboard as code » de l'atelier 04.

---

## 8. Utiliser le dashboard

### 8.1 Ouvrir le dashboard

Avec Flask et le trafic actifs (étapes 5.2 et 5.3), ouvrez `http://localhost:3000`, **Dashboards**, dossier **Atelier 04 bis**, puis **[A04bis] Observabilité Python / Flask (Tempo)**.

Réglez en haut à droite la période sur **Last 15 minutes** et laissez le rafraîchissement automatique de 30 secondes.

### 8.2 Les sections

| Section | Contenu | Lecture |
|---|---|---|
| Guide | Rappel d'utilisation | — |
| Vue d'ensemble HTTP | 6 indicateurs : débit, erreurs 5xx et 4xx par seconde, latences p50, p95, max | État global du service Flask |
| Trafic HTTP par route et par code | 4 courbes | Quelle route est sollicitée, lente, en erreur |
| Traitements métier | Latence p95 par opération, **répétée par service** | Quelle étape métier ralentit |
| Opérations et commandes | Appels par opération ; commandes par type ; montant moyen ; commandes refusées | Activité métier |
| Traces à examiner | Traces récentes, traces en erreur, spans lents | Passer de la métrique à des traces réelles |
| Investigation | Une trace complète, choisie par la variable Trace ID | Cascade de spans |

### 8.3 Les variables en action

| Variable | Type | Effet |
|---|---|---|
| Source Tempo | Source de données | Choix de la datasource Tempo des panneaux |
| Service | Choix multiple, All | Limite tous les panneaux aux services cochés ; répète le panneau « Latence p95 par opération » |
| Route HTTP | Choix multiple, All | Limite les panneaux HTTP à des routes précises |
| Opération métier | Choix multiple, All | Limite les panneaux de la section métier |
| Type de commande | Choix multiple, All | Limite les panneaux sur les commandes du programme demo |
| Code HTTP minimal | Choix unique : 0, 400, 500 | Ne garde que les réponses au-dessus de ce code |
| Durée minimale | Choix unique : 0 ms à 500 ms | Ne garde que les spans plus longs |
| Trace ID | Texte libre | Affiche la trace dans le dernier panneau |

### 8.4 Manipulations guidées

**M1 — Le choix « All » et la sélection multiple.** Laissez Service sur All : vérifiez que le panneau « Latence p95 par opération » est répété deux fois (`atelier03-flask` et `atelier03-demo`). Décochez All et cochez seulement `atelier03-flask` : un seul panneau reste, et les autres panneaux changent de valeur. **Interpréter** : si les panneaux affichent « No data » avec All, la substitution de `${service:pipe}` par `.*` ne fonctionne pas dans votre version de Grafana : voir le chapitre 11.

**M2 — Filtrer une route.** Dans Route HTTP, décochez All et choisissez `/commandes/<int:commande_id>`. Le panneau « Débit par route » ne montre plus qu'une courbe ; les indicateurs du haut se recalculent sur cette route.

**M3 — Ne garder que les erreurs.** Réglez Code HTTP minimal sur 400. Le panneau « Débit par code HTTP » ne montre plus que 404, 400 et 409 ; le panneau « Requêtes HTTP / s » compte uniquement les réponses d'erreur.

**M4 — Ne garder que les lenteurs.** Réglez Durée minimale sur 100ms. Comparez avec 0ms : les latences p50 et p95 remontent, car les spans courts sont exclus du calcul. **Interpréter** : un filtre de durée change la population mesurée, pas seulement l'affichage ; ne comparez pas des percentiles calculés avec des filtres différents.

**M5 — Les opérations métier.** Dans Opération métier, ne gardez que `rechercher_commande`, `verifier_statut` et `calculer_montant`. Les panneaux « Latence p95 par opération » et « Appels par opération » se limitent à ces spans.

**M6 — Du chiffre à la trace.** Dans « Traces en erreur », cliquez l'identifiant d'une trace : elle s'ouvre. Copiez l'identifiant, collez-le dans la variable Trace ID : le dernier panneau affiche la cascade des spans dans le dashboard. **Interpréter** : une requête à `/clients/9999` produit une trace où le span `rechercher_client` est en erreur alors que le span HTTP reste sans erreur : la réponse 404 est une erreur client, pas serveur.

### 8.5 Injecter un incident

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

### 8.6 Arrêter

```bash
bash scripts/arreter_pile.sh
```

**Attention** : l'option `--supprimer-donnees` supprime aussi la base de Grafana, donc **votre dashboard**. Exportez-le avant (7.22).

---


---

## 9. Lire le dashboard : du symptôme à la cause

Le chemin d'investigation type, que vous rejouez avec le scénario `mixte` :

1. **Constater.** L'indicateur « Latence p95 » est rouge. Il dit qu'une partie des requêtes dépasse 0,5 s, pas laquelle.
2. **Localiser.** « Latence p95 par route » montre quelle route porte le pic : `/simuler/lent`.
3. **Vérifier le périmètre.** « Débit par route » indique si cette route est fréquente. Une route lente mais rare pèse peu sur l'expérience.
4. **Chercher la cause métier.** « Latence p95 par opération » du service Flask indique si une opération interne ralentit. Pour `/simuler/lent`, aucune opération métier n'est concernée : la lenteur est dans la route elle-même. Une lenteur de `/commandes/<id>` serait au contraire visible dans `rechercher_commande`.
5. **Prendre un exemple.** Réglez Durée minimale sur 500ms. Le tableau « Traces récentes » ne contient plus que des traces lentes. Ouvrez-en une.
6. **Confirmer.** Dans la cascade, repérez le span le plus long et ses attributs (`app.http.route`, `app.http.status_code`).

Même démarche pour les erreurs : indicateur 5xx, route concernée, tableau « Traces en erreur », span en erreur, événement `exception` du span.

---


---

## 10. Limites et prolongements

- **Pas de pourcentage d'erreurs.** Avec Tempo 2.9, aucune expression ne divise une requête par une autre. Le dashboard affiche des débits d'erreurs (par seconde) à côté du débit total. Les versions récentes de Tempo documentent des expressions arithmétiques de la forme `100 * ({status=error} | count_over_time()) / ({} | count_over_time())`. Avec une telle version, un panneau « Taux d'erreurs (%) » devient possible.
- **Fenêtre de 3 heures.** Les panneaux de métriques refusent des périodes plus longues avec cette version. Pour de l'historique, on utilise des métriques stockées (Prometheus ou Mimir) alimentées par le metrics-generator de Tempo (processeur `span-metrics`).
- **Calcul coûteux.** Chaque panneau lance une requête sur les blocs de traces. Beaucoup de panneaux et un rafraîchissement court chargent Tempo : le rafraîchissement du dashboard est de 30 secondes.
- **Variables custom.** Les listes de services, routes et opérations sont saisies à la main dans les variables. Un nouveau service n'apparaît pas tout seul. Selon votre version de Grafana, l'éditeur de variables peut proposer pour Tempo un type de requête qui lit les valeurs d'un attribut ; à vérifier dans l'éditeur, car cet atelier n'en dépend pas.
- **Pas d'alerte.** Le dashboard n'alerte personne. L'alerte sur une requête de métriques est une extension naturelle.
- **Pas de heatmap.** `histogram_over_time` existe mais sa visualisation demande un réglage de panneau propre à votre version de Grafana ; elle n'est pas fournie.
- **Exemplars.** Les requêtes de métriques peuvent rattacher des traces exemplaires aux points d'une courbe, avec un réglage côté Tempo. Non utilisé ici.

---


---

## 11. Diagnostic et dépannage

Format : symptôme, cause probable, diagnostic, correction, résultat attendu.

### 11.1 `localblocks processor not found`

- **Symptôme** : les panneaux de métriques affichent une erreur ; le script `04` signale `localblocks processor not found`.
- **Cause** : le bloc `overrides` de `tempo.yaml` n'est pas pris en compte.
- **Diagnostic** : `docker compose -f infra/docker-compose.yml exec tempo cat /etc/tempo/tempo.yaml | grep -A4 overrides` ; `docker compose logs tempo | tail`.
- **Correction** : vérifier `overrides.defaults.metrics_generator.processors: [local-blocks]`, puis `cd infra && docker compose up -d --force-recreate tempo`.
- **Résultat attendu** : `python scripts/04_verifier_metriques_tempo.py --service atelier03-flask` affiche `[OK ]`.


### 11.2 Tempo ne démarre pas après la modification

- **Symptôme** : le conteneur `tempo` redémarre ; `docker compose ps` indique `Restarting`.
- **Cause** : option de configuration refusée par votre version (nom de clé, indentation).
- **Diagnostic** : `docker compose logs tempo | head -30` : l'erreur de lecture de configuration nomme la clé.
- **Correction** : corriger la clé ; en dernier recours, retirer `traces_storage` puis `storage` du bloc `metrics_generator` et relancer, en gardant `processor` et `overrides`.
- **Résultat attendu** : `curl http://127.0.0.1:3200/ready` répond `ready`.


### 11.3 Le dashboard a disparu ou n'apparaît pas

- **Symptôme** : le dossier « Atelier 04 bis » est vide, ou le dashboard n'existe plus après un redémarrage.
- **Causes** : volumes supprimés (`docker compose down --volumes`, `--supprimer-donnees`) ; dashboard jamais enregistré ; enregistré dans un autre dossier ; nom de projet Compose différent qui a créé de nouveaux volumes.
- **Diagnostic** : **Dashboards**, barre de recherche : chercher `A04bis` ; `docker volume ls | grep grafana` ; `docker compose -f infra/docker-compose.yml ps`.
- **Correction** : réimporter l'export JSON (7.22) : **Dashboards → New → Import**. Sans export, il faut le reconstruire (chapitres 6 et 7).
- **Résultat attendu** : le dashboard réapparaît dans le dossier choisi.

### 11.4 Panneaux « No data »

- **Symptôme** : tous les panneaux de métriques sont vides.
- **Causes** : pas de trafic, mauvaise période, Flask en mode console, trafic trop récent.
- **Diagnostic** : `echo $OTEL_EXPORTER` dans le terminal de Flask ; `python scripts/04_verifier_metriques_tempo.py --service atelier03-flask` ; recherche du service dans Explore (Tempo) ; période de 15 minutes.
- **Correction** : relancer Flask avec `source scripts/env_otlp.sh`, générer du trafic, patienter 30 secondes.
- **Résultat attendu** : les panneaux se remplissent au prochain rafraîchissement.


### 11.5 « No data » seulement avec la sélection « All »

- **Symptôme** : les panneaux fonctionnent avec une valeur cochée, mais pas avec **All**.
- **Causes** : la valeur personnalisée `.*` n'est pas saisie dans **Custom all value** ; ou le format `:pipe` n'est pas substitué comme prévu avec All dans votre version.
- **Diagnostic** : ouvrir un panneau, **Inspect → Query** : lire la requête réellement envoyée ; dans **Settings → Variables**, ouvrir la variable et lire **Custom all value**.
- **Correction** : renseigner `.*` dans **Custom all value** de chaque variable à choix multiple ; si le problème persiste, remplacer `${service:pipe}` par `${service:regex}` (ou `${service}`) dans la requête du panneau, panneau par panneau.
- **Résultat attendu** : la requête envoyée contient `=~ ".*"` ou la liste des valeurs, et les données reviennent.

### 11.6 Les séries sont absentes pour un panneau qui filtre sur un attribut

- **Symptôme** : panneaux HTTP vides alors que d'autres fonctionnent.
- **Cause** : les attributs `app.http.route` et `app.http.status_code` sont absents des spans (Flask lancé avec l'ancien code de l'atelier 03).
- **Diagnostic** : dans Explore, requête `{ resource.service.name = "atelier03-flask" && kind = server }` ; ouvrir une trace et chercher `app.http.route`.
- **Correction** : lancer Flask depuis le dossier de l'atelier 04, venv actif.
- **Résultat attendu** : les attributs apparaissent sur le span serveur.


### 11.7 Erreur « time range too long » ou équivalente

- **Symptôme** : les panneaux de métriques échouent quand la période dépasse 3 heures.
- **Cause** : limite `query_frontend.metrics.max_duration` de Tempo 2.9.
- **Correction** : réduire la période, ou relever la limite dans `tempo.yaml` (`query_frontend: metrics: max_duration: 6h`) en acceptant le coût des requêtes.
- **Résultat attendu** : les panneaux répondent pour la période choisie.


### 11.8 Le panneau n'affiche pas de courbe

- **Symptôme** : le panneau affiche une liste de traces, une table ou « No data » au lieu d'une courbe ou d'un nombre.
- **Causes** : onglet **Search** utilisé à la place de **TraceQL** ; **Metrics options → Type** sur **Instant** ; fonction de métriques absente de la requête (`| rate()`) ; **Table format** réglé sur Traces.
- **Diagnostic** : relire la requête dans l'éditeur ; **Inspect → Panel JSON** : le champ du type de requête de métriques doit désigner une plage (`range`). Le nom du champ peut varier selon la version.
- **Correction** : onglet **TraceQL**, requête avec une fonction de métriques, **Type = Range**, puis choisir la visualisation **Stat** ou **Time series**.
- **Résultat attendu** : la courbe apparaît ; en cas de nom de champ différent, comparer avec le panneau construit dans Explore (5.5).

### 11.9 Variable vide ou valeur par défaut incorrecte

- **Symptôme** : une liste déroulante est vide, ou la valeur affichée n'est pas celle attendue.
- **Causes** : valeurs mal séparées (espace après une virgule, virgule oubliée) ; valeur courante qui n'est pas dans la liste ; **Multi-value** ou **Include All option** oubliés ; **Custom all value** vide.
- **Diagnostic** : **Settings → Variables**, ouvrir la variable : l'aperçu des valeurs (**Preview of values**) en bas de l'écran montre ce que Grafana a compris.
- **Correction** : corriger la liste ; une valeur de variable ne peut pas contenir de virgule ; choisir la valeur par défaut dans la liste du dashboard, puis enregistrer.
- **Résultat attendu** : l'aperçu liste toutes les valeurs saisies, et les panneaux se recalculent quand on change de valeur.

### 11.10 Le panneau répété n'apparaît qu'une fois

- **Symptôme** : « Latence p95 par opération » n'est pas dupliqué.
- **Cause** : un seul service coché, ou variable non multiple.
- **Correction** : vérifier que **Repeat by variable** vaut `service`, que la variable est à choix multiple, puis cocher plusieurs services ou All.
- **Résultat attendu** : un panneau par service.


### 11.11 Le panneau Trace n'affiche rien ou une erreur

- **Symptôme** : le dernier panneau est vide ou signale une requête invalide.
- **Causes** : variable Trace ID vide ; identifiant incorrect ; trace pas encore stockée ; version de Grafana qui attend un autre type de requête pour un identifiant.
- **Diagnostic** : tester l'identifiant dans Explore (Tempo, requête par identifiant de trace) ; `curl -s http://127.0.0.1:3200/api/traces/<identifiant>` : une réponse non vide prouve que Tempo possède la trace.
- **Correction** : coller un identifiant valide (32 caractères hexadécimaux) ; patienter quelques secondes.
- **Résultat attendu** : la cascade s'affiche.


### 11.12 Des modifications sont perdues

- **Symptôme** : un panneau ou un réglage disparaît au rechargement de la page.
- **Causes** : **Apply** sans **Save dashboard** ; navigation vers une autre page sans enregistrer ; dashboard copié depuis l'atelier 04 et toujours provisionné (« Cannot save provisioned dashboard »).
- **Correction** : enregistrer après chaque panneau ; pour un dashboard provisionné, utiliser **Save as** et créer votre copie dans le dossier `Atelier 04 bis`.
- **Résultat attendu** : après rechargement (F5), tous les panneaux sont là.

### 11.13 Ports déjà utilisés ou piles des ateliers 03 et 04 actives

- **Symptôme** : `docker compose up` signale un port occupé.
- **Diagnostic** : `bash scripts/00_verifier_prerequis.sh`.
- **Correction** : `bash scripts/arreter_pile.sh` dans les ateliers 03 et 04 ; `sudo systemctl stop grafana-server loki-formation alloy` pour les services natifs.
- **Résultat attendu** : tous les ports de la pile sont libres.


### 11.14 Le générateur de trafic ne joint pas Flask

- **Symptôme** : `Service injoignable`.
- **Cause** : Flask n'est pas lancé, ou écoute sur un autre port.
- **Correction** : `python -m app.flask_app` dans un autre terminal ; `--url http://127.0.0.1:5001` si `PORT=5001`.
- **Résultat attendu** : le script affiche le décompte des réponses.

---


### 11.15 Un nouveau panneau a remplacé un panneau existant

- **Symptôme** : un panneau a pris le titre et la requête d'un autre ; un panneau a disparu.
- **Cause** : le bouton **Edit** d'un panneau existant a été utilisé à la place de **Add → Visualization**.
- **Diagnostic** : **Settings → Versions** (si proposé) liste les versions enregistrées du dashboard.
- **Correction** : restaurer la version précédente, ou recréer le panneau supprimé en suivant son bloc du chapitre 7.
- **Résultat attendu** : les 20 panneaux sont présents.

### 11.16 Le panneau Trace n'accepte pas l'identifiant

- **Symptôme** : le panneau P20 signale une requête invalide, ou reste vide avec une variable renseignée.
- **Cause** : selon la version de Grafana, l'éditeur Tempo attend l'identifiant dans un onglet ou un champ distinct du TraceQL.
- **Diagnostic** : tester l'identifiant dans Explore (Tempo) : `curl -s http://127.0.0.1:3200/api/traces/<identifiant>` doit répondre.
- **Correction** : utiliser le mode de requête par identifiant de trace proposé par l'éditeur et saisir `${trace_id}` ; conserver la visualisation **Traces**.
- **Résultat attendu** : la cascade s'affiche quand la variable Trace ID contient un identifiant valide (32 caractères hexadécimaux).

### 11.17 La variable de source n'est pas proposée dans l'éditeur

- **Symptôme** : la liste des sources de l'éditeur ne propose pas `${tempo_ds}`.
- **Cause** : variable de type **Data source** non enregistrée, type de source différent de **Tempo**, ou version de l'éditeur qui ne liste pas les variables.
- **Correction** : vérifier **Settings → Variables → tempo_ds** ; sinon conserver **Tempo-Formation** (choix fixe, noté dans votre compte rendu), ce qui ne change aucune requête.
- **Résultat attendu** : le panneau interroge Tempo dans les deux cas.

### 11.18 La valeur d'un indicateur semble trompeuse

- **Symptôme** : un indicateur ne correspond pas à ce que montre la courbe en fond.
- **Cause** : le **Calculation** de **Value options** ne convient pas : **Mean** moyenne la série, **Max** prend le pic, **Sum** additionne les points, **Last** prend le dernier point.
- **Correction** : utiliser le calcul prévu par le bloc du panneau (Mean pour les débits et latences, Max pour la latence maximale, Sum pour un nombre de commandes). Un dernier point peut être incomplet : ne l'utilisez pas pour un débit.
- **Résultat attendu** : la valeur est cohérente avec la courbe sur la période choisie.

---

## 12. Exercices

Les exercices se font dans Grafana, sur votre dashboard **[A04bis] Observabilité Python / Flask (Tempo)**. Chacun se termine par un enregistrement. Les corrections sont au chapitre 13.

### Exercice 1 — Ajouter un panneau

**Objectif** : ajouter un indicateur « Commandes express traitées ».

**Consignes** : créer un panneau **Stat** qui compte les spans `commande_traitement` du service demo dont `span.commande.type` vaut `express`. Largeur 8, hauteur 4. Calcul **Sum**, **Decimals = 0**.

**Étapes**
1. Suivre les blocs A à D du panneau P16, en changeant la requête.
2. Saisir la requête dans l'onglet **TraceQL** :

```text
{ resource.service.name = "atelier03-demo" && name = "commande_traitement" && span.commande.type = "express" } | count_over_time()
```

3. Choisir **Type = Range**, visualisation **Stat**, calcul **Sum**.
4. Titre : `X01 — Commandes express traitées`.
5. Lancer `python -m app.demo --type express` plusieurs fois en mode OTLP, puis observer la valeur.

**Résultat attendu** : l'indicateur augmente à chaque commande express ; les 20 panneaux d'origine sont toujours présents.

### Exercice 2 — Ajouter une variable et un panneau

**Objectif** : filtrer les recherches par résultat (`trouve` ou `introuvable`).

**Consignes** : ajouter une variable **Custom** `resultat` (valeurs `trouve,introuvable`, **Multi-value**, **Include All option**, **Custom all value** `.*`), puis un panneau **Time series** en barres empilées « Recherches par résultat ».

**Étapes**
1. Créer la variable en suivant 6.2.
2. Créer le panneau avec la requête :

```text
{ resource.service.name =~ "${service:pipe}" && name =~ "rechercher_.*" && span.app.resultat =~ "${resultat:pipe}" } | count_over_time() by (span.app.resultat)
```

3. **Style = Bars**, **Stack series = Normal**.
4. Générer du trafic : `python scripts/03_generer_trafic.py --scenario erreurs --duree 120 --rps 4`.

**Résultat attendu** : une série `trouve` et une série `introuvable` ; décocher une valeur de la variable isole l'autre ; **Settings → Variables** ne signale aucune variable inutilisée.

### Exercice 3 — Répéter un panneau

**Objectif** : afficher un panneau de latence p95 par route sélectionnée.

**Consignes** : créer un panneau **Time series** « Latence p95 - route ${route} » répété sur la variable `route`, avec trois panneaux par ligne.

**Étapes**
1. Requête : `{ resource.service.name =~ "${service:pipe}" && kind = server && span.app.http.route =~ "${route:pipe}" } | quantile_over_time(duration, .95)`.
2. Unité **seconds (s)**.
3. **Repeat options** : **Repeat by variable = route**, **Direction = Horizontal**, **Max per row = 3**.
4. Dans la variable Route HTTP, cocher trois routes.

**Résultat attendu** : trois panneaux, un par route, chacun avec son titre complété par le nom de la route.

### Exercice 4 — Lier un tableau à l'investigation

**Objectif** : passer d'un clic de la table « Traces en erreur » au panneau d'investigation.

**Consignes** : ajouter à la colonne d'identifiant de trace un lien de données vers votre dashboard, qui renseigne la variable `trace_id`.

**Étapes**
1. Relever l'identifiant (uid) de votre dashboard dans l'adresse : `/d/<uid>/...`.
2. Ouvrir le panneau P18 en édition. Repérer le nom de la colonne d'identifiant avec **Inspect → Data**.
3. Dans **Overrides**, cliquer **Add field override → Fields with name matching regex** et saisir `/trace.?id/i`.
4. Cliquer **Add override property → Data links**, puis **Add link**.
5. **Title** : Examiner dans le dashboard ; **URL** : `/d/<uid>?var-trace_id=${__value.raw}&from=${__from}&to=${__to}`.
6. Appliquer, enregistrer, cliquer un identifiant dans le tableau.

**Résultat attendu** : un clic sur l'identifiant propose le lien ; la variable Trace ID est renseignée et la cascade s'affiche dans P20.

### Exercice 5 — Diagnostiquer un incident

**Objectif** : retrouver la cause d'un incident à partir du seul dashboard.

**Consignes** : un collègue lance ce trafic sans vous dire lequel :

```bash
python scripts/03_generer_trafic.py --scenario mixte --duree 180 --rps 4 --avec-demo
```

Remplissez un court compte rendu : quels signaux sont anormaux, depuis quand, sur quelle route, quelle opération, quelle trace le prouve.

**Étapes**
1. Fixer la période sur 15 minutes.
2. Parcourir les indicateurs puis les courbes (chapitre 9).
3. Utiliser la durée minimale et le code HTTP minimal pour isoler les anomalies.
4. Ouvrir une trace de chaque famille et noter ses attributs.

**Résultat attendu** : un compte rendu qui nomme la route lente, la route en erreur serveur, le rapport entre erreurs client et erreurs serveur, et deux identifiants de trace.

### Exercice 6 — Dashboard d'investigation

**Objectif** : créer un second dashboard dédié à l'examen d'une trace.

**Consignes** : un dashboard `[A04bis] Investigation d'une trace`, avec deux variables (`service` et `trace_id`), une table de traces récentes et un panneau Trace.

**Étapes**
1. **Dashboards → New → New dashboard**, enregistrer dans le dossier `Atelier 04 bis`.
2. Créer les variables `service` (comme en 6.2, B) et `trace_id` (comme en 6.2, H).
3. Ajouter un panneau **Table** (requête `{ resource.service.name =~ "${service:pipe}" }`, **Table format = Traces**), puis un panneau **Traces** (requête `${trace_id}`), en suivant les blocs de P17 et P20.
4. Enregistrer.

**Résultat attendu** : un second dashboard dans le dossier Atelier 04 bis ; en collant un identifiant dans Trace ID, la cascade s'affiche.

### Exercice 7 — Exporter et réimporter

**Objectif** : constituer une sauvegarde de votre dashboard et la tester.

**Consignes** : exporter le dashboard principal en JSON, l'importer sous un autre nom et un autre uid dans un dossier d'essai, puis comparer.

**Étapes**
1. **Export → Export as JSON → Download file** (7.22).
2. **Dashboards → New → Folder** : `Essai`.
3. **Dashboards → New → Import**, déposer le fichier, changer le nom en `[A04bis-copie] ...` et l'uid, choisir le dossier `Essai`, **Import**.
4. Ouvrir la copie : panneaux, variables et requêtes doivent être identiques.
5. Dans le panneau P06 de la copie, ouvrir **Inspect → Panel JSON** et repérer le champ de la requête, du type de requête de métriques et de la datasource.

**Résultat attendu** : une copie fonctionnelle ; vous savez où se trouvent, dans le JSON, la requête, la visualisation et les options d'un panneau.

---

## 13. Corrections

Ces corrections décrivent la configuration finale et les contrôles. Il n'y a pas de code à exécuter : la preuve est dans le dashboard.

### Correction de l'exercice 1

| Réglage | Valeur |
|---|---|
| Source | Tempo-Formation (ou `${tempo_ds}`) |
| Requête | Le bloc TraceQL de l'énoncé |
| Metrics options | Type = Range |
| Visualisation | Stat ; Calculation = Sum ; Decimals = 0 ; unité Short |
| Titre | X01 — Commandes express traitées |

**Explication** : `Sum` additionne les points de la courbe : chaque point est le nombre de commandes express par pas de temps, la somme sur la période est donc le total. Avec `Mean`, on obtiendrait un nombre moyen par pas, sans signification.

### Correction de l'exercice 2

| Élément | Réglage |
|---|---|
| Variable | `resultat`, Custom, valeurs `trouve,introuvable`, Multi-value, Include All option, Custom all value `.*` |
| Panneau | Time series, Style = Bars, Stack series = Normal |
| Requête | Le bloc de l'énoncé |

**Explication** : la variable et le panneau doivent aller ensemble : une variable sans panneau reste inutilisée, un panneau qui cite `${resultat:pipe}` sans la variable envoie une requête avec un texte non remplacé. Contrôle : **Inspect → Query** ne doit plus contenir `${`.

### Correction de l'exercice 3

Le panneau est configuré avec **Repeat by variable = route**, **Direction = Horizontal**, **Max per row = 3**.

**Explication** : dans un panneau répété, `${route:pipe}` ne contient que la valeur de ce panneau : chaque exemplaire interroge une seule route. La répétition exige une variable à choix multiple (ou avec All) : sans cela, un seul exemplaire apparaît (11.10).

### Correction de l'exercice 4

| Réglage | Valeur |
|---|---|
| Override | Fields with name matching regex : `/trace.?id/i` |
| Propriété | Data links → Add link |
| URL | `/d/<uid>?var-trace_id=${__value.raw}&from=${__from}&to=${__to}` |

**Explication** : `var-trace_id=...` renseigne la variable du dashboard cible par l'URL ; `from` et `to` conservent la période. Le sélecteur de colonne est une expression régulière parce que le nom exact de la colonne dépend de la version : si le lien n'apparaît pas, lisez le nom dans **Inspect → Data** et utilisez **Fields with name** avec ce nom.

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

| Élément | Réglage |
|---|---|
| Variables | `service` (Custom, Multi-value, All, `.*`) ; `trace_id` (Text box) |
| Panneau 1 | Table, Table format = Traces, requête `{ resource.service.name =~ "${service:pipe}" }` |
| Panneau 2 | Traces, requête `${trace_id}` |

**Explication** : ce dashboard réutilise exactement les ingrédients de P17 et de P20. C'est le principe de la construction à la main : chaque panneau est un assemblage requête, visualisation, options que l'on sait refaire.

### Correction de l'exercice 7

- Le fichier exporté est un JSON : champs `panels` (20 panneaux plus les rangées), `templating` (8 variables), `time`, `refresh`.
- Dans le JSON d'un panneau de métriques, la requête est dans `targets[0].query`, le type de requête de métriques dans un champ de la cible (nom variable selon la version), la visualisation dans `type`, les options dans `fieldConfig` et `options`.
- La copie importée fonctionne si l'uid a été changé et si la source `Tempo-Formation` existe ; sinon, Grafana signale une source introuvable.

---

## 14. Vérifications effectuées lors de la rédaction

### 14.1 Exécuté

| Vérification | Résultat |
|---|---|
| Reprise des chapitres techniques de l'atelier 04 (concepts, architecture, configuration de Tempo, Flask, trafic, incidents, diagnostic) | Texte repris de l'atelier 04, adapté |
| Contrôles du document : 20 panneaux P01 à P20 numérotés sans trou, huit variables, parenthèses et accolades équilibrées dans chaque requête TraceQL, toute variable citée dans une requête est définie au chapitre 6, blocs de code fermés | Conformes |
| Syntaxe Bash du script `02bis_verifier_pile.sh` et des blocs Bash | Conforme |
| Analyse YAML du fichier Compose modifié | Conforme |
| Références croisées entre chapitres | Cohérentes |

### 14.2 Non exécuté

| Élément | Risque principal |
|---|---|
| **Toutes** les manipulations dans l'interface de Grafana (chapitres 6 et 7) | Libellés, emplacement des options (**Metrics options**, **Table format**, **Repeat options**, **Custom all value**) et comportement différents selon la version de Grafana 12 |
| Substitution de `${var:pipe}` avec All | Panneaux vides avec All (11.5) |
| Requête par identifiant de trace dans le panneau Traces | Panneau vide ou refus (11.16) |
| Acceptation de `tempo.yaml` par Tempo 2.9.0 ; réponse de Tempo aux requêtes de métriques | Voir l'atelier 04 (11.1 et 11.2) |
| Installation d'OpenTelemetry et de Flask, Docker et les tags d'images | Voir l'atelier 04 |
| Script `02bis_verifier_pile.sh` contre une vraie pile | Une ligne `[ERR]` signale un composant ou une datasource absente |

### 14.3 À consigner lors de votre première exécution

Pour chaque panneau vide, la requête lue dans **Inspect → Query** ; la version de Grafana (menu d'aide) ; les libellés de l'interface qui diffèrent de ceux du document. Ces notes permettent de corriger les blocs du chapitre 7.

---

## 15. Références

- Tempo, requêtes de métriques TraceQL : https://grafana.com/docs/tempo/latest/metrics-from-traces/metrics-queries/
- Tempo 2.9, configuration des métriques TraceQL : https://grafana.com/docs/tempo/v2.9.x/metrics-from-traces/metrics-queries/configure-traceql-metrics/
- Tempo 2.9, fonctions de métriques : https://grafana.com/docs/tempo/v2.9.x/metrics-from-traces/metrics-queries/functions/
- Tempo, fonctions de métriques (version récente, expressions arithmétiques) : https://grafana.com/docs/tempo/latest/metrics-from-traces/metrics-queries/functions/
- Grafana, syntaxe des variables : https://grafana.com/docs/grafana/latest/visualizations/dashboards/variables/variable-syntax/
- Grafana, provisionnement des datasources et des dashboards : https://grafana.com/docs/grafana/latest/administration/provisioning/
- Grafana, exemples de requêtes TraceQL : https://grafana.com/docs/grafana/latest/datasources/tempo/query-editor/traceql-query-examples/

- Grafana, créer et configurer un dashboard : https://grafana.com/docs/grafana/latest/visualizations/dashboards/build-dashboards/
- Grafana, exporter et importer un dashboard : https://grafana.com/docs/grafana/latest/visualizations/dashboards/manage-dashboards/


## Glossaire

| Terme | Définition |
|---|---|
| RED | Rate, Errors, Duration : trois indicateurs de santé d'un service |
| TraceQL metrics | Requêtes de Tempo qui calculent des séries temporelles à partir des spans |
| `local-blocks` | Processeur du metrics-generator de Tempo qui permet ces requêtes |
| Variable custom | Variable Grafana dont la liste de valeurs est écrite à la main |
| `allValue` | Valeur substituée quand « All » est choisi |
| Provisionnement | Chargement automatique de dashboards et de datasources depuis des fichiers |
| Dashboard as code | Dashboard produit par un programme plutôt que dessiné à la main (atelier 04) |
| Panneau (panel) | Assemblage d'une requête, d'une visualisation et d'options |
| Query inspector | Outil de Grafana qui montre la requête réellement envoyée, variables remplacées |
| Export JSON | Fichier qui décrit un dashboard et permet de le sauvegarder, le versionner et le réimporter |
| Cardinalité | Nombre de valeurs distinctes d'un attribut ; une cardinalité élevée multiplie les séries |
