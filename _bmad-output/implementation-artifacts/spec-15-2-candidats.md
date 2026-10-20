---
title: 'Candidats multiples et juge croisé Kimi (story 15.2, O2)'
type: 'feature'
created: '2026-10-20'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context: ['{project-root}/_bmad-output/implementation-artifacts/spec-o3-selection.md']
warnings: []
deferred:
  - 'RE : aucune grille de données (config/prompts/juge-donnees/) : `data juger` ne note que CR, LC, CT. Les candidats RE sont produits mais ne peuvent pas être jugés ; 15.3 (ou une story de grille RE) doit trancher.'
  - 'Tarif `moonshotai/kimi-k2` provisoire et prudent (1,0 / 3,0 $/Mtok), non relevé : à renseigner par Anaël après `slmsp eval juges-tiers --verifier`.'
---

<intent-contract>

## Intent

**Problem:** la sélection de cibles (O3) a besoin de plusieurs candidats par entrée, jugés par un juge d'une autre famille que le générateur.

**Approach:** `slmsp data candidats` produit `candidats.jsonl` (Mistral existant, base locale par température, DeepSeek pour LC) ; `slmsp data juger --candidats RUN --juge {deepseek,kimi}` note chaque candidat.

## Boundaries & Constraints

**Always:** contrat de sortie de `spec-o3-selection.md` (aucun texte dans `candidats.jsonl`, texte relu dans son journal) ; conversation d'entraînement exacte pour les candidats locaux et DeepSeek ; sortie tronquée journalisée mais jamais candidate (C2) ; run idempotent et reprenable ; budget OpenRouter réservé avant chaque appel (usage `generateur-openrouter`) ; D1 (aucun texte rédigé).

**Never:** appel payant ou génération réelle en test ; modifier le format de verdict O1 au-delà de l'ajout du champ `juge` ; implémenter la sélection (15.3).

</intent-contract>

## Contrat de sortie (pour 15.3)

`runs/data-candidats/<run_id>/candidats.jsonl`, une ligne par candidat : `session_id`, `candidat_id` (`mistral:<appel_id>`, `slm:<appel_local_id>`, `openrouter:<appel_id>`), `source` (`mistral`, `slm:<slug>`, `openrouter:<modèle>`), `tache`, `temperature`, `graine` (nuls pour Mistral), `cle` (clé de reprise), `rang`. `ecartes.jsonl` : candidats exclus (`tronquee`, `interrompue`, `vide`, `non_texte`, `contexte`) avec `appel_local_id`/`appel_id`. `run.json` : `generate_run_id`, `build_run_id`, `jeu_sft_version`, `base`, `temperatures`, `graine`.
Verdicts : `runs/data-juger/<run_id>/verdicts.jsonl`, jointure par `(session_id, candidat_id)` ; chaque ligne porte `juge` (identifiant du modèle) ; `run.json` porte `juge_nom` et `origine: candidats`. Un même candidat jugé par deux juges donne deux runs.

## Code Map

- `src/slmsp/data/candidats.py` : `lancer_candidats`, `candidats_depuis_run`, `texte_candidat` (relecture SHA-256 du journal local ou OpenRouter, lecteur `data`).
- `src/slmsp/data/juge_donnees.py` : `lancer_jugement(config_run=…)`, champ `juge` des verdicts.
- `src/slmsp/data/config.py`, `config/donnees.toml` : `[candidats]`, `[juge_donnees.juges.kimi]`, `JugeDonneesConfig.pour_juge`.
- `src/slmsp/core/artefacts.py` : le lecteur `data` lit `generations-locales.sqlite` et `appels-generateur-openrouter.sqlite` (lecture seule, AD-24 ; pris sur le périmètre de 15.3 règle 6 car `data juger` en a besoin).
- `src/slmsp/cli/data.py` : `data candidats`, `data juger --candidats --juge`.
- `config/tarifs.toml`, `config/juges.toml` : entrée `moonshotai/kimi-k2` (juge tiers `kimi`).
- Tests : `tests/data/test_candidats.py`.

## Auto Run Result

- Décisions prises seul : (1) Kimi = `moonshotai/kimi-k2`, aucun Kimi dans la config ni la liste blanche : **à confirmer par Anaël**, tarif provisoire à renseigner ; pas de `reasoning` envoyé, et le schéma JSON strict de O1 (`response_format`) est à valider au premier appel réel (provider Kimi sur OpenRouter). (2) Accès `data` aux deux journaux ajouté ici (avancé de 15.3). (3) Défaut `--variante cuda` (qualité des candidats). (4) Aucune génération DeepSeek si la ligne a des outils (LC n'en a pas).
- Reports : RE sans grille de jugement (voir `deferred`) ; la ligne nettoyée (`nettoyage`) peut différer du texte Mistral journalisé : `mistral:<appel_id>` est jugé sur le texte du journal, pas sur la ligne nettoyée.
