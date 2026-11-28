#!/usr/bin/env bash
# Apres une installation reussie, fige les versions exactes dans requirements.lock.txt.
# Usage : source .venv/bin/activate && bash scripts/geler_versions.sh
set -euo pipefail
[[ "${VIRTUAL_ENV:-}" != "" ]] || { echo "Activer d'abord le venv." >&2; exit 1; }
python -m pip freeze --exclude-editable > requirements.lock.txt
echo "requirements.lock.txt ecrit ($(wc -l < requirements.lock.txt) paquets)."
