"""Classification des documents par mots-clés pondérés (français, anglais, arabe).

Un mot-clé générique (ex. « VIN », présent sur presque toutes les pièces d'un véhicule) pèse peu ; un titre explicite
(ex. « déclaration en douane ») pèse beaucoup. En dessous d'un score minimal, le type reste inconnu : on préfère avouer
l'incertitude (le dossier part alors en examen humain) plutôt que de deviner.
"""
import re

from .textutil import normalize

MIN_SCORE = 1.0

# (mot-clé, poids)
KEYWORDS: dict[str, list[tuple[str, float]]] = {
    "ID_DOCUMENT": [
        ("carte d'identite", 2), ("carte nationale", 2), ("identity card", 2), ("national id", 2),
        ("passeport", 2), ("passport", 2), ("nina", 1), ("date de naissance", 1), ("date of birth", 1),
        ("lieu de naissance", 1), ("place of birth", 1), ("nationalite", 1), ("nationality", 1),
        ("بطاقة التعريف", 2), ("بطاقة", 1), ("هوية", 1), ("جواز", 2), ("تاريخ الميلاد", 1),
    ],
    "PROOF_OF_OWNERSHIP": [
        ("facture", 2), ("invoice", 2), ("attestation de vente", 2), ("bill of sale", 2),
        ("certificat de cession", 2), ("cession", 1), ("acheteur", 1), ("vendeur", 1), ("buyer", 1),
        ("seller", 1), ("montant", 1), ("amount", 1), ("total", 0.5),
        ("فاتورة", 2), ("بيع", 1), ("مشتري", 1), ("بائع", 1),
    ],
    "TECHNICAL_DOCUMENT": [
        ("carte grise", 2), ("fiche technique", 2), ("certificat de conformite", 2),
        ("certificate of conformity", 2), ("technical sheet", 2), ("technical data", 2),
        ("numero de chassis", 1.5), ("chassis number", 1.5), ("chassis", 1), ("vin", 0.5),
        ("puissance", 1), ("cylindree", 1), ("moteur", 1), ("engine", 1), ("poids", 0.5),
        ("شهادة المطابقة", 2), ("رقم الهيكل", 1.5), ("محرك", 1),
    ],
    "INSURANCE_CERTIFICATE": [
        ("attestation d'assurance", 2), ("assurance automobile", 2), ("police d'assurance", 2), ("numero de police", 1.5),
        ("compagnie d'assurance", 1.5), ("assureur", 1), ("carte brune", 2), ("carte verte", 1),
        ("insurance certificate", 2), ("certificate of insurance", 2), ("insurance policy", 2), ("policy no", 1), ("insurer", 1),
        ("شهادة تأمين", 2), ("وثيقة التأمين", 2), ("بوليصة", 1.5), ("التأمين", 1),
    ],
    "TECHNICAL_INSPECTION_CERTIFICATE": [
        ("visite technique", 2), ("controle technique", 2), ("certificat de visite", 2), ("proces-verbal de visite", 1.5),
        ("centre de controle", 1.5), ("technical inspection", 2), ("roadworthiness", 2), ("inspection certificate", 1.5),
        ("الفحص الفني", 2), ("الفحص التقني", 2), ("المراقبة التقنية", 2), ("شهادة الفحص", 1.5),
    ],
    "TAX_RECEIPT": [
        ("vignette", 2), ("taxe sur les vehicules", 2), ("taxe annuelle", 1.5), ("quittance", 1.5), ("recu de paiement", 1),
        ("annual tax", 1.5), ("tax receipt", 1.5), ("vehicle tax", 1.5),
        ("الملصق الضريبي", 2), ("ضريبة المركبات", 2), ("إيصال", 1),
    ],
    "TRANSPORT_LICENSE_DOC": [
        ("licence de transport", 2), ("carte de transport", 2), ("autorisation de transport", 2), ("transport licence", 2),
        ("transport license", 2), ("رخصة النقل", 2),
    ],
    "CUSTOMS_DOCUMENT": [
        ("declaration en douane", 2), ("customs declaration", 2), ("quitus", 2), ("douane", 1.5), ("douanes", 1.5),
        ("customs", 1.5), ("dedouanement", 1.5), ("تصريح جمركي", 2), ("جمارك", 1.5), ("الجمارك", 1.5),
    ],
}


def _hit(norm_text: str, keyword: str) -> bool:
    kw = normalize(keyword)
    if re.search(r"[\u0600-\u06FF]", kw):
        return kw in norm_text
    return re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", norm_text) is not None


def classify(text: str) -> tuple[str, float]:
    """Retourne (type détecté, score 0..1). UNKNOWN si les indices sont insuffisants."""
    norm = normalize(text)
    best, best_score = "UNKNOWN", 0.0
    for doc_type, words in KEYWORDS.items():
        score = sum(weight for word, weight in words if _hit(norm, word))
        if score > best_score:
            best, best_score = doc_type, score
    if best_score < MIN_SCORE:
        return "UNKNOWN", 0.0
    return best, min(1.0, best_score / 3)
