"""Bootstrap apparié (story E1b) : deux runs de notation factices, aucun réseau.

Jeu v1.0 copié (`depot_eval`), juges factices : les verdicts sont des chaînes factices.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from evaluation_factices import ITEMS_8, JugeFactice, verdict_factice

from slmsp.cli import main
from slmsp.core.artefacts import nouveau_run
from slmsp.core.erreurs import CodeSortie
from slmsp.core.items import lire_jeu
from slmsp.core.schemas.generation import Generation
from slmsp.evaluation import bootstrap
from slmsp.evaluation import generation as phase_generation
from slmsp.evaluation.notation import Juges, noter
from slmsp.judge.cache import CacheVerdicts

TACHES = ("Q", "CR")


def _noter(depot: Path, tmp_path: Path, nom: str, choix: Any) -> str:
    run = nouveau_run(
        phase_generation.TYPE_RUN,
        "granite-4.0-1b",
        {"phase": "generation", "items": list(ITEMS_8)},
        racine=depot,
        modele_ref="base:granite-4.0-1b",
        quantification="q4_k_m",
        variante_llamacpp="cpu",
        jeu_version="v1.0",
    )
    jeu = lire_jeu("v1.0", depot)
    for identifiant in ITEMS_8:
        run.ajouter_jsonl(
            phase_generation.FICHIER_GENERATIONS,
            Generation(
                item_id=identifiant,
                tache=jeu.item(identifiant).code,
                statut="ok",
                sortie_canonique={"texte": f"<réponse-factice-{nom}-{identifiant}>"},
                trace=[{"type": "fin", "raison": "terminee"}],
                duree_ms=1,
            ),
        )
    run.terminer("complet")
    cache = CacheVerdicts(tmp_path / f"verdicts-{nom}.sqlite")
    juges = Juges(
        principal=JugeFactice(cache, "principal", fabriquer=lambda i: verdict_factice(i, choix)),
        second=JugeFactice(cache, "second"),
        cache=cache,
        description={"principal": {"modele": "factice"}},
    )
    return noter(run.run_id, juges=juges, racine=depot).run.run_id


@pytest.fixture
def notations(depot_eval: Path, tmp_path: Path) -> tuple[Path, str, str]:
    a = _noter(depot_eval, tmp_path, "a", min)
    b = _noter(depot_eval, tmp_path, "b", max)
    return depot_eval, a, b


def test_recalcul_identique_et_ecart_nul_avec_soi_meme(
    notations: tuple[Path, str, str],
) -> None:
    depot, a, _ = notations
    seuils = bootstrap.cfg.charger_evaluation().seuils
    charge = bootstrap.charger_run(a, depot, seuils)
    bootstrap.verifier_recalcul(charge)  # ne lève pas

    resultat = bootstrap.comparer_runs([a, a], racine=depot, tirages=50, graine=3)
    for ligne in resultat.comparaisons[0].lignes:
        assert ligne.ecart == 0
        assert ligne.ic is not None and ligne.ic.bas == ligne.ic.haut == 0
        assert ligne.p_positif == 0


def test_ic_contient_ecart_observe_et_graine_reproductible(
    notations: tuple[Path, str, str],
) -> None:
    depot, a, b = notations
    premier = bootstrap.comparer_runs([a, b], racine=depot, tirages=200, graine=5)
    second = bootstrap.comparer_runs([a, b], racine=depot, tirages=200, graine=5)
    assert premier == second
    lignes = {ligne.nom: ligne for ligne in premier.comparaisons[0].lignes}
    assert bootstrap.QUALITE in lignes
    for ligne in lignes.values():
        if ligne.ecart is None:
            continue
        assert ligne.ic is not None and ligne.ic.bas <= ligne.ecart <= ligne.ic.haut
        assert ligne.p_positif is not None and 0 <= ligne.p_positif <= 1
    assert premier.bruit_qualite[a] is not None


def test_recalcul_different_de_scores_json_refuse(notations: tuple[Path, str, str]) -> None:
    depot, a, _ = notations
    seuils = bootstrap.cfg.charger_evaluation().seuils
    charge = bootstrap.charger_run(a, depot, seuils)
    charge.principal.clear()  # verdicts absents : le recalcul s'écarte de scores.json
    with pytest.raises(bootstrap.ErreurRecalcul, match="scores.json"):
        bootstrap.verifier_recalcul(charge)


def test_cli_sortie_markdown(notations: tuple[Path, str, str], tmp_path: Path, capsys: Any) -> None:
    depot, a, b = notations
    sortie = tmp_path / "comparaison.md"
    code = main(
        [
            "eval",
            "comparer",
            "--runs",
            a,
            b,
            "--bootstrap",
            "20",
            "--sortie",
            str(sortie),
            "--racine",
            str(depot),
        ]
    )
    assert code == int(CodeSortie.SUCCES)
    texte = sortie.read_text(encoding="utf-8")
    assert "| Tâche |" in texte and "Bruit items" in texte
    assert texte.strip() in capsys.readouterr().out
