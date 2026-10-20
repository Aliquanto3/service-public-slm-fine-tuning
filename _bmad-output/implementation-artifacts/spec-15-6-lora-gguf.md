---
title: 'LoRA GGUF et --lora-scaled (story 15.6, N6)'
type: 'feature'
created: '2026-10-20'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context: ['{project-root}/_bmad-output/planning-artifacts/stories-epic-15-nuit-2026-10-20.md']
warnings: []
deferred: []
---

<intent-contract>

## Intent

**Problem:** l'évaluation d'un adaptateur passe par une fusion F16 puis un Q4_K_M (30 min, 3 Gio) : impossible de comparer vite plusieurs échelles d'adaptateur sur la base Q4_K_M officielle.

**Approach:** convertir l'adaptateur PEFT en LoRA GGUF (`convert_lora_to_gguf.py` du tag b11429) sans fusion, et servir la base Q4_K_M avec `--lora-scaled`, l'échelle étant choisie à l'évaluation et à la mesure.

## Boundaries & Constraints

**Always:** run d'export immuable (`runs/export-lora/<id>`, `adaptateur-lora.gguf`, `export.json`, SHA-256) ; échelle (défaut 1.0) et adaptateur consignés dans la référence du modèle (`lora:<id>@<échelle>`), dans `run.json` (`config.lora`, `serveur.lora`) et dans `measure` ; template et GGUF de la base inchangés (`base:<slug>` q4_k_m).

**Never:** DoRA, rsLoRA (échelle alpha/sqrt(r)), PiSSA non converti, `modules_to_save` ou embeddings : refus clair avant tout run. Pas de LoRA sur `f16`, ni au banc (`bench`). Aucune conversion réelle lancée ici.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Export | `export lora --depuis <train>` | run `export-lora` complet, contrôles `general.type = adapter` et architecture = base Q4_K_M, sonde de chargement (`--lora-scaled`, `/lora-adapters`) | non convertible : `ConfigurationInvalide`, aucun run ; sonde non valide : `degrade` |
| Évaluation | `eval run --modele lora:<id> --echelle-lora 0.5` | `modele_ref = lora:<id>@0.5`, serveur base Q4_K_M + `--lora-scaled adaptateur-lora.gguf:0.5` | échelle contradictoire, <= 0, ou hors `lora:` : usage (code 2) |
| Sans échelle | `--modele lora:<id>` | `@1` normalisé | n/a |
| Mesure | `measure run --modele lora:<id> --echelle-lora 0.5` | RAM/latence base + LoRA, composant `lora` compté | idem |

</intent-contract>

## Code Map

- `src/slmsp/inference/serveur.py` -- `Lora`, `ServeurLlama(lora=)`, `commande_conversion_lora`, `convertir_lora_vers_gguf`.
- `src/slmsp/train/export.py` -- `controler_lora_convertible`, `exporter_lora`.
- `src/slmsp/cli/export.py` -- `export lora`, `controler_lora`, `sonder_lora`.
- `src/slmsp/evaluation/modele_ref.py` -- `lora:`, `composer_lora`, `echelle_lora_de`.
- `src/slmsp/core/schemas/run.py` -- motif `ModeleRef`. `cli/eval.py`, `cli/measure.py`, `harness/assemblage.py`, `evaluation/assemblage.py|generation.py` -- échelle et adaptateur transmis.
- `config/llamacpp.toml` -- SHA-256 de `src/convert_lora_to_gguf.py`.

## Auto Run Result

Tests ciblés : `tests/inference`, `tests/train`, `tests/evaluation`, `tests/measure`, `tests/harness`, `tests/benchmarks`, `tests/core`, `tests/compare`, `tests/cli`, architecture : verts ; ruff, format, contrôle rapide verts.

Vérifié dans les sources b11429 : script `src/convert_lora_to_gguf.py` (`--base`, `--outfile`, `--outtype f32|f16|bf16|q8_0|auto`, `lora_path` positionnel) ; `--lora-scaled FNAME:SCALE` coupe sur `:`. Dépendances du script (torch, transformers, numpy) présentes dans le venv ; `gguf` vient de `src/gguf-py` via `PYTHONPATH`. `--dry-run` du script validé sur `20261020-125424-m1-qlora-minicpm5-2b-v18-82ef` (588 tenseurs, 50,2 Mo).

Décisions : (1) un chemin Windows contient `:` : le serveur est lancé avec `cwd` = dossier du LoRA et `--lora-scaled <nom>:<échelle>` ; (2) l'échelle fait partie de la référence (`lora:<id>@<échelle>`) pour que reprise, notation et `eval comparer` voient deux échelles comme deux modèles ; (3) LoRA F16 ; (4) sonde de chargement en variante `--variante` (échelle 1.0), non valide : run `degrade`. À confirmer par Anaël : la forme `lora:<id>@<échelle>` du `modele_ref` (schéma `ModeleRef` étendu).

Reports : `bench` (`slmsp bench` refuse `lora:`), `eval comparer` regroupe par run (pas de regroupement par adaptateur), `compare/chargement.py` ignore les refs `lora:`.
