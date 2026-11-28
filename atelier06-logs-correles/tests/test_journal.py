import io
import json
import logging
import os
import tempfile
import unittest

import support
from app import journal
from app.journal import FiltreContexteTrace, FormatteurJSON, contexte_courant, journaliser, obtenir_logger

LOG = obtenir_logger("tests")


class TestCorrelation(unittest.TestCase):
    def setUp(self):
        support.vider()
        self.tracer = support.tracer()

    def test_hors_span_pas_d_identifiants(self):
        self.assertEqual(contexte_courant(), ("", ""))
        journaliser(LOG, logging.INFO, "hors span")
        enregistrement = support.logs_de("hors span")[0]
        self.assertEqual(support.trace_hex(enregistrement), "")
        self.assertEqual(support.span_hex(enregistrement), "")

    def test_dans_un_span(self):
        with self.tracer.start_as_current_span("parent"):
            parent = contexte_courant()
            journaliser(LOG, logging.INFO, "dans parent")
            with self.tracer.start_as_current_span("enfant"):
                enfant = contexte_courant()
                journaliser(LOG, logging.INFO, "dans enfant")
        self.assertEqual(parent[0], enfant[0])
        self.assertNotEqual(parent[1], enfant[1])
        self.assertEqual(support.trace_hex(support.logs_de("dans parent")[0]), parent[0])
        self.assertEqual(support.span_hex(support.logs_de("dans parent")[0]), parent[1])
        self.assertEqual(support.span_hex(support.logs_de("dans enfant")[0]), enfant[1])
        self.assertEqual(parent[0], format(support.par_nom("parent").context.trace_id, "032x"))
        self.assertEqual(enfant[1], format(support.par_nom("enfant").context.span_id, "016x"))

    def test_niveau_filtre(self):
        journaliser(LOG, logging.DEBUG, "detail")
        journaliser(LOG, logging.INFO, "info")
        self.assertEqual(support.logs_de("detail"), [])
        self.assertEqual(len(support.logs_de("info")), 1)

    def test_champs_surs(self):
        journaliser(LOG, logging.INFO, "champs", {"Commande ID": "C1", "carte": "4111111111111111", "note": None,
                                                  "produits": ["A", "B"], "name": "reserve", "x": "y" * 400})
        attributs = support.logs_de("champs")[0].attributes
        self.assertEqual(attributs["commande_id"], "C1")
        self.assertEqual(attributs["carte"], "[masque]")
        self.assertNotIn("note", attributs)
        self.assertEqual(list(attributs["produits"]), ["A", "B"])
        self.assertEqual(len(attributs["x"]), 256)
        self.assertNotIn("4111111111111111", str(dict(attributs)))

    def test_exception_journalisee(self):
        try:
            1 / 0
        except ZeroDivisionError as erreur:
            journaliser(LOG, logging.ERROR, "panne", exc_info=erreur)
        attributs = support.logs_de("panne")[0].attributes
        self.assertTrue(attributs["exception.type"].endswith("ZeroDivisionError"))
        self.assertIn("Traceback", attributs["exception.stacktrace"])


class TestCheminB(unittest.TestCase):
    def setUp(self):
        support.vider()
        self.tracer = support.tracer()
        self.flux = io.StringIO()
        self.handler = logging.StreamHandler(self.flux)
        self.handler.addFilter(FiltreContexteTrace())
        self.handler.setFormatter(FormatteurJSON("svc"))
        logging.getLogger(journal.RACINE).addHandler(self.handler)

    def tearDown(self):
        logging.getLogger(journal.RACINE).removeHandler(self.handler)

    def lignes(self):
        return [json.loads(ligne) for ligne in self.flux.getvalue().splitlines()]

    def test_json_avec_trace_id(self):
        with self.tracer.start_as_current_span("s"):
            ids = contexte_courant()
            journaliser(LOG, logging.WARNING, "alerte", {"commande.id": 7})
        document = self.lignes()[0]
        self.assertEqual(document["trace_id"], ids[0])
        self.assertEqual(document["span_id"], ids[1])
        self.assertEqual(document["level"], "warning")
        self.assertEqual(document["service"], "svc")
        self.assertEqual(document["commande.id"], 7)
        self.assertEqual(document["logger"], "atelier06.tests")

    def test_json_hors_span_et_exception(self):
        try:
            raise ValueError("x")
        except ValueError as erreur:
            journaliser(LOG, logging.ERROR, "echec", exc_info=erreur)
        document = self.lignes()[0]
        self.assertEqual(document["trace_id"], "")
        self.assertIn("ValueError", document["exception"])

    def test_meme_log_meme_trace_dans_les_deux_chemins(self):
        with self.tracer.start_as_current_span("s"):
            journaliser(LOG, logging.INFO, "double")
        self.assertEqual(self.lignes()[0]["trace_id"], support.trace_hex(support.logs_de("double")[0]))


class TestConfiguration(unittest.TestCase):
    def tearDown(self):
        journal.retirer_handlers()
        logging.getLogger(journal.RACINE).setLevel(logging.INFO)
        os.environ.pop("APP_LOGS", None)
        os.environ.pop("APP_LOG_FICHIER", None)
        os.environ.pop("APP_LOG_NIVEAU", None)

    def test_sorties_par_defaut_et_invalides(self):
        os.environ.pop("APP_LOGS", None)
        self.assertEqual(journal.lire_sorties(), ["otlp"])
        os.environ["APP_LOGS"] = "otlp, fichier"
        self.assertEqual(journal.lire_sorties(), ["otlp", "fichier"])
        os.environ["APP_LOGS"] = "aucune"
        self.assertEqual(journal.lire_sorties(), [])
        for valeur in ("kafka", "otlp,kafka", ","):
            os.environ["APP_LOGS"] = valeur
            with self.assertRaises(journal.ConfigurationJournalError):
                journal.lire_sorties()

    def test_niveau_invalide(self):
        os.environ["APP_LOG_NIVEAU"] = "BAVARD"
        with self.assertRaises(journal.ConfigurationJournalError):
            journal.lire_niveau()

    def test_fichier_idempotent_et_correle(self):
        with tempfile.TemporaryDirectory() as dossier:
            chemin = os.path.join(dossier, "sous", "app.jsonl")
            os.environ["APP_LOG_FICHIER"] = chemin
            self.assertEqual(journal.configurer_journaux("svc", ["fichier", "texte"], logging.INFO), ["fichier:" + chemin, "texte:stderr"])
            journal.configurer_journaux("svc", ["fichier"], logging.INFO)
            marques = [h for h in logging.getLogger(journal.RACINE).handlers if getattr(h, journal.MARQUE, False)]
            self.assertEqual(len(marques), 1)
            with support.tracer().start_as_current_span("s"):
                ids = contexte_courant()
                journaliser(LOG, logging.INFO, "dans fichier")
            for h in marques:
                h.flush()
            with open(chemin, encoding="utf-8") as f:
                document = json.loads(f.read().splitlines()[-1])
            self.assertEqual(document["trace_id"], ids[0])
            journal.retirer_handlers()


if __name__ == "__main__":
    unittest.main()
