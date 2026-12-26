import hashlib
import json
import os
import shutil
import tempfile
import unittest

from app.models import Field
from benchmark import generate_dataset
from benchmark.metrics import norm_value, percentile, prf, score_fields, summarize, time_stats

HAS_TESSERACT = shutil.which("tesseract") is not None


class MetricsTests(unittest.TestCase):
    def test_normalisation(self):
        self.assertEqual(norm_value("owner_name", "Amadou TRAORÉ"), norm_value("owner_name", "traore  amadou"))
        self.assertEqual(norm_value("amount", "4 500 000 FCFA"), "4500000")
        self.assertEqual(norm_value("vin", "jtd br32e-720123456"), "JTDBR32E720123456")

    def test_prf(self):
        r = prf(8, 2, 2)
        self.assertAlmostEqual(r["precision"], 0.8)
        self.assertAlmostEqual(r["recall"], 0.8)
        self.assertAlmostEqual(r["f1"], 0.8)
        self.assertIsNone(prf(0, 0, 0)["precision"])

    def test_score_fields(self):
        truth = {"vin": ["AAAAAAAAAAAAAAAAA"], "brand": ["Toyota"], "model": ["Corolla"], "manufacture_year": ["2020"]}
        extracted = [Field("vin", "AAAAAAAAAAAAAAAAA", 1), Field("brand", "toyota", 1), Field("model", "Corola", 1),
                     Field("date", "01/01/2020", 1)]
        scores, spurious = score_fields("TECHNICAL_DOCUMENT", truth, extracted)
        self.assertEqual(scores["vin"], (1, 0, 0))
        self.assertEqual(scores["brand"], (1, 0, 0))
        self.assertEqual(scores["model"], (0, 1, 1))              # une lettre manquante : erreur
        self.assertEqual(scores["manufacture_year"], (0, 0, 1))   # champ manquant
        self.assertEqual(spurious, 1)                             # "date" n'est pas attendu sur une fiche technique

    def test_percentile_and_time_stats(self):
        self.assertEqual(percentile([1, 2, 3, 4, 5], 50), 3)
        self.assertAlmostEqual(percentile([10, 20], 95), 19.5)
        self.assertEqual(time_stats([])["n"], 0)

    def test_summarize_decisions(self):
        docs = [{"true_type": "ID_DOCUMENT", "detected_type": "ID_DOCUMENT", "language": "fr", "quality": "clean",
                 "format": "pdf-text", "readable": True, "ms": 10.0, "fields": {"owner_name": (1, 0, 0)}, "spurious": 0}]
        cases = [
            {"case": "a", "scenario": "OK", "expected": "COMPLETE", "predicted": "COMPLETE", "ms": 5.0, "issues": ""},
            {"case": "b", "scenario": "VIN_MISMATCH", "expected": "REVIEW_REQUIRED", "predicted": "COMPLETE", "ms": 5.0, "issues": ""},
            {"case": "c", "scenario": "OK", "expected": "COMPLETE", "predicted": "REVIEW_REQUIRED", "ms": 5.0, "issues": "X"},
            {"case": "d", "scenario": "MISSING_ID", "expected": "INCOMPLETE", "predicted": "INCOMPLETE", "ms": 5.0, "issues": ""},
        ]
        d = summarize(docs, cases)["decision"]
        self.assertAlmostEqual(d["accuracy"], 0.5)
        self.assertAlmostEqual(d["unsafe_complete_rate"], 0.5)   # 1 dossier à problème sur 2 accepté à tort
        self.assertAlmostEqual(d["over_review_rate"], 0.5)       # 1 dossier conforme sur 2 envoyé en examen


class GeneratorTests(unittest.TestCase):
    def _hash_dir(self, path):
        h = hashlib.sha256()
        for root, _, files in sorted(os.walk(path)):
            for f in sorted(files):
                h.update(f.encode())
                with open(os.path.join(root, f), "rb") as fh:
                    h.update(fh.read())
        return h.hexdigest()

    def test_dataset_is_reproducible(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            generate_dataset.generate(a, 8, 123, ["fr", "en"], ["pdf", "image"])
            generate_dataset.generate(b, 8, 123, ["fr", "en"], ["pdf", "image"])
            self.assertEqual(self._hash_dir(a), self._hash_dir(b))

    def test_manifest_is_consistent(self):
        with tempfile.TemporaryDirectory() as d:
            m = generate_dataset.generate(d, 20, 5, ["fr", "en", "ar"], ["pdf", "image"])
            self.assertEqual(len(m["cases"]), 20)
            valid = {"COMPLETE", "INCOMPLETE", "REVIEW_REQUIRED"}
            for c in m["cases"]:
                self.assertIn(c["expected_result"], valid)
                for doc in c["documents"]:
                    self.assertTrue(os.path.exists(os.path.join(d, doc["file"])))
                    if doc["language"] == "ar":
                        self.assertEqual(doc["format"], "image")   # pas de PDF arabe : le texte arabe est rendu en image
            with open(os.path.join(d, "manifest.json"), encoding="utf-8") as f:
                self.assertEqual(json.load(f)["seed"], 5)


@unittest.skipUnless(HAS_TESSERACT, "Tesseract non installé")
class EndToEndTests(unittest.TestCase):
    def test_digital_pdfs_give_reliable_decisions(self):
        """Sur des PDF numériques (sans incertitude de lecture), les règles doivent tout détecter sans faux accord."""
        from benchmark.evaluate import evaluate

        with tempfile.TemporaryDirectory() as d:
            generate_dataset.generate(d, 30, 99, ["fr", "en"], ["pdf"], qualities=["clean"])
            docs, cases, _ = evaluate(d)
            summary = summarize(docs, cases)
        dec = summary["decision"]
        self.assertGreaterEqual(dec["accuracy"], 0.9, dec["by_scenario"])
        self.assertEqual(dec["unsafe_complete_rate"], 0.0, dec["by_scenario"])


if __name__ == "__main__":
    unittest.main()
