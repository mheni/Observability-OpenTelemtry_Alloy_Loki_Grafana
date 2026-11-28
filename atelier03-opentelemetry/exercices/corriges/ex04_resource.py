"""Corrige de l'exercice 4 : lire et modifier les informations de Resource.

    export OTEL_EXPORTER=console
    export DEPLOYMENT_ENVIRONMENT=formation
    export OTEL_RESOURCE_ATTRIBUTES="team.name=plateforme,service.namespace=atelier03"
    python -m exercices.corriges.ex04_resource
"""
from __future__ import annotations

from opentelemetry import trace

from app import telemetry


def main():
    tracer = telemetry.setup_tracing("atelier03-resource", version="2.0.0")
    try:
        with tracer.start_as_current_span("verification_resource"):
            pass
        attributs = dict(trace.get_tracer_provider().resource.attributes)
        for cle in sorted(attributs):
            print("%-34s %s" % (cle, attributs[cle]))
    finally:
        telemetry.flush()
        telemetry.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
