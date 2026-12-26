"""Lecture d'un document : couche texte des PDF numériques, sinon OCR sur les images / PDF scannés."""
import io

from . import config
from .models import Line, TextResult
from .ocr.registry import get_engine
from .preprocess import decode_image, preprocess


def _kind(content: bytes) -> str:
    if content.startswith(b"%PDF"):
        return "pdf"
    if content.startswith(b"\x89PNG") or content.startswith(b"\xff\xd8\xff"):
        return "image"
    return "unknown"


def _ocr_image(image) -> list[Line]:
    return get_engine().read(preprocess(image))


def _pdf_text_layer(content: bytes) -> list[Line]:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    lines: list[Line] = []
    for page in reader.pages[: config.MAX_PDF_PAGES]:
        for raw in (page.extract_text() or "").splitlines():
            if raw.strip():
                lines.append(Line(raw.strip(), 1.0))  # texte numérique : pas d'incertitude de reconnaissance
    return lines


def _pdf_render_and_ocr(content: bytes) -> tuple[list[Line], str | None]:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return [], "PDF scanné : PyMuPDF est requis pour l'OCR des PDF"
    import numpy as np

    lines: list[Line] = []
    with fitz.open(stream=content, filetype="pdf") as doc:
        for page in list(doc)[: config.MAX_PDF_PAGES]:
            pix = page.get_pixmap(dpi=200, colorspace=fitz.csRGB)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
            lines.extend(_ocr_image(arr[:, :, ::-1].copy()))  # RGB -> BGR
    return lines, None


def read_document(content: bytes) -> TextResult:
    kind = _kind(content)

    if kind == "pdf":
        lines = _pdf_text_layer(content)
        if sum(len(line.text) for line in lines) >= config.MIN_TEXT_CHARS:
            return TextResult(lines, "pdf-text")
        lines, note = _pdf_render_and_ocr(content)
        return TextResult(lines, "ocr" if lines else "none", note)

    if kind == "image":
        image = decode_image(content)
        if image is None:
            return TextResult([], "none", "Image illisible ou corrompue")
        return TextResult(_ocr_image(image), "ocr")

    return TextResult([], "none", "Format non pris en charge (PDF, PNG ou JPEG attendus)")
