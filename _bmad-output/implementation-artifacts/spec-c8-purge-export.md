---
title: 'Purge des intermédiaires d''export et contrôle d''espace (story C8)'
type: 'feature'
status: 'review'
---

## Intent

Le disque a saturé deux fois : chaque export garde `hf-f16/` et `modele-f16.gguf` (7 à 10 Go) en plus du Q4_K_M. Purge autorisée par Anaël pour les runs notés ; Q4_K_M, `mmproj-f16.gguf` et runs d'entraînement gardés.

## Réalisé

- `slmsp export ... --purger-intermediaires` : après un export complet et des sondes valides, `train.purge.purger_apres_export` supprime `hf-f16/` et `modele-f16.gguf` si le Q4_K_M est présent et non vide ; événement `purge` ajouté à `log.jsonl` (runs immuables).
- `slmsp export purger --depuis <export_run_id> [--forcer-non-note]` : refus sans notation (`runs/eval-notation/*` avec `modele_ref = ft:<export_run_id>`) ou sans Q4_K_M ; affiche l'espace libéré. `--tous-notes [--dry-run]` : tous les exports notés.
- Contrôle d'espace avant export : `[export]` de `config/entrainement.toml` (`facteur_espace`, défaut 3 ; `espace_libre_go` fixe, prioritaire). Refus `EspaceInsuffisant` avec la commande de purge suggérée.
- Fichiers : `src/slmsp/train/purge.py`, `train/config.py`, `train/export.py`, `cli/export.py`, `tests/train/test_purge.py`, `tests/train/test_export.py`.

## Auto Run Result

- Décisions : `--purger-intermediaires` ne exige pas de notation (choix explicite de l'opérateur) ; facteur par défaut passé de 2,4 à 3 (test réaligné 240 vers 300) ; `export purger` est une action positionnelle de `export` (`--depuis` y désigne l'export, pas le run d'entraînement). À confirmer par Anaël : le facteur 3 et la purge de l'option sans notation.
- Report : après purge, `ft:<id>` en `f16` n'est plus résoluble (seul le Q4_K_M reste évaluable) ; le SHA du F16 reste dans `export.json`.
