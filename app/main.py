"""Service IA de Mali SmartPlate : OCR, classification, extraction et prévalidation des dossiers."""
import logging

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from . import config
from .certificates import read_certificate, reading_to_json
from .pipeline import analyze
from .serialization import parse_metadata, result_to_json

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="Mali SmartPlate AI service", version="0.2.0")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "engine": config.OCR_ENGINE, "version": config.ENGINE_VERSION}


@app.post("/api/v1/analyze")
async def analyze_registration(metadata: str = Form(...), files: list[UploadFile] = File(default=[])) -> dict:
    """Analyse les documents d'un dossier. `files` suit l'ordre de `metadata.documents`."""
    try:
        meta = parse_metadata(metadata)
    except (ValueError, KeyError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Métadonnées invalides : {exc}") from exc

    if len(files) != len(meta.documents):
        raise HTTPException(status_code=400, detail="Le nombre de fichiers ne correspond pas aux métadonnées")

    contents = {}
    for doc, upload in zip(meta.documents, files):
        contents[doc.id] = await upload.read()

    result = await run_in_threadpool(analyze, meta, contents)
    return result_to_json(result)


@app.post("/api/v1/read-certificate")
async def read_certificate_endpoint(file: UploadFile = File(...), expected_vin: str | None = Form(default=None),
                                    expected_type: str | None = Form(default=None)) -> dict:
    """Lit une pièce administrative de véhicule (assurance, visite technique, vignette…) et PROPOSE les champs à enregistrer."""
    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Fichier vide")
    try:
        reading = await run_in_threadpool(read_certificate, content, expected_vin, expected_type)
    except Exception as exc:  # noqa: BLE001 : on renvoie une erreur lisible plutôt qu'une trace
        logging.getLogger(__name__).exception("Lecture de pièce impossible")
        raise HTTPException(status_code=422, detail=f"Lecture impossible : {type(exc).__name__}") from exc
    return reading_to_json(reading)
