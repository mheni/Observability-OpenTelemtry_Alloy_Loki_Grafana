# Rapport de vérification — Atelier 06

Ce rapport distingue ce qui a été **exécuté** de ce qui ne l'a **pas** été. Aucun test de bout en bout n'a été réalisé.

## Environnement de génération

Python 3.12 sans accès à PyPI ni à Docker. OpenTelemetry, Flask, Docker, Alloy, Loki, Tempo et Grafana n'étaient pas disponibles.

## Exécuté

| # | Vérification | Résultat |
|---|---|---|
| 1 | Compilation de tous les fichiers Python | Réussie |
| 2 | 34 tests (`tests/`) avec des **substituts** du SDK OpenTelemetry pour les traces et les logs, écrits pour le test et non livrés : span courant par `contextvars`, valeurs invalides ignorées, événements, parent, exportateurs en mémoire, `LoggingHandler` qui lit le span courant et recopie les champs `extra` | 34 réussis. Ils valident la logique du projet, pas le SDK |
| 3 | Cinq laboratoires et six corrigés exécutés avec `python -m` ; sorties `fichier` et `texte` observées ; `APP_LOGS` invalide refusé avec un message explicite | Conformes |
| 4 | Génération du dashboard et comparaison avec le fichier fourni ; analyse YAML des fichiers YAML ; contrôle que tout modèle Grafana du provisioning est protégé par un double dollar | Conformes |
| 5 | `bash -n` sur les scripts et sur les blocs Bash du support et du README ; compilation des scripts Python | Conforme |
| 6 | Références du support et du README (fichiers, modules `python -m`) | Résolues |

Une erreur a été trouvée par un test : une exception journalisée avant d'être levée ne contient aucune pile d'appels. Le corrigé de l'exercice 1 et la fiche de dépannage 10.9 en tiennent compte.

## Non exécuté

| Élément | Risque |
|---|---|
| Vrai SDK OpenTelemetry (traces et logs) | Imports `opentelemetry.sdk._logs`, nom de l'exportateur en mémoire, forme des enregistrements, valeurs de `severity_text`, rendu de la console |
| `app/flask_app.py` (journalisation des requêtes, gestionnaires d'erreurs) | Erreur d'exécution non détectée |
| Docker et tags d'images | Image introuvable |
| Configuration Alloy du chemin B (`stage.json`, `stage.labels`, `stage.structured_metadata`) | Erreur de syntaxe ; valeurs vides (`trace_id` hors span) |
| Réception OTLP des logs par Loki, stockage de `trace_id` et `span_id` en métadonnées structurées, champ `detected_level` | Requêtes sans résultat |
| Datasources provisionnées : requête personnalisée `tracesToLogsV2`, champs dérivés `label` et `regex`, double dollar | Liens vides |
| Rendu du dashboard dans Grafana 12 | Panneaux vides |

## Hypothèses à confirmer lors de la première exécution

1. `from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter` est valide dans la version installée.
2. `LoggingHandler(level=..., logger_provider=...)` recopie les champs `extra` en attributs et renseigne `trace_id` et `span_id` depuis le span courant.
3. `InMemoryLogExporter` (ou `InMemoryLogRecordExporter`) expose `get_finished_logs()` ; les éléments exposent le log directement ou par `.log_record`.
4. Loki enregistre `trace_id` et `span_id` des logs OTLP comme métadonnées structurées, et `service.name` comme label `service_name`.
5. Grafana applique `$$` comme échappement dans les fichiers de provisioning.
6. Un champ dérivé de type `label` résout une métadonnée structurée ; sinon le chemin B reste la solution.
7. `stage.structured_metadata` ignore une valeur vide.
