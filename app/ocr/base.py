from typing import Protocol

import numpy as np

from ..models import Line


class OcrEngine(Protocol):
    name: str

    def read(self, image: np.ndarray) -> list[Line]:
        """Lit une image (niveaux de gris ou BGR) et retourne les lignes de texte avec leur confiance (0..1)."""
        ...
