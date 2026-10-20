"""Purge des intermédiaires d'un export (story C8).

Un export garde `hf-f16/` et `modele-f16.gguf` (7 à 10 Go) en plus du Q4_K_M. Pour un export
**noté** (une notation `runs/eval-notation/*/run.json` référence `ft:<export_run_id>`), ces
intermédiaires ne servent plus : on les supprime, le Q4_K_M et le run restent. Les runs sont
immuables : la purge ajoute un événement `purge` à `log.jsonl`, sans réécrire un fichier.
"""

from __future__ import annotations

import os
import shutil
import stat
from collections.abc import Callable
from pathlib import Path
from typing import Final

from slmsp.core.artefacts import Run, ouvrir_run
from slmsp.core.erreurs import SlmspError
from slmsp.train.export import DOSSIER_FUSION, NOM_F16, NOM_LOG, NOM_Q4, TYPE_RUN

INTERMEDIAIRES: Final = (DOSSIER_FUSION, NOM_F16)
"""Noms supprimés ; `mmproj-f16.gguf` (sonde vision) et le Q4_K_M sont gardés."""
TYPE_NOTATION: Final = "eval-notation"


class PurgeRefusee(SlmspError):
    """Purge refusée (Q4_K_M absent, export non noté)."""


def q4_valide(dossier: Path) -> bool:
    """Le Q4_K_M est présent et non vide."""
    q4 = dossier / NOM_Q4
    return q4.is_file() and q4.stat().st_size > 0


def _octets(chemin: Path) -> int:
    if chemin.is_file():
        return chemin.stat().st_size
    return sum(f.stat().st_size for f in chemin.rglob("*") if f.is_file())


def octets_intermediaires(dossier: Path) -> int:
    """Taille des intermédiaires encore présents sous `dossier`."""
    return sum(_octets(dossier / nom) for nom in INTERMEDIAIRES if (dossier / nom).exists())


def exports_notes(racine: Path) -> dict[str, list[str]]:
    """`{export_run_id: [notation_run_id, ...]}` d'après `modele_ref` des notations."""
    notes: dict[str, list[str]] = {}
    for dossier in sorted((racine / "runs" / TYPE_NOTATION).glob("*")):
        try:
            ref = ouvrir_run(dossier.name, racine=racine).manifeste.modele_ref
        except (SlmspError, ValueError):
            continue  # manifeste illisible : ne référence aucun export
        if isinstance(ref, str) and ref.startswith("ft:"):
            notes.setdefault(ref[3:], []).append(dossier.name)
    return notes


def _rmtree_force(chemin: Path) -> None:
    def retirer(fonction: Callable[..., object], nom: str, _info: object) -> None:
        os.chmod(nom, stat.S_IWRITE)  # fichier en lecture seule (Windows)
        fonction(nom)

    shutil.rmtree(chemin, onexc=retirer)


def purger(
    run: Run, *, notations: list[str], forcer_non_note: bool = False, dry_run: bool = False
) -> int:
    """Supprime les intermédiaires de l'export `run` ; renvoie les octets libérés.

    Refus (`PurgeRefusee`) : Q4_K_M absent ou vide ; export non noté sans `forcer_non_note`.
    `dry_run` : calcule sans supprimer ni journaliser.
    """
    if run.type != TYPE_RUN:
        raise PurgeRefusee(f"{run.run_id} n'est pas un run d'export")
    if not q4_valide(run.dossier):
        raise PurgeRefusee(f"{run.run_id} : {NOM_Q4} absent ou vide, rien n'est supprimé")
    if not notations and not forcer_non_note:
        raise PurgeRefusee(
            f"{run.run_id} : aucune notation ne référence ft:{run.run_id} "
            "(--forcer-non-note pour purger quand même)"
        )
    presents = [nom for nom in INTERMEDIAIRES if (run.dossier / nom).exists()]
    octets = octets_intermediaires(run.dossier)
    if dry_run or not presents:
        return octets
    for nom in presents:
        cible = run.dossier / nom
        if cible.is_dir():
            _rmtree_force(cible)
        else:
            cible.unlink()
    run.ajouter_jsonl(
        NOM_LOG,
        {
            "evenement": "purge",
            "supprimes": presents,
            "octets_liberes": octets,
            "notations": notations,
            "forcee": not notations,
        },
    )
    return octets


def purger_depuis(
    export_run_id: str, *, racine: Path, forcer_non_note: bool = False, dry_run: bool = False
) -> int:
    """`purger` pour l'export `export_run_id` (notations lues sous `racine`)."""
    run = ouvrir_run(export_run_id, racine=racine)
    return purger(
        run,
        notations=exports_notes(racine).get(export_run_id, []),
        forcer_non_note=forcer_non_note,
        dry_run=dry_run,
    )


def purger_apres_export(run: Run) -> int:
    """Purge immédiate d'un export qui vient de réussir (`--purger-intermediaires`).

    Le Q4_K_M est contrôlé par `purger` ; le critère « noté » ne s'applique pas : l'option
    est un choix explicite de l'opérateur.
    """
    return purger(run, notations=[], forcer_non_note=True)


def exports_a_purger(racine: Path) -> list[tuple[str, int]]:
    """Exports notés, Q4_K_M valide, intermédiaires présents : `(run_id, octets)`."""
    resultat: list[tuple[str, int]] = []
    for export_id in sorted(exports_notes(racine)):
        dossier = racine / "runs" / TYPE_RUN / export_id
        if dossier.is_dir() and q4_valide(dossier) and (octets := octets_intermediaires(dossier)):
            resultat.append((export_id, octets))
    return resultat


__all__ = [
    "INTERMEDIAIRES",
    "PurgeRefusee",
    "exports_a_purger",
    "exports_notes",
    "octets_intermediaires",
    "purger",
    "purger_apres_export",
    "purger_depuis",
    "q4_valide",
]
