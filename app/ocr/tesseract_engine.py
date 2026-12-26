import os

import numpy as np

from ..models import Line


class TesseractEngine:
    name = "tesseract"

    def __init__(self, requested_langs: str = "fra+eng+ara") -> None:
        import pytesseract

        cmd = os.getenv("TESSERACT_CMD")  # ex. C:\\Program Files\\Tesseract-OCR\\tesseract.exe
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd
        self._pt = pytesseract
        installed = set(pytesseract.get_languages(config=""))
        wanted = [lang for lang in requested_langs.split("+") if lang in installed]
        self.langs = "+".join(wanted) if wanted else "eng"
        self.missing = [lang for lang in requested_langs.split("+") if lang not in installed]

    def read(self, image: np.ndarray) -> list[Line]:
        pt = self._pt
        data = pt.image_to_data(image, lang=self.langs, config="--psm 6", output_type=pt.Output.DICT)

        grouped: dict[tuple[int, int, int], list[tuple[str, float]]] = {}
        order: list[tuple[int, int, int]] = []
        for i, raw in enumerate(data["text"]):
            word = raw.strip()
            conf = float(data["conf"][i])
            if not word or conf < 0:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            if key not in grouped:
                grouped[key] = []
                order.append(key)
            grouped[key].append((word, conf / 100.0))

        lines = []
        for key in order:
            words = grouped[key]
            text = " ".join(w for w, _ in words)
            conf = sum(c for _, c in words) / len(words)
            lines.append(Line(text, conf))
        return lines
