import io
import shutil
import unittest

from app import config
from app.classify import classify
from app.extract import extract_fields, find_vins
from app.models import DocumentInput, Line, Metadata
from app.pipeline import analyze
from app.serialization import parse_metadata, result_to_json
from app.textutil import detect_language
from app.validate import name_match_score

HAS_TESSERACT = shutil.which("tesseract") is not None

VIN = "JTDBR32E720123456"

ID_TEXT = """REPUBLIQUE DU MALI
CARTE NATIONALE D'IDENTITE
Nom et prenoms: TRAORE Amadou
Date de naissance: 04/05/1988
Lieu de naissance: Bamako
NINA: ML9876543210"""

INVOICE_TEXT = f"""FACTURE No 2026-014
Acheteur: Amadou Traore
Vehicule: Toyota Corolla
VIN: {VIN}
Montant: 4 500 000 FCFA
Date: 12/03/2026"""

TECH_TEXT = f"""FICHE TECHNIQUE DU VEHICULE
Marque: Toyota
Modele: Corolla
Annee de fabrication: 2022
Numero de chassis (VIN): {VIN}
Puissance: 97 kW
Cylindree: 1798 cm3"""


def lines(text: str, conf: float = 0.95):
    return [Line(t, conf) for t in text.splitlines() if t.strip()]


def pdf_bytes(text: str) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    y = 800
    for row in text.splitlines():
        c.drawString(50, y, row)
        y -= 20
    c.save()
    return buf.getvalue()


def png_bytes(text: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    font = ImageFont.load_default(size=34)
    img = Image.new("RGB", (1500, 80 + 60 * len(text.splitlines())), "white")
    draw = ImageDraw.Draw(img)
    y = 30
    for row in text.splitlines():
        draw.text((40, y), row, fill="black", font=font)
        y += 60
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def meta(docs, vin=VIN, year=2022, reg_type="FIRST_REGISTRATION", owner="Amadou Traore"):
    return Metadata("r1", reg_type, vin, "Toyota", "Corolla", year, None, owner, docs)


class TextTests(unittest.TestCase):
    def test_language(self):
        self.assertEqual(detect_language("Facture de vente du véhicule, le propriétaire est Amadou"), "fr")
        self.assertEqual(detect_language("Invoice of the vehicle, the owner is Amadou"), "en")
        self.assertEqual(detect_language("فاتورة بيع سيارة المالك أحمد"), "ar")

    def test_classify(self):
        self.assertEqual(classify(ID_TEXT)[0], "ID_DOCUMENT")
        self.assertEqual(classify(INVOICE_TEXT)[0], "PROOF_OF_OWNERSHIP")
        self.assertEqual(classify(TECH_TEXT)[0], "TECHNICAL_DOCUMENT")
        self.assertEqual(classify("Declaration en douane - Bureau des douanes de Bamako")[0], "CUSTOMS_DOCUMENT")
        self.assertEqual(classify("فاتورة بيع")[0], "PROOF_OF_OWNERSHIP")
        self.assertEqual(classify("rien de reconnaissable ici")[0], "UNKNOWN")

    def test_vin_ocr_confusions(self):
        # un O lu à la place d'un 0 doit être corrigé
        vins = find_vins(lines("VIN: JTDBR32E72O123456"))
        self.assertEqual([v for v, _ in vins], [VIN])

    def test_extract_fields(self):
        by_name = {}
        for f in extract_fields(lines(TECH_TEXT)):
            by_name.setdefault(f.name, f.value)
        self.assertEqual(by_name["vin"], VIN)
        self.assertEqual(by_name["brand"], "Toyota")
        self.assertEqual(by_name["model"], "Corolla")
        self.assertEqual(by_name["manufacture_year"], "2022")

    def test_extract_invoice_and_id(self):
        inv = {f.name: f.value for f in extract_fields(lines(INVOICE_TEXT))}
        self.assertIn("4 500 000", inv["amount"])
        self.assertEqual(inv["date"], "12/03/2026")
        ident = {f.name: f.value for f in extract_fields(lines(ID_TEXT))}
        self.assertEqual(ident["id_number"], "ML9876543210")

    def test_name_match(self):
        self.assertEqual(name_match_score("Amadou Traoré", "Acheteur: Amadou TRAORE"), 1.0)
        self.assertLess(name_match_score("Amadou Traoré", "Acheteur: Fatoumata Diallo"), 0.5)

    def test_parse_metadata(self):
        m = parse_metadata('{"registrationId":"r","vin":"X","ownerName":"A B","manufactureYear":2020,'
                           '"documents":[{"id":"d1","type":"ID_DOCUMENT","filename":"a.pdf"}]}')
        self.assertEqual(m.documents[0].type, "ID_DOCUMENT")
        self.assertEqual(m.manufacture_year, 2020)


class VinRulesTests(unittest.TestCase):
    def test_confusable_characters_match(self):
        from app.validate import compare_vin
        self.assertEqual(compare_vin("A4HJK50XRYWSTV8UW", "A4HJKS0XRYWSTV8UW"), "match")   # 5 lu S

    def test_near_and_mismatch(self):
        from app.validate import compare_vin
        self.assertEqual(compare_vin(VIN, VIN[:-1] + "X"), "near")
        self.assertEqual(compare_vin(VIN, "WVWZZZ1JZ3W386752"), "mismatch")
        self.assertEqual(compare_vin("X82XMN6RZZ31PK5J4", "X82XMN6RZZ31PK5)4"), "near")      # ')' lu à la place de J

    def test_label_candidates_keep_invalid_characters(self):
        from app.validate import vin_candidates
        self.assertEqual(vin_candidates("VIN: X82XMN6RZZ31PK5)4"), ["X82XMN6RZZ31PK5)4"])
        self.assertEqual(vin_candidates("Chassis number (VIN): " + VIN), [VIN])

    def test_accented_words_are_not_a_vin(self):
        # « HICULETOYOTAHILUX » (17 lettres après « VÉ ») ne doit pas devenir un VIN grâce aux corrections O->0 et I->1
        self.assertEqual(find_vins(lines("Véhicule: Toyota Hilux")), [])

    def test_vin_with_few_digits_is_kept(self):
        self.assertEqual([v for v, _ in find_vins(lines("VIN: ADGZTYBL9NF44NLSR"))], ["ADGZTYBL9NF44NLSR"])

    def test_words_glued_together_are_not_a_vin(self):
        # « DATE DE NAISSANCE 13/05/1988 » recollé donne 17 caractères alphanumériques sans être un VIN
        self.assertEqual(find_vins(lines("DATE DE NAISSANCE 13/05/1988")), [])


class PipelineTests(unittest.TestCase):
    def docs3(self):
        return [DocumentInput("d1", "ID_DOCUMENT", "id.pdf"),
                DocumentInput("d2", "PROOF_OF_OWNERSHIP", "facture.pdf"),
                DocumentInput("d3", "TECHNICAL_DOCUMENT", "fiche.pdf")]

    def test_complete_with_text_pdfs(self):
        contents = {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT), "d3": pdf_bytes(TECH_TEXT)}
        res = analyze(meta(self.docs3()), contents)
        self.assertEqual(res.result, "COMPLETE", [(c.code, c.status, c.message) for c in res.checks])

    def test_missing_document_is_incomplete(self):
        docs = self.docs3()[:2]
        res = analyze(meta(docs), {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT)})
        self.assertEqual(res.result, "INCOMPLETE")
        self.assertTrue(any(c.code == "REQUIRED_DOCUMENTS" and c.status == "FAIL" for c in res.checks))

    def test_no_document_is_incomplete(self):
        self.assertEqual(analyze(meta([]), {}).result, "INCOMPLETE")

    def test_invalid_declared_vin_is_incomplete(self):
        contents = {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT), "d3": pdf_bytes(TECH_TEXT)}
        self.assertEqual(analyze(meta(self.docs3(), vin="ABC123"), contents).result, "INCOMPLETE")

    def test_vin_mismatch_needs_review(self):
        other = TECH_TEXT.replace(VIN, "WVWZZZ1JZ3W386752")
        contents = {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT.replace(VIN, "WVWZZZ1JZ3W386752")),
                    "d3": pdf_bytes(other)}
        res = analyze(meta(self.docs3()), contents)
        self.assertEqual(res.result, "REVIEW_REQUIRED")
        self.assertTrue(any(c.code == "VIN_MATCH" and c.status == "FAIL" for c in res.checks))

    def test_contradictory_vin_between_documents_needs_review(self):
        # le VIN déclaré figure sur la douane mais la facture et la fiche technique en portent un autre
        other = "WVWZZZ1JZ3W386752"
        docs = self.docs3() + [DocumentInput("d4", "CUSTOMS_DOCUMENT", "douane.pdf")]
        customs = f"DECLARATION EN DOUANE\nBureau des douanes de Bamako\nVIN: {VIN}\nDate: 12/03/2026"
        contents = {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT.replace(VIN, other)),
                    "d3": pdf_bytes(TECH_TEXT.replace(VIN, other)), "d4": pdf_bytes(customs)}
        res = analyze(meta(docs), contents)
        self.assertEqual(res.result, "REVIEW_REQUIRED")
        self.assertTrue(any(c.code == "VIN_MATCH" and c.status == "FAIL" for c in res.checks))

    def test_other_owner_name_needs_review(self):
        contents = {"d1": pdf_bytes(ID_TEXT), "d2": pdf_bytes(INVOICE_TEXT), "d3": pdf_bytes(TECH_TEXT)}
        res = analyze(meta(self.docs3(), owner="Fatoumata Diallo"), contents)
        self.assertEqual(res.result, "REVIEW_REQUIRED")

    def test_unreadable_document_needs_review(self):
        contents = {"d1": b"not a real file", "d2": pdf_bytes(INVOICE_TEXT), "d3": pdf_bytes(TECH_TEXT)}
        res = analyze(meta(self.docs3()), contents)
        self.assertEqual(res.result, "REVIEW_REQUIRED")

    def test_json_is_camel_case(self):
        res = analyze(meta([]), {})
        data = result_to_json(res)
        self.assertIn("engineVersion", data)
        self.assertIn("processingMs", data)

    @unittest.skipUnless(HAS_TESSERACT, "Tesseract non installé")
    def test_ocr_on_image(self):
        contents = {"d1": png_bytes(ID_TEXT), "d2": png_bytes(INVOICE_TEXT), "d3": png_bytes(TECH_TEXT)}
        res = analyze(meta(self.docs3()), contents)
        by_id = {d.document_id: d for d in res.documents}
        self.assertEqual(by_id["d2"].source, "ocr")
        self.assertEqual(by_id["d2"].detected_type, "PROOF_OF_OWNERSHIP")
        self.assertEqual(by_id["d3"].detected_type, "TECHNICAL_DOCUMENT")
        vins = [f.value for d in res.documents for f in d.fields if f.name == "vin"]
        self.assertIn(VIN, vins)
        print("\nOCR image ->", res.result, [(d.document_id, round(d.avg_confidence, 2)) for d in res.documents])


if __name__ == "__main__":
    unittest.main()
