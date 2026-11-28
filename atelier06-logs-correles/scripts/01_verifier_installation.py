"""Verifie le venv, les paquets, la coherence des versions et les modules (dont ceux du signal logs).

Usage : python scripts/01_verifier_installation.py
"""
import importlib
import importlib.metadata as metadata
import subprocess
import sys

REQUIS = ["opentelemetry-api", "opentelemetry-sdk", "opentelemetry-exporter-otlp-proto-grpc",
          "opentelemetry-instrumentation-flask", "Flask"]
IMPORTS = [
    "opentelemetry.trace", "opentelemetry.context", "opentelemetry.sdk.trace",
    "opentelemetry.sdk.trace.export.in_memory_span_exporter",
    "opentelemetry._logs", "opentelemetry.sdk._logs", "opentelemetry.sdk._logs.export",
    "opentelemetry.exporter.otlp.proto.grpc.trace_exporter",
    "opentelemetry.exporter.otlp.proto.grpc._log_exporter",
    "opentelemetry.instrumentation.flask", "flask",
]


def main():
    erreurs = 0
    dans_venv = sys.prefix != sys.base_prefix
    print("Interpreteur :", sys.executable)
    print("Venv actif   :", "oui" if dans_venv else "NON (source .venv/bin/activate)")
    erreurs += 0 if dans_venv else 1
    versions = {}
    for nom in REQUIS:
        try:
            versions[nom] = metadata.version(nom)
            print("  [OK]  %-45s %s" % (nom, versions[nom]))
        except metadata.PackageNotFoundError:
            print("  [ERR] %-45s absent" % nom)
            erreurs += 1
    api, sdk = versions.get("opentelemetry-api"), versions.get("opentelemetry-sdk")
    if api and sdk:
        if api == sdk:
            print("  [OK]  api et sdk ont la meme version (%s)" % api)
        else:
            print("  [ERR] api (%s) et sdk (%s) differents" % (api, sdk))
            erreurs += 1
    for module in IMPORTS:
        try:
            importlib.import_module(module)
            print("  [OK]  import %s" % module)
        except Exception as erreur:
            print("  [ERR] import %s : %s" % (module, erreur))
            erreurs += 1
    try:
        from app import otel_logs
        classe = type(otel_logs.exporteur_memoire()).__name__
        print("  [OK]  exportateur de logs en memoire : %s" % classe)
    except Exception as erreur:
        print("  [ERR] exportateur de logs en memoire : %s (adapter app/otel_logs.py)" % erreur)
        erreurs += 1
    controle = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    print("  [%s] pip check : %s" % ("OK " if controle.returncode == 0 else "ERR", (controle.stdout or controle.stderr).strip()))
    erreurs += 0 if controle.returncode == 0 else 1
    print()
    print("Installation conforme." if erreurs == 0 else "%d probleme(s) detecte(s)." % erreurs)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
