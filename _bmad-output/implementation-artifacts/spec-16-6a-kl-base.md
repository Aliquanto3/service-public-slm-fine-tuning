---
title: 'Régularisation KL vers la base (auto-distillation) dans l entraîneur'
type: 'feature'
created: '2026-10-21'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context: ['{project-root}/_bmad-output/planning-artifacts/stories-epic-16-derive-et-confirmation.md']
warnings: []
deferred: []
---

<intent-contract>

## Intent
Retenir l'adaptateur QLoRA près de la base pendant l'entraînement : perte = entropie croisée + `kl_base` × KL(élève ‖ base) par token de réponse. Validé par Anaël le 21/10 (0 €, aucune donnée nouvelle, D1 inchangé).

## Boundaries
- `kl_base = 0` (défaut) : `SFTTrainer` tel quel, arguments et `run.json` identiques aux runs d'avant.
- QLoRA seulement : `RunConfig` refuse `kl_base > 0` pour toute autre méthode (Unsloth, ORPO compris), `creer_entraineur` aussi (défense en profondeur).
- Aucun entraînement réel dans la story : l'essai de 5 pas est lancé par l'orchestrateur.

</intent-contract>

## Réalisation
- `train/config.py` : `HyperParametres.kl_base` (≥ 0, défaut 0) et `kl_temperature` (> 0, défaut 1) ; refus hors `qlora`.
- `train/kl_base.py` : `somme_kl` (positions t → label t + 1, labels ≠ `IGNORE`, float32 sur ces seules positions, `kl_div(log_q, log_p, log_target=True)` × T²) ; `classe_entraineur_kl(SFTTrainer, torch)` : `compute_loss` = entropie croisée de `super()` + passe de la base sous `torch.no_grad()` et `disable_adapter()` (aucune copie de poids) ; KL normalisée comme l'entropie croisée du `Trainer` (`num_items_in_batch` si `model_accepts_loss_kwargs`, sinon tokens du micro-lot) ; `log` ajoute `entropie_croisee` et `kl` (moyennes par token des micro-lots depuis le dernier log) et écrit `{"evenement": "perte", "pas", "perte", "entropie_croisee", "kl", "kl_base"}` dans `metriques.jsonl`.
- `train/methodes.py` : `loss_type = "nll"` quand `kl_base > 0` (la perte `chunked_nll` de TRL ne rend pas les logits) ; `creer_entraineur(kl=, kl_temperature=, journal=)`.
- `train/run.py` : passage des hyperparamètres et du journal ; `_toml_resolu` retire `kl_base`/`kl_temperature` au défaut (reprise des runs d'avant), les garde toutes deux sinon (manifeste `run.json`).
- `compare` : `Entrainement.kl_base` lu du TOML résolu ; `compare comparatif` affiche « (qlora, KL base 0.1, T 1, run …) », rendu inchangé sans KL.
- `config/runs/m1-qlora-minicpm5-2b-v18-kl-essai.toml` : essai de 5 pas, campagne à part.

## Tests
`tests/train/test_kl_base.py` (14, dont 1 `lent` : vrai `SFTTrainer` de TRL, 2 pas CPU, KL nulle au pas 1 avec adaptateur neuf) : KL nulle élève = base et adaptateur neuf, masque et décalage causal, T², perte = CE + poids × KL, gradient sur LoRA seul, normalisation `num_items_in_batch`, journal, `kl_base = 0` → `SFTTrainer` exact et arguments identiques, refus hors QLoRA (config, entraîneur, run Unsloth), manifeste. `tests/compare/test_comparatif.py::test_kl_vers_la_base_affichee`. Ciblés : `tests/train tests/compare tests/core` verts (1194).

## Auto Run Result
- Décision : facteur T² sur la KL (convention de distillation ; sans effet à T = 1). Réversible.
- Décision : la passe de la base garde le mode `train` du modèle (dropout LoRA désactivé avec l'adaptateur ; dropout de la base nul dans les modèles visés).
- Décision : « QLoRA seulement » lu strictement (`methode = "qlora"`) ; dora, rslora, lora, pissa refusés aussi (pissa modifie la base : `disable_adapter` n'y rendrait pas la base). Extension possible plus tard.
- Décision : l'entropie croisée journalisée est ramenée à une moyenne par token du micro-lot (`perte_ce × dénominateur / n`), puis moyennée entre micro-lots : diagnostic, pas la perte optimisée.
- Surcoût attendu : une passe avant de plus sans gradient, plus les logits complets des deux passes (perte `nll` au lieu de `chunked_nll`) : VRAM des logits (longueur × vocabulaire) à mesurer sur l'essai de 5 pas, risque d'OOM à 8192 tokens sur 6 Go. **À confirmer par Anaël** si l'essai sature la VRAM (piste : calcul par tranches de positions).
- Effet de bord : un `.venv` vide créé par erreur dans le worktree (`uv run --no-sync`), ignoré par git, suppression refusée par le classifieur : à supprimer à la fin du run.
