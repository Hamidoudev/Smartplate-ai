"""Génère des pièces administratives fictives (assurance, visite technique, vignette…) pour tester la lecture par l'IA.

    python -m benchmark.make_certificate_samples --out ../smartplate-stack/documents-de-test/08-pieces-administratives

Les dates sont calculées par rapport à AUJOURD'HUI (ou --today) : relancer la commande pour avoir des dates fraîches.
Véhicule de référence : Toyota Corolla, VIN JTDBR32E720123456, plaque ML-2026-000001.
"""
import argparse
import os
from datetime import date, timedelta

import cv2
import numpy as np

from .degrade import degrade
from .generate_dataset import render_pdf, render_text_image

VIN, PLATE, OWNER = "JTDBR32E720123456", "ML-2026-000001", "Amadou Traoré"


def fr(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def build(today: date) -> dict[str, tuple[str, list[str]]]:
    """nom de fichier -> (format, lignes)."""
    start = today - timedelta(days=60)
    end = start + timedelta(days=364)
    return {
        "assurance-fr.pdf": ("pdf", [
            "ATTESTATION D'ASSURANCE AUTOMOBILE", "Compagnie : Sahel Assurances SA", "Police n° POL-2026-004512",
            f"Assuré : {OWNER}", "Véhicule : Toyota Corolla", f"VIN : {VIN}", f"Immatriculation : {PLATE}",
            f"Période de garantie : du {fr(start)} au {fr(end)}", "Prime totale : 85 000 FCFA"]),
        "visite-technique-en.pdf": ("pdf", [
            "TECHNICAL INSPECTION CERTIFICATE", "Inspection centre: Bamako Auto Control", "Certificate no 2026-TI-77412",
            "Owner: Amadou Traore", f"VIN: {VIN}", f"Inspection date: {fr(today - timedelta(days=30))}",
            f"Next inspection: {fr(today + timedelta(days=335))}"]),
        "vignette-fr.pdf": ("pdf", [
            "QUITTANCE VIGNETTE AUTOMOBILE", "Bureau : Direction Générale des Impôts, Bamako", "Quittance n° Q-2026-558120",
            f"Année : {today.year}", "Montant payé : 25 000 FCFA", f"Date de paiement : {fr(today - timedelta(days=20))}",
            f"Véhicule : {VIN}"]),
        "assurance-expiree-fr.pdf": ("pdf", [
            "ATTESTATION D'ASSURANCE AUTOMOBILE", "Compagnie : Niger Assurances", "Police n° POL-2025-001873",
            f"Assuré : {OWNER}", f"VIN : {VIN}",
            f"Période de garantie : du {fr(today - timedelta(days=375))} au {fr(today - timedelta(days=10))}", "Prime totale : 78 000 FCFA"]),
        "assurance-autre-vehicule-fr.pdf": ("pdf", [
            "ATTESTATION D'ASSURANCE AUTOMOBILE", "Compagnie : Sahel Assurances SA", "Police n° POL-2026-007700",
            "Assuré : Fatoumata Diallo", "VIN : VF3CCHMZ6KT012345",
            f"Période de garantie : du {fr(start)} au {fr(end)}", "Prime totale : 91 000 FCFA"]),
        "assurance-scan-bruite-fr.png": ("png-noise", [
            "ATTESTATION D'ASSURANCE AUTOMOBILE", "Compagnie : Sahel Assurances SA", "Police n° POL-2026-004512",
            f"Assuré : {OWNER}", f"VIN : {VIN}",
            f"Période de garantie : du {fr(start)} au {fr(end)}", "Prime totale : 85 000 FCFA"]),
        "assurance-arabe.png": ("png-ar", [
            "شهادة تأمين", "رقم الوثيقة: POL-2026-009981", "المؤمن له: Amadou Traore", f"VIN: {VIN}",
            f"من {fr(start)} إلى {fr(end)}", "المبلغ: 120 000 FCFA"]),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="benchmark/certificate-samples")
    ap.add_argument("--today", default=None, help="AAAA-MM-JJ (par défaut : aujourd'hui)")
    args = ap.parse_args()
    today = date.fromisoformat(args.today) if args.today else date.today()
    os.makedirs(args.out, exist_ok=True)
    rng = np.random.default_rng(11)
    for name, (kind, lines) in build(today).items():
        path = os.path.join(args.out, name)
        if kind == "pdf":
            data = render_pdf(lines)
        else:
            gray = render_text_image(lines, "ar" if kind == "png-ar" else "fr")
            gray = degrade(gray, "noise" if kind == "png-noise" else "clean", rng)
            ok, buf = cv2.imencode(".png", gray)
            data = buf.tobytes()
        with open(path, "wb") as f:
            f.write(data)
    print(f"{len(build(today))} pièces générées dans {args.out} (dates calculées au {today.isoformat()})")


if __name__ == "__main__":
    main()
