"""Lecture d'une pièce administrative de véhicule (assurance, visite technique, vignette…) : propose les champs d'un document à enregistrer.

L'IA PROPOSE, l'agent VÉRIFIE et décide : chaque valeur lue peut être fausse (OCR, mise en page inhabituelle). Rien n'est enregistré ici.
"""
import re
from dataclasses import dataclass, field
from datetime import date

from .classify import classify
from .config import MIN_CONFIDENCE, MIN_TEXT_CHARS
from .extract import AMOUNT, ARABIC, ID_VALUE, _value_after_label, find_vins
from .models import Line
from .reader import read_document
from .textutil import detect_language, normalize

MONTHS = {
    "janvier": 1, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "decembre": 12, "january": 1, "february": 2, "march": 3, "april": 4, "may": 5,
    "june": 6, "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}

DATE_ANY = r"(?:\d{1,2}[/.\-]\d{1,2}[/.\-](?:19|20)\d{2}|\d{1,2}(?:er)?\s+[a-z]+\s+(?:19|20)\d{2})"
DATE_FIND = re.compile(DATE_ANY)
RANGE = re.compile(
    rf"(?:du|from|de|entre le|من)\s*(?P<a>{DATE_ANY})\s*(?:au|to|a|-|–|jusqu'?au|et le|الى|إلى)\s*(?P<b>{DATE_ANY})")
YEAR_LABEL = re.compile(r"(?:annee|exercice|vignette|year|tax year|السنة)\s*[:\-]?\s*((?:19|20)\d{2})")
PLATE = re.compile(r"(?<![A-Z0-9])(ML-\d{4}-\d{6}|[A-Z]{2}-\d{4}-[A-Z]{2})(?![A-Z0-9])")

# Libellés, du plus précis au plus général (le premier trouvé l'emporte)
VALID_FROM_LABELS = ["date d'effet", "prise d'effet", "a compter du", "valable a partir du", "debut de validite", "date de debut",
                     "effective date", "valid from", "starts", "effet", "تاريخ البدء", "يبدأ"]
VALID_UNTIL_LABELS = ["date d'echeance", "date d'expiration", "valable jusqu'au", "valable jusqu au", "fin de validite", "fin de garantie",
                      "prochaine visite", "prochain controle", "next inspection", "valid until", "valid to", "expiry date", "expires",
                      "expire le", "echeance", "expiration", "تاريخ الانتهاء", "ينتهي"]
ISSUED_LABELS = ["date d'emission", "date de delivrance", "emis le", "delivre le", "date of issue", "issue date", "issued on",
                 "date de visite", "date du controle", "inspection date", "date de paiement", "paye le", "fait le", "تاريخ الإصدار", "تاريخ الفحص"]
NUMBER_LABELS = ["numero de police", "police n", "attestation n", "n° d'attestation", "policy no", "certificate no", "numero du certificat",
                 "pv n", "n° de quittance", "quittance n", "receipt no", "recu n", "vignette n", "n° de visite", "numero", "n°", "رقم الوثيقة", "رقم الشهادة"]
ISSUER_LABELS = ["compagnie d'assurance", "compagnie", "assureur", "insurer", "company", "centre de controle", "centre", "bureau",
                 "service des impots", "recette", "delivre par", "emis par", "issued by", "شركة التأمين", "الجهة"]
AMOUNT_LABELS = ["prime totale", "prime nette", "prime ttc", "prime", "montant paye", "montant", "total", "amount", "premium", "المبلغ", "القسط"]
OWNER_LABELS = ["assure", "souscripteur", "proprietaire", "titulaire", "insured", "policyholder", "owner", "المؤمن له", "المالك"]

CERT_TYPE_OF_DOC = {
    "INSURANCE_CERTIFICATE": "INSURANCE",
    "TECHNICAL_INSPECTION_CERTIFICATE": "TECHNICAL_INSPECTION",
    "TAX_RECEIPT": "ANNUAL_TAX",
    "TRANSPORT_LICENSE_DOC": "TRANSPORT_LICENSE",
    "CUSTOMS_DOCUMENT": "CUSTOMS_CLEARANCE",
}


@dataclass
class Found:
    value: str
    confidence: float


@dataclass
class CertificateReading:
    detected_type: str
    certificate_type: str | None
    type_score: float
    language: str
    readable: bool
    avg_confidence: float
    source: str
    fields: dict[str, Found] = field(default_factory=dict)
    suggestion: dict = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


def parse_date(raw: str) -> date | None:
    """« 31/12/2026 », « 31-12-2026 », « 5 mars 2026 » → date ; None si invalide."""
    text = normalize(raw.strip())
    m = re.match(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-]((?:19|20)\d{2})$", text)
    try:
        if m:
            return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
        m = re.match(r"^(\d{1,2})(?:er)?\s+([a-z]+)\s+((?:19|20)\d{2})$", text)
        if m and m.group(2) in MONTHS:
            return date(int(m.group(3)), MONTHS[m.group(2)], int(m.group(1)))
    except ValueError:
        return None
    return None


def _first_date(text: str) -> date | None:
    for m in DATE_FIND.finditer(normalize(text)):
        d = parse_date(m.group(0))
        if d:
            return d
    return None


def _labeled_date(lines: list[Line], labels: list[str]) -> tuple[date, float] | None:
    """Date écrite après un libellé, sur la même ligne ou sur la suivante."""
    for i, line in enumerate(lines):
        norm = normalize(line.text)
        for label in labels:
            m = re.search(rf"(?<!\w){re.escape(normalize(label))}(?!\w)", norm)
            if not m:
                continue
            d = _first_date(line.text[m.end():])
            if d:
                return d, line.confidence
            if not line.text[m.end():].strip(" :.-") and i + 1 < len(lines):
                d = _first_date(lines[i + 1].text)
                if d:
                    return d, min(line.confidence, lines[i + 1].confidence)
    return None


def _amount_xof(raw: str) -> int | None:
    digits = re.sub(r"[.,]\d{2}$", "", raw.strip())          # « 85 000,00 » → « 85 000 »
    digits = re.sub(r"\D", "", digits)
    if not digits:
        return None
    value = int(digits)
    return value if 100 <= value <= 100_000_000 else None


def read_certificate_lines(lines: list[Line], expected_vin: str | None = None, expected_type: str | None = None,
                           today: date | None = None) -> CertificateReading:
    """Cœur de la lecture, sans OCR : testable sur du texte."""
    today = today or date.today()
    text = "\n".join(l.text for l in lines)
    detected, score = classify(text)
    cert_type = CERT_TYPE_OF_DOC.get(detected) or expected_type
    avg = (sum(l.confidence * (len(l.text) or 1) for l in lines) / sum(len(l.text) or 1 for l in lines)) if lines else 0.0
    reading = CertificateReading(detected, cert_type, round(score, 2), detect_language(text),
                                 len(text.strip()) >= MIN_TEXT_CHARS and avg >= MIN_CONFIDENCE, round(avg, 3), "text")
    warn = reading.warnings

    if not reading.readable:
        warn.append("Document peu lisible : vérifier ou saisir les informations à la main")
    if detected not in CERT_TYPE_OF_DOC:
        warn.append("Le type de document n'a pas été reconnu comme une pièce administrative de véhicule")
    elif expected_type and CERT_TYPE_OF_DOC[detected] != expected_type:
        warn.append(f"Le document ressemble à « {CERT_TYPE_OF_DOC[detected]} » alors que « {expected_type} » est choisi")

    # --- dates : plage « du … au … » d'abord, puis libellés, puis année de vignette
    valid_from = valid_until = issued_on = None
    conf = avg
    for line in lines:
        m = RANGE.search(normalize(line.text))
        if m:
            a, b = parse_date(m.group("a")), parse_date(m.group("b"))
            if a and b:
                valid_from, valid_until, conf = a, b, line.confidence
                break
    if valid_until is None:
        hit = _labeled_date(lines, VALID_UNTIL_LABELS)
        if hit:
            valid_until, conf = hit
    if valid_from is None:
        hit = _labeled_date(lines, VALID_FROM_LABELS)
        if hit:
            valid_from = hit[0]
    hit = _labeled_date(lines, ISSUED_LABELS)
    if hit:
        issued_on = hit[0]
    if cert_type == "ANNUAL_TAX" and valid_until is None:
        m = YEAR_LABEL.search(normalize(text))
        if m:
            year = int(m.group(1))
            valid_from, valid_until = date(year, 1, 1), date(year, 12, 31)
            warn.append(f"Vignette de l'année {year} : validité proposée du 01/01 au 31/12, à confirmer")
    if valid_from and valid_until and valid_until < valid_from:
        warn.append("La date de fin lue précède la date de début : dates à vérifier")
        valid_until = None
    if cert_type and valid_until is None and cert_type in ("INSURANCE", "TECHNICAL_INSPECTION", "ANNUAL_TAX", "TRANSPORT_LICENSE"):
        warn.append("Date de fin de validité non trouvée : à saisir")
    if valid_until and valid_until < today:
        warn.append("Ce document est déjà expiré à la date d'aujourd'hui")

    # --- numéro, émetteur, montant, titulaire, véhicule
    hit = _value_after_label(lines, NUMBER_LABELS)
    if hit:
        m = ID_VALUE.search(hit[0].upper())
        if m and any(ch.isdigit() for ch in m.group(1)):
            reading.fields["number"] = Found(m.group(1), hit[1])
    hit = _value_after_label(lines, ISSUER_LABELS)
    if hit and not _first_date(hit[0]) and len(hit[0].strip()) >= 3:
        reading.fields["issuer"] = Found(hit[0].strip()[:80], hit[1])
    hit = _value_after_label(lines, AMOUNT_LABELS)
    if hit:
        m = AMOUNT.search(hit[0])
        value = _amount_xof(m.group(0)) if m else None
        if value:
            reading.fields["amountXof"] = Found(str(value), hit[1])
    hit = _value_after_label(lines, OWNER_LABELS)
    if hit:
        reading.fields["holder"] = Found(hit[0].strip()[:80], hit[1])
    m = PLATE.search(text.upper())
    if m:
        reading.fields["plate"] = Found(m.group(1), avg)

    vins = [v for v, _ in find_vins(lines)]
    if vins:
        reading.fields["vin"] = Found(vins[0], avg)
        if expected_vin and expected_vin.strip().upper() not in vins:
            warn.append(f"Le VIN lu sur la pièce ({vins[0]}) diffère de celui du véhicule : vérifier qu'il s'agit du bon véhicule")

    def iso(d: date | None) -> str | None:
        return d.isoformat() if d else None

    reading.suggestion = {
        "type": cert_type,
        "number": reading.fields["number"].value if "number" in reading.fields else None,
        "issuer": reading.fields["issuer"].value if "issuer" in reading.fields else None,
        "issuedOn": iso(issued_on),
        "validFrom": iso(valid_from),
        "validUntil": iso(valid_until),
        "amountXof": int(reading.fields["amountXof"].value) if "amountXof" in reading.fields else None,
    }
    return reading


def read_certificate(content: bytes, expected_vin: str | None = None, expected_type: str | None = None) -> CertificateReading:
    tr = read_document(content)
    reading = read_certificate_lines(tr.lines, expected_vin, expected_type)
    reading.source = tr.source
    if tr.note:
        reading.warnings.append(tr.note)
    return reading


def reading_to_json(r: CertificateReading) -> dict:
    return {
        "detectedType": r.detected_type,
        "certificateType": r.certificate_type,
        "typeScore": r.type_score,
        "language": r.language,
        "readable": r.readable,
        "avgConfidence": r.avg_confidence,
        "source": r.source,
        "fields": {k: {"value": v.value, "confidence": round(v.confidence, 3)} for k, v in r.fields.items()},
        "suggestion": r.suggestion,
        "warnings": r.warnings,
    }
