"""Génère un jeu de test annoté : dossiers d'immatriculation fictifs avec leurs documents et la vérité terrain.

    python -m benchmark.generate_dataset --out benchmark/dataset --cases 120 --seed 42 --languages fr,en,ar

Chaque dossier suit un scénario (conforme, pièce manquante, VIN incohérent, nom incohérent...) dont le résultat
attendu est connu : c'est ce qui permet de mesurer la prévalidation. La graine rend le jeu reproductible.
"""
import argparse
import io
import json
import os
import random
from datetime import date, timedelta

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

from .degrade import QUALITIES, degrade
from .templates import (FIRST_NAMES, LAST_NAMES, PLACES, SELLERS, TEMPLATES, VEHICLES, VIN_ALPHABET)

SCENARIOS = {  # nom -> (poids, résultat attendu)
    "OK": (0.38, "COMPLETE"),
    "RENEWAL_OK": (0.05, "COMPLETE"),
    "MISSING_ID": (0.06, "INCOMPLETE"),
    "MISSING_PROOF": (0.06, "INCOMPLETE"),
    "MISSING_TECH": (0.06, "INCOMPLETE"),
    "INVALID_VIN_DECLARED": (0.05, "INCOMPLETE"),
    "VIN_MISMATCH": (0.08, "REVIEW_REQUIRED"),
    "NAME_MISMATCH": (0.08, "REVIEW_REQUIRED"),
    "YEAR_MISMATCH": (0.06, "REVIEW_REQUIRED"),
    "WRONG_TYPE": (0.06, "REVIEW_REQUIRED"),
    "UNREADABLE": (0.06, "REVIEW_REQUIRED"),
}
QUALITY_WEIGHTS = {"clean": 0.5, "noise": 0.2, "blur": 0.15, "skew": 0.15}

FONT_CANDIDATES = [
    os.environ.get("BENCH_FONT", ""),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def find_font() -> str:
    for path in FONT_CANDIDATES:
        if path and os.path.exists(path):
            return path
    raise SystemExit("Aucune police trouvée (latin + arabe). Définir BENCH_FONT=chemin/vers/police.ttf")


# ---------------------------------------------------------------- données fictives

def make_vin(rng: random.Random) -> str:
    return "".join(rng.choice(VIN_ALPHABET) for _ in range(17))


def mutate_vin(vin: str, rng: random.Random, n: int = 5) -> str:
    chars = list(vin)
    for i in rng.sample(range(17), n):
        chars[i] = rng.choice([c for c in VIN_ALPHABET if c != chars[i]])
    return "".join(chars)


def make_person(rng: random.Random) -> dict:
    return {"first": rng.choice(FIRST_NAMES), "last": rng.choice(LAST_NAMES)}


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fmt_amount(value: int) -> str:
    return f"{value:,}".replace(",", " ")


# ---------------------------------------------------------------- rendu

def render_text_image(lines: list[str], lang: str) -> np.ndarray:
    """Dessine les lignes sur une image blanche (niveaux de gris). L'arabe est écrit de droite à gauche."""
    path = find_font()
    raqm = features.check("raqm")
    layout = ImageFont.Layout.RAQM if raqm else ImageFont.Layout.BASIC
    font = ImageFont.truetype(path, 34, layout_engine=layout)

    if lang == "ar" and not raqm:
        try:
            import arabic_reshaper
            from bidi.algorithm import get_display
        except ImportError as exc:
            raise SystemExit("Texte arabe : installer libraqm (Pillow) ou `pip install arabic-reshaper python-bidi`") from exc
        lines = [get_display(arabic_reshaper.reshape(line)) for line in lines]

    width, height = 1500, 110 + 64 * len(lines)
    img = Image.new("L", (width, height), 255)
    draw = ImageDraw.Draw(img)
    y = 45
    for line in lines:
        if lang == "ar" and raqm:
            w = draw.textlength(line, font=font, direction="rtl", language="ar")
            draw.text((width - 70 - w, y), line, font=font, fill=0, direction="rtl", language="ar")
        elif lang == "ar":
            w = draw.textlength(line, font=font)
            draw.text((width - 70 - w, y), line, font=font, fill=0)
        else:
            draw.text((70, y), line, font=font, fill=0)
        y += 64
    return np.array(img)


def render_pdf(lines: list[str]) -> bytes:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4, invariant=1)   # invariant : pas de date ni d'identifiant aléatoire, donc des PDF reproductibles
    c.setFont("Helvetica", 12)
    y = 790
    for line in lines:
        c.drawString(50, y, line)
        y -= 22
    c.save()
    return buf.getvalue()


# ---------------------------------------------------------------- construction des dossiers

def doc_content(doc_type: str, lang: str, values: dict) -> tuple[list[str], dict]:
    """Retourne les lignes imprimées et la vérité terrain des champs (ce qui est réellement écrit sur le document)."""
    lines = [t.format(**values) for t in TEMPLATES[doc_type][lang]]
    full_name = f"{values['first']} {values['last']}"
    truth = {
        "ID_DOCUMENT": {"owner_name": [full_name], "id_number": [values["nina"]], "date": [values["dob"]]},
        "PROOF_OF_OWNERSHIP": {"owner_name": [full_name], "vin": [values["vin"]], "reference": [values["ref"]],
                               "amount": [values["amount"]], "date": [values["date"]]},
        "TECHNICAL_DOCUMENT": {"brand": [values["brand"]], "model": [values["model"]],
                               "manufacture_year": [str(values["year"])], "vin": [values["vin"]]},
        "CUSTOMS_DOCUMENT": {"vin": [values["vin"]], "date": [values["date"]]},
    }[doc_type]
    return lines, truth


def build_case(index: int, rng: random.Random, languages: list[str], formats: list[str], out_dir: str,
               np_rng: np.random.Generator, qualities: list[str]) -> dict:
    scenario = rng.choices(list(SCENARIOS), weights=[w for w, _ in SCENARIOS.values()])[0]
    expected = SCENARIOS[scenario][1]

    owner = make_person(rng)
    brand, model = rng.choice(VEHICLES)
    vin = make_vin(rng)
    year = rng.randint(2012, 2025)
    reg_type = "RENEWAL" if scenario == "RENEWAL_OK" else "FIRST_REGISTRATION"
    today = date(2026, 11, 1)

    base_values = {
        **owner, "brand": brand, "model": model, "vin": vin, "year": year, "kw": rng.choice([66, 74, 97, 110]),
        "cc": rng.choice([1200, 1400, 1600, 1800, 2400]), "seller": rng.choice(SELLERS),
        "ref": f"{rng.randint(2024, 2026)}-{rng.randint(100, 999)}", "amount": fmt_amount(rng.randint(35, 120) * 100_000),
        "date": fmt_date(today - timedelta(days=rng.randint(10, 400))), "place": rng.choice(PLACES),
        "dob": fmt_date(date(1960, 1, 1) + timedelta(days=rng.randint(0, 14000))),
        "nina": "ML" + "".join(rng.choice("0123456789") for _ in range(10)),
    }

    declared_vin = vin[:15] if scenario == "INVALID_VIN_DECLARED" else vin

    # documents prévus : (type déclaré, type réel, valeurs imprimées)
    plan = [("ID_DOCUMENT", "ID_DOCUMENT", dict(base_values))]
    if scenario != "RENEWAL_OK":
        proof_values, tech_values = dict(base_values), dict(base_values)
        if scenario == "VIN_MISMATCH":
            other = mutate_vin(vin, rng)
            proof_values["vin"] = tech_values["vin"] = other
        if scenario == "NAME_MISMATCH":
            other_person = make_person(rng)
            while other_person["last"] == owner["last"] or other_person["first"] == owner["first"]:
                other_person = make_person(rng)
            proof_values.update(other_person)
        if scenario == "YEAR_MISMATCH":
            tech_values["year"] = year + rng.choice([-5, -3, -2, 2, 3, 5])
        plan.append(("PROOF_OF_OWNERSHIP", "PROOF_OF_OWNERSHIP", proof_values))
        plan.append(("TECHNICAL_DOCUMENT", "TECHNICAL_DOCUMENT", tech_values))
        if rng.random() < 0.2:
            plan.append(("CUSTOMS_DOCUMENT", "CUSTOMS_DOCUMENT", dict(base_values)))

    if scenario == "MISSING_ID":
        plan = [p for p in plan if p[0] != "ID_DOCUMENT"]
    if scenario == "MISSING_PROOF":
        plan = [p for p in plan if p[0] != "PROOF_OF_OWNERSHIP"]
    if scenario == "MISSING_TECH":
        plan = [p for p in plan if p[0] != "TECHNICAL_DOCUMENT"]
    if scenario == "WRONG_TYPE":   # le déposant intervertit les types déclarés de deux pièces
        types = {t: i for i, (t, _, _) in enumerate(plan)}
        i, j = types["PROOF_OF_OWNERSHIP"], types["TECHNICAL_DOCUMENT"]
        plan[i] = ("TECHNICAL_DOCUMENT", plan[i][1], plan[i][2])
        plan[j] = ("PROOF_OF_OWNERSHIP", plan[j][1], plan[j][2])
    unreadable_target = None
    if scenario == "UNREADABLE":
        unreadable_target = [k for k, (_, real, _) in enumerate(plan) if real == "TECHNICAL_DOCUMENT"][0]

    case_id = f"case-{index:04d}"
    documents = []
    for k, (declared, real, values) in enumerate(plan, start=1):
        lang = rng.choice(languages)
        quality = "destroyed" if (unreadable_target is not None and k - 1 == unreadable_target) else \
            rng.choices(qualities, weights=[QUALITY_WEIGHTS.get(q, 0.1) for q in qualities])[0]
        use_pdf = ("pdf" in formats and lang != "ar" and quality == "clean" and
                   ("image" not in formats or rng.random() < 0.5))
        lines, truth = doc_content(real, lang, values)

        doc_id = f"{case_id}-d{k}"
        if use_pdf:
            ext, payload, fmt = "pdf", render_pdf(lines), "pdf-text"
        else:
            gray = degrade(render_text_image(lines, lang), quality, np_rng)
            ok, buf = cv2.imencode(".png", gray)
            ext, payload, fmt = "png", buf.tobytes(), "image"
        rel = f"files/{doc_id}.{ext}"
        with open(os.path.join(out_dir, rel), "wb") as f:
            f.write(payload)

        documents.append({
            "id": doc_id, "declared_type": declared, "true_type": real, "language": lang,
            "quality": "clean" if fmt == "pdf-text" else quality, "format": fmt, "file": rel,
            "truth": {"fields": {} if quality == "destroyed" else truth},
        })

    return {
        "id": case_id, "scenario": scenario, "registration_type": reg_type, "expected_result": expected,
        "metadata": {"registrationId": case_id, "registrationType": reg_type, "vin": declared_vin, "brand": brand,
                     "model": model, "manufactureYear": year, "ownerName": f"{owner['first']} {owner['last']}"},
        "documents": documents,
    }


def generate(out_dir: str, cases: int, seed: int, languages: list[str], formats: list[str],
             qualities: list[str] | None = None) -> dict:
    qualities = qualities or [q for q in QUALITIES if q != "destroyed"]
    os.makedirs(os.path.join(out_dir, "files"), exist_ok=True)
    rng = random.Random(seed)
    np_rng = np.random.default_rng(seed)
    manifest = {
        "version": 1, "seed": seed, "languages": languages, "formats": formats, "qualities": qualities,
        "note": "Jeu de test SYNTHÉTIQUE : données inventées, rendu propre ou dégradé artificiellement.",
        "cases": [build_case(i + 1, rng, languages, formats, out_dir, np_rng, qualities) for i in range(cases)],
    }
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="benchmark/dataset")
    ap.add_argument("--cases", type=int, default=120)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--languages", default="fr,en,ar")
    ap.add_argument("--formats", default="pdf,image", help="pdf (PDF numérique), image (scan), ou les deux")
    args = ap.parse_args()
    m = generate(args.out, args.cases, args.seed, args.languages.split(","), args.formats.split(","))
    n_docs = sum(len(c["documents"]) for c in m["cases"])
    print(f"{len(m['cases'])} dossiers, {n_docs} documents -> {args.out}")


if __name__ == "__main__":
    main()
