"""Prétraitement d'image avant OCR (OpenCV) : niveaux de gris, agrandissement, réduction du bruit."""
import cv2
import numpy as np


def decode_image(content: bytes) -> np.ndarray | None:
    return cv2.imdecode(np.frombuffer(content, np.uint8), cv2.IMREAD_COLOR)


def preprocess(image: np.ndarray, target: int = 1800) -> np.ndarray:
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    longest = max(gray.shape[:2])
    if longest < target:  # les petits scans donnent de mauvais résultats : on agrandit
        scale = target / longest
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    return cv2.medianBlur(gray, 3)
