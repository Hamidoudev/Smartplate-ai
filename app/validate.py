"""Contrôles de complétude et de cohérence, puis décision de prévalidation.

Principe : dans le doute, on envoie le dossier à un humain (REVIEW_REQUIRED). L'IA ne rejette jamais
et n'approuve jamais : elle trie.
"""
import re
from datetime import date
from difflib import SequenceMatcher

from . import config
from .extract import VIN_VALID
from .models import Check, DocumentAnalysis, Metadata
from .textutil import normalize

PASS, WARN, FAIL = "PASS", "WARN", "FAIL"
NAME_DOC_TYPES = {"ID_DOCUMENT", "PROOF_OF_OWNERSHIP"}


def name_match_score(owner_name: str, text: str) -> float:
    """Part des mots du nom du propriétaire retrouvés (approximativement) dans le texte du document."""
    tokens = [t for t in re.findall(r"\w+", normalize(owner_name)) if len(t) >= 2]
    if not tokens:
        return 0.0
    words = set(re.findall(r"\w+", normalize(text)))
    found = 0
    for token in tokens:
        if token in words or any(SequenceMatcher(None, token, w).ratio() >= 0.85 for w in words if abs(len(w) - len(token)) <= 2):
            found += 1
    return found / len(tokens)


def _hamming(a: str, b: str) -> int:
    return sum(x != y for x, y in zip(a, b)) if len(a) == len(b) else 99


# Caractères que l'OCR confond couramment : on les traite comme identiques pour comparer deux VIN
CONFUSABLE = {"O": "0", "Q": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2", "G": "6"}


def _canon(vin: str) -> str:
    return "".join(CONFUSABLE.get(c, c) if c.isalnum() else "?" for c in vin.upper())


def compare_vin(declared: str, seen: str) -> str:
    """'match' (identique, à une confusion de lecture près), 'near' (1 ou 2 caractères d'écart) ou 'mismatch'."""
    a, b = _canon(declared), _canon(seen)
    if a == b:
        return "match"
    return "near" if _hamming(a, b) <= 2 else "mismatch"


def vin_candidates(text: str) -> list[str]:
    """Chaînes de 17 caractères lues juste après un libellé « VIN », même si l'OCR y a mis un caractère invalide."""
    out = []
    for line in text.splitlines():
        norm = normalize(line)
        found = list(re.finditer(r"(?<!\w)vin(?!\w)\)?\s*[:\-]?\s*", norm))
        if not found:
            continue
        compact = re.sub(r"\s+", "", line[found[-1].end():])
        if len(compact) == 17:
            out.append(compact.upper())
    return out


def run_checks(meta: Metadata, docs: list[DocumentAnalysis], texts: dict[str, str]) -> tuple[list[Check], str]:
    checks: list[Check] = []

    # 1. Pièces obligatoires
    required = config.REQUIRED_DOCUMENTS.get(meta.registration_type, ["ID_DOCUMENT"])
    provided = {d.declared_type for d in docs}
    missing = [r for r in required if r not in provided]
    if missing:
        checks.append(Check("REQUIRED_DOCUMENTS", FAIL, "Pièces manquantes : " + ", ".join(missing)))
    else:
        checks.append(Check("REQUIRED_DOCUMENTS", PASS, "Toutes les pièces obligatoires sont déposées"))

    # 2. Format du VIN déclaré
    if VIN_VALID.match(meta.vin.strip().upper()):
        checks.append(Check("VIN_FORMAT", PASS, "Le VIN déclaré a un format valide"))
    else:
        checks.append(Check("VIN_FORMAT", FAIL, "Le VIN déclaré n'a pas 17 caractères valides (I, O et Q sont interdits)"))

    # 3. Année plausible
    year = meta.manufacture_year
    if year is not None and (year < 1950 or year > date.today().year + 1):
        checks.append(Check("YEAR_PLAUSIBLE", WARN, f"Année de fabrication déclarée peu plausible : {year}"))

    # 4. Par document : lisibilité et type
    for d in docs:
        if d.readable:
            checks.append(Check("DOCUMENT_READABLE", PASS, f"{d.declared_type} lisible (confiance {d.avg_confidence:.0%})", d.document_id))
        else:
            why = d.note or "texte insuffisant ou confiance trop faible"
            checks.append(Check("DOCUMENT_READABLE", WARN, f"Document difficile à lire : {why}", d.document_id))

        if d.declared_type == "OTHER":
            continue
        if d.detected_type == d.declared_type:
            checks.append(Check("DOCUMENT_TYPE_MATCH", PASS, f"Type confirmé : {d.declared_type}", d.document_id))
        elif d.detected_type == "UNKNOWN":
            checks.append(Check("DOCUMENT_TYPE_MATCH", WARN, "Type de document non reconnu automatiquement", d.document_id))
        else:
            checks.append(Check("DOCUMENT_TYPE_MATCH", WARN,
                                f"Déclaré {d.declared_type}, détecté {d.detected_type}", d.document_id))

    # 5. Cohérence du VIN entre le dossier et TOUS les documents
    declared = meta.vin.strip().upper()
    seen = [f.value for d in docs for f in d.fields if f.name == "vin"]
    for d in docs:
        seen += vin_candidates(texts.get(d.document_id, ""))
    seen = list(dict.fromkeys(seen))
    if seen:
        kinds = [compare_vin(declared, v) for v in seen]
        if "mismatch" in kinds:
            others = ", ".join(v for v, k in zip(seen, kinds) if k == "mismatch")
            checks.append(Check("VIN_MATCH", FAIL, f"Le VIN des documents ({others}) diffère du VIN déclaré"))
        elif "near" in kinds:
            checks.append(Check("VIN_MATCH", WARN, "VIN presque identique dans un document (erreur de lecture ou VIN proche)"))
        else:
            checks.append(Check("VIN_MATCH", PASS, "Le VIN déclaré figure dans les documents"))
    elif any(d.declared_type == "TECHNICAL_DOCUMENT" and d.readable for d in docs):
        checks.append(Check("VIN_MATCH", WARN, "Aucun VIN retrouvé dans les documents"))

    # 6. Cohérence du nom du propriétaire
    for d in docs:
        if d.declared_type in NAME_DOC_TYPES and d.readable:
            score = name_match_score(meta.owner_name, texts.get(d.document_id, ""))
            if score >= 0.99:
                checks.append(Check("OWNER_NAME_MATCH", PASS, "Le nom du propriétaire figure dans le document", d.document_id))
            else:
                checks.append(Check("OWNER_NAME_MATCH", WARN,
                                    f"Nom du propriétaire retrouvé à {score:.0%} seulement", d.document_id))

    # 7. Cohérence de l'année de fabrication
    if year is not None:
        doc_years = {f.value for d in docs for f in d.fields if f.name == "manufacture_year"}
        if doc_years:
            if str(year) in doc_years:
                checks.append(Check("YEAR_MATCH", PASS, "L'année déclarée figure dans les documents"))
            else:
                checks.append(Check("YEAR_MATCH", WARN, "Année des documents (" + ", ".join(sorted(doc_years)) + f") différente de {year}"))

    statuses = {c.code: c.status for c in checks}
    if statuses.get("REQUIRED_DOCUMENTS") == FAIL or statuses.get("VIN_FORMAT") == FAIL:
        return checks, "INCOMPLETE"
    if any(c.status in (WARN, FAIL) for c in checks):
        return checks, "REVIEW_REQUIRED"
    return checks, "COMPLETE"
