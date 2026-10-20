---
title: 'eval composer, routage par tâche (story 15.1)'
type: 'feature'
created: '2026-10-20'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context: []
warnings: []
deferred: []
---

## Intent

**Problem:** comparer un routage par tâche (une base ou un adaptateur par tâche) exige de renoter ; or les verdicts existent déjà dans les runs de notation.

**Approach:** `slmsp eval composer --route TACHE=RUN ... --defaut RUN [--marque deja-consulte]` assemble, sans appel, un run `eval-notation` (phase `composition`) lisible tel quel par `eval comparer`.

## Boundaries & Constraints

**Always:** runs sources en lecture seule ; refus avant toute écriture si une source n'est pas `complet`, est déjà composée, ou diffère par jeu et version, liste d'items, SHA de grille, modèle du juge principal, SHA des prompts de Tâche (entrée `taches` du run de génération).

**Never:** aucun appel au juge ; pas de recalcul de score (Score de Tâche, verdicts et contrôles copiés par Tâche).

## Design

`src/slmsp/evaluation/composition.py` : `composer`, `ErreurComposition`. Le run porte `config.route`, `defaut`, `sources`, `marque`, `empreintes_sources`, `generations_par_tache`. `bootstrap.charger_run` lit ce dernier (générations par Tâche depuis le run de génération de chaque source) ; le recalcul de `comparer` redonne `scores.json`. CLI `eval composer` (code 2 sur refus).

## Verification

`tests/evaluation/test_composition.py` (composition, 6 motifs de refus, lecture par `comparer`, marque, sources intactes, CLI).

## Auto Run Result

Décisions : « ok » = statut `complet` ; source déjà composée refusée (simple, réversible) ; `modele_ref` du run composé = celui du run par défaut (à confirmer par Anaël : un run composé n'a pas de modèle unique) ; pas de `relecture.md` dans le run composé. Report : le jeu de verdicts de runs `partiel-erreur` n'est pas composable.
