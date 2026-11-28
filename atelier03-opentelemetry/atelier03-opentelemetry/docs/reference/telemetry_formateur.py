import os
from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import (
    BatchSpanProcessor, ConsoleSpanExporter
)

def setup_tracing(service_name, version="1.0.0"):
    resource = Resource.create({
        "service.name": service_name,
        "service.version": version,
        "deployment.environment": "lab"
    })

    provider = TracerProvider(resource=resource)

    if os.getenv("OTEL_EXPORTER", "console") == "otlp":
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter
        )

        exporter = OTLPSpanExporter(
            endpoint="http://127.0.0.1:4317",
            insecure=True
        )
    else:
        exporter = ConsoleSpanExporter()

    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    return trace.get_tracer(service_name)
