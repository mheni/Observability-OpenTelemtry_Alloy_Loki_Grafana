import unittest

import support
from opentelemetry.trace import StatusCode

from app import metier
from exercices.corriges import ex01_attributs, ex02_evenements, ex03_exceptions, ex04_liens, ex05_contexte, ex06_annulation


class TestCorriges(unittest.TestCase):
    def setUp(self):
        support.vider()
        metier.DEPOT.reinitialiser()
        self.tracer = support.tracer()

    def test_ex01(self):
        ex01_attributs.executer(self.tracer)
        attributs = support.par_nom("ex01.commande").attributes
        self.assertEqual(attributs["client.mot_de_passe"], "[masque]")
        self.assertEqual(list(attributs["commande.produits"]), ["REF-A", "REF-B"])
        self.assertNotIn("commande.note", attributs)
        self.assertEqual(attributs["commande.nombre_lignes"], 2)

    def test_ex02(self):
        ex02_evenements.executer(self.tracer)
        span = support.par_nom("ex02.rembourser")
        self.assertEqual([e.name for e in span.events], ["remboursement.demande", "droits.verifies",
                                                         "banque.reponse_recue", "ecriture.comptable_creee", "remboursement.termine"])
        self.assertEqual(support.par_nom("ex02.appeler_banque").parent.span_id, span.get_span_context().span_id)

    def test_ex03(self):
        bilan = ex03_exceptions.executer(self.tracer)
        self.assertEqual(bilan["ok"], "ok")
        spans = [s for s in support.spans() if s.name == "ex03.comptabiliser"]
        statuts = sorted(s.status.status_code.name for s in spans)
        self.assertEqual(statuts, ["ERROR", "UNSET", "UNSET"])
        erreur = next(s for s in spans if s.status.status_code == StatusCode.ERROR)
        self.assertEqual(len(support.evenements(erreur, "comptabilite.nouvelle_tentative")), 1)

    def test_ex04(self):
        bilan = ex04_liens.executer(self.tracer)
        lot = support.par_nom("ex04.expedier_lot")
        self.assertEqual(bilan["liens"], 4)
        self.assertEqual([dict(l.attributes)["commande.id"] for l in lot.links], ["CMD-1", "CMD-2", "CMD-3", "CMD-4"])

    def test_ex05(self):
        bilan = ex05_contexte.executer(self.tracer)
        self.assertTrue(bilan["toutes_les_taches_ont_le_bon_parent"])

    def test_ex06(self):
        self.assertEqual(ex06_annulation.annuler_commande(1002)["statut"], "annulee")
        span = support.par_nom("annuler_commande")
        self.assertEqual([e.name for e in span.events], ["annulation.demandee", "annulation.effectuee"])
        with self.assertRaises(metier.ConflitMetier):
            ex06_annulation.annuler_commande(1002)
        with self.assertRaises(metier.RessourceIntrouvable):
            ex06_annulation.annuler_commande(9999)
        with self.assertRaises(metier.ConflitMetier):
            ex06_annulation.annuler_commande(1001)


if __name__ == "__main__":
    unittest.main()
