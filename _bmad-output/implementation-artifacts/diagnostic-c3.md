# Diagnostic C3 : export M3 DoRA Qwen3.5-0.8B

- Adaptateur 1f18 sain : 558 tenseurs, aucun NaN/Inf (bf16), PEFT 0.21.2, torch 2.14.1. Magnitudes de `in_proj_qkv` : min 0,0015, max 3,2.
- Fusion déjà en fp32 (`torch_dtype=float32`) : le dtype n'est pas en cause. Norme DoRA calculée sur `dim=1` d'un poids (sortie, entrée) : bon axe.
- Cause : la base bf16 `layers.0.linear_attn.in_proj_qkv.weight` (6144x1024) a 14 lignes exactement nulles (canaux morts, ex. 397, 423, 438). Pour DoRA, `W' = m * (W + sBA) / ||W + sBA||` : la norme de ces lignes vaut 0, donc `m/0 = inf`, puis `inf * 0 = NaN`.
- Les M1 QLoRA ne divisent pas par cette norme : ils s'exportent.
- Correctif : `norme_dora_sure()` (export.py) ramène à 1 les normes nulles pendant `merge_and_unload` ; la ligne reste nulle, comme dans la base. Test unitaire sur couche factice (`tests/train/test_export_dora.py`), qui reproduit aussi le NaN sans garde.
- Export réel du run 1f18 réussi : run d'export `20261020-075847-ft-qwen3.5-0.8b-e69a` (sondes outils et vision valides).
- Réserve : l'entraînement 4 bits a pu voir ces canaux avec une norme non nulle après quantification ; l'écart est à vérifier à la notation (non lancée).
