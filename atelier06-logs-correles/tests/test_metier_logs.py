import unittest

import support
from opentelemetry.trace import StatusCode

from app import metier


class TestMetierLogs(unittest.TestCase):
    def setUp(self):
        support.vider()
        metier.DEPOT.reinitialiser()

    def assert_logs_dans_des_spans(self):
        identifiants = {format(s.context.span_id, "016x") for s in support.spans()}
        traces = {format(s.context.trace_id, "032x") for s in support.spans()}
        for enregistrement in support.logs():
            self.assertIn(support.span_hex(enregistrement), identifiants, enregistrement.body)
            self.assertIn(support.trace_hex(enregistrement), traces, enregistrement.body)

    def test_creer_commande(self):
        commande = metier.creer_commande({"client_id": 42, "montant": 250.50})
        self.assertEqual([e.body for e in support.logs()], ["Creation de commande demandee", "Commande enregistree"])
        enregistree = support.logs_de("Commande enregistree")[0]
        self.assertEqual(enregistree.attributes["commande.id"], commande["id"])
        self.assertEqual(support.span_hex(enregistree), format(support.par_nom("creer_commande").context.span_id, "016x"))
        self.assert_logs_dans_des_spans()

    def test_paiement_ok_ne_fuit_pas_la_carte(self):
        metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "ok"})
        demande = support.logs_de("Demande d'autorisation envoyee")[0]
        self.assertEqual(demande.attributes["paiement.carte"], "[masque]")
        self.assertEqual(demande.attributes["paiement.derniers_chiffres"], "4242")
        self.assertNotIn("4242424242424242", str([dict(e.attributes) for e in support.logs()]))
        self.assertEqual(support.span_hex(demande), format(support.par_nom("paiement.autoriser").context.span_id, "016x"))
        self.assertEqual([e.body for e in support.logs()][-2:], ["Paiement autorise", "Commande payee"])
        self.assert_logs_dans_des_spans()

    def test_timeout_un_avertissement_par_nouvelle_tentative(self):
        with self.assertRaises(metier.PasserelleIndisponible):
            metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "timeout"})
        self.assertEqual(len(support.logs_de("Demande d'autorisation envoyee")), 2)
        avertissement = support.logs_de("Delai depasse, nouvelle tentative")
        self.assertEqual(len(avertissement), 1)
        self.assertEqual(avertissement[0].severity_text.upper()[:4], "WARN")
        self.assertEqual(support.par_nom("paiement.autoriser").status.status_code, StatusCode.ERROR)
        self.assertEqual(len({support.trace_hex(e) for e in support.logs()}), 1)
        self.assert_logs_dans_des_spans()

    def test_erreurs_attendues_non_journalisees_par_le_metier(self):
        with self.assertRaises(metier.RessourceIntrouvable):
            metier.recuperer_commande(9999)
        self.assertEqual(support.logs(), [])


if __name__ == "__main__":
    unittest.main()
