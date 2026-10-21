"""Modèle externe de l'application (story 17.4) : réglage, client hybride, test de connexion.

Réglage `modele_externe` (table `reglages`) : `{actif, url_base, modele,
parametres_supplementaires}`, inactif par défaut, appliqué au démarrage suivant. Actif, il
remplace le `LlmPort` du service par un `ClientHybride` (modèle local en secours) dont le client
externe passe par une passerelle au profil `modele-externe` (une seule règle : `POST
<url_base>/chat/completions`). Inactif : rien n'est construit, aucune requête nouvelle.
"""

from __future__ import annotations

import copy
import logging
import time
from collections.abc import Callable
from typing import Any, Final

from pydantic import SecretStr

from slmsp.app.stockage import REGLAGES_DEFAUT
from slmsp.inference.client_openai import (
    DELAIS_EXTERNE,
    ClientOpenAI,
    EchecAppel,
    motif_exception,
    valider_parametres,
    valider_url_base,
)
from slmsp.inference.hybride import ClientHybride
from slmsp.net.client import Passerelle
from slmsp.net.config import avec_modele_externe
from slmsp.net.profils import hote_de

LOGGER: Final = logging.getLogger("slmsp.app.modele_externe")
CLE_REGLAGE: Final = "modele_externe"
DEFAUT: Final[dict[str, Any]] = REGLAGES_DEFAUT[CLE_REGLAGE]
LONGUEUR_MAX_MODELE: Final = 200
PROFIL: Final = "modele-externe"
MESSAGE_TEST: Final = "Test de connexion."


def valider_reglage(valeur: Any) -> dict[str, Any]:
    """Réglage normalisé ; `ValueError` (message court, sans la valeur saisie) sinon."""
    if not isinstance(valeur, dict):
        raise ValueError("réglage : objet attendu")
    inconnues = set(valeur) - set(DEFAUT)
    if inconnues:
        raise ValueError("réglage : clé inconnue")
    actif = valeur.get("actif", False)
    if not isinstance(actif, bool):
        raise ValueError("actif : booléen attendu")
    url_base = valider_url_base(valeur.get("url_base", DEFAUT["url_base"]))
    modele = valeur.get("modele", DEFAUT["modele"])
    if (
        not isinstance(modele, str)
        or not modele.strip()
        or len(modele) > LONGUEUR_MAX_MODELE
        or any(c.isspace() for c in modele.strip())
    ):
        raise ValueError("modèle : identifiant attendu")
    parametres = valider_parametres(valeur.get("parametres_supplementaires") or {})
    return {
        "actif": actif,
        "url_base": url_base,
        "modele": modele.strip(),
        "parametres_supplementaires": parametres,
    }


def lire_reglage(stockage: Any) -> dict[str, Any]:
    """Réglage enregistré, normalisé ; un réglage illisible vaut le défaut (inactif)."""
    try:
        return valider_reglage(copy.deepcopy(stockage.lire_reglage(CLE_REGLAGE)))
    except (ValueError, KeyError):
        LOGGER.warning("réglage modele_externe illisible : défaut inactif")
        return copy.deepcopy(DEFAUT)


def client_externe(
    reglage: dict[str, Any],
    cle: SecretStr | None,
    passerelle: Passerelle,
    *,
    transport_interne: Any = None,
    **options: Any,
) -> ClientOpenAI:
    """`ClientOpenAI` dont le client HTTP passe par une passerelle au profil `modele-externe`.

    La passerelle fournie n'est pas modifiée : une copie partage son Mode, son journal et sa
    Liste blanche, avec la seule règle du profil `modele-externe`.
    """
    dediee = Passerelle(
        passerelle.mode,
        passerelle.journal,
        config=avec_modele_externe(passerelle.config, reglage["url_base"]),
        liste_blanche=passerelle.liste_blanche,
        lib=passerelle.lib,
    )
    http = dediee.client(PROFIL, transport_interne=transport_interne, delais_appel=DELAIS_EXTERNE)
    return ClientOpenAI(
        http,
        reglage["url_base"],
        reglage["modele"],
        cle,
        parametres_supplementaires=reglage["parametres_supplementaires"],
        **options,
    )


def brancher_hybride(
    assemblage: Any,
    slug_local: str,
    reglage: dict[str, Any],
    cle: SecretStr | None,
    *,
    transport_interne: Any = None,
) -> str | None:
    """Remplace le `LlmPort` du service par un `ClientHybride` si le réglage est actif.

    Rend l'hôte externe (indicateur de Mode, À propos), ou `None` (rien n'est changé).
    """
    if not reglage.get("actif"):
        return None
    service = assemblage.service
    externe = client_externe(
        reglage, cle, assemblage.passerelle, transport_interne=transport_interne
    )
    service.llm = ClientHybride(service.llm, externe, service.mode, slug_local=slug_local)
    LOGGER.info("modèle externe actif : %s", externe.hote)
    return externe.hote


def tester_connexion(
    reglage: dict[str, Any],
    cle: SecretStr | None,
    passerelle: Passerelle,
    *,
    transport_interne: Any = None,
    horloge: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """Une requête de 1 token de sortie : `{reussi: True, latence_ms}` ou `{reussi: False,
    motif}` (code court). Ne lève pas."""
    debut = horloge()
    try:
        client = client_externe(
            reglage, cle, passerelle, transport_interne=transport_interne, relances_max=0
        )
        for _ in client.generer(
            [{"role": "user", "content": MESSAGE_TEST}], options={"max_tokens": 1}
        ):
            pass
    except EchecAppel as exc:
        motif = exc.code
    except ValueError:
        motif = "reponse-invalide"
    except Exception as exc:
        motif = motif_exception(exc)
    else:
        latence = round((horloge() - debut) * 1000)
        LOGGER.info("test du modèle externe : réussi (%d ms)", latence)
        return {"reussi": True, "latence_ms": latence, "hote": hote_de(reglage["url_base"])}
    LOGGER.info("test du modèle externe : échec (%s)", motif)
    return {"reussi": False, "motif": motif, "hote": hote_de(reglage["url_base"])}


__all__ = [
    "CLE_REGLAGE",
    "DEFAUT",
    "brancher_hybride",
    "client_externe",
    "lire_reglage",
    "tester_connexion",
    "valider_reglage",
]
