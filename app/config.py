import os

ENGINE_VERSION = "ocr-0.2"

# Moteur OCR : "tesseract" (par défaut, installé dans l'image) ou "paddle" (optionnel, voir README)
OCR_ENGINE = os.getenv("OCR_ENGINE", "tesseract").lower()
# Langues demandées à Tesseract : français, anglais, arabe (celles qui ne sont pas installées sont ignorées)
OCR_LANGS = os.getenv("OCR_LANGS", "fra+eng+ara")

# Seuils de qualité : en dessous, le document est jugé "illisible" et le dossier part en examen humain
MIN_CONFIDENCE = float(os.getenv("MIN_CONFIDENCE", "0.60"))
MIN_TEXT_CHARS = int(os.getenv("MIN_TEXT_CHARS", "25"))
MAX_PDF_PAGES = int(os.getenv("MAX_PDF_PAGES", "5"))

# Pièces obligatoires par type de démarche.
# À CONFIRMER avec les procédures administratives maliennes : cette liste est une hypothèse de travail.
REQUIRED_DOCUMENTS: dict[str, list[str]] = {
    "FIRST_REGISTRATION": ["ID_DOCUMENT", "PROOF_OF_OWNERSHIP", "TECHNICAL_DOCUMENT"],
    "OWNERSHIP_TRANSFER": ["ID_DOCUMENT", "PROOF_OF_OWNERSHIP"],
    "RE_REGISTRATION": ["ID_DOCUMENT", "PROOF_OF_OWNERSHIP"],
    "DUPLICATE": ["ID_DOCUMENT"],
    "RENEWAL": ["ID_DOCUMENT"],
}
