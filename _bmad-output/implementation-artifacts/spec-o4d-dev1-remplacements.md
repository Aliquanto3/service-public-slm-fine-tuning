---
title: 'O4d — correction des items de dev1 rejetés par la revérification croisée'
type: 'bugfix'
created: '2026-10-20'
status: 'review'
context: ['{project-root}/_bmad-output/implementation-artifacts/spec-o4-jeu-dev.md', '{project-root}/_bmad-output/implementation-artifacts/spec-o4c-dev1-suite.md']
warnings: []
deferred: []
---

## Intent

**Problème :** la revérification croisée de dev1 (DeepSeek V4 Pro, GLM-5.3, consigne 3) a retenu 123 items et en a rejeté 37 : CR 8, NR 8, RE 6, Q 5, CT 3, RD 3, CO 2, LC 2. Le gel `relu-llm` exige 20 items par Tâche, chacun retenu par les deux juges sur son `item_sha256` courant.

**Approche :** lire les griefs des deux juges, puis corriger chaque item (`version_item` + 1, verdict de construction O4d dans `verification/`) ou le remplacer. Pour CR et NR, chercher d'abord une cause commune. Ensuite réassembler, contrôler la composition et la disjonction. Aucun appel payant : l'orchestrateur relance la revérification.

## Boundaries & Constraints

**Always :** même schéma et même procédé qu'O4b. Les faits d'une référence restent tirés de la source citée. Les extraits complétés sont relus dans les chunks.

**Never :** donnée d'entraînement (D1), modification de v1.0 ou v1.1, plaidoyer adressé aux juges, que ce soit par une note dans l'item ou par `contestations.jsonl`.

## Livré

Les 37 items sont corrigés, aucun n'est remplacé. Composition, difficultés et quotas de `CIBLES_DEV` sont inchangés. 49 items changent d'empreinte : les 37 rejetés et les 12 CR retenus.

- **CR, cause commune (6 rejets sur 8) :** la consigne demandait les « points abordés », mais aucune clé de la grille ne les note (`participants_reference`, `decisions_reference`, `actions_reference`, `pieges`). La consigne devient « participants, décisions, actions (responsable, échéance) ». Le changement porte sur les **20 CR**, pour garder une consigne homogène. CR-518 : la décision « prochain comité le vendredi 2 avril 2027 », annoncée en séance, entre dans `decisions_reference`. CR-511 (synonymes possibles) n'a pas d'autre correction que la consigne.
- **NR, cause commune :** la consigne ou les critères laissaient la forme ouverte, et la référence passait pour l'unique réponse. Les cas : ordre des lignes (NR-517), format des puces (NR-512), démarche de calcul imposée (NR-502), notation de l'heure (NR-503), titres sans contrainte de contenu (NR-516), critères aux libellés différents de la référence (NR-520), courriel sans interdiction d'ajouts (NR-511). Chaque contrainte est désormais écrite dans la consigne ou dans les critères. NR-505 : la référence reprend le libellé de la fiche, « grande médaille d'or ».
- **Q :** Q-503 et Q-511, extraits complétés : « médecin agréé par le procureur de la République », chunk 5 de F2120 ; poursuite du contrat si l'employeur accepte, chunk 1 de F131. Q-515 : le rôle de l'amorce dit qu'elle est restreinte au mandat local, le seul que traite la fiche (l'amorce reste verbatim). Q-519 : « construction ou aménagement sans autorisation », comme la fiche. Q-520 : l'orientation est présentée comme un conseil pratique, non sourcé.
- **CO :** CO-514, « pré-demande » remplace « prédemande » dans l'entrée et dans la référence, positions recalculées. CO-516 : la licence et la note précisent que `fictif` porte sur le texte d'entrée fautif, pas sur la référence réelle (F642).
- **CT :** l'expéditeur est ajouté aux `elements_connus` (CT-507, CT-511, CT-519). CT-507 : la formule d'appel admet « Mesdames, Messieurs, ».
- **LC :** LC-504, la pause est due « soit immédiatement après 6 heures, soit avant ». LC-507 : l'exemple de la piscine dépend de l'impossibilité de la déplacer.
- **RD :** RD-501 et RD-519, la provenance cite l'extrait de la cassette. RD-519 : la référence explique l'adresse à l'ancien nom (« entreprises ») et les critères situent la variante « Géo ». RD-505 : `filter_operator = contains` devient obligatoire, car sans lui le filtre exact ne trouve pas la ligne. Aucune cassette n'est réenregistrée.
- **RE :** RE-501, le point 4 ne garde que la durée de la sauvegarde de justice : la cellule « tutelle » du tableau est vide. RE-510 : « en ligne » pour une naturalisation, cerfa si la demande était sur papier. RE-515 : CCAS et association agréée sont rattachés aux étrangers, comme dans le document. RE-519 : le point 2 est réduit aux 4 étapes, pour 80 mots. RE-502 : la consigne nomme les sujets attendus. RE-520 : le public devient « collège ou lycée ».
- Contrôles :
  - `construire_jeu.py assembler --version dev1` : 160 items, SHA-256 `d8f0ff1c…`, 0 exclu.
  - `slmsp eval gel --version dev1 --verifier-seulement` : 0 erreur, 0 écart.
  - Disjonction des items du worktree contre les données du dépôt principal (v1.0, v1.1, `data/train/v*` dont v17 et v18, amorces seed) : 0 conflit.
  - `tests/eval_outils/test_items_dev1.py` contre les instantanés réels (`SLMSP_EVAL_SOURCES`) : 97 tests passés.

## Auto Run Result

Statut : review. Tests ciblés `tests/eval_outils` et `tests/evaluation` : 1097 passés, 300 ignorés.

Revérification (orchestrateur, payante) : `python eval/outils/verifier_jeu_croise.py verifier --version dev1 --juges deepseek,glm`. Seuls les 49 items à empreinte nouvelle sont rappelés, soit 98 appels : environ 0,5 $, 1 $ au pire avec une relance par appel. Suivent `python eval/outils/construire_jeu.py assembler --version dev1`, puis `slmsp eval gel --version dev1 --statut relu-llm --graine <g>`.

Décisions :
- Corriger plutôt que remplacer : chaque grief était corrigeable sans changer la source. Aucun nouvel identifiant, aucune nouvelle cassette.
- **À confirmer par Anaël :** la consigne CR de dev1 ne demande plus les « points abordés », alors que celle de v1.1 les demande encore. La grille v1.1 ne les note pas non plus, donc v1.1 porte le même décalage. Le changement est réversible : il suffit de remettre l'ancienne consigne, et les 20 CR seront revérifiés.
- Consigne CR appliquée aux 20 items, y compris les 12 retenus, pour garder un jeu homogène. Ces 12 seront revérifiés.

Reports : si la revérification rejette encore un item, le remplacer par un nouvel item tiré d'une source réelle (identifiants 521 et suivants). L'écart de consigne CR entre dev1 et v1.1 reste à trancher pour v1.1 : hors périmètre, jeu gelé.
