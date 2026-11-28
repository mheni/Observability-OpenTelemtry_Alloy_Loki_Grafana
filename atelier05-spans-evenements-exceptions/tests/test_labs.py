import unittest

import support
from opentelemetry.trace import SpanKind, StatusCode

from labs import lab01_anatomie, lab02_attributs, lab03_evenements, lab04_exceptions, lab05_erreurs_attendues
from labs import lab06_liens, lab07_contexte


class TestLabs(unittest.TestCase):
    def setUp(self):
        support.vider()
        self.tracer = support.tracer()

    def test_lab01(self):
        bilan = lab01_anatomie.executer(self.tracer)
        for cle in ("span_enregistre", "parent_est_courant", "enfant_est_courant", "enfant_a_pour_parent_le_parent",
                    "parent_redevient_courant", "start_span_ne_change_pas_le_span_courant", "use_span_rend_courant"):
            self.assertTrue(bilan[cle], cle)
        self.assertFalse(bilan["apres_la_sortie"])
        parent = support.par_nom("lab01.parent_renomme")
        self.assertEqual(parent.kind, SpanKind.SERVER)
        self.assertEqual(parent.status.status_code, StatusCode.OK)
        self.assertEqual(len(support.spans()), 4)

    def test_lab02(self):
        bilan = lab02_attributs.executer(self.tracer)
        span = support.par_nom("lab02.attributs")
        self.assertEqual(span.attributes["commande.quantite"], 3)
        self.assertEqual(list(span.attributes["commande.produits"]), ["REF-A", "REF-B"])
        self.assertEqual(span.attributes["lab.carte"], "[masque]")
        self.assertEqual(span.attributes["lab.client_id"], 42)
        self.assertEqual(span.attributes["lab.options"], '{"cadeau": true}')
        self.assertNotIn("lab.vide", span.attributes)
        self.assertEqual(list(span.attributes["lab.liste_mixte"]), ["1", "a", "2.5"])
        self.assertEqual(list(span.attributes["lab.etiquettes"]), ["a", "b"])
        self.assertEqual(bilan["longueur_message"], 256)

    def test_lab03(self):
        lab03_evenements.executer(self.tracer)
        span = support.par_nom("lab03.traitement_de_lot")
        self.assertEqual([e.name for e in span.events],
                         ["lot.debut", "element.traite", "element.traite", "element.traite", "controle.externe_recu", "lot.fin"])
        recu = support.evenements(span, "controle.externe_recu")[0]
        self.assertLess(recu.timestamp, support.evenements(span, "lot.fin")[0].timestamp)
        self.assertEqual(support.par_nom("lab03.etape_longue").parent.span_id, span.get_span_context().span_id)

    def test_lab04(self):
        lab04_exceptions.executer(self.tracer)
        a = support.par_nom("lab04.a_automatique")
        self.assertEqual(a.status.status_code, StatusCode.ERROR)
        self.assertEqual(len(support.evenements(a, "exception")), 1)
        b = support.par_nom("lab04.b_sans_enregistrement")
        self.assertEqual(b.status.status_code, StatusCode.UNSET)
        self.assertEqual(b.events, ())
        c = support.par_nom("lab04.c_manuel")
        self.assertEqual(c.status.status_code, StatusCode.ERROR)
        self.assertEqual(support.evenements(c, "exception")[0].attributes["commande.id"], "CMD-1")
        d = support.par_nom("lab04.d_geree")
        self.assertEqual(d.status.status_code, StatusCode.UNSET)
        self.assertEqual(support.evenements(d, "exception"), [])
        e = support.par_nom("lab04.e_ok_final")
        self.assertEqual(e.status.status_code, StatusCode.OK)

    def test_lab05(self):
        lab05_erreurs_attendues.executer(self.tracer)
        spans = [s for s in support.spans() if s.name.startswith("lab05.")]
        attendue = [s for s in spans if s.attributes.get("app.erreur.attendue") is True]
        inattendue = [s for s in spans if s.attributes.get("app.erreur.attendue") is False]
        self.assertEqual(len(attendue), 2)
        self.assertEqual(len(inattendue), 2)
        self.assertTrue(all(s.status.status_code == StatusCode.UNSET for s in attendue))
        self.assertTrue(all(s.status.status_code == StatusCode.ERROR for s in inattendue))

    def test_lab06(self):
        bilan = lab06_liens.executer(self.tracer)
        lot = support.par_nom("lab06.lot")
        self.assertEqual(len(lot.links), 3)
        self.assertEqual(lot.kind, SpanKind.CONSUMER)
        self.assertEqual([dict(l.attributes)["requete.index"] for l in lot.links], [0, 1, 2])
        self.assertEqual(len(set(bilan["traces_des_requetes"]) | {bilan["trace_du_lot"]}), 4)
        self.assertIsNone(lot.parent)

    def test_lab07(self):
        bilan = lab07_contexte.executer(self.tracer)
        self.assertTrue(bilan["naif_est_une_racine"])
        self.assertTrue(bilan["copy_context_garde_le_parent"])
        self.assertTrue(bilan["pool_avec_copy_context_garde_le_parent"])
        self.assertTrue(bilan["attach_explicite_garde_le_parent"])
        racine = support.par_nom("lab07.thread_naif")
        parent = support.par_nom("lab07.parent")
        self.assertNotEqual(racine.context.trace_id, parent.context.trace_id)


if __name__ == "__main__":
    unittest.main()
