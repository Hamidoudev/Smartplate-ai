"""Rapport Markdown à partir du résumé des métriques."""


def pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f} %"


def num(x) -> str:
    return "n/a" if x is None else f"{x:.0f}"


def table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(out)


def _group_table(title_col: str, groups: dict, cols: list[tuple[str, str]], fmt=pct) -> str:
    rows = [[k] + [fmt(v.get(key)) if key != "n" else v.get("n") for _, key in cols] for k, v in groups.items()]
    return table([title_col] + [name for name, _ in cols], rows)


def build_report(summary: dict, info: dict) -> str:
    s = summary
    lines = [f"# Rapport d'évaluation : prévalidation documentaire", ""]
    lines += [f"- Dossiers : **{s['n_cases']}** · documents : **{s['n_documents']}**",
              f"- Jeu de test : graine `{info.get('seed')}`, langues `{info.get('languages')}`, formats `{info.get('formats')}`",
              f"- Moteur OCR : `{info.get('engine')}` (langues utilisées : `{info.get('ocr_langs')}`)",
              f"- Moteur de règles : `{info.get('engine_version')}`", "",
              "> Jeu de test **synthétique** : les chiffres mesurent le comportement du système sur des documents "
              "inventés et dégradés artificiellement ; ils ne prédisent pas la performance sur de vrais scans.", ""]

    c = s["classification"]
    lines += ["## 1. Classification des documents", "", f"Exactitude globale : **{pct(c['accuracy'])}** ({c['n']} documents).", "",
              "**Par langue**", "", _group_table("Langue", c["by_language"], [("Documents", "n"), ("Exactitude", "accuracy")]), "",
              "**Par qualité**", "", _group_table("Qualité", c["by_quality"], [("Documents", "n"), ("Exactitude", "accuracy")]), "",
              "**Par format**", "", _group_table("Format", c["by_format"], [("Documents", "n"), ("Exactitude", "accuracy")]), ""]
    types = sorted({d for row in c["confusion"].values() for d in row} | set(c["confusion"]))
    lines += ["**Matrice de confusion** (lignes : type réel, colonnes : type détecté)", "",
              table(["Réel \\ Détecté"] + types, [[t] + [c["confusion"].get(t, {}).get(d, 0) for d in types] for t in sorted(c["confusion"])]), ""]

    e = s["extraction"]
    o = e["overall"]
    lines += ["## 2. Extraction des champs", "",
              f"Global (correspondance exacte après normalisation) : précision **{pct(o['precision'])}**, rappel **{pct(o['recall'])}**, "
              f"F1 **{pct(o['f1'])}** ; champs hors périmètre extraits : {o['spurious']}.", "",
              "**Par champ**", "", _group_table("Champ", e["by_field"], [("Précision", "precision"), ("Rappel", "recall"), ("F1", "f1")]), "",
              "**Par langue**", "", _group_table("Langue", e["by_language"], [("Précision", "precision"), ("Rappel", "recall"), ("F1", "f1")]), "",
              "**Par qualité**", "", _group_table("Qualité", e["by_quality"], [("Précision", "precision"), ("Rappel", "recall"), ("F1", "f1")]), "",
              "**Par format**", "", _group_table("Format", e["by_format"], [("Précision", "precision"), ("Rappel", "recall"), ("F1", "f1")]), ""]

    r = s["readability"]
    lines += ["## 3. Lisibilité", "", f"Documents jugés lisibles : **{pct(r['readable_rate'])}**.", "",
              "| Qualité | Lisibles |", "|---|---|"] + [f"| {k} | {pct(v)} |" for k, v in r["by_quality"].items()] + [""]

    d = s["decision"]
    lines += ["## 4. Décision de prévalidation (par dossier)", "",
              f"Exactitude : **{pct(d['accuracy'])}** ({d['n']} dossiers).", "",
              f"- **Faux accord** (dossier à problème déclaré COMPLETE, erreur grave) : **{pct(d['unsafe_complete_rate'])}**",
              f"- **Sur-examen** (dossier conforme envoyé à l'agent sans nécessité, erreur coûteuse) : **{pct(d['over_review_rate'])}**", "",
              "**Matrice de confusion** (lignes : attendu, colonnes : prédit)", "",
              table(["Attendu \\ Prédit"] + ["COMPLETE", "INCOMPLETE", "REVIEW_REQUIRED"],
                    [[k] + [d["confusion"].get(k, {}).get(p, 0) for p in ["COMPLETE", "INCOMPLETE", "REVIEW_REQUIRED"]]
                     for k in ["COMPLETE", "INCOMPLETE", "REVIEW_REQUIRED"]]), "",
              "**Par scénario** (détection des cas injectés)", "",
              table(["Scénario", "Dossiers", "Attendu", "Exactitude", "Prédit"],
                    [[k, v["n"], v["expected"], pct(v["accuracy"]), ", ".join(f"{a}: {b}" for a, b in sorted(v["predicted"].items()))]
                     for k, v in d["by_scenario"].items()]), ""]

    t = s["timing_ms"]
    lines += ["## 5. Temps de traitement (ms)", "",
              table(["Élément", "N", "Moyenne", "Médiane", "p95", "Max"],
                    [[f"document ({k})", v["n"], num(v.get("mean")), num(v.get("median")), num(v.get("p95")), num(v.get("max"))]
                     for k, v in t["document_by_format"].items()] +
                    [["dossier", t["case"]["n"], num(t["case"].get("mean")), num(t["case"].get("median")),
                      num(t["case"].get("p95")), num(t["case"].get("max"))]]), ""]
    return "\n".join(lines)
