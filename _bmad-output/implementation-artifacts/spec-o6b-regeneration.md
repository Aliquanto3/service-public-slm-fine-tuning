---
title: 'O6b — Génération vérifiée, régénération avec les motifs de refus'
type: 'feature'
created: '2026-10-20'
status: 'review'
---

# Spec O6b — Génération vérifiée, régénération

Partie O6b de `spec-o6-generation-verifiee.md` (fait autorité, revue incluse ; règles D1) : une cible CR, LC, CT refusée (contrôles déterministes ou juge O1) est régénérée par Mistral avec le motif du refus, au plus `essais_max − 1` fois, puis écartée. Touche AD-3 (verrous 3, 5, 6 du Générateur).

## Critères de fin (O6b)
- Boucle avec clients simulés : refus des tests → régénération ; refus du juge → idem ; 3 refus → écartée.
- Test D1 : la requête de régénération est exactement le gabarit de correction rempli par les amorces de la session et le bloc rendu des seules phrases fixes, extraits vérifiés et observation filtrée ; amorce de corrections fournie par l'appelant refusée.
- `validate` et `build` acceptent une session régénérée ; son exemple d'entraînement ne contient pas le bloc et garde l'entrée de la session non régénérée.
- Réutilisation sans coût au rejeu ; estimation et plafond Mistral incluant les essais ; verrous AD-3 verts.
- Aucun appel réel ; ruff ; contrôle rapide.

## Auto Run Result

Implémentation du 2026-10-20 (branche `story/o6b-regeneration`), aucun appel réel.

**Fichiers.** `config/prompts/generateur/{cr,lc,ct}-correction.md` (consigne de la Tâche inchangée + paragraphe fixe + `{corrections}`, v1) et `corrections.md` (une phrase fixe par code, deux libellés ; validé par `core.gabarits`) ; `src/slmsp/core/schemas/amorce.py` (provenance `verification`, emplacement `corrections` qui lui est réservé) ; `src/slmsp/mistral/generateur.py` (`MotifCorrection`, `filtrer_motif`, `phrases_corrections`, `amorce_corrections` ; amorce `verification` refusée dans un seed ; corrections d'une autre session refusées) ; `src/slmsp/data/sessions.py` (`ExecuteurSessions.regenerer`) ; `src/slmsp/data/generation_verifiee.py` (`Regeneration`, boucle d'essais, `abandonner`) ; `src/slmsp/data/generate.py` (régénération dans `_executer_plan`, estimation, entrées du run, complément entre seeds) ; `src/slmsp/data/seed.py` + `src/slmsp/cli/data.py` (seed partiel) ; `config/donnees.toml` et `data/config.py` (`essais_max = 3`). Tests : `tests/data/test_regeneration.py` (17), `tests/data/test_seed_partiel.py` (2), `tests/mistral/test_gabarits_generateur.py` et `tests/data/test_generation_verifiee.py` réalignés.

**Flux.** Refus bloquant à l'essai n < `essais_max` → `Regeneration` (motifs bloquants structurés : code, extraits, message du juge pour les codes `juge_*`). `generate` appelle `ExecuteurSessions.regenerer` : le Générateur rend l'amorce de corrections (`corr-<session_id>-e<n>-<sha12>`, consignée dans `amorces-derivees.jsonl`), puis l'appel `*-correction` (CR : transcription gardée). La nouvelle cible est resoumise (contrôles, juge). `verification.jsonl` porte tous les essais ; `ecartees.jsonl` leur nombre ; `brut.jsonl` la seule chaîne retenue, sans l'amorce de corrections (ni `amorce_ids`, ni `amorces_derivees`).

**Bloc de corrections (D1).** Pour chaque motif : `- <phrase fixe du code>` ; `Passages concernés : « … »` (extraits sous-chaînes de la réponse refusée journalisée ou des amorces de la session, 5 au plus, 200 caractères) ; pour un code `juge_*`, `Observation du contrôle : …` (motif du juge sans ses segments entre guillemets ou chevrons absents de ces textes, 300 caractères). Code sans phrase : `ProvenanceInvalide`. Les quatre codes du calibrage v14 (`lc_gain_lisibilite`, `lc_modalite_perdue`, `valeur_absente`, `url_inventee`) et tous les codes des contrôles et du juge ont leur phrase (test).

**Décisions prises seul (solution simple et réversible).**
1. `corrections.md` est un gabarit validé (verrou 6) dont la section Emplacements porte les phrases (`- code : phrase`) ; sa Consigne documente, n'est pas rendue.
2. Seuls les motifs **bloquants** entrent dans le bloc ; le `message` des contrôles déterministes n'y entre jamais (phrase fixe seule).
3. Pas de conversation multi-tour : la requête est un message unique (gabarit de correction), la réponse refusée n'y figure que par ses extraits vérifiés.
4. Motifs consignés dans `verification.jsonl` (essai précédent), pas dans `amorces-derivees.jsonl` (schéma `Amorce` strict, relu par `validate`).
5. Une régénération sans cible (réponse tronquée, provenance) écarte la session (`refus_par = regeneration`, abandon de son motif) ; `cible_illisible` et `juge-non-conclusif` ne sont pas régénérés.
6. La session régénérée est réécrite en fin de file (l'ordre de `brut.jsonl` n'est plus strictement celui du plan pour elle).
7. Estimation Mistral pire cas : chaque session CR, LC, CT compte `essais_max − 1` appels de correction (toutes refusées), entrée majorée de 3 000 caractères ; OpenRouter : pire cas × `essais_max`. Un rejeu complet ne paie rien, mais l'estimation reste au pire cas (ne pas passer `--plafond-estime-mistral 0` avec `essais_max` > 1 sur un run qui peut régénérer).
8. Gabarits de correction et `corrections.md` ajoutés aux entrées du run seulement si `essais_max` > 1 : un run O6a (essais 1) se reprend sans écart d'entrées.
9. `--verifiee --completer-depuis` admet les CR, LC, CT d'un run source **vérifié avec juge** (avant : toujours refusé).
10. **Jeu v17** (hors O6b strict, petit outillage) : `data seed --taches LC --completer-depuis SEED` tire seulement LC (filtre O5) et recopie à l'identique les autres amorces ; `generate --completer-depuis` admet un run d'un autre seed si les amorces de ses sessions reprises sont identiques dans le seed courant. **À confirmer par Anaël** : procédure ci-dessous.

**Procédure v17 (commandes, après la fin du run payant `20261020-082915-generate-1402`).**
1. `slmsp data seed --taches LC --completer-depuis 20261017-111645-seed-b335` (aucun appel ; LC 240 amorces de 195 à 361 mots, le reste recopié).
2. `slmsp data generate --depuis <SEED_LC> --verifiee --taches LC --completer-depuis 20261020-082915-generate-1402 --plafond-estime-mistral 3 --plafond-estime-openrouter 10` (CR, CT vérifiés et autres Tâches repris sans appel ; LC générées, vérifiées, régénérées).
3. `slmsp data validate --depuis <GEN>`, `slmsp data filter --depuis <VAL>`, `slmsp data build --depuis <FILTER> --variante recherche` (v17), puis le nettoyage habituel.
Coûts estimés (80 sessions LC, tarifs prudents) : Mistral ~2 € pire cas (80 appels + 160 corrections au `max_tokens`), ~1 € attendu ; DeepSeek ~9,8 € pire cas (80 × 3 essais), ~2 € attendus. Pas de calibrage gratuit possible sur les nouvelles LC (cibles à générer).

**À confirmer par Anaël.** `lc_gain_lisibilite` bloquant (47 refus v14) : il pilote l'essentiel des régénérations LC et du coût. Procédure v17 et plafonds ci-dessus.

**Reports.** Taux de refus du calibrage non utilisé pour l'estimation (pire cas seulement). Mise à jour de `spec-o6-generation-verifiee.md` (document de décision) laissée à l'orchestrateur.
