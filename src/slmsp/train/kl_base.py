"""Régularisation KL vers la base (auto-distillation, story 16.6a).

Perte = entropie croisée + `kl_base` × KL(élève ‖ base), par token de réponse (même masque
que le SFT : labels différents de `IGNORE`, décalés d'une position comme la perte causale).
La distribution de la base vient du même modèle, adaptateur désactivé (`disable_adapter` de
PEFT) et sans gradient : aucune copie des poids. Avec `kl_temperature` = T, les deux
distributions sont adoucies par T et la KL est multipliée par T² (convention de Hinton :
l'ordre de grandeur du gradient ne dépend pas de T).

La KL est normalisée comme l'entropie croisée du `Trainer` : par `num_items_in_batch` (tokens
de réponse de tout le pas d'accumulation) quand le modèle le reçoit, sinon par les tokens du
micro-lot (le `Trainer` divise alors la perte par le nombre de micro-lots). L'entropie croisée
et la KL, moyennées par token, sont journalisées à chaque `log` (`metriques.jsonl`, événement
`perte`). `kl_base = 0` n'utilise jamais ce module (`methodes.creer_entraineur`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from slmsp.train.masque import IGNORE

Journal = Callable[[Mapping[str, Any]], None]


def somme_kl(
    torch: Any, logits: Any, logits_base: Any, labels: Any, *, temperature: float = 1.0
) -> tuple[Any, int]:
    """Somme de KL(élève ‖ base) sur les tokens de réponse, et nombre de ces tokens.

    Position t des logits → label t + 1 (décalage causal) ; seules les positions dont le label
    n'est pas `IGNORE` comptent. Calcul en float32 sur ces seules positions.
    """
    masque = labels[..., 1:] != IGNORE
    eleve = logits[..., :-1, :][masque].float() / temperature
    base = logits_base[..., :-1, :][masque].float() / temperature
    log_p = torch.log_softmax(eleve, dim=-1)
    log_q = torch.log_softmax(base, dim=-1)
    kl = torch.nn.functional.kl_div(log_q, log_p, log_target=True, reduction="sum")
    return kl * (temperature**2), int(masque.sum())


def classe_entraineur_kl(base: type, torch: Any) -> type:
    """Sous-classe de `base` (`SFTTrainer`) dont la perte ajoute le terme KL vers la base."""

    class EntraineurKL(base):  # type: ignore[misc, valid-type]
        def __init__(
            self,
            *args: Any,
            kl_base: float,
            kl_temperature: float = 1.0,
            journal: Journal | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(*args, **kwargs)
            self.kl_base, self.kl_temperature, self._journal = kl_base, kl_temperature, journal
            self._lots_kl: list[tuple[float, float]] = []

        def _sans_adaptateur(self, model: Any) -> Any:
            accelerateur = getattr(self, "accelerator", None)
            cible = accelerateur.unwrap_model(model) if accelerateur is not None else model
            return cible.disable_adapter()

        def compute_loss(
            self,
            model: Any,
            inputs: dict[str, Any],
            return_outputs: bool = False,
            num_items_in_batch: Any = None,
        ) -> Any:
            labels = inputs["labels"]
            perte_ce, sorties = super().compute_loss(
                model, inputs, return_outputs=True, num_items_in_batch=num_items_in_batch
            )
            entrees = {cle: valeur for cle, valeur in inputs.items() if cle != "labels"}
            with torch.no_grad(), self._sans_adaptateur(model):
                logits_base = model(**entrees).logits
            somme, n = somme_kl(
                torch, sorties.logits, logits_base, labels, temperature=self.kl_temperature
            )
            del logits_base
            par_pas = bool(getattr(self, "model_accepts_loss_kwargs", False))
            denominateur = num_items_in_batch if par_pas and num_items_in_batch is not None else n
            denominateur = max(float(denominateur), 1.0)
            perte = perte_ce + self.kl_base * (somme / denominateur)
            if n > 0:
                self._lots_kl.append(
                    (float(perte_ce.detach()) * denominateur / n, float(somme.detach()) / n)
                )
            return (perte, sorties) if return_outputs else perte

        def log(self, logs: dict[str, float], *args: Any, **kwargs: Any) -> None:
            if self._lots_kl and "loss" in logs:
                ce = sum(c for c, _ in self._lots_kl) / len(self._lots_kl)
                kl = sum(k for _, k in self._lots_kl) / len(self._lots_kl)
                self._lots_kl.clear()
                logs = {**logs, "entropie_croisee": ce, "kl": kl}
                if self._journal is not None:
                    etat = getattr(self, "state", None)
                    self._journal(
                        {
                            "evenement": "perte",
                            "pas": int(getattr(etat, "global_step", 0)),
                            "perte": float(logs["loss"]),
                            "entropie_croisee": ce,
                            "kl": kl,
                            "kl_base": self.kl_base,
                        }
                    )
            super().log(logs, *args, **kwargs)

    return EntraineurKL
