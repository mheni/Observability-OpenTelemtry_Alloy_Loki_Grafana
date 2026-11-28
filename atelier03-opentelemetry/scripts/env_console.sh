# A charger avec : source scripts/env_console.sh
export OTEL_EXPORTER=console
unset OTEL_EXPORTER_OTLP_ENDPOINT
echo "Mode console : OTEL_EXPORTER=$OTEL_EXPORTER"
