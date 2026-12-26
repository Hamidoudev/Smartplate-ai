# Banc de mesure de la prévalidation documentaire

Mesure, sur un jeu de test **annoté**, ce que fait vraiment le service IA : classification des documents, extraction des champs,
décision sur le dossier, temps de traitement. Les résultats alimentent le chapitre « évaluation » du mémoire.

## Utilisation

```bash
pip install -r requirements.txt -r benchmark/requirements-benchmark.txt     # reportlab en plus
python -m benchmark.generate_dataset --out benchmark/dataset --cases 150 --seed 42 --languages fr,en,ar
python -m benchmark.evaluate --dataset benchmark/dataset --out benchmark/results
```

Résultats dans `benchmark/results/` : `report.md` (tableaux prêts à reprendre), `summary.json` (toutes les métriques),
`per_document.csv` et `per_case.csv` (une ligne par document / par dossier, pour faire ses propres graphiques).
Le jeu est **reproductible** : même graine, mêmes documents, octet pour octet.

Pour un résultat représentatif, **installer les langues Tesseract `fra` et `ara`** (sans elles, Tesseract ignore le français et l'arabe
et le rapport l'indique : ligne « langues utilisées »). Pour comparer deux moteurs : relancer `evaluate` avec `OCR_ENGINE=paddle`
sur le même jeu et comparer les `report.md`.

## Ce que contient le jeu de test

- **Dossiers fictifs** (aucune vraie donnée) : une pièce d'identité, un justificatif de propriété (facture), une fiche technique,
  parfois un document douanier ; en français, anglais et arabe (libellés arabes, identifiants latins).
- **Formats** : PDF numériques (couche texte) et images. **Qualités** : propre, bruitée (grain + compression), floue, inclinée,
  et « détruite » (volontairement illisible). Les PDF arabes n'existent pas : le texte arabe est rendu en image.
- **11 scénarios** dont le résultat attendu est connu :

| Scénario | Ce qui est injecté | Attendu |
|---|---|---|
| `OK`, `RENEWAL_OK` | dossier cohérent | `COMPLETE` |
| `MISSING_ID`, `MISSING_PROOF`, `MISSING_TECH` | une pièce obligatoire manque | `INCOMPLETE` |
| `INVALID_VIN_DECLARED` | VIN déclaré de 15 caractères | `INCOMPLETE` |
| `VIN_MISMATCH` | les documents portent un autre VIN que celui déclaré | `REVIEW_REQUIRED` |
| `NAME_MISMATCH` | la facture est au nom d'une autre personne | `REVIEW_REQUIRED` |
| `YEAR_MISMATCH` | année de la fiche technique différente de celle déclarée | `REVIEW_REQUIRED` |
| `WRONG_TYPE` | deux pièces déposées sous le mauvais type | `REVIEW_REQUIRED` |
| `UNREADABLE` | une pièce illisible | `REVIEW_REQUIRED` |

## Métriques

- **Classification** : part des documents dont le type détecté est le vrai type ; matrice de confusion ; par langue, qualité, format.
- **Extraction** : précision, rappel et F1 en **correspondance exacte** après normalisation (casse, accents, espaces ; nom comparé
  mot par mot sans l'ordre). Seuls les champs *attendus* pour le type du document sont évalués ; les autres sont comptés à part
  (« hors périmètre »).
- **Décision** : exactitude sur les trois résultats, matrice de confusion, et surtout deux taux :
  - **faux accord** : dossier à problème déclaré `COMPLETE` (erreur grave : il passerait sans regard humain) ;
  - **sur-examen** : dossier conforme envoyé à l'agent sans nécessité (erreur coûteuse, mais sans danger).
- **Temps** : moyenne, médiane, p95 et maximum, par format de document et par dossier.

## Limites à citer dans le mémoire

Documents **synthétiques** et dégradations artificielles : ils mesurent le comportement du système, pas sa performance sur de vrais
scans (photos, tampons, écritures manuscrites, papiers froissés). Les gabarits suivent un modèle unique par type de document et par
langue, donc l'extraction par règles y est favorisée par rapport à des documents réels très variés. Les noms de personnes sont latins
même dans les documents arabes (la comparaison entre écritures arabe et latine n'est pas traitée). Le seuil « illisible » et les règles
de cohérence sont des choix de conception, à justifier et à faire varier (`app/config.py`).
