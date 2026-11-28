#!/usr/bin/env bash
# Arrete la pile Docker. --supprimer-donnees supprime aussi les volumes.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../infra"
if [[ "${1:-}" == "--supprimer-donnees" ]]; then docker compose down --volumes; else docker compose down; fi
