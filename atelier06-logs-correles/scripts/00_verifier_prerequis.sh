#!/usr/bin/env bash
# Verifie les prerequis de l'atelier 06 sans rien modifier.
# Usage : bash scripts/00_verifier_prerequis.sh [--python-seulement]
set -u
SEULEMENT_PYTHON=0
[[ "${1:-}" == "--python-seulement" ]] && SEULEMENT_PYTHON=1
ERREURS=0
ok()   { printf '  [OK]   %s\n' "$1"; }
ko()   { printf '  [ERR]  %s\n' "$1"; ERREURS=$((ERREURS + 1)); }
info() { printf '  [INFO] %s\n' "$1"; }

echo "== Python"
if command -v python3 >/dev/null; then
  info "python3 $(python3 --version 2>&1 | cut -d' ' -f2)"
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' && ok "Python >= 3.10" || ko "Python trop ancien"
else
  ko "python3 absent : sudo apt install -y python3"
fi
python3 -c 'import ensurepip' 2>/dev/null && ok "ensurepip disponible" || ko "ensurepip absent : sudo apt install -y python3-venv python3-pip"
[[ -d .venv ]] && ok "dossier .venv present" || info ".venv absent : python3 -m venv .venv"
[[ -d logs ]] && ok "dossier logs present (chemin B)" || ko "dossier logs absent : mkdir logs (il est monte dans Alloy)"

if [[ $SEULEMENT_PYTHON -eq 0 ]]; then
  echo "== Docker (necessaire a partir du chapitre 7)"
  if command -v docker >/dev/null; then
    ok "docker $(docker --version 2>&1)"
    docker compose version >/dev/null 2>&1 && ok "$(docker compose version 2>&1)" || ko "Docker Compose V2 absent (docker-compose-plugin)"
    docker info >/dev/null 2>&1 && ok "demon Docker accessible" || ko "demon inaccessible (service arrete ou utilisateur hors du groupe docker)"
    AUTRES=$(docker ps --format '{{.Names}}' 2>/dev/null | grep -E '^atelier0[345]-otel' || true)
    [[ -n "$AUTRES" ]] && ko "pile d'un atelier precedent active ($AUTRES) : bash scripts/arreter_pile.sh dans son dossier"
  else
    ko "docker absent : voir le chapitre 3 de l'atelier 03"
  fi
  echo "== Ports (libres avant docker compose up)"
  if command -v ss >/dev/null; then
    for PORT in 3000 3100 3200 4317 4318 12345; do
      if ss -ltnH "sport = :$PORT" | grep -q .; then ko "port $PORT deja utilise : ss -ltnp | grep :$PORT"; else ok "port $PORT libre"; fi
    done
    if ss -ltnH "sport = :5000" | grep -q .; then info "port 5000 occupe : lancer Flask avec PORT=5001"; else ok "port 5000 libre (Flask)"; fi
  else
    info "commande ss absente : sudo apt install -y iproute2"
  fi
  for SERVICE in grafana-server loki loki-formation alloy; do
    systemctl is-active --quiet "$SERVICE" 2>/dev/null && ko "service natif $SERVICE actif : sudo systemctl stop $SERVICE"
  done
fi
echo
if [[ $ERREURS -eq 0 ]]; then echo "Prerequis satisfaits."; else echo "$ERREURS probleme(s) a corriger."; exit 1; fi
