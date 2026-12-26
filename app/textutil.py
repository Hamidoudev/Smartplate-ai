"""Normalisation de texte (accents, casse) qui conserve la longueur de la chaîne."""
import re
import unicodedata

ARABIC_RANGE = re.compile(r"[\u0600-\u06FF\u0750-\u077F]")
LATIN_LETTER = re.compile(r"[A-Za-z\u00C0-\u024F]")


def normalize(text: str) -> str:
    """Minuscules sans accents ni diacritiques, caractère par caractère (longueur identique)."""
    out = []
    for ch in text:
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        out.append(base[0].lower() if base else ch)
    return "".join(out)


FR_WORDS = {"le", "la", "les", "de", "du", "des", "et", "est", "numero", "nom", "prenom", "date", "proprietaire",
            "vehicule", "facture", "acheteur", "vendeur", "montant", "carte", "naissance", "marque", "annee"}
EN_WORDS = {"the", "of", "and", "is", "name", "number", "date", "owner", "vehicle", "invoice", "buyer", "seller",
            "amount", "card", "birth", "make", "year", "certificate"}


def detect_language(text: str) -> str:
    arabic = len(ARABIC_RANGE.findall(text))
    latin = len(LATIN_LETTER.findall(text))
    if arabic + latin == 0:
        return "unknown"
    if arabic / (arabic + latin) > 0.3:
        return "ar"
    words = set(re.findall(r"[a-z]+", normalize(text)))
    fr, en = len(words & FR_WORDS), len(words & EN_WORDS)
    return "en" if en > fr else "fr"
