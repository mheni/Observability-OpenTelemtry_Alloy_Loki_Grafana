import unittest

import support
from opentelemetry.trace import SpanKind, StatusCode

from app import metier


class TestMetier(unittest.TestCase):
    def setUp(self):
        support.vider()
        metier.DEPOT.reinitialiser()

    def test_creer_commande_jalons_dans_l_ordre(self):
        commande = metier.creer_commande({"client_id": 42, "montant": 250.50})
        self.assertEqual(commande["id"], 1003)
        span = support.par_nom("creer_commande")
        self.assertEqual([e.name for e in span.events],
                         ["commande.entree_validee", "client.verifie", "montant.calcule", "commande.enregistree"])
        self.assertEqual(span.status.status_code, StatusCode.UNSET)

    def test_commande_inconnue_est_une_erreur_attendue(self):
        with self.assertRaises(metier.RessourceIntrouvable):
            metier.recuperer_commande(9999)
        racine = support.par_nom("recuperer_commande")
        self.assertEqual(racine.status.status_code, StatusCode.UNSET)
        self.assertEqual(racine.attributes["app.erreur.code"], "ressource_introuvable")
        self.assertEqual(len(support.evenements(racine, "erreur.attendue")), 1)

    def test_client_inactif_conflit(self):
        with self.assertRaises(metier.ConflitMetier):
            metier.creer_commande({"client_id": 7, "montant": 10})
        self.assertEqual(support.par_nom("creer_commande").attributes["app.erreur.attendue"], True)

    def test_validation(self):
        with self.assertRaises(metier.ErreurValidation):
            metier.creer_commande({"client_id": 42, "montant": -1})

    def test_paiement_ok(self):
        resultat = metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "ok"})
        self.assertEqual(resultat["statut"], "payee")
        appel = support.par_nom("paiement.autoriser")
        self.assertEqual(appel.kind, SpanKind.CLIENT)
        self.assertEqual(appel.attributes["peer.service"], "passerelle-paiement")
        self.assertEqual(appel.attributes["paiement.carte"], "[masque]")
        self.assertEqual(appel.attributes["paiement.derniers_chiffres"], "4242")
        self.assertEqual(appel.attributes["paiement.tentatives"], 1)
        self.assertNotIn("4242424242424242", str([dict(e.attributes) for e in appel.events]))
        self.assertEqual(metier.DEPOT.commandes[1002]["statut"], "payee")

    def test_paiement_refuse_est_attendu(self):
        with self.assertRaises(metier.PaiementRefuse):
            metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "refus"})
        appel = support.par_nom("paiement.autoriser")
        self.assertEqual(appel.status.status_code, StatusCode.UNSET)
        self.assertEqual(appel.attributes["app.erreur.code"], "paiement_refuse")
        self.assertEqual(metier.DEPOT.commandes[1002]["statut"], "en_attente")

    def test_paiement_timeout_est_inattendu(self):
        with self.assertRaises(metier.PasserelleIndisponible):
            metier.payer_commande(1002, {"carte": "4242424242424242", "simuler": "timeout"})
        appel = support.par_nom("paiement.autoriser")
        self.assertEqual(appel.status.status_code, StatusCode.ERROR)
        self.assertEqual(appel.attributes["error.type"], "app.metier.PasserelleIndisponible")
        self.assertEqual(len(support.evenements(appel, "paiement.nouvelle_tentative")), 1)
        self.assertEqual(len(support.evenements(appel, "paiement.demande_envoyee")), 2)
        self.assertEqual(len(support.evenements(appel, "exception")), 1)
        racine = support.par_nom("payer_commande")
        self.assertEqual(racine.status.status_code, StatusCode.ERROR)

    def test_paiement_deja_effectue(self):
        metier.payer_commande(1002, {"carte": "4242424242424242"})
        with self.assertRaises(metier.ConflitMetier):
            metier.payer_commande(1002, {"carte": "4242424242424242"})

    def test_paiement_validation(self):
        with self.assertRaises(metier.ErreurValidation):
            metier.payer_commande(1002, {"carte": "abc", "simuler": "x"})


if __name__ == "__main__":
    unittest.main()
