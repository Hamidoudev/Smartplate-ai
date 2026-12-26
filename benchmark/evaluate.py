"""Évalue le pipeline sur un jeu de test annoté et écrit les résultats (JSON, CSV, rapport Markdown).

    python -m benchmark.evaluate --dataset benchmark/dataset --out benchmark/results

Le pipeline est appelé directement (sans HTTP) pour mesurer le traitement lui-même.
"""
import argparse
import csv
import json
import os
import time

from app import config
from app.models import DocumentInput, Metadata
from app.pipeline import analyze_document
from app.validate import run_checks

from .metrics import score_fields, summarize
from .report import build_report


def evaluate(dataset_dir: str, limit: int | None = None) -> tuple[list[dict], list[dict], dict]:
    with open(os.path.join(dataset_dir, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)

    docs: list[dict] = []
    cases: list[dict] = []
    for case in manifest["cases"][:limit]:
        m = case["metadata"]
        meta = Metadata(
            registration_id=m["registrationId"], registration_type=m["registrationType"], vin=m["vin"],
            brand=m["brand"], model=m["model"], manufacture_year=m["manufactureYear"], category=None,
            owner_name=m["ownerName"],
            documents=[DocumentInput(d["id"], d["declared_type"], os.path.basename(d["file"])) for d in case["documents"]],
        )
        started = time.perf_counter()
        analyses, texts = [], {}
        for d in case["documents"]:
            with open(os.path.join(dataset_dir, d["file"]), "rb") as fh:
                content = fh.read()
            t0 = time.perf_counter()
            analysis, text = analyze_document(d["id"], d["declared_type"], content)
            ms = (time.perf_counter() - t0) * 1000
            analyses.append(analysis)
            texts[d["id"]] = text

            fields, spurious = score_fields(d["true_type"], d["truth"]["fields"], analysis.fields)
            docs.append({
                "case": case["id"], "document": d["id"], "language": d["language"], "quality": d["quality"],
                "format": d["format"], "declared_type": d["declared_type"], "true_type": d["true_type"],
                "detected_type": analysis.detected_type, "readable": analysis.readable,
                "avg_confidence": analysis.avg_confidence, "ms": ms, "fields": fields, "spurious": spurious,
            })
        checks, predicted = run_checks(meta, analyses, texts)
        cases.append({
            "case": case["id"], "scenario": case["scenario"], "expected": case["expected_result"],
            "predicted": predicted, "ms": (time.perf_counter() - started) * 1000,
            "issues": ";".join(sorted({c.code for c in checks if c.status != "PASS"})),
        })

    info = {k: manifest.get(k) for k in ("seed", "languages", "formats")}
    info.update(engine=config.OCR_ENGINE, engine_version=config.ENGINE_VERSION)
    try:   # langues réellement chargées par Tesseract
        from app.ocr.registry import get_engine
        info["ocr_langs"] = getattr(get_engine(), "langs", "n/a")
    except Exception:  # noqa: BLE001 : OCR absent, on le signale simplement
        info["ocr_langs"] = "indisponible"
    return docs, cases, info


def write_outputs(out_dir: str, docs: list[dict], cases: list[dict], info: dict) -> dict:
    os.makedirs(out_dir, exist_ok=True)
    summary = summarize(docs, cases)

    with open(os.path.join(out_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"info": info, "summary": summary}, f, ensure_ascii=False, indent=2)

    with open(os.path.join(out_dir, "per_document.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case", "document", "language", "quality", "format", "declared_type", "true_type", "detected_type",
                    "readable", "avg_confidence", "ms", "tp", "fp", "fn", "spurious"])
        for d in docs:
            tp = sum(v[0] for v in d["fields"].values())
            fp = sum(v[1] for v in d["fields"].values())
            fn = sum(v[2] for v in d["fields"].values())
            w.writerow([d["case"], d["document"], d["language"], d["quality"], d["format"], d["declared_type"],
                        d["true_type"], d["detected_type"], d["readable"], f"{d['avg_confidence']:.3f}",
                        f"{d['ms']:.0f}", tp, fp, fn, d["spurious"]])

    with open(os.path.join(out_dir, "per_case.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case", "scenario", "expected", "predicted", "correct", "ms", "issues"])
        for c in cases:
            w.writerow([c["case"], c["scenario"], c["expected"], c["predicted"], c["expected"] == c["predicted"],
                        f"{c['ms']:.0f}", c["issues"]])

    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as f:
        f.write(build_report(summary, info))
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", default="benchmark/dataset")
    ap.add_argument("--out", default="benchmark/results")
    ap.add_argument("--limit", type=int, default=None, help="n'évaluer que les N premiers dossiers")
    args = ap.parse_args()

    docs, cases, info = evaluate(args.dataset, args.limit)
    s = write_outputs(args.out, docs, cases, info)
    print(f"{s['n_cases']} dossiers, {s['n_documents']} documents -> {args.out}/report.md")
    print(f"classification : {s['classification']['accuracy']:.1%} · extraction F1 : {s['extraction']['overall']['f1']:.1%} · "
          f"décision : {s['decision']['accuracy']:.1%} · faux accords : {s['decision']['unsafe_complete_rate']:.1%}")


if __name__ == "__main__":
    main()
