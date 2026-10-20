"""Fusion DoRA sûre : ligne de norme nulle (canal mort de la base), story C3."""

from __future__ import annotations

import pytest

torch = pytest.importorskip("torch")
peft = pytest.importorskip("peft")

from slmsp.train.export import norme_dora_sure  # noqa: E402


def _modele_dora() -> torch.nn.Module:
    class Petit(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.proj = torch.nn.Linear(8, 6, bias=False)

    base = Petit()
    with torch.no_grad():
        base.proj.weight[2].zero_()  # canal mort
    config = peft.LoraConfig(r=2, lora_alpha=4, target_modules=["proj"], use_dora=True)
    return peft.get_peft_model(base, config)


def test_fusion_dora_ligne_nulle_finie() -> None:
    torch.manual_seed(0)
    modele = _modele_dora()
    with norme_dora_sure():
        fusionne = modele.merge_and_unload()
    poids = fusionne.proj.weight
    assert bool(torch.isfinite(poids).all())
    assert float(poids[2].abs().max()) == 0.0


def test_fusion_dora_sans_garde_non_finie_et_methode_restauree() -> None:
    from peft.tuners.lora.dora import DoraLinearLayer

    avant = DoraLinearLayer.get_weight_norm
    with norme_dora_sure():
        assert DoraLinearLayer.get_weight_norm is not avant
    assert DoraLinearLayer.get_weight_norm is avant
    modele = _modele_dora()
    assert not bool(torch.isfinite(modele.merge_and_unload().proj.weight).all())
