"""`LlmPort` composite du mode hybride (story 17.4) : modèle externe, modèle local en secours.

Un échange (une réponse de l'Assistant, boucle d'outils et vérification comprises) est
représenté par un `EchangeHybride`, obtenu par `ClientHybride.echange()`. Règles :

- la décision se prend au **premier appel** de l'échange : en Mode hors ligne (forcé ou
  détecté), ou si l'appel externe échoue avant son premier évènement (connexion, délai, HTTP,
  clé absente, `HoteBloque`), tout l'échange part vers le modèle local et `motif_secours`
  porte le code court de l'échec ;
- une fois l'externe utilisé dans l'échange, un échec ultérieur lève `EchecAppel` : le
  Harnais termine l'échange en erreur (`modele-externe-interrompu`) ;
- `taille_contexte` et `compter_tokens` sont ceux du modèle local (passages bornés comme
  aujourd'hui) ;
- `modele_repondant` vaut `local:<slug>` ou `externe:<hôte>/<modèle>`.

Le motif et la durée d'un échec partent au logger `slmsp.inference.hybride`, sans contenu.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator, Mapping, Sequence
from typing import Any, Final

from slmsp.core.ports import ModePort
from slmsp.inference.client_openai import ClientOpenAI, EchecAppel, Evenement

LOGGER: Final = logging.getLogger("slmsp.inference.hybride")
MODES_HORS_LIGNE: Final = frozenset({"hors-ligne-force", "hors-ligne-detecte"})


def identifiant_local(slug: str) -> str:
    return f"local:{slug}"


class EchangeHybride:
    """`LlmPort` d'un échange (voir le module)."""

    def __init__(self, hybride: ClientHybride, *, forcer_local: bool = False) -> None:
        self._hybride = hybride
        self.choix: str | None = "local" if forcer_local else None
        self.motif_secours: str | None = None
        self.modele_repondant: str | None = None
        self.externe_utilise = False

    @property
    def taille_contexte(self) -> int | None:
        return self._hybride.taille_contexte

    def compter_tokens(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> int:
        return self._hybride.compter_tokens(messages, tools)

    def _local(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]] | None,
        options: Mapping[str, Any] | None,
    ) -> Iterator[Evenement]:
        self.choix = "local"
        self.modele_repondant = self._hybride.identifiant_local
        return self._hybride.local.generer(messages, tools=tools, options=options)

    def _secours(self, motif: str, duree_ms: int | None) -> None:
        self.motif_secours = motif
        LOGGER.warning(
            "modèle externe indisponible (%s, %s ms) : secours local",
            motif,
            "?" if duree_ms is None else duree_ms,
        )

    def generer(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> Iterator[Evenement]:
        externe = self._hybride.externe
        if self.choix == "local" or externe is None:
            return self._local(messages, tools, options)
        if self.choix == "externe":
            self.externe_utilise = True
            return externe.generer(messages, tools=tools, options=options)
        if self._hybride.hors_ligne():
            self._secours("hors-ligne", None)
            return self._local(messages, tools, options)
        flux = externe.generer(messages, tools=tools, options=options)
        return self._premier(flux, messages, tools, options)

    def _premier(
        self,
        flux: Iterator[Evenement],
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]] | None,
        options: Mapping[str, Any] | None,
    ) -> Iterator[Evenement]:
        externe = self._hybride.externe
        assert externe is not None
        try:
            premier = next(flux)
        except EchecAppel as exc:
            self._secours(exc.code, externe.derniere_duree_ms)
            yield from self._local(messages, tools, options)
            return
        except StopIteration:
            self._secours("reponse-invalide", externe.derniere_duree_ms)
            yield from self._local(messages, tools, options)
            return
        self.choix = "externe"
        self.externe_utilise = True
        self.modele_repondant = externe.identifiant
        yield premier
        try:
            yield from flux
        except EchecAppel as exc:
            LOGGER.warning("modèle externe interrompu (%s) après le premier jeton", exc.code)
            raise


class ClientHybride:
    """Composite `LlmPort` : `externe` (ou `None`), `local` en secours (voir le module)."""

    def __init__(
        self,
        local: Any,
        externe: ClientOpenAI | None,
        mode: ModePort | None,
        *,
        slug_local: str,
    ) -> None:
        self.local = local
        self.externe = externe
        self.mode = mode
        self.identifiant_local = identifiant_local(slug_local)

    @property
    def taille_contexte(self) -> int | None:
        return getattr(self.local, "taille_contexte", None)

    def hors_ligne(self) -> bool:
        if self.mode is None:
            return False
        try:
            return self.mode.mode_courant() in MODES_HORS_LIGNE
        except Exception:
            return True

    def echange(self, *, forcer_local: bool = False) -> EchangeHybride:
        return EchangeHybride(self, forcer_local=forcer_local)

    def compter_tokens(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]] | None = None,
    ) -> int:
        return self.local.compter_tokens(messages, tools)

    def generer(
        self,
        messages: Sequence[Mapping[str, Any]],
        *,
        tools: Sequence[Mapping[str, Any]] | None = None,
        options: Mapping[str, Any] | None = None,
    ) -> Iterator[Evenement]:
        """Appel isolé (vérification FR-12) : un échange d'un seul appel."""
        return self.echange().generer(messages, tools=tools, options=options)

    def __getattr__(self, nom: str) -> Any:
        # Attributs propres au client local (`protocole_outils`, `fermer`…).
        if nom.startswith("__") or nom in {"local", "externe", "mode", "identifiant_local"}:
            raise AttributeError(nom)
        return getattr(self.local, nom)


__all__ = ["ClientHybride", "EchangeHybride", "identifiant_local"]
