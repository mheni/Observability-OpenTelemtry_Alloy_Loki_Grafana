# A charger avec : source scripts/env_otlp.sh   (chemin A seul : logs OTLP)
# Pour ajouter le chemin B (fichier JSON collecte par Alloy) : export APP_LOGS=otlp,fichier
export OTEL_EXPORTER=otlp
export OTEL_EXPORTER_OTLP_ENDPOINT=http://127.0.0.1:4317
export APP_LOGS=otlp
echo "Mode OTLP : OTEL_EXPORTER=$OTEL_EXPORTER endpoint=$OTEL_EXPORTER_OTLP_ENDPOINT APP_LOGS=$APP_LOGS"
