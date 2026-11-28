# Rapport de vérification — Atelier 04

Ce rapport distingue ce qui a été **exécuté** de ce qui ne l'a **pas** été. Aucun test de bout en bout n'a été réalisé.

## Environnement de génération

Python 3.12 sans accès à PyPI ni à Docker. OpenTelemetry, Flask, Docker, Tempo, Alloy, Loki et Grafana n'étaient pas disponibles.

## Exécuté

| # | Vérification | Résultat |
|---|---|---|
| 1 | Compilation de tous les fichiers Python | Réussie |
| 2 | 23 tests unitaires : générateur (6), validateur (12, dont 11 fautes injectées), corrigés (5) | 23 réussis |
| 3 | `python -m dashboard.construire` puis `python -m dashboard.valider` | 20 panneaux, 7 variables, conforme |
| 4 | Le JSON fourni est identique à la sortie du générateur | Identique |
| 5 | Les cinq corrigés produisent des dashboards valides (`--stdout`) | Valides |
| 6 | Analyse YAML des cinq fichiers YAML ; cohérence de Compose : volumes, fichiers montés, dépendances, 6 ports hôte distincts | Conformes |
| 7 | `bash -n` sur les scripts et sur les blocs Bash du support et du README | Conforme |
| 8 | `scripts/03_generer_trafic.py` contre un serveur HTTP simulé (scénario mixte) | 90 requêtes en 3 s, codes 200, 201, 400, 404, 500 ; code retour 1 si le service est injoignable |
| 9 | `scripts/04_verifier_metriques_tempo.py` contre une API simulée | Données, absence de données et `localblocks processor not found` correctement diagnostiqués |
| 10 | `scripts/00_verifier_prerequis.sh` | Détecte l'absence de Docker et de `.venv` |
| 11 | Les extraits de code et de configuration du support sont identiques aux fichiers du projet | Identiques |

## Non exécuté

| Élément | Risque |
|---|---|
| Installation d'OpenTelemetry et de Flask ; exécution de `app/flask_app.py` modifié (hook, routes de simulation) | Erreur d'exécution non détectée |
| Images Docker et leurs tags (`infra/.env`) | Image introuvable |
| Acceptation de `tempo.yaml` par Tempo 2.9.0 (`metrics_generator`, `overrides`) | Tempo refuse de démarrer |
| Réponse de Tempo aux requêtes de métriques ; format de `/api/metrics/query_range` | Le script `04` suppose des séries avec des `samples` |
| Rendu par Grafana 12 du JSON : `metricsQueryType`, panneau Trace, répétition, lien de données | Panneaux vides ou ignorés |
| Interpolation de `${var:pipe}` avec « All » (`allValue: ".*"`) | Panneaux vides avec All |
| Grammaire TraceQL complète des requêtes | Le validateur ne contrôle que la syntaxe de base |
| Valeurs numériques réelles des panneaux | Les ordres de grandeur du support sont déduits des pauses simulées du code |

## Sources de la configuration

La configuration de Tempo 2.9 (`local-blocks`, `filter_server_spans`, `flush_to_storage`, limite de 3 heures, message `localblocks processor not found`) vient de la documentation de Tempo 2.9 ; les fonctions de métriques de la même documentation. Le provisionnement des dashboards vient de la documentation de Grafana. Les noms de champs JSON des cibles Tempo (`queryType`, `metricsQueryType`, `tableType`) n'ont pas été confirmés par une source officielle : le chapitre 5.5 du support explique comment les comparer au JSON d'un panneau créé à la main.
