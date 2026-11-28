#!/usr/bin/env bash
# Cree .venv a la racine du projet et installe requirements.txt (equivalent des commandes du chapitre 3 et 4).
# Usage : bash scripts/01_creer_venv.sh
set -euo pipefail
RACINE=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
cd "$RACINE"
if [[ ! -d .venv ]]; then
  python3 -m venv .venv || { echo "Echec de creation du venv : sudo apt install -y python3-venv python3-pip" >&2; exit 1; }
fi
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python scripts/02_verifier_installation.py
echo "Activer l'environnement dans votre shell : source .venv/bin/activate"
