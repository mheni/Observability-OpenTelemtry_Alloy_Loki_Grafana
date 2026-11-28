import logging
import unittest

import support
from opentelemetry.trace import StatusCode

from app import metier
from app.journal import contexte_courant, journaliser, obtenir_logger
from exercices.corriges import (ex01_journaliser_remboursement as ex01, ex02_log_evenement_attribut as ex02,
                                ex03_logs_d_une_trace as ex03, ex04_champ_derive as ex04,
                                ex05_panneau_logs_trace as ex05, ex06_diagnostic as ex06)


class TestCorriges(unittest.TestCase):
    def setUp(self):
        support.vider()
        metier.DEPOT.reinitialiser()
        self.tracer = support.tracer()

    def test_ex01(self):
        ex01.executer(self.tracer)
        messages = [e.body for e in support.logs()]
        self.assertEqual(messages, ["Remboursement demande", "Remboursement termine",
                                    "Remboursement demande", "Remboursement important", "Remboursement termine",
                                    "Remboursement demande", "Remboursement impossible"])
        self.assertTrue(all(e.attributes.get("paiement.carte", "[masque]") == "[masque]" for e in support.logs()))
        erreur = support.logs_de("Remboursement impossible")[0]
        self.assertIn("Traceback", erreur.attributes["exception.stacktrace"])
        self.assertEqual([s.status.status_code for s in support.spans()].count(StatusCode.ERROR), 1)

    def test_ex02(self):
        reponses = ex02.executer(self.tracer)
        span = support.par_nom("ex02.controle_fraude")
        self.assertEqual(reponses["montant de la commande"], "attribut")
        self.assertEqual(span.attributes["commande.montant"], 250.0)
        self.assertEqual(reponses["controle antifraude passe"], "evenement")
        self.assertEqual([e.name for e in span.events], ["controle.fraude_passe"])
        self.assertEqual(reponses["score de risque detaille et regles declenchees"], "log")
        self.assertEqual(support.logs_de("Controle antifraude termine")[0].attributes["fraude.score"], 0.12)

    def test_ex03(self):
        with self.tracer.start_as_current_span("a"):
            trace_id = contexte_courant()[0]
            journaliser(obtenir_logger("t"), logging.INFO, "premier")
            journaliser(obtenir_logger("t"), logging.INFO, "second")
        journaliser(obtenir_logger("t"), logging.INFO, "autre")
        self.assertEqual(ex03.logs_de_la_trace(support.logs(), trace_id), ["premier", "second"])
        self.assertEqual(ex03.requete_logql(trace_id), '{service_name="atelier06-flask"} | trace_id="%s"' % trace_id)
        self.assertIn('{job="atelier06-fichier"} |= "', ex03.requete_logql(trace_id, chemin="b"))
        with self.assertRaises(ValueError):
            ex03.requete_logql("abc")

    def test_ex04(self):
        provisionnes = ex04.champs_provisionnes()
        self.assertEqual(provisionnes, [ex04.champ_derive_otlp(), ex04.champ_derive_fichier()])
        self.assertTrue(all(c["url"].startswith("$${") for c in provisionnes))

    def test_ex05(self):
        from dashboard import construire
        modele = next(p for p in construire.construire()["panels"] if p["title"].startswith("Logs de la trace saisie"))
        mien = ex05.panneau_logs_trace()
        self.assertEqual(mien["targets"][0]["expr"], modele["targets"][0]["expr"])
        self.assertEqual(ex05.variable_trace_id()["query"], ".+")

    def test_ex06(self):
        with self.assertRaises(metier.PasserelleIndisponible):
            metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "timeout"})
        rapports = ex06.diagnostiquer(support.spans(), support.logs())
        self.assertEqual(len(rapports), 1)
        rapport = rapports[0]
        self.assertEqual(rapport["cause"], "paiement.autoriser")
        self.assertTrue(rapport["type_erreur"].endswith("PasserelleIndisponible"))
        self.assertEqual(rapport["tentatives"], 2)
        self.assertIn("Delai depasse, nouvelle tentative", [message for _, message in rapport["logs"]])
        self.assertEqual(ex06.diagnostiquer(support.spans(), [])[0]["logs"], [])


if __name__ == "__main__":
    unittest.main()
