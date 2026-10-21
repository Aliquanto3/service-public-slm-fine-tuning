---
title: 'Story 16.2 : Q à 8 passages et dédoublonnage du préfixe (harnais v2)'
type: 'feature'
created: '2026-10-21'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context: ['_bmad-output/planning-artifacts/stories-epic-16-derive-et-confirmation.md']
warnings: []
deferred: []
---

## Intent

**Problem:** Q reçoit 5 passages dont les chunks d'une même page répètent titre et introduction ; D0 (levier 3) chiffre le gain de k = 8.

**Approach:** `k = 8` (source unique `config/index.toml`, lue aussi par l'application), préfixe commun retiré à l'assemblage des passages suivants d'une même page, version du harnais 2 consignée dans les runs de génération et vérifiée par `eval comparer`.

## Réalisé
- `config/index.toml` : `k = 8` ; `config/harnais.toml` : `[dedoublonnage] prefixe_min_caracteres = 80`.
- `harness/dedoublonnage.py` : `dedoublonner_prefixes` (groupe par `doc_id`, plus long préfixe commun coupé sur ligne ou mot, ignoré sous le minimum ; premier passage de la page intact ; passage réduit au préfixe laissé intact ; ordre et numérotation inchangés). Appelé dans `taches/question.py` avant `borner_passages`. `extrait` des Sources vient du texte du passage, donc propre à chacun.
- `harness/config.py` : `VERSION_HARNAIS = 2` (16.3 et 16.8 n'incrémentent pas).
- `evaluation/generation.py` : `config.version_harnais` dans le `run.json` des générations (locales et distantes).
- `evaluation/bootstrap.py` : `RunCharge.version_harnais` (1 si absent ; run composé : la plus haute) ; `comparer` refuse des versions différentes, avertissement avec `--autoriser-jeux-differents`.
- Tests : `tests/harness/test_dedoublonnage.py`, cas ajouté à `test_bootstrap.py` et `test_generation.py`. Ciblés (harness, index, evaluation, app) : 1168 passés ; ruff et contrôle rapide OK.

## Décisions et reports
- Les `Passage` ne portent pas de métadonnée de préfixe : seul le plus long préfixe commun est implémenté (le cas « métadonnées » reste à faire si l'Index les expose).
- Page = `doc_id` ; dédoublonnage limité à Q (la Recherche de données n'est pas touchée). Minimum 80 caractères : à confirmer par Anaël.
- Reste à l'orchestrateur : rejeu D0 (57/69) et mesure CPU du premier token (`measure run`). Les scripts D0 `c2/c3/c5.py` ne sont pas dans le dépôt.

## Auto Run Result
Statut : review. Aucun appel payant, aucune donnée générée.
