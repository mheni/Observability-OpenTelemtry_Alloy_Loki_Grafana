import unittest

import support
from labs import lab01_log_dans_span, lab02_niveaux_exceptions, lab03_attributs_log, lab04_chemins, lab05_threads


class TestLabs(unittest.TestCase):
    def setUp(self):
        support.vider()
        self.tracer = support.tracer()

    def test_lab01(self):
        bilan = lab01_log_dans_span.executer(self.tracer)
        self.assertEqual(bilan["hors_span"], ("", ""))
        self.assertEqual(bilan["parent"][0], bilan["enfant"][0])
        self.assertNotEqual(bilan["parent"][1], bilan["enfant"][1])
        self.assertEqual(support.trace_hex(support.logs_de("Log hors de tout span")[0]), "")
        self.assertEqual(support.span_hex(support.logs_de("Log dans le span enfant")[0]), bilan["enfant"][1])
        self.assertEqual(support.span_hex(support.logs_de("Log de nouveau dans le parent")[0]), bilan["parent"][1])

    def test_lab02(self):
        lab02_niveaux_exceptions.executer(self.tracer)
        messages = [e.body for e in support.logs()]
        self.assertNotIn("Detail de mise au point (ignore au niveau INFO)", messages)
        self.assertEqual(messages, ["Fait metier normal", "Anomalie recuperable", "Panne de calcul"])
        erreur = support.logs_de("Panne de calcul")[0]
        self.assertIn("ZeroDivisionError", erreur.attributes["exception.type"])
        self.assertEqual(erreur.attributes["erreur.code"], "calcul")

    def test_lab03(self):
        bilan = lab03_attributs_log.executer(self.tracer)
        attributs = support.logs_de("Log avec champs varies")[0].attributes
        self.assertEqual(attributs["carte"], "[masque]")
        self.assertEqual(attributs["commande_id"], "CMD-2026-0007")
        self.assertEqual(attributs["options"], '{"cadeau": true}')
        self.assertNotIn("note", attributs)
        self.assertEqual(bilan["champs_exportes"]["message"], "(256 caracteres)")

    def test_lab04(self):
        bilan = lab04_chemins.executer(self.tracer)
        enregistrement = support.logs_de("Commande enregistree")[0]
        self.assertEqual(bilan["chemin_b_ligne_json"]["trace_id"], bilan["span"]["trace_id"])
        self.assertEqual(support.trace_hex(enregistrement), bilan["span"]["trace_id"])
        self.assertEqual(support.span_hex(enregistrement), bilan["span"]["span_id"])
        self.assertEqual(bilan["chemin_b_ligne_json"]["commande.montant_ttc"], 300.6)

    def test_lab05(self):
        bilan = lab05_threads.executer(self.tracer)
        self.assertEqual(bilan["thread_naif"], ("", ""))
        self.assertEqual(bilan["thread_copie"], bilan["parent"])
        self.assertEqual(support.trace_hex(support.logs_de("Log depuis un thread (naif)")[0]), "")
        self.assertEqual(support.trace_hex(support.logs_de("Log depuis un thread (copie)")[0]), bilan["parent"][0])


if __name__ == "__main__":
    unittest.main()
