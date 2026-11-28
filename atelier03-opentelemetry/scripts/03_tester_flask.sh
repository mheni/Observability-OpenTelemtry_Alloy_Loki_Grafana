#!/usr/bin/env bash
# Joue la serie de requetes du chapitre 7 contre l'application Flask deja lancee.
# Usage : bash scripts/03_tester_flask.sh [URL_DE_BASE]    (defaut : http://127.0.0.1:5000)
set -u
BASE="${1:-http://127.0.0.1:5000}"
COMMANDE() { printf '\n$ %s\n' "$*"; }

appel() {
  COMMANDE "curl $*"
  curl -sS -i "$@" | sed -n '1p;/^[Xx]-[Tt]race-[Ii]d/p;/^[Ll]ocation/p;/^\r$/,$p'
}

appel "$BASE/"
appel "$BASE/health"
appel "$BASE/clients"
appel "$BASE/clients/42"
appel "$BASE/commandes"
appel "$BASE/commandes/1001"
appel -X POST "$BASE/clients" -H "Content-Type: application/json" -d '{"nom":"Ahmed","email":"ahmed@example.com"}'
appel -X POST "$BASE/commandes" -H "Content-Type: application/json" -d '{"client_id":42,"montant":250.50}'
echo
echo "== Cas d'erreur (attendus : 404, 400, 409, 409)"
appel "$BASE/clients/9999"
appel -X POST "$BASE/clients" -H "Content-Type: application/json" -d '{"nom":"","email":"invalide"}'
appel -X POST "$BASE/clients" -H "Content-Type: application/json" -d '{"nom":"Doublon","email":"amina.benali@example.com"}'
appel -X POST "$BASE/commandes" -H "Content-Type: application/json" -d '{"client_id":7,"montant":10}'
