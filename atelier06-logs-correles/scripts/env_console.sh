# A charger avec : source scripts/env_console.sh
export OTEL_EXPORTER=console
export APP_LOGS=otlp,texte
unset OTEL_EXPORTER_OTLP_ENDPOINT
echo "Mode console : OTEL_EXPORTER=$OTEL_EXPORTER APP_LOGS=$APP_LOGS"
