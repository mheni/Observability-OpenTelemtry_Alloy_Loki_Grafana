"""Verifie le venv, les paquets requis, la coherence des versions et les modules utilises par l'atelier 05.

Usage : python scripts/01_verifier_installation.py
"""
import importlib
import importlib.metadata as metadata
import subprocess
import sys

REQUIS = [
    "opentelemetry-api",
    "opentelemetry-sdk",
    "opentelemetry-exporter-otlp-proto-grpc",
    "opentelemetry-instrumentation-flask",
    "Flask",
]
IMPORTS = [
    "opentelemetry.trace",
    "opentelemetry.context",
    "opentelemetry.sdk.trace",
    "opentelemetry.sdk.resources",
    "opentelemetry.sdk.trace.export.in_memory_span_exporter",
    "opentelemetry.exporter.otlp.proto.grpc.trace_exporter",
    "opentelemetry.instrumentation.flask",
    "flask",
]


def main():
    erreurs = 0
    dans_venv = sys.prefix != sys.base_prefix
    print("Interpreteur :", sys.executable)
    print("Venv actif   :", "oui" if dans_venv else "NON (activer .venv : source .venv/bin/activate)")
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
            print("  [ERR] api (%s) et sdk (%s) differents : reinstaller dans le meme venv" % (api, sdk))
            erreurs += 1

    for module in IMPORTS:
        try:
            importlib.import_module(module)
            print("  [OK]  import %s" % module)
        except Exception as erreur:
            print("  [ERR] import %s : %s" % (module, erreur))
            erreurs += 1

    controle = subprocess.run([sys.executable, "-m", "pip", "check"], capture_output=True, text=True)
    print("  [%s] pip check : %s" % ("OK " if controle.returncode == 0 else "ERR", (controle.stdout or controle.stderr).strip()))
    erreurs += 0 if controle.returncode == 0 else 1

    print()
    print("Installation conforme." if erreurs == 0 else "%d probleme(s) detecte(s)." % erreurs)
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
