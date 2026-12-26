# smartplate-ai

Service d'**OCR et de prévalidation** des dossiers de Mali SmartPlate (FastAPI, Python 3.12).
Le backend `smartplate` lui envoie les données du dossier et ses documents ; il répond avec la langue, le type,
les champs extraits (avec confiance), les contrôles de complétude et de cohérence, et un résultat
`COMPLETE`, `INCOMPLETE` ou `REVIEW_REQUIRED`. L'IA trie : elle ne rejette et n'approuve jamais.

## Lancer en local

Prérequis : Python 3.12 et **Tesseract OCR** avec les langues `fra`, `eng`, `ara`.

- **Windows** : installer Tesseract (installeur UB Mannheim), cocher les langues French, Arabic, English, puis soit
  ajouter son dossier au `PATH`, soit définir `TESSERACT_CMD=C:\Program Files\Tesseract-OCR\tesseract.exe`.
- Linux : `apt install tesseract-ocr tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr-ara`.

```bash
python -m venv .venv
.venv\Scripts\activate                      # Windows  (Linux/macOS : source .venv/bin/activate)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Documentation interactive : http://localhost:8000/docs · santé : http://localhost:8000/health

## Tests

```bash
python -m unittest discover -s tests -v
```

Jeu de documents synthétiques (PDF numériques, images OCR). Les tests d'OCR sont ignorés si Tesseract est absent.

## Configuration (variables d'environnement)

`OCR_ENGINE` (`tesseract` par défaut, ou `paddle`), `OCR_LANGS` (`fra+eng+ara`), `TESSERACT_CMD`,
`MIN_CONFIDENCE` (0.60), `MIN_TEXT_CHARS` (25), `MAX_PDF_PAGES` (5).
Les pièces obligatoires par démarche sont dans `app/config.py` : **hypothèse à confirmer** avec les procédures maliennes.

## Organisation

```
app/
├── main.py          API (POST /api/v1/analyze)
├── pipeline.py      orchestration : lecture, classification, extraction, contrôles
├── reader.py        PDF (couche texte, sinon OCR) et images
├── preprocess.py    prétraitement OpenCV
├── ocr/             moteurs : tesseract (défaut), paddle (optionnel, non testé)
├── classify.py      type de document (mots-clés FR/EN/AR)
├── extract.py       VIN, marque, modèle, année, numéros, dates, nom…
├── validate.py      contrôles et décision de prévalidation
└── config.py
```

PaddleOCR (optionnel) : `pip install paddlepaddle paddleocr` puis `OCR_ENGINE=paddle`.


## Lecture des pièces administratives (assurance, visite technique, vignette…)

`POST /api/v1/read-certificate` (multipart : `file`, et facultativement `expected_vin`, `expected_type`) lit une pièce et **propose** les champs d'un document de véhicule :
type (`INSURANCE`, `TECHNICAL_INSPECTION`, `ANNUAL_TAX`, `TRANSPORT_LICENSE`, `CUSTOMS_CLEARANCE`), numéro, émetteur, dates (plage « du … au … », libellés « date d'effet »,
« échéance », « prochaine visite »…, ou année de vignette), montant en FCFA, VIN, plaque, titulaire. Réponse : `suggestion`, `fields` avec confiance, `warnings` (VIN d'un autre
véhicule, document expiré, date de fin introuvable, pièce peu lisible). Code : `app/certificates.py` ; tests : `tests/test_certificates.py` ; pièces d'exemple :
`python -m benchmark.make_certificate_samples`. C'est une **aide à la saisie** : un agent vérifie toujours avant d'enregistrer.
