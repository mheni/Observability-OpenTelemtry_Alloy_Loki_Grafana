"""Tests du module telemetry (necessite le SDK OpenTelemetry installe).

Lancement : python -m unittest discover -s tests -v
"""
import os
import unittest
from unittest import mock

from app import telemetry


class TestConfiguration(unittest.TestCase):
    def test_exporteur_inconnu_refuse(self):
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER": "jaeger"}):
            with self.assertRaises(telemetry.ConfigurationTelemetrieError):
                telemetry._lire_exporteur()

    def test_exporteur_vide_refuse(self):
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER": "  "}):
            with self.assertRaises(telemetry.ConfigurationTelemetrieError):
                telemetry._lire_exporteur()

    def test_exporteur_insensible_a_la_casse(self):
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER": " OTLP "}):
            self.assertEqual(telemetry._lire_exporteur(), "otlp")

    def test_endpoint_par_defaut(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(telemetry._lire_endpoint(), ("http://127.0.0.1:4317", True))

    def test_endpoint_invalide(self):
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER_OTLP_ENDPOINT": "127.0.0.1:4317"}):
            with self.assertRaises(telemetry.ConfigurationTelemetrieError):
                telemetry._lire_endpoint()

    def test_nom_de_service_vide(self):
        with self.assertRaises(telemetry.ConfigurationTelemetrieError):
            telemetry.setup_tracing("  ")


class TestCycleDeVie(unittest.TestCase):
    def test_initialisation_unique_flush_et_shutdown(self):
        with mock.patch.dict(os.environ, {"OTEL_EXPORTER": "console"}):
            premier = telemetry.setup_tracing("atelier03-test")
            second = telemetry.setup_tracing("atelier03-test")
        self.assertIsNotNone(premier)
        self.assertIsNotNone(second)
        self.assertTrue(telemetry.est_initialise())
        self.assertTrue(telemetry.flush())
        telemetry.shutdown()
        telemetry.shutdown()
        self.assertFalse(telemetry.est_initialise())


if __name__ == "__main__":
    unittest.main()
