#!/usr/bin/env bash
# Verifie les prerequis de l'atelier 03 sans rien modifier.
# Usage : bash scripts/00_verifier_prerequis.sh [--python-seulement]
set -u
SEULEMENT_PYTHON=0
[[ "${1:-}" == "--python-seulement" ]] && SEULEMENT_PYTHON=1
ERREURS=0
ok()   { printf '  [OK]   %s\n' "$1"; }
ko()   { printf '  [ERR]  %s\n' "$1"; ERREURS=$((ERREURS + 1)); }
info() { printf '  [INFO] %s\n' "$1"; }

echo "== Systeme"
if [[ -r /etc/os-release ]]; then . /etc/os-release; info "${PRETTY_NAME:-systeme inconnu}"; [[ "${VERSION_ID:-}" == "24.04" ]] || info "Atelier ecrit pour Ubuntu 24.04"; fi

echo "== Python"
if command -v python3 >/dev/null; then
  VERSION=$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])')
  info "python3 $(python3 --version 2>&1 | cut -d' ' -f2)"
  python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' && ok "Python >= 3.10 (3.12 attendu sur Ubuntu 24.04)" || ko "Python trop ancien (version $VERSION)"
else
  ko "python3 absent : sudo apt install -y python3"
fi
python3 -c 'import ensurepip' 2>/dev/null && ok "ensurepip disponible (paquet python3-venv installe)" || ko "ensurepip absent : sudo apt install -y python3-venv python3-pip"
python3 -m venv --help >/dev/null 2>&1 && ok "module venv disponible" || ko "module venv absent : sudo apt install -y python3-venv"
[[ -e /usr/lib/python3.12/EXTERNALLY-MANAGED ]] && info "PEP 668 actif : installer les paquets uniquement dans un venv"

if [[ $SEULEMENT_PYTHON -eq 0 ]]; then
  echo "== Docker"
  if command -v docker >/dev/null; then
    ok "docker $(docker --version 2>&1)"
    if docker compose version >/dev/null 2>&1; then ok "$(docker compose version 2>&1)"; else ko "Docker Compose V2 absent (paquet docker-compose-plugin)"; fi
    docker info >/dev/null 2>&1 && ok "demon Docker accessible pour cet utilisateur" || ko "demon inaccessible : sudo systemctl start docker, ou utilisateur hors du groupe docker"
  else
    ko "docker absent : voir le chapitre 3 du support"
  fi

  echo "== Ports de la pile (doivent etre libres avant docker compose up)"
  if command -v ss >/dev/null; then
    for PORT in 3000 3100 3200 4317 4318 12345; do
      if ss -ltnH "sport = :$PORT" | grep -q .; then ko "port $PORT deja utilise : ss -ltnp | grep :$PORT"; else ok "port $PORT libre"; fi
    done
    if ss -ltnH "sport = :5000" | grep -q .; then info "port 5000 occupe : lancer Flask avec PORT=5001"; else ok "port 5000 libre (Flask)"; fi
  else
    info "commande ss absente : sudo apt install -y iproute2"
  fi
  for SERVICE in grafana-server loki loki-formation alloy; do
    systemctl is-active --quiet "$SERVICE" 2>/dev/null && ko "service natif $SERVICE actif : sudo systemctl stop $SERVICE (conflit de ports avec la pile Docker)"
  done
fi

echo
if [[ $ERREURS -eq 0 ]]; then echo "Prerequis satisfaits."; else echo "$ERREURS probleme(s) a corriger."; exit 1; fi
