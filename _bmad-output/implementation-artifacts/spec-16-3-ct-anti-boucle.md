---
title: 'CT : prompts d''entraînement alignés et garde-fou anti-boucle (story 16.3)'
type: 'feature'
created: '2026-10-21'
status: 'review'
review_loop_iteration: 0
followup_review_recommended: false
context:
  - '{project-root}/_bmad-output/planning-artifacts/stories-epic-16-derive-et-confirmation.md'
  - '{project-root}/_bmad-output/implementation-artifacts/diagnostic-d0.md'
warnings: []
deferred:
  - summary: 'Build v21 non produit : aucune formulation de consigne de libellés d''origine non-Claude vérifiable (D1)'
    evidence: 'config/prompts/ (taches, generateur, juge-donnees) sans consigne de libellés ; « avec exactement ces libellés » vient des items dev1/v1.x rédigés par Claude (eval/construction/dev1/README.md) et serait de plus une fuite du Jeu ; [alignement.consignes_agent] de config/donnees.toml est rédigé par Claude'
    severity: 'bloquant pour 16.6'
  - summary: 'Application : pas d''avertissement affiché pour Fin(raison="boucle")'
    evidence: 'src/slmsp/app/ui/js/composants/reponse.js ne traite que « longueur » ; texte d''interface à valider par Anaël'
---

<intent-contract>

## Intent

**Problem:** 13/20 sorties CT de v18 bouclent dans le bloc d'en-tête jusqu'à 1024 tokens (D0 (b)) ; 20/20 consignes CT d'évaluation imposent des libellés, 0/30 prompts CT d'entraînement.

**Approach:** (1) garde-fou anti-boucle déterministe dans le Harnais (`[anti_boucle]` de `config/harnais.toml`), commun à l'évaluation et à l'application ; (2) commande `data build --aligner-ct` qui ajoute aux prompts CT une consigne de libellés fournie de l'extérieur, libellés extraits de la cible Mistral de chaque ligne.

## Boundaries & Constraints

**Always:** aucune pénalité de répétition ; sortie non bouclante relayée à l'identique (mêmes `Jeton`, même ordre) ; coupure avant la ligne de trop, `Fin(raison="boucle")` ; cibles jamais réécrites ; formulation et origine consignées au MANIFEST et revérifiées au chargement.

**Never:** formulation rédigée par Claude dans le code, la config ou les tests (fixtures `<formulation-factice>`) ; incrément de la version du harnais (porté par 16.2) ; build v21 réel par un sous-agent.

## I/O & Edge-Case Matrix

| Scenario | Input / State | Expected Output / Behavior | Error Handling |
|----------|--------------|---------------------------|----------------|
| Ligne répétée | même ligne non vide > `repetitions_ligne_max` | texte jusqu'au début de la ligne de trop, `Fin(boucle)` | flux amont fermé |
| Boucle sans saut de ligne | part de 4-grammes répétés > seuil sur la fenêtre | coupure au début de la ligne en cours (jamais avant l'émis) | — |
| Lignes sans alphanumérique | `| --- |`, `***` répétés | ignorées | — |
| Section absente | `[anti_boucle]` absent | garde-fou inactif | — |
| Alignement | ligne CT avec libellés | `Consigne :\n<consigne> <formulation rendue>\n\n…` | ligne CT sans « Consigne : » → `ManifesteInvalide` |
| Refus | formulation sans `{libelles}`, multi-lignes, origine vide, jeu déjà aligné/restreint/sélectionné, aucune ligne CT | aucune version créée | `ManifesteInvalide` (CLI : USAGE) |

</intent-contract>

## Code Map

- `src/slmsp/harness/anti_boucle.py` -- `DetecteurBoucle` (incrémental, pur), `borner_boucles` (flux), `point_de_coupure` (rejeu)
- `src/slmsp/harness/config.py` -- `ConfigAntiBoucle`, champ `anti_boucle`
- `src/slmsp/harness/service.py` -- `_flux` enveloppe le traitement dans `borner_boucles`
- `src/slmsp/core/evenements.py` -- `Fin.raison` admet `boucle` ; `taches/compte_rendu.py` : gravité 1
- `config/harnais.toml` -- section `[anti_boucle]` (actif, 8 lignes, fenêtre 120 mots, 4-grammes, 0,95)
- `src/slmsp/core/alignement_ct.py` -- extraction des libellés, alignement, vérification
- `src/slmsp/data/alignement_ct.py`, `src/slmsp/cli/data.py` -- `data build --aligner-ct`
- `src/slmsp/core/schemas/entrainement.py`, `src/slmsp/train/chargement.py` -- bloc `alignement_ct`, `controler_alignement_ct`
- `outils/rejouer_anti_boucle.py` -- rejeu hors ligne sur un run `eval-generation`

## Verification

- `tests/harness/test_anti_boucle.py` (22), `tests/data/test_alignement_ct.py` (20).
- Rejeu (lecture seule) : `uv run python outils/rejouer_anti_boucle.py <run>`.

## Auto Run Result

- **Statut : partiel.** Garde-fou livré et calé ; commande de build livrée et testée sur fixtures. **Build v21 non produit** (D1) : aucun gabarit d'origine non-Claude vérifiable ne porte une consigne de libellés (recherche : `config/prompts/taches`, `generateur`, `juge-donnees`, `config/donnees.toml`, items du Jeu). La formulation des items (« avec exactement ces libellés : … ») est rédigée par Claude et appartient au Jeu d'évaluation. **À confirmer par Anaël** : fournir la formulation (une ligne avec `{libelles}`) et son origine.
- Contrôle à blanc en mémoire (rien écrit) sur v18 avec une formulation factice : 30/468 lignes modifiées, toutes CT.
- **Rejeu** (seuils retenus) : v18 `20261020-175424-ft-minicpm5-2b-35b9` : CT 13/20 coupées (les 13 `longueur`), plus CR-517, CR-518, NR-518 (toutes `longueur`) ; Baseline `20261020-163743-minicpm5-2b-f9fc` : 0/160.
- **Décision (à confirmer par Anaël)** : seuils 8 lignes et 0,95. Avec 6 lignes ou 0,6, la Baseline CR-515 (vraie boucle à 1024 tokens : deux lignes répétées 8 et 7 fois) serait coupée aussi ; le critère « aucune sortie de la Baseline » a été appliqué à la lettre.
- Décision : sur coupure, `Fin` sans `usage` ni `urls_inventees` (le `Fin` du modèle n'est pas reçu) ; `generation.tronquee` reste vrai pour `longueur` seulement.
- Décision : un évènement non `Jeton` (Sources, appel d'outil) libère les jetons retenus sans contrôle de la ligne en cours.
- Commande à lancer par l'orchestrateur, formulation validée par Anaël : `slmsp.exe data build --aligner-ct --depuis 20261020-125334-nettoyage-440e --formulation-fichier <fichier> --origine-formulation "<origine>"`.
