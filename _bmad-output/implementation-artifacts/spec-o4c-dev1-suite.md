---
title: 'O4c — suite de dev1 après la contre-vérification croisée'
type: 'bugfix'
created: '2026-10-20'
status: 'review'
context: ['{project-root}/_bmad-output/implementation-artifacts/spec-o4-jeu-dev.md']
warnings: []
deferred: []
---

## Intent

**Problème :** la contre-vérification croisée de dev1 (DeepSeek V4 Pro, GLM-5.3) a laissé 54 items `incomplet` (52 « glm : pas de verdict valide », 2 erreurs d'appel DeepSeek sur CR-509 et CR-516) et 30 `rejete`. Règles 3 et 4 de `spec-o4-jeu-dev.md` : un item jugé ambigu ou incohérent par l'un des deux juges est écarté, ou corrigé puis revérifié par les deux.

**Approche :** diagnostiquer les verdicts manquants dans le journal des juges tiers et corriger l'outil ; trier les 30 rejets (corriger l'item ou contester un rejet infondé, avec justification) ; réassembler, contrôler le gel et la disjonction. Aucun appel payant : l'orchestrateur relance la vérification.

## Diagnostic GLM (journal `appels-juges-tiers.sqlite`, sessions `jeu-croise-*`)

`ouvrir_appelant` n'envoyait ni `reasoning`, ni `temperature`, ni le schéma : seulement `response_format: json_object`. Sans borne d'effort, GLM a raisonné jusqu'à `max_tokens` : 50 sorties vides, `finish_reason: length`, 8 000 tokens. Les 2 autres sont des sorties `stop` illisibles : `{}` et du texte incohérent. Les 4 erreurs DeepSeek (CR-509, CR-516, deux tentatives chacune) sont des dépassements du délai de lecture, à 5 minutes d'intervalle. Le juge tiers de notation (`JugeTiers._parametres`, effort `low`, `json_schema`) n'a été coupé que 4 fois sur 620 appels GLM.

## Livré

- `eval/outils/verifier_jeu_croise.py` :
  - `parametres_appel(config)` reprend la configuration de `juges.toml`, comme `JugeTiers._parametres` : température, `reasoning.effort`, schéma strict `SCHEMA_VERDICT` (ou `json_object` selon `format_reponse`) et `require_parameters`.
  - Une relance corrective (`RELANCES_MAX = 1`) après une sortie sans verdict valide.
  - Consigne précisée (`VERSION_PROMPT = 2`, champ `version_prompt` des verdicts) : la grille est portée par les clés de notation de chaque Tâche, la source inclut le texte fourni en entrée, et une Tâche de rédaction admet par nature d'autres formulations, ce qui ne rend pas l'item « ambigu ».
  - Pour un item `incomplet` inchangé, seuls les juges sans verdict valide sont rappelés, et seulement si la version de la consigne est la même.
  - Un rejet contesté (`eval/construction/<v>/contestations.jsonl` : `item_id`, `item_sha256`, `justification`) est revérifié une seule fois par les deux juges (`apres_contestation`).
- `eval/outils/construire_jeu.py` : `contestations.jsonl` est un fichier annexe et n'est pas lu comme un brouillon.
- Items, en `version_item` 2, chacun avec un verdict de construction O4c dans `verification/` :
  - 13 rejets corrigés : Q-502, Q-503, Q-507, Q-518 et Q-519 (extraits complétés des passages élidés qui portent les faits de la référence, relus dans les chunks) ; NR-505 (parenthèse sans source retirée) ; NR-511 (signature inventée) ; CR-504 (responsable « non précisé ») ; CT-503 (élément « prévenir en cas d'empêchement » ajouté à l'entrée) ; LC-520 (informations à conserver complétées) ; RE-503 et RE-515 (public de la consigne rendu cohérent avec les points clés) ; CO-516 (coquille de la source « délais de prescriptions » corrigée hors faute, positions recalculées).
  - 4 items `incomplet` dont le grief DeepSeek était fondé, corrigés aussi : Q-504, Q-511 et Q-512 (extraits complétés) ; CT-510 (éléments obligatoires alignés sur l'entrée).
- 17 rejets contestés et maintenus tels quels, justification dans `contestations.jsonl` : CR-506, CR-507, CR-513, CT-513, CT-515, LC-504, LC-506, NR-506, NR-512, NR-516, NR-517, NR-519, NR-520, RE-504, RE-513, RE-516 et RE-518. Ce sont des « ambigu » attribués à une rédaction ouverte, une « grille absente » alors qu'elle est portée par `points_cles_reference`, un fait présent dans l'entrée ou le chunk cité, et un décompte de dates juste.
- `eval/jeu/dev1/items.jsonl` réassemblé (SHA-256 `256a26ce…`). `eval gel --version dev1 --verifier-seulement` : 0 erreur, 0 écart. Disjonction (items du worktree contre les données du dépôt principal) : 0 conflit.

## Auto Run Result

Statut : review. Tests ciblés : `tests/eval_outils`, `tests/judge`, `tests/evaluation`.

À revérifier, 84 items par les deux juges : 50 `incomplet`, 17 modifiés et 17 contestés. Les anciens verdicts n'ont pas de `version_prompt`, donc aucun n'est repris. Commande de l'orchestrateur : `python eval/outils/verifier_jeu_croise.py verifier --version dev1 --juges deepseek,glm`. Coût estimé : DeepSeek à environ 0,0075 $ par appel et GLM à environ 0,002-0,004 $ avec un effort `low`, soit environ 1 $ (pire cas avec relances : environ 2 $).

Décisions prises seul :
- Consigne de vérification précisée (version 2), sans exemple de réponse. Les 76 items retenus l'ont été avec la consigne 1, plus stricte sur « ambigu », et ne sont pas revérifiés. **À confirmer par Anaël.**
- Un rejet contesté puis confirmé par la revérification reste rejeté : il n'y a pas de seconde contestation automatique.
- Quand l'extrait d'une Q élidait un fait présent dans la fiche, il a été complété plutôt que la référence amputée. Q-518 : la phrase « Ils ne sont pas librement accessibles. » a été omise de l'extrait.
- LC-509, LC-516, LC-517 et CO-514 (`incomplet`, griefs DeepSeek infondés ou erronés : « lieu de résistance » et « passeport » sont absents de l'item) n'ont pas été modifiés : ils seront revérifiés avec la consigne 2.

Reports : gel `relu-llm` après la revérification. Le rapport de vérification croisée n'est pas intégré au MANIFEST (report O4b toujours ouvert).
