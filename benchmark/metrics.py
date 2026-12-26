"""Calcul des métriques du banc de mesure. Fonctions pures : aucune dépendance à l'OCR ni au disque."""
import math
import re
import unicodedata
from collections import Counter, defaultdict

from .templates import EXPECTED_FIELDS

DECISIONS = ["COMPLETE", "INCOMPLETE", "REVIEW_REQUIRED"]


def _fold(text: str) -> str:
    base = "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", base.lower()).strip()


def norm_value(name: str, value: str) -> str:
    """Forme canonique d'une valeur pour la comparer à la vérité terrain."""
    if name in ("vin", "reference", "id_number"):
        return re.sub(r"[\s\-:]", "", value.upper())
    if name == "owner_name":
        return " ".join(sorted(re.findall(r"\w+", _fold(value))))
    if name in ("amount", "manufacture_year"):
        return re.sub(r"\D", "", value)
    return _fold(value)


def score_fields(doc_type: str, truth: dict[str, list[str]], extracted) -> tuple[dict[str, tuple[int, int, int]], int]:
    """Retourne ({champ: (vrais positifs, faux positifs, faux négatifs)}, nombre de champs hors périmètre)."""
    scored = EXPECTED_FIELDS.get(doc_type, [])
    by_name: dict[str, list[str]] = defaultdict(list)
    for f in extracted:
        by_name[f.name].append(norm_value(f.name, f.value))

    result = {}
    for name in scored:
        t = Counter(norm_value(name, v) for v in truth.get(name, []))
        e = Counter(by_name.get(name, []))
        tp = sum((t & e).values())
        result[name] = (tp, sum(e.values()) - tp, sum(t.values()) - tp)
    spurious = sum(len(v) for n, v in by_name.items() if n not in scored)
    return result, spurious


def prf(tp: int, fp: int, fn: int) -> dict:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * precision * recall / (precision + recall) if precision and recall else (0.0 if precision is not None and recall is not None else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    k = (len(ordered) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] if lo == hi else ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)


def time_stats(values: list[float]) -> dict:
    if not values:
        return {"n": 0}
    return {"n": len(values), "mean": sum(values) / len(values), "median": percentile(values, 50),
            "p95": percentile(values, 95), "max": max(values)}


def _group(records: list[dict], key) -> dict[str, list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in records:
        groups[str(key(r))].append(r)
    return dict(sorted(groups.items()))


def _accuracy(records: list[dict], pred_key: str, true_key: str) -> dict:
    n = len(records)
    ok = sum(1 for r in records if r[pred_key] == r[true_key])
    return {"n": n, "accuracy": ok / n if n else None}


def _extraction(records: list[dict]) -> dict:
    tp = fp = fn = spurious = 0
    for r in records:
        for t, f, n in r["fields"].values():
            tp, fp, fn = tp + t, fp + f, fn + n
        spurious += r["spurious"]
    out = prf(tp, fp, fn)
    out["spurious"] = spurious
    return out


def _per_field(records: list[dict]) -> dict:
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in records:
        for name, (t, f, n) in r["fields"].items():
            totals[name][0] += t
            totals[name][1] += f
            totals[name][2] += n
    return {name: prf(*v) for name, v in sorted(totals.items())}


def summarize(docs: list[dict], cases: list[dict]) -> dict:
    """docs : un enregistrement par document ; cases : un enregistrement par dossier."""
    confusion_types: dict[str, Counter] = defaultdict(Counter)
    for d in docs:
        confusion_types[d["true_type"]][d["detected_type"]] += 1

    confusion_dec: dict[str, Counter] = defaultdict(Counter)
    for c in cases:
        confusion_dec[c["expected"]][c["predicted"]] += 1
    not_complete = [c for c in cases if c["expected"] != "COMPLETE"]
    complete = [c for c in cases if c["expected"] == "COMPLETE"]

    by_scenario = {}
    for name, rows in _group(cases, lambda c: c["scenario"]).items():
        by_scenario[name] = {**_accuracy(rows, "predicted", "expected"), "expected": rows[0]["expected"],
                             "predicted": dict(Counter(r["predicted"] for r in rows))}

    return {
        "n_cases": len(cases),
        "n_documents": len(docs),
        "classification": {
            **_accuracy(docs, "detected_type", "true_type"),
            "by_language": {k: _accuracy(v, "detected_type", "true_type") for k, v in _group(docs, lambda d: d["language"]).items()},
            "by_quality": {k: _accuracy(v, "detected_type", "true_type") for k, v in _group(docs, lambda d: d["quality"]).items()},
            "by_format": {k: _accuracy(v, "detected_type", "true_type") for k, v in _group(docs, lambda d: d["format"]).items()},
            "confusion": {t: dict(c) for t, c in confusion_types.items()},
        },
        "extraction": {
            "overall": _extraction(docs),
            "by_field": _per_field(docs),
            "by_language": {k: _extraction(v) for k, v in _group(docs, lambda d: d["language"]).items()},
            "by_quality": {k: _extraction(v) for k, v in _group(docs, lambda d: d["quality"]).items()},
            "by_format": {k: _extraction(v) for k, v in _group(docs, lambda d: d["format"]).items()},
        },
        "readability": {
            "readable_rate": sum(1 for d in docs if d["readable"]) / len(docs) if docs else None,
            "by_quality": {k: sum(1 for d in v if d["readable"]) / len(v) for k, v in _group(docs, lambda d: d["quality"]).items()},
            "by_language": {k: sum(1 for d in v if d["readable"]) / len(v) for k, v in _group(docs, lambda d: d["language"]).items()},
        },
        "decision": {
            **_accuracy(cases, "predicted", "expected"),
            "confusion": {e: dict(c) for e, c in confusion_dec.items()},
            # Erreur grave : un dossier à problème déclaré COMPLETE (il passerait sans regard humain)
            "unsafe_complete_rate": (sum(1 for c in not_complete if c["predicted"] == "COMPLETE") / len(not_complete)) if not_complete else None,
            # Erreur coûteuse : un dossier conforme envoyé à l'agent sans nécessité
            "over_review_rate": (sum(1 for c in complete if c["predicted"] != "COMPLETE") / len(complete)) if complete else None,
            "by_scenario": by_scenario,
        },
        "timing_ms": {
            "document_by_format": {k: time_stats([d["ms"] for d in v]) for k, v in _group(docs, lambda d: d["format"]).items()},
            "case": time_stats([c["ms"] for c in cases]),
        },
    }
