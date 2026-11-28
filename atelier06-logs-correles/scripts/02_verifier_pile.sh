#!/usr/bin/env bash
# Verifie que les composants de la pile repondent et que le dashboard est provisionne.
set -u
ERREURS=0
controle() {
  local nom="$1" url="$2"
  if curl -fsS --max-time 5 "$url" >/dev/null 2>&1; then printf '  [OK]  %-22s %s\n' "$nom" "$url"; else printf '  [ERR] %-22s %s\n' "$nom" "$url"; ERREURS=$((ERREURS + 1)); fi
}
port_ouvert() {
  local nom="$1" port="$2"
  if (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null; then printf '  [OK]  %-22s 127.0.0.1:%s\n' "$nom" "$port"; else printf '  [ERR] %-22s 127.0.0.1:%s\n' "$nom" "$port"; ERREURS=$((ERREURS + 1)); fi
}
controle "Grafana"  "http://127.0.0.1:3000/api/health"
controle "Tempo"    "http://127.0.0.1:3200/ready"
controle "Loki"     "http://127.0.0.1:3100/ready"
controle "Alloy UI" "http://127.0.0.1:12345/-/ready"
port_ouvert "Alloy OTLP/gRPC" 4317
port_ouvert "Alloy OTLP/HTTP" 4318
if curl -fsS --max-time 5 -u admin:admin "http://127.0.0.1:3000/api/dashboards/uid/atelier06-logs" >/dev/null 2>&1; then
  printf '  [OK]  %-22s %s\n' "Dashboard" "uid atelier06-logs"
else
  printf '  [ERR] %-22s %s\n' "Dashboard" "uid atelier06-logs introuvable (docker compose logs grafana)"; ERREURS=$((ERREURS + 1))
fi
if curl -fsS --max-time 5 -u admin:admin "http://127.0.0.1:3000/api/datasources/uid/loki" 2>/dev/null | grep -q derivedFields; then
  printf '  [OK]  %-22s %s\n' "Champs derives Loki" "provisionnes"
else
  printf '  [ERR] %-22s %s\n' "Champs derives Loki" "absents (voir datasources.yaml et docker compose logs grafana)"; ERREURS=$((ERREURS + 1))
fi
echo
if [[ $ERREURS -eq 0 ]]; then echo "Pile operationnelle."; else echo "$ERREURS composant(s) en erreur : docker compose logs <service>"; exit 1; fi
