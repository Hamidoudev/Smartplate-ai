"""Extraction de champs par règles : VIN, marque, modèle, année, numéros, dates, nom du propriétaire…"""
import re

from .models import Field, Line
from .textutil import normalize

VIN_CANDIDATE = re.compile(r"(?<![A-Z0-9])[A-Z0-9]{17}(?![A-Z0-9])")
VIN_VALID = re.compile(r"^[A-HJ-NPR-Z0-9]{17}$")
DATE = re.compile(r"(?<!\d)(0?[1-9]|[12]\d|3[01])[/.\-](0?[1-9]|1[0-2])[/.\-]((?:19|20)\d{2})(?!\d)")
YEAR = re.compile(r"(?<!\d)(19[5-9]\d|20\d{2})(?!\d)")
AMOUNT = re.compile(r"\d[\d \u00a0.,]{3,}\d")
ID_VALUE = re.compile(r"([A-Z0-9][A-Z0-9\-/]{5,19})")
ARABIC = re.compile(r"[\u0600-\u06FF]")

LABELS = {
    "brand": ["marque", "make", "brand", "الماركة", "العلامة التجارية"],
    "model": ["modele", "model", "الطراز", "الموديل"],
    "manufacture_year": ["annee de fabrication", "annee", "year of manufacture", "year", "premiere mise en circulation", "سنة الصنع"],
    "id_number": ["nina", "numero de carte", "numero de passeport", "passport no", "id no", "numero", "n°", "رقم البطاقة", "رقم الهوية", "نينا"],
    "owner_name": ["nom et prenoms", "nom complet", "proprietaire", "titulaire", "acheteur", "buyer", "owner", "full name",
                   "الاسم الكامل", "المالك", "المشتري"],
    "reference": ["facture n", "invoice no", "n° facture", "reference", "ref", "رقم الفاتورة"],
    "amount": ["montant", "total", "amount", "المبلغ", "المجموع"],
}


def clean_vin(raw: str) -> str | None:
    """Corrige les confusions OCR classiques (O/0, I/1, Q/0) puis valide le format d'un VIN."""
    candidate = raw.upper().replace("O", "0").replace("I", "1").replace("Q", "0")
    return candidate if VIN_VALID.match(candidate) else None


def _digits(token: str) -> int:
    return sum(ch.isdigit() for ch in token)


def find_vins(lines: list[Line]) -> list[tuple[str, float]]:
    """VIN valides trouvés dans les lignes.

    Garde-fous contre les faux VIN : on compte les chiffres du texte *tel que lu* (avant correction O->0, I->1, qui en
    fabriquerait), on exige au moins un chiffre dans un mot isolé, et au moins quatre quand les espaces ont été recollés
    (« DATE DE NAISSANCE 13 » ou « VÉHICULE TOYOTA HILUX » donneraient sinon des suites de 17 caractères sans être des VIN)."""
    found: list[tuple[str, float]] = []

    def add(token: str, conf: float, min_digits: int) -> None:
        vin = clean_vin(token)
        if vin and _digits(token) >= min_digits and all(vin != v for v, _ in found):
            found.append((vin, conf))

    for line in lines:
        upper = line.text.upper()
        for token in VIN_CANDIDATE.findall(upper):          # d'abord dans le texte tel que lu
            add(token, line.confidence, 1)
        compact = re.sub(r"[\s:]+", "", upper)              # puis en recollant les espaces parasites
        for token in VIN_CANDIDATE.findall(compact):
            add(token, line.confidence, 4)
    return found


def _value_after_label(lines: list[Line], labels: list[str]) -> tuple[str, float] | None:
    for i, line in enumerate(lines):
        norm = normalize(line.text)
        for label in labels:
            m = re.search(rf"(?<!\w){re.escape(normalize(label))}(?!\w)", norm)
            if not m:
                continue
            # "nom" ne doit pas capter "prenom" : le lookbehind \w s'en charge
            rest = line.text[m.end():].strip(" :.-\t")
            if rest:
                return rest, line.confidence
            # Texte de droite à gauche (arabe) : selon le moteur OCR, la valeur peut précéder le libellé
            before = line.text[:m.start()].strip(" :.-\t")
            if before and ARABIC.search(label):
                return before, line.confidence
            if i + 1 < len(lines) and lines[i + 1].text.strip():
                nxt = lines[i + 1]
                return nxt.text.strip(), min(line.confidence, nxt.confidence)
    return None


def extract_fields(lines: list[Line]) -> list[Field]:
    fields: list[Field] = []

    for vin, conf in find_vins(lines):
        fields.append(Field("vin", vin, conf))

    for name in ("brand", "model"):
        hit = _value_after_label(lines, LABELS[name])
        if hit:
            fields.append(Field(name, hit[0][:60], hit[1]))

    hit = _value_after_label(lines, LABELS["manufacture_year"])
    if hit:
        m = YEAR.search(hit[0])
        if m:
            fields.append(Field("manufacture_year", m.group(1), hit[1]))

    hit = _value_after_label(lines, LABELS["id_number"])
    if hit:
        m = ID_VALUE.search(hit[0].upper())
        if m and any(ch.isdigit() for ch in m.group(1)):
            fields.append(Field("id_number", m.group(1), hit[1]))

    hit = _value_after_label(lines, LABELS["owner_name"])
    if hit:
        fields.append(Field("owner_name", hit[0][:80], hit[1]))

    hit = _value_after_label(lines, LABELS["reference"])
    if hit:
        fields.append(Field("reference", hit[0][:40], hit[1]))

    hit = _value_after_label(lines, LABELS["amount"])
    if hit:
        m = AMOUNT.search(hit[0])
        if m:
            fields.append(Field("amount", m.group(0).strip(), hit[1]))

    seen: set[str] = set()
    for line in lines:
        for m in DATE.finditer(line.text):
            value = f"{int(m.group(1)):02d}/{int(m.group(2)):02d}/{m.group(3)}"
            if value not in seen and len(seen) < 3:
                seen.add(value)
                fields.append(Field("date", value, line.confidence))
    return fields
