"""Vérification quotidienne des conditions Mistral (story C9) : client réseau simulé."""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from slmsp.mistral.conditions import ConditionsAVerifier, verifier_conditions

PAGE = b"<page-factice>"
JOUR = date(2026, 10, 21)


class _Reponse:
    def __init__(self, contenu: bytes) -> None:
        self.content = contenu

    def raise_for_status(self) -> None:
        return None


class _Client:
    def __init__(self, contenu: bytes | None) -> None:
        self.contenu = contenu

    def __enter__(self) -> _Client:
        return self

    def __exit__(self, *_: Any) -> None:
        return None

    def get(self, url: str) -> _Reponse:
        if self.contenu is None:
            raise ConnectionError("simulé")
        return _Reponse(self.contenu)


def _fichier(tmp_path: Path) -> Path:
    sha = hashlib.sha256(PAGE).hexdigest()
    f = tmp_path / "donnees.toml"
    f.write_text(
        "[mistral]\n# commentaire conservé\nconditions_verifiees_le = 2026-10-20  # fin\n"
        f'conditions_url = "https://exemple.invalide/"\nconditions_sha256 = "{sha}"\n',
        encoding="utf-8",
    )
    return f


def test_identique_met_a_jour_la_date(tmp_path: Path) -> None:
    f, journal = _fichier(tmp_path), tmp_path / "j" / "journal.jsonl"
    r = verifier_conditions(
        f, fabrique_client=lambda: _Client(PAGE), aujourd_hui=JOUR, journal=journal
    )
    texte = f.read_text(encoding="utf-8")
    assert r.ecrit
    assert "conditions_verifiees_le = 2026-10-21  # fin" in texte
    assert "# commentaire conservé" in texte
    assert json.loads(journal.read_text(encoding="utf-8"))["resultat"] == "identique"


def test_verifier_seulement_n_ecrit_rien(tmp_path: Path) -> None:
    f = _fichier(tmp_path)
    avant = f.read_text(encoding="utf-8")
    r = verifier_conditions(
        f, fabrique_client=lambda: _Client(PAGE), aujourd_hui=JOUR, ecrire=False
    )
    assert not r.ecrit
    assert f.read_text(encoding="utf-8") == avant


def test_different_refuse_sans_mise_a_jour(tmp_path: Path) -> None:
    f, journal = _fichier(tmp_path), tmp_path / "journal.jsonl"
    avant = f.read_text(encoding="utf-8")
    with pytest.raises(ConditionsAVerifier, match="relecture d'Anaël requise") as exc:
        verifier_conditions(
            f, fabrique_client=lambda: _Client(b"<autre>"), aujourd_hui=JOUR, journal=journal
        )
    assert hashlib.sha256(PAGE).hexdigest() in str(exc.value)
    assert hashlib.sha256(b"<autre>").hexdigest() in str(exc.value)
    assert f.read_text(encoding="utf-8") == avant
    assert json.loads(journal.read_text(encoding="utf-8"))["resultat"] == "different"


def test_erreur_reseau_bloque(tmp_path: Path) -> None:
    f = _fichier(tmp_path)
    avant = f.read_text(encoding="utf-8")
    with pytest.raises(ConditionsAVerifier, match="GET impossible"):
        verifier_conditions(f, fabrique_client=lambda: _Client(None), aujourd_hui=JOUR)
    assert f.read_text(encoding="utf-8") == avant
