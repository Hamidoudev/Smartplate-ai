"""Adaptateur PaddleOCR (optionnel, NON testé dans cet environnement).

Installation : pip install paddlepaddle paddleocr  (voir README). Gère les deux API connues :
PaddleOCR 3.x (`predict`) et 2.x (`ocr`). Une passe par script : latin (fr) puis arabe (ar).
"""
import numpy as np

from ..models import Line


class PaddleEngine:
    name = "paddle"

    def __init__(self, langs: tuple[str, ...] = ("fr", "ar")) -> None:
        from paddleocr import PaddleOCR  # import tardif : dépendance optionnelle

        self._engines = {}
        for lang in langs:
            try:
                self._engines[lang] = PaddleOCR(lang=lang)
            except TypeError:
                self._engines[lang] = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)

    def read(self, image: np.ndarray) -> list[Line]:
        best: list[Line] = []
        for engine in self._engines.values():
            lines = self._read_one(engine, image)
            if sum(len(line.text) for line in lines) > sum(len(line.text) for line in best):
                best = lines
        return best

    @staticmethod
    def _read_one(engine, image: np.ndarray) -> list[Line]:
        lines: list[Line] = []
        if hasattr(engine, "predict"):  # PaddleOCR 3.x
            for res in engine.predict(image):
                data = res if isinstance(res, dict) else getattr(res, "json", {}).get("res", {})
                for text, score in zip(data.get("rec_texts", []), data.get("rec_scores", [])):
                    if str(text).strip():
                        lines.append(Line(str(text).strip(), float(score)))
            return lines
        result = engine.ocr(image, cls=True)  # PaddleOCR 2.x
        for page in result or []:
            for item in page or []:
                text, score = item[1]
                if str(text).strip():
                    lines.append(Line(str(text).strip(), float(score)))
        return lines
