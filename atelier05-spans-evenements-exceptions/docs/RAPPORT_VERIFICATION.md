# Rapport de vérification — Atelier 05

Ce rapport distingue ce qui a été **exécuté** de ce qui ne l'a **pas** été. Aucun test de bout en bout n'a été réalisé.

## Environnement de génération

Python 3.12 sans accès à PyPI ni à Docker. OpenTelemetry, Flask, Docker, Tempo, Alloy, Loki et Grafana n'étaient pas disponibles.

## Exécuté

| # | Vérification | Résultat |
|---|---|---|
| 1 | Compilation de tous les fichiers Python | Réussie |
| 2 | 40 tests unitaires (`tests/`) avec des **substituts** du SDK OpenTelemetry, écrits pour le test et non livrés. Les substituts reproduisent : span courant par `contextvars`, valeurs d'attributs invalides ignorées, événements, liens, parent, statut `OK` final, exportateur en mémoire | 40 réussis. Ils valident la logique du projet, pas le SDK |
| 3 | Sept laboratoires et cinq corrigés (`ex01` à `ex05`) exécutés avec `python -m` contre les substituts | Code retour 0, bilans conformes |
| 4 | `python -m dashboard.construire` ; contrôle du fichier fourni (identique à la sortie du générateur, identifiants uniques, pas de chevauchement, accolades et parenthèses équilibrées, `metricsQueryType` présent) | Conforme |
| 5 | Analyse YAML des cinq fichiers YAML ; cohérence de Compose | Conformes |
| 6 | `bash -n` sur les scripts et sur les blocs Bash du support et du README | Conforme |
| 7 | `scripts/03_generer_scenarios.py` contre un serveur HTTP simulé (scénarios `mixte` et `panne`) | Codes 200, 201, 400, 402, 404, 409, 503 comptés ; code retour 1 si le service est injoignable |
| 8 | Références du support et du README (fichiers, modules `python -m`) | Toutes résolues |

Une correction a été apportée grâce aux tests : le champ `error.type` contient le nom qualifié de la classe (`module.Classe`), et un test supposait le nom court.

## Non exécuté

| Élément | Risque |
|---|---|
| Vrai SDK OpenTelemetry : tests, laboratoires, corrigés | Écarts de comportement (format de `exception.type`, description du statut, chemins d'import) |
| `app/flask_app.py`, `FlaskInstrumentor`, route de paiement, corrigé `ex06` | Erreur d'exécution non détectée |
| Docker et tags d'images (`infra/.env`) | Image introuvable |
| Acceptation de `tempo.yaml` par Tempo 2.9.0 | Tempo refuse de démarrer |
| Requêtes de métriques et filtres sur un attribut booléen | Panneau vide |
| Rendu du JSON par Grafana 12 (`metricsQueryType`, tableaux) | Panneaux vides ou ignorés |
| Affichage des événements et des liens dans Grafana | Libellés différents selon la version |

## Hypothèses à confirmer lors de la première exécution

1. `from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter` est valide dans la version installée.
2. `ReadableSpan.events`, `.links`, `.parent`, `.status.description` ont la forme utilisée par les tests.
3. Une valeur `None` ou un objet passés à `set_attribute` sont ignorés avec un avertissement (comportement documenté pour le SDK Python, non vérifié ici).
4. `span.set_status(Status(StatusCode.OK))` rend le statut final dans le SDK installé.
5. L'attribut booléen `span.app.erreur.attendue = true` est interrogeable en TraceQL.
6. Le hook `after_request` s'exécute pendant que le span serveur est actif.
