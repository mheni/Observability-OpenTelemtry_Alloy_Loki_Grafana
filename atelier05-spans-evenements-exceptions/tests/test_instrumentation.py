import unittest

import support
from opentelemetry.trace import SpanKind, StatusCode

from app import instrumentation as ins


class Attendue(Exception):
    attendue = True
    code = "regle_metier"


class Inattendue(Exception):
    pass


class TestAttributs(unittest.TestCase):
    def test_cles(self):
        self.assertEqual(ins.normaliser_cle("Client ID"), "client_id")
        self.assertEqual(ins.normaliser_cle("a..b"), "a.b")
        self.assertEqual(ins.normaliser_cle("1abc"), "attr_1abc")
        self.assertEqual(ins.normaliser_cle("***"), "attr")
        self.assertEqual(ins.normaliser_cle("commande.id"), "commande.id")

    def test_valeurs_simples(self):
        for valeur in ("a", 3, 2.5, True):
            self.assertEqual(ins.normaliser_valeur(valeur), valeur)
        self.assertIsNone(ins.normaliser_valeur(None))

    def test_listes(self):
        self.assertEqual(ins.normaliser_valeur(["a", "b"]), ["a", "b"])
        self.assertEqual(ins.normaliser_valeur([1, 2.5]), [1.0, 2.5])
        self.assertEqual(ins.normaliser_valeur([1, "a", 2.5]), ["1", "a", "2.5"])
        self.assertEqual(ins.normaliser_valeur([True, 1]), ["True", "1"])
        self.assertEqual(ins.normaliser_valeur({"b", "a"}), ["a", "b"])
        self.assertEqual(ins.normaliser_valeur([None, "x"]), ["x"])
        self.assertEqual(len(ins.normaliser_valeur(list(range(50)))), ins.MAX_ELEMENTS_LISTE)

    def test_objets_et_troncature(self):
        self.assertEqual(ins.normaliser_valeur({"b": 1, "a": 2}), '{"a": 2, "b": 1}')
        self.assertEqual(len(ins.normaliser_valeur("x" * 1000)), ins.LONGUEUR_MAX_VALEUR)

    def test_sensibles_masques(self):
        surs = ins.attributs_surs({"carte": "4111", "Mot de passe": "x", "client.token": "abc", "ok": 1})
        self.assertEqual(surs["carte"], ins.MASQUE)
        self.assertEqual(surs["mot_de_passe"], ins.MASQUE)
        self.assertEqual(surs["client.token"], ins.MASQUE)
        self.assertEqual(surs["ok"], 1)

    def test_prefixe_et_none(self):
        self.assertEqual(ins.attributs_surs({"a": 1, "b": None}, prefixe="p"), {"p.a": 1})


class TestSpans(unittest.TestCase):
    def setUp(self):
        support.vider()
        self.tracer = support.tracer()

    def test_jalon(self):
        with self.tracer.start_as_current_span("s") as span:
            ins.jalon(span, "etape", {"n": 1, "x": None}, horodatage_ns=1_700_000_000_000_000_000)
        evenement = support.evenements(support.par_nom("s"), "etape")[0]
        self.assertEqual(dict(evenement.attributes), {"n": 1})
        self.assertEqual(evenement.timestamp, 1_700_000_000_000_000_000)

    def test_erreur_attendue(self):
        with self.assertRaises(Attendue):
            with ins.span_metier(self.tracer, "op"):
                raise Attendue("refuse")
        span = support.par_nom("op")
        self.assertEqual(span.status.status_code, StatusCode.UNSET)
        self.assertEqual(span.attributes["app.erreur.attendue"], True)
        self.assertEqual(span.attributes["app.erreur.code"], "regle_metier")
        self.assertNotIn("error.type", span.attributes)
        self.assertEqual(len(support.evenements(span, "erreur.attendue")), 1)
        self.assertEqual(support.evenements(span, "exception"), [])

    def test_erreur_inattendue(self):
        with self.assertRaises(Inattendue):
            with ins.span_metier(self.tracer, "op"):
                raise Inattendue("panne")
        span = support.par_nom("op")
        self.assertEqual(span.status.status_code, StatusCode.ERROR)
        self.assertEqual(span.status.description, "panne")
        self.assertEqual(span.attributes["app.erreur.attendue"], False)
        self.assertTrue(span.attributes["error.type"].endswith("Inattendue"))
        evenement = support.evenements(span, "exception")[0]
        self.assertTrue(evenement.attributes["exception.type"].endswith("Inattendue"))
        self.assertEqual(evenement.attributes["exception.message"], "panne")

    def test_une_seule_exception_par_span(self):
        with self.assertRaises(Inattendue):
            with ins.span_metier(self.tracer, "op"):
                raise Inattendue("x")
        self.assertEqual(len(support.evenements(support.par_nom("op"), "exception")), 1)

    def test_propagation_dans_des_spans_imbriques(self):
        with self.assertRaises(Inattendue):
            with ins.span_metier(self.tracer, "parent"):
                with ins.span_metier(self.tracer, "enfant"):
                    raise Inattendue("x")
        self.assertEqual(support.par_nom("parent").status.status_code, StatusCode.ERROR)
        self.assertEqual(support.par_nom("enfant").status.status_code, StatusCode.ERROR)

    def test_kind_et_attributs(self):
        with ins.span_metier(self.tracer, "appel", kind=SpanKind.CLIENT, attributs={"peer.service": "x", "carte": "1"}):
            pass
        span = support.par_nom("appel")
        self.assertEqual(span.kind, SpanKind.CLIENT)
        self.assertEqual(span.attributes["peer.service"], "x")
        self.assertEqual(span.attributes["carte"], ins.MASQUE)

    def test_signaler_exception_force_attendue(self):
        with self.tracer.start_as_current_span("s") as span:
            self.assertFalse(ins.signaler_exception(span, Inattendue("x"), attendue=True))
        self.assertEqual(support.par_nom("s").status.status_code, StatusCode.UNSET)


if __name__ == "__main__":
    unittest.main()
