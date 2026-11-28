#!/usr/bin/env bash
# Arrete la pile Docker. Avec --supprimer-donnees, supprime aussi les volumes (traces, logs, Grafana).
# Usage : bash scripts/arreter_pile.sh [--supprimer-donnees]
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../infra"
if [[ "${1:-}" == "--supprimer-donnees" ]]; then
  docker compose down --volumes
else
  docker compose down
fi
