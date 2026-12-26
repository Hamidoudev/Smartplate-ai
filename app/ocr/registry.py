import logging

from .. import config
from .base import OcrEngine

log = logging.getLogger("smartplate.ocr")
_engine: OcrEngine | None = None


def get_engine() -> OcrEngine:
    """Crée le moteur au premier usage (le chargement des modèles peut être long)."""
    global _engine
    if _engine is not None:
        return _engine

    if config.OCR_ENGINE == "paddle":
        from .paddle_engine import PaddleEngine

        _engine = PaddleEngine()
    else:
        from .tesseract_engine import TesseractEngine

        engine = TesseractEngine(config.OCR_LANGS)
        if engine.missing:
            log.warning("Langues Tesseract absentes (ignorées) : %s ; langues utilisées : %s", engine.missing, engine.langs)
        _engine = engine
    log.info("Moteur OCR : %s", _engine.name)
    return _engine
