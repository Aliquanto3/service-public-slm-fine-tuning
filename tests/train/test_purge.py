"""Purge des intermédiaires d'export et contrôle d'espace (story C8).

Dossiers temporaires factices : aucun vrai export, aucun GPU.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from slmsp.cli import main
from slmsp.core.artefacts import nouveau_run, ouvrir_run
from slmsp.core.erreurs import CodeSortie
from slmsp.train import purge
from slmsp.train.config import charger_config_export


def faux_export(racine: Path, *, q4: bytes = b"q4", slug: str = "ft-test") -> str:
    run = nouveau_run("export", slug, {"source": "train"}, racine=racine)
    (run.dossier / "hf-f16").mkdir()
    (run.dossier / "hf-f16" / "model.safetensors").write_bytes(b"x" * 1000)
    (run.dossier / "modele-f16.gguf").write_bytes(b"y" * 500)
    (run.dossier / "mmproj-f16.gguf").write_bytes(b"m" * 10)
    if q4:
        (run.dossier / "modele-q4_k_m.gguf").write_bytes(q4)
    return run.run_id


def fausse_notation(racine: Path, export_id: str) -> str:
    run = nouveau_run("eval-notation", "ft-test", {}, racine=racine, modele_ref=f"ft:{export_id}")
    return run.run_id


def args(racine: Path, *reste: str) -> list[str]:
    return ["export", "purger", *reste, "--racine", str(racine)]


def test_purge_export_note(tmp_path: Path, capsys) -> None:
    export_id = faux_export(tmp_path)
    notation = fausse_notation(tmp_path, export_id)
    assert main(args(tmp_path, "--depuis", export_id)) == CodeSortie.SUCCES
    dossier = tmp_path / "runs" / "export" / export_id
    assert not (dossier / "hf-f16").exists() and not (dossier / "modele-f16.gguf").exists()
    assert (dossier / "modele-q4_k_m.gguf").read_bytes() == b"q4"
    assert (dossier / "mmproj-f16.gguf").exists()
    assert "Gio libérés" in capsys.readouterr().out
    (evenement,) = [e for e in ouvrir_run(export_id, racine=tmp_path).lire_jsonl("log.jsonl")]
    assert evenement["evenement"] == "purge" and evenement["octets_liberes"] == 1500
    assert evenement["notations"] == [notation] and evenement["supprimes"] == [
        "hf-f16",
        "modele-f16.gguf",
    ]


def test_purge_refusee_sans_notation(tmp_path: Path, capsys) -> None:
    export_id = faux_export(tmp_path)
    assert main(args(tmp_path, "--depuis", export_id)) == CodeSortie.ERREUR
    assert "aucune notation" in capsys.readouterr().out
    assert (tmp_path / "runs" / "export" / export_id / "modele-f16.gguf").exists()


def test_purge_forcee_non_note(tmp_path: Path) -> None:
    export_id = faux_export(tmp_path)
    code = main(args(tmp_path, "--depuis", export_id, "--forcer-non-note"))
    assert code == CodeSortie.SUCCES
    assert not (tmp_path / "runs" / "export" / export_id / "hf-f16").exists()


@pytest.mark.parametrize("q4", [b"", None])
def test_purge_refusee_sans_q4(tmp_path: Path, q4) -> None:
    export_id = faux_export(tmp_path, q4=b"")
    fausse_notation(tmp_path, export_id)
    if q4 is not None:
        (tmp_path / "runs" / "export" / export_id / "modele-q4_k_m.gguf").write_bytes(b"")
    assert main(args(tmp_path, "--depuis", export_id, "--forcer-non-note")) == CodeSortie.ERREUR
    assert (tmp_path / "runs" / "export" / export_id / "hf-f16").exists()


def test_tous_notes_dry_run_puis_reel(tmp_path: Path, capsys) -> None:
    note = faux_export(tmp_path)
    fausse_notation(tmp_path, note)
    non_note = faux_export(tmp_path, slug="ft-autre")
    assert main(args(tmp_path, "--tous-notes", "--dry-run")) == CodeSortie.SUCCES
    sortie = capsys.readouterr().out
    assert note in sortie and non_note not in sortie and "dry-run" in sortie
    assert (tmp_path / "runs" / "export" / note / "modele-f16.gguf").exists()
    assert main(args(tmp_path, "--tous-notes")) == CodeSortie.SUCCES
    assert not (tmp_path / "runs" / "export" / note / "modele-f16.gguf").exists()
    assert (tmp_path / "runs" / "export" / non_note / "modele-f16.gguf").exists()


def test_purger_usage(tmp_path: Path) -> None:
    assert main(args(tmp_path)) == CodeSortie.USAGE
    assert main(args(tmp_path, "--depuis", "x", "--tous-notes")) == CodeSortie.USAGE


def test_purge_idempotente(tmp_path: Path) -> None:
    export_id = faux_export(tmp_path)
    fausse_notation(tmp_path, export_id)
    assert purge.purger_depuis(export_id, racine=tmp_path) == 1500
    assert purge.purger_depuis(export_id, racine=tmp_path) == 0


def test_purge_apres_export_garde_q4(tmp_path: Path) -> None:
    run = ouvrir_run(faux_export(tmp_path), racine=tmp_path)
    assert purge.purger_apres_export(run) == 1500
    assert (run.dossier / "modele-q4_k_m.gguf").exists()


# --- Contrôle d'espace -------------------------------------------------------------------


def test_config_export_defaut_et_fichier(tmp_path: Path) -> None:
    (tmp_path / "entrainement.toml").write_text(
        "[couts]\npas_chauffe = 1\nperiode_echantillonnage = 0.1\nindice_gpu = 0\n",
        encoding="utf-8",
    )
    config = charger_config_export(tmp_path)
    assert config.facteur_espace == 3.0 and config.espace_libre_go is None
    assert charger_config_export().facteur_espace == 3.0  # config/ du projet
