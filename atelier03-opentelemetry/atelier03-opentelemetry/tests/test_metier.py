"""Tests de la logique metier (sans Flask, sans collecteur).

Lancement : python -m unittest discover -s tests -v
"""
import os
import unittest

os.environ.setdefault("APP_LATENCE_FACTEUR", "0")

from app import metier  # noqa: E402


class TestMetier(unittest.TestCase):
    def setUp(self):
        metier.DEPOT.reinitialiser()

    def test_client_existant(self):
        self.assertEqual(metier.recuperer_client(42)["nom"], "Amina Benali")

    def test_client_introuvable(self):
        with self.assertRaises(metier.RessourceIntrouvable):
            metier.recuperer_client(9999)

    def test_creation_client(self):
        client = metier.creer_client({"nom": "Ahmed", "email": "Ahmed@Example.com"})
        self.assertEqual(client["id"], 100)
        self.assertEqual(client["email"], "ahmed@example.com")

    def test_email_en_double(self):
        with self.assertRaises(metier.ConflitMetier):
            metier.creer_client({"nom": "Autre", "email": "amina.benali@example.com"})

    def test_validation_client(self):
        with self.assertRaises(metier.ErreurValidation) as contexte:
            metier.creer_client({"nom": "", "email": "invalide"})
        self.assertEqual(set(contexte.exception.details), {"nom", "email"})

    def test_commande_detail_avec_montants(self):
        commande = metier.recuperer_commande(1001)
        self.assertEqual(commande["montants"]["ht"], 249.9)
        self.assertEqual(commande["montants"]["ttc"], round(249.9 * 1.2, 2))
        self.assertFalse(commande["modifiable"])

    def test_creation_commande(self):
        commande = metier.creer_commande({"client_id": 42, "montant": 250.50})
        self.assertEqual(commande["id"], 1003)
        self.assertEqual(commande["statut"], "en_attente")
        self.assertEqual(commande["montants"]["tva"], 50.1)

    def test_commande_client_inactif(self):
        with self.assertRaises(metier.ConflitMetier):
            metier.creer_commande({"client_id": 7, "montant": 10})

    def test_commande_montant_invalide(self):
        for montant in (0, -5, True, "12", 20000):
            with self.assertRaises(metier.ErreurValidation, msg=repr(montant)):
                metier.creer_commande({"client_id": 42, "montant": montant})


if __name__ == "__main__":
    unittest.main()
