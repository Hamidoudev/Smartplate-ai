import logging
import time

from . import config
from .classify import classify
from .extract import extract_fields
from .models import AnalysisResult, DocumentAnalysis, Metadata
from .reader import read_document
from .textutil import detect_language
from .validate import run_checks

log = logging.getLogger("smartplate.pipeline")


def analyze_document(doc_id: str, declared_type: str, content: bytes) -> tuple[DocumentAnalysis, str]:
    try:
        tr = read_document(content)
    except Exception as exc:  # un document défectueux ne doit pas faire échouer tout le dossier
        log.exception("Lecture impossible du document %s", doc_id)
        tr_note = f"Erreur de lecture : {type(exc).__name__}"
        analysis = DocumentAnalysis(doc_id, declared_type, "UNKNOWN", 0.0, "unknown", 0, 0.0, False, "none", [], tr_note)
        return analysis, ""

    text = tr.text
    detected, score = classify(text)
    avg = tr.avg_confidence
    readable = len(text.strip()) >= config.MIN_TEXT_CHARS and avg >= config.MIN_CONFIDENCE
    analysis = DocumentAnalysis(
        document_id=doc_id,
        declared_type=declared_type,
        detected_type=detected,
        type_score=round(score, 2),
        language=detect_language(text),
        text_length=len(text.strip()),
        avg_confidence=round(avg, 3),
        readable=readable,
        source=tr.source,
        fields=extract_fields(tr.lines),
        note=tr.note,
    )
    return analysis, text


def analyze(meta: Metadata, contents: dict[str, bytes]) -> AnalysisResult:
    started = time.perf_counter()
    analyses: list[DocumentAnalysis] = []
    texts: dict[str, str] = {}

    for doc in meta.documents:
        analysis, text = analyze_document(doc.id, doc.type, contents.get(doc.id, b""))
        analyses.append(analysis)
        texts[doc.id] = text

    checks, result = run_checks(meta, analyses, texts)
    return AnalysisResult(
        result=result,
        engine_version=config.ENGINE_VERSION,
        processing_ms=int((time.perf_counter() - started) * 1000),
        documents=analyses,
        checks=checks,
    )
