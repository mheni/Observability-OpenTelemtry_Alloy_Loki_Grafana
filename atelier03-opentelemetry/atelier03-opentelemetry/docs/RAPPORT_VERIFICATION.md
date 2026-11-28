# Rapport de vérification — Atelier 03

Ce rapport distingue ce qui a été **exécuté** de ce qui n'a **pas** pu l'être lors de la génération du projet. Il ne prétend à aucun test de bout en bout.

## Environnement de génération

Python 3.12, sans accès à PyPI ni à Docker. Les paquets `opentelemetry-*` et `Flask` n'étaient pas installés et ne pouvaient pas l'être.

## Vérifications exécutées

| # | Vérification | Résultat |
|---|---|---|
| 1 | Compilation de 15 fichiers Python (`compile`) | Réussie |
| 2 | 16 tests unitaires `tests/` avec des **substituts minimaux** (modules factices `opentelemetry.*` écrits pour le test et non livrés) | 16 réussis |
| 3 | `app.demo` avec les substituts : hiérarchie (parent `commande_traitement`, 4 enfants), calcul 2 × 160 × 1,2 = 384,00, cas `--echec-stock` (statut `ERROR` sur `verifier_stock` et le parent, code retour 2), `--sans-arret-propre`, refus de `OTEL_EXPORTER=jaeger` (code retour 1) | Conforme |
| 4 | Exercices 1 à 3 avec les substituts : trois niveaux sous `preparer_expedition`, montant final 359,10 | Conforme |
| 5 | Analyse YAML de `docker-compose.yml`, `tempo.yaml`, `loki-config.yaml`, `datasources.yaml` | Syntaxe valide |
| 6 | Cohérence de Compose : 6 ports hôte distincts, fichiers montés existants, volumes nommés déclarés, `depends_on` valides | Conforme |
| 7 | `bash -n` sur 8 scripts et sur les blocs Bash du support et du README | Conforme |
| 8 | Blocs Python et YAML du support : compilation ou analyse | Conformes, sauf deux extraits volontairement indentés (insertions dans un fichier existant) |
| 9 | Les fichiers de code et de configuration insérés dans le support sont identiques aux fichiers du projet | Identiques (10 fichiers) |
| 10 | `scripts/00_verifier_prerequis.sh` | Détecte Python, `ensurepip`, l'absence de Docker et les ports libres |
| 11 | `scripts/02_verifier_installation.py` | Détecte l'absence des paquets requis (code retour 1) |
| 12 | `scripts/03_tester_flask.sh` et `scripts/04_verifier_traces_tempo.py` contre un serveur HTTP simulé | Fonctionnent ; le format des réponses de Tempo est supposé |
| 13 | Références du support et du README (fichiers, modules `python -m`) | Toutes résolues, hors fichiers à créer par les stagiaires (`app/demo_exercice.py`, `app/flask_exercice.py`) |

## Non exécuté

| Élément | Raison | Risque principal |
|---|---|---|
| Installation réelle des cinq paquets Python | Pas d'accès à PyPI | Versions résolues, conflits de dépendances |
| Exécution de `app.flask_app`, de `FlaskInstrumentor` et de l'exporteur OTLP/gRPC réels | Paquets absents | Écarts d'API entre versions ; noms d'attributs HTTP |
| `docker compose pull` et `up` | Pas de Docker | Existence des tags d'images de `infra/.env` (`ALLOY_VERSION`, `TEMPO_VERSION`, `LOKI_VERSION`, `GRAFANA_VERSION`) non contrôlée |
| Validation des configurations par Alloy, Tempo, Loki | Binaires absents | Option ou bloc refusé par la version utilisée |
| Provisionnement Grafana, requêtes TraceQL, noms d'onglets d'Explore | Grafana absent | Libellés d'interface et syntaxe selon la version |
| Test de bout en bout, de l'application à Grafana | Prérequis ci-dessus | Premier contrôle à réaliser par le formateur avant la séance |

## Hypothèses à confirmer lors de la première exécution

1. Les images des versions de `infra/.env` existent ; sinon utiliser des versions plus récentes.
2. Les chemins d'import `opentelemetry.exporter.otlp.proto.grpc.trace_exporter` et `opentelemetry.instrumentation.flask` sont valides dans les versions résolues par `pip`.
3. Alloy répond sur `/-/ready` et expose des compteurs `otelcol_*spans*` sur `/metrics`.
4. L'API de recherche de Tempo accepte le paramètre `q` (TraceQL) avec `start` et `end`.
5. L'en-tête `X-Trace-Id` est produit : le span serveur doit être actif dans `after_request`.
