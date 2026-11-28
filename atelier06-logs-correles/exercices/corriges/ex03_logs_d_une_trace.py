"""Corrige de l'exercice 3 : retrouver tous les logs d'une trace.

    python -m exercices.corriges.ex03_logs_d_une_trace
"""
import re
import sys


def trace_id_hex(enregistrement):
    """Identifiant de trace d'un enregistrement de log, en hexadecimal ('' s'il n'y en a pas)."""
    identifiant = getattr(enregistrement, "trace_id", 0) or 0
    return format(identifiant, "032x") if identifiant else ""


def logs_de_la_trace(enregistrements, trace_id):
    """Messages des logs d'une trace, dans l'ordre chronologique."""
    retenus = [e for e in enregistrements if trace_id_hex(e) == trace_id.lower()]
    retenus.sort(key=lambda e: e.timestamp or 0)
    return [e.body for e in retenus]


def requete_logql(trace_id, flux='{service_name="atelier06-flask"}', chemin="a"):
    """Requete LogQL : chemin A (metadonnee structuree) ou chemin B (texte JSON du fichier)."""
    if not re.fullmatch(r"[0-9a-fA-F]{32}", trace_id):
        raise ValueError("trace_id attendu : 32 caracteres hexadecimaux")
    if chemin == "a":
        return '%s | trace_id="%s"' % (flux, trace_id.lower())
    if chemin == "b":
        return '%s |= "%s"' % ('{job="atelier06-fichier"}' if flux.startswith('{service_name') else flux, trace_id.lower())
    raise ValueError("chemin attendu : 'a' ou 'b'")


if __name__ == "__main__":
    exemple = "0123456789abcdef0123456789abcdef"
    print(requete_logql(exemple))
    print(requete_logql(exemple, chemin="b"))
    sys.exit(0)
