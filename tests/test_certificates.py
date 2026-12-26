import unittest
from datetime import date

from app.certificates import _amount_xof, parse_date, read_certificate_lines
from app.models import Line


def lines(text: str, conf: float = 0.95) -> list[Line]:
    return [Line(t, conf) for t in text.strip().split("\n")]


INSURANCE_FR = """
ATTESTATION D'ASSURANCE AUTOMOBILE
Compagnie : Sahel Assurances SA
Police n° POL-2026-004512
Assuré : Amadou Traoré
Véhicule : Toyota Corolla
VIN : JTDBR32E720123456
Immatriculation : ML-2026-000001
Période de garantie : du 01/01/2026 au 31/12/2026
Prime totale : 85 000 FCFA
"""

INSPECTION_EN = """
TECHNICAL INSPECTION CERTIFICATE
Inspection centre: Bamako Auto Control
Certificate no 2026-TI-77412
Owner: Amadou Traore
VIN: JTDBR32E720123456
Inspection date: 15/03/2026
Next inspection: 14/03/2027
"""

TAX_FR = """
QUITTANCE VIGNETTE AUTOMOBILE
Bureau : Direction Générale des Impôts, Bamako
Quittance n° Q-2026-558120
Année : 2026
Montant payé : 25 000 FCFA
Date de paiement : 20/01/2026
"""

INSURANCE_AR = """
شهادة تأمين
رقم الوثيقة: POL-2026-009981
المؤمن له: Amadou Traore
من 01/01/2026 إلى 31/12/2026
المبلغ: 120 000 FCFA
"""

TODAY = date(2026, 6, 1)


class ReadCertificateTests(unittest.TestCase):
    def test_french_insurance(self):
        r = read_certificate_lines(lines(INSURANCE_FR), expected_vin="JTDBR32E720123456", today=TODAY)
        self.assertEqual(r.detected_type, "INSURANCE_CERTIFICATE")
        s = r.suggestion
        self.assertEqual(s["type"], "INSURANCE")
        self.assertEqual(s["number"], "POL-2026-004512")
        self.assertEqual(s["issuer"], "Sahel Assurances SA")
        self.assertEqual((s["validFrom"], s["validUntil"]), ("2026-01-01", "2026-12-31"))
        self.assertEqual(s["amountXof"], 85000)
        self.assertEqual(r.fields["vin"].value, "JTDBR32E720123456")
        self.assertEqual(r.fields["plate"].value, "ML-2026-000001")
        self.assertEqual(r.fields["holder"].value, "Amadou Traoré")
        self.assertEqual(r.warnings, [])

    def test_english_inspection_uses_next_inspection_as_end(self):
        r = read_certificate_lines(lines(INSPECTION_EN), today=TODAY)
        self.assertEqual(r.detected_type, "TECHNICAL_INSPECTION_CERTIFICATE")
        s = r.suggestion
        self.assertEqual(s["type"], "TECHNICAL_INSPECTION")
        self.assertEqual(s["number"], "2026-TI-77412")
        self.assertEqual(s["issuer"], "Bamako Auto Control")
        self.assertEqual(s["issuedOn"], "2026-03-15")
        self.assertEqual(s["validUntil"], "2027-03-14")

    def test_tax_receipt_gets_calendar_year_with_a_warning(self):
        r = read_certificate_lines(lines(TAX_FR), today=TODAY)
        s = r.suggestion
        self.assertEqual(s["type"], "ANNUAL_TAX")
        self.assertEqual((s["validFrom"], s["validUntil"]), ("2026-01-01", "2026-12-31"))
        self.assertEqual(s["amountXof"], 25000)
        self.assertEqual(s["number"], "Q-2026-558120")
        self.assertEqual(s["issuedOn"], "2026-01-20")
        self.assertTrue(any("à confirmer" in w for w in r.warnings))   # l'année est une déduction, pas une date lue

    def test_arabic_insurance(self):
        r = read_certificate_lines(lines(INSURANCE_AR), today=TODAY)
        self.assertEqual(r.detected_type, "INSURANCE_CERTIFICATE")
        s = r.suggestion
        self.assertEqual(s["number"], "POL-2026-009981")
        self.assertEqual((s["validFrom"], s["validUntil"]), ("2026-01-01", "2026-12-31"))
        self.assertEqual(s["amountXof"], 120000)

    def test_vin_of_another_vehicle_is_flagged(self):
        r = read_certificate_lines(lines(INSURANCE_FR), expected_vin="WVWZZZ1JZ3W386752", today=TODAY)
        self.assertTrue(any("VIN" in w for w in r.warnings))

    def test_expired_document_is_flagged(self):
        r = read_certificate_lines(lines(INSURANCE_FR), today=date(2027, 2, 1))
        self.assertTrue(any("expiré" in w for w in r.warnings))

    def test_wrong_expected_type_is_flagged(self):
        r = read_certificate_lines(lines(INSURANCE_FR), expected_type="TECHNICAL_INSPECTION", today=TODAY)
        self.assertTrue(any("ressemble" in w for w in r.warnings))

    def test_end_before_start_is_dropped(self):
        text = "ATTESTATION D'ASSURANCE\nPolice n° POL-1\nPériode : du 31/12/2026 au 01/01/2026"
        r = read_certificate_lines(lines(text), today=TODAY)
        self.assertIsNone(r.suggestion["validUntil"])
        self.assertTrue(any("précède" in w for w in r.warnings))

    def test_textual_date_and_missing_end_date(self):
        text = "CERTIFICAT DE VISITE TECHNIQUE\nValable jusqu'au 31 décembre 2026"
        r = read_certificate_lines(lines(text), today=TODAY)
        self.assertEqual(r.suggestion["validUntil"], "2026-12-31")
        text2 = "CERTIFICAT DE VISITE TECHNIQUE\nCentre de contrôle : Kati Auto"
        r2 = read_certificate_lines(lines(text2), today=TODAY)
        self.assertIsNone(r2.suggestion["validUntil"])
        self.assertTrue(any("non trouvée" in w for w in r2.warnings))

    def test_unrelated_document_and_empty_document(self):
        invoice = "FACTURE No 2026-123\nAcheteur: Amadou Traoré\nMontant: 4 500 000 FCFA"
        r = read_certificate_lines(lines(invoice), today=TODAY)
        self.assertIsNone(r.suggestion["type"])
        self.assertTrue(any("pas été reconnu" in w for w in r.warnings))
        empty = read_certificate_lines([], today=TODAY)
        self.assertFalse(empty.readable)

    def test_helpers(self):
        self.assertEqual(parse_date("5 mars 2026"), date(2026, 3, 5))
        self.assertEqual(parse_date("31-12-2026"), date(2026, 12, 31))
        self.assertIsNone(parse_date("31/02/2026"))
        self.assertEqual(_amount_xof("85.000,00"), 85000)
        self.assertEqual(_amount_xof("85 000"), 85000)
        self.assertIsNone(_amount_xof("12"))


if __name__ == "__main__":
    unittest.main()
