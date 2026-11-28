"""Corrige de l'exercice 4 : champs derives Loki vers Tempo (dans un fichier de provisioning, $ double).

    python -m exercices.corriges.ex04_champ_derive
"""
import sys
from pathlib import Path

import yaml

DATASOURCES = Path(__file__).resolve().parents[2] / "infra" / "grafana" / "provisioning" / "datasources" / "datasources.yaml"


def champ_derive_otlp():
    """Chemin A : trace_id est une metadonnee structuree, on la lit comme un label."""
    return {"name": "trace_id_otlp", "matcherType": "label", "matcherRegex": "trace_id",
            "url": "$${__value.raw}", "datasourceUid": "tempo", "urlDisplayLabel": "Voir la trace"}


def champ_derive_fichier():
    """Chemin B : trace_id est dans le texte JSON de la ligne, on l'extrait par expression reguliere."""
    return {"name": "trace_id_fichier", "matcherType": "regex", "matcherRegex": '"trace_id":\\s*"([0-9a-f]{32})"',
            "url": "$${__value.raw}", "datasourceUid": "tempo", "urlDisplayLabel": "Voir la trace"}


def champs_provisionnes():
    document = yaml.safe_load(DATASOURCES.read_text(encoding="utf-8"))
    loki = next(d for d in document["datasources"] if d["uid"] == "loki")
    return loki["jsonData"]["derivedFields"]


if __name__ == "__main__":
    print(yaml.safe_dump([champ_derive_otlp(), champ_derive_fichier()], allow_unicode=True, sort_keys=False))
    sys.exit(0)
