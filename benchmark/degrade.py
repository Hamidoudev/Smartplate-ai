"""Dégradations d'image qui imitent des scans de qualité moyenne (bruit, flou, inclinaison)."""
import cv2
import numpy as np

QUALITIES = ["clean", "noise", "blur", "skew", "destroyed"]


def _add_noise(gray: np.ndarray, rng: np.random.Generator, sigma: float, salt_pepper: float) -> np.ndarray:
    noisy = gray.astype(np.float32) + rng.normal(0, sigma, gray.shape)
    mask = rng.random(gray.shape)
    noisy[mask < salt_pepper / 2] = 0
    noisy[mask > 1 - salt_pepper / 2] = 255
    return np.clip(noisy, 0, 255).astype(np.uint8)


def degrade(gray: np.ndarray, quality: str, rng: np.random.Generator) -> np.ndarray:
    """Retourne une image en niveaux de gris dégradée selon la qualité demandée."""
    if quality == "clean":
        return gray
    if quality == "noise":
        out = _add_noise(gray, rng, sigma=22, salt_pepper=0.004)
        ok, buf = cv2.imencode(".jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 55])   # compression de type photocopie
        return cv2.imdecode(buf, cv2.IMREAD_GRAYSCALE) if ok else out
    if quality == "blur":
        return cv2.GaussianBlur(gray, (0, 0), 2.0)
    if quality == "skew":
        angle = float(rng.uniform(2.0, 4.0) * rng.choice([-1, 1]))
        h, w = gray.shape
        matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
        return cv2.warpAffine(gray, matrix, (w, h), borderValue=255)
    if quality == "destroyed":   # illisible volontairement
        return _add_noise(cv2.GaussianBlur(gray, (0, 0), 9.0), rng, sigma=45, salt_pepper=0.02)
    raise ValueError(f"qualité inconnue : {quality}")
