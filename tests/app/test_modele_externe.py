"""Story 17.4 : réglage du modèle externe, clé chiffrée, profil réseau, pont et traçabilité.

Aucun appel réel ; chiffreur factice (DPAPI réelle : un aller-retour local sous Windows).
Textes factices seulement (D1).
"""

from __future__ import annotations

import json
import sys
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import SecretStr

from slmsp.app.cle_externe import CoffreCle
from slmsp.app.export_retours import construire_export
from slmsp.app.modele_externe import (
    DEFAUT,
    brancher_hybride,
    lire_reglage,
    valider_reglage,
)
from slmsp.app.modele_externe import (
    tester_connexion as connexion_testee,
)
from slmsp.app.pont.conversation import Conversation
from slmsp.app.pont.historique import PontHistorique
from slmsp.app.pont.mode import PontMode
from slmsp.app.pont.reglages import PontReglages
from slmsp.app.pont.retours import PontRetours
from slmsp.app.stockage import Stockage
from slmsp.core.evenements import Fin, Jeton
from slmsp.net.client import Passerelle
from slmsp.net.config import avec_modele_externe, charger_config_reseau, charger_liste_blanche
from slmsp.net.journal import JournalMemoire
from slmsp.net.profils import evaluer

CLE = "<cle-factice-secrete>"


class ChiffreurFactice:
    def proteger(self, donnees: bytes) -> bytes:
        return b"X" + donnees[::-1]

    def deproteger(self, donnees: bytes) -> bytes:
        if not donnees.startswith(b"X"):
            raise OSError("illisible")
        return donnees[1:][::-1]


@pytest.fixture
def stockage(tmp_path: Path) -> Stockage:
    return Stockage(tmp_path / "assistant.sqlite")


@pytest.fixture
def coffre(tmp_path: Path) -> CoffreCle:
    return CoffreCle(tmp_path, ChiffreurFactice())


# --- Réglage --------------------------------------------------------------------------------


def test_reglage_par_defaut_inactif(stockage: Stockage) -> None:
    assert lire_reglage(stockage) == DEFAUT
    assert DEFAUT["actif"] is False
    assert DEFAUT["url_base"] == "https://openrouter.ai/api/v1"


@pytest.mark.parametrize(
    "url",
    [
        "http://openrouter.ai/api/v1",
        "https://u:p@openrouter.ai/api/v1",
        "https://1.2.3.4/v1",
        "https://openrouter.ai:8443/v1",
        "https://openrouter.ai/v1?cle=x",
    ],
)
def test_reglage_url_refusee(url: str) -> None:
    with pytest.raises(ValueError):
        valider_reglage({**DEFAUT, "url_base": url})


def test_parametres_supplementaires_valides() -> None:
    assert valider_reglage({**DEFAUT, "parametres_supplementaires": {"reasoning_effort": "low"}})
    with pytest.raises(ValueError, match="interdites"):
        valider_reglage({**DEFAUT, "parametres_supplementaires": {"model": "x"}})
    with pytest.raises(ValueError, match="2 Ko"):
        valider_reglage({**DEFAUT, "parametres_supplementaires": {"a": "x" * 3000}})


def test_reglage_illisible_vaut_defaut(stockage: Stockage) -> None:
    stockage.ecrire_reglage("modele_externe", {"actif": True, "url_base": "http://x.example"})
    assert lire_reglage(stockage)["actif"] is False


# --- Clé ----------------------------------------------------------------------------------


def test_coffre_chiffre_lit_efface(coffre: CoffreCle) -> None:
    assert coffre.lire() is None
    coffre.enregistrer(CLE)
    assert CLE.encode() not in coffre.chemin.read_bytes()
    lue = coffre.lire()
    assert isinstance(lue, SecretStr) and lue.get_secret_value() == CLE
    coffre.effacer()
    assert coffre.lire() is None and not coffre.presente()


def test_coffre_corrompu_vaut_absente(coffre: CoffreCle) -> None:
    coffre.chemin.write_bytes(b"corrompu")
    assert coffre.lire() is None


@pytest.mark.skipif(sys.platform != "win32", reason="DPAPI : Windows seulement")
def test_dpapi_aller_retour(tmp_path: Path) -> None:
    coffre = CoffreCle(tmp_path)
    coffre.enregistrer(CLE)
    assert CLE.encode() not in coffre.chemin.read_bytes()
    lue = coffre.lire()
    assert lue is not None and lue.get_secret_value() == CLE


def test_pont_ne_renvoie_jamais_la_cle(stockage: Stockage, coffre: CoffreCle) -> None:
    pont = PontReglages(stockage, coffre=coffre)
    assert pont.appeler("modele_externe")["cle_enregistree"] is False
    assert pont.appeler("enregistrer_cle", CLE) == {"ok": True, "cle_enregistree": True}
    reponse = pont.appeler("modele_externe")
    assert reponse["cle_enregistree"] is True and CLE not in json.dumps(reponse)
    assert CLE not in json.dumps(pont.appeler("lire"))
    assert pont.appeler("effacer_cle") == {"ok": True, "cle_enregistree": False}
    assert pont.appeler("enregistrer_cle", "")["ok"] is False


def test_pont_ecrire_reglage(stockage: Stockage) -> None:
    pont = PontReglages(stockage)
    valeur = {**DEFAUT, "actif": True, "url_base": "https://oai.endpoints.example/v1"}
    assert pont.appeler("ecrire", "modele_externe", valeur) == {"ok": True}
    assert lire_reglage(stockage)["actif"] is True
    refus = pont.appeler("ecrire", "modele_externe", {**valeur, "url_base": "http://a.example"})
    assert refus["ok"] is False and refus["erreur"]["code"] == "reglage-invalide"
    assert "http://a.example" not in refus["erreur"]["message"]


def test_pont_tester_cle_du_champ_ou_enregistree(stockage: Stockage, coffre: CoffreCle) -> None:
    recus: list[Any] = []

    def tester(reglage: dict[str, Any], cle: Any) -> dict[str, Any]:
        recus.append((reglage, cle))
        return {"reussi": False, "motif": "http-401", "hote": "openrouter.ai"}

    pont = PontReglages(stockage, coffre=coffre, tester=tester)
    r = pont.appeler("tester_modele_externe", {**DEFAUT, "cle": CLE})
    assert r == {"ok": True, "reussi": False, "motif": "http-401", "hote": "openrouter.ai"}
    assert recus[-1][1].get_secret_value() == CLE
    coffre.enregistrer("<autre-cle-factice>")
    pont.appeler("tester_modele_externe", dict(DEFAUT))
    assert recus[-1][1].get_secret_value() == "<autre-cle-factice>"
    assert pont.appeler("tester_modele_externe", {**DEFAUT, "url_base": "http://a"})["ok"] is False


# --- Réseau -------------------------------------------------------------------------------


def _verdict(config: Any, profil: str, methode: str, url: str) -> bool:
    return evaluer(
        profil,
        methode,
        url,
        mode="connecte",
        config=config,
        liste_blanche=charger_liste_blanche(),
    ).autorise


def test_profil_modele_externe_une_seule_regle() -> None:
    base = charger_config_reseau()
    url = "https://openrouter.ai/api/v1/chat/completions"
    assert not _verdict(base, "modele-externe", "POST", url)  # inactif : rien
    config = avec_modele_externe(base, "https://openrouter.ai/api/v1")
    assert _verdict(config, "modele-externe", "POST", url)
    assert not _verdict(config, "modele-externe", "GET", url)
    assert not _verdict(config, "modele-externe", "POST", "https://openrouter.ai/api/v1/models")
    assert not _verdict(
        config, "modele-externe", "POST", "https://openrouter.ai:8443/api/v1/chat/completions"
    )
    # ni l'assistant ni l'outillage n'héritent de l'hôte ; la Liste blanche est inchangée
    assert not _verdict(config, "assistant", "POST", url)
    assert not _verdict(config, "outillage", "GET", url)
    assert config.profils.outillage == base.profils.outillage
    assert base.profils.modele_externe.regles == []


def test_mode_hors_ligne_refuse_le_profil() -> None:
    config = avec_modele_externe(charger_config_reseau(), "https://openrouter.ai/api/v1")
    verdict = evaluer(
        "modele-externe",
        "POST",
        "https://openrouter.ai/api/v1/chat/completions",
        mode="hors-ligne-force",
        config=config,
        liste_blanche=charger_liste_blanche(),
    )
    assert verdict.statut == "bloquee-mode"


# --- Branchement et test de connexion -----------------------------------------------------


class Mode:
    def mode_courant(self) -> str:
        return "connecte"


def _passerelle(journal: JournalMemoire) -> Passerelle:
    return Passerelle(Mode(), journal)


def test_inactif_aucun_changement(stockage: Stockage) -> None:
    llm = object()
    assemblage = SimpleNamespace(
        service=SimpleNamespace(llm=llm, mode=Mode()), passerelle=_passerelle(JournalMemoire())
    )
    assert brancher_hybride(assemblage, "slm", lire_reglage(stockage), None) is None
    assert assemblage.service.llm is llm


def test_actif_branche_le_composite() -> None:
    from slmsp.inference.hybride import ClientHybride

    llm = SimpleNamespace(taille_contexte=2048)
    assemblage = SimpleNamespace(
        service=SimpleNamespace(llm=llm, mode=Mode()), passerelle=_passerelle(JournalMemoire())
    )
    hote = brancher_hybride(assemblage, "slm", {**DEFAUT, "actif": True}, SecretStr(CLE))
    assert hote == "openrouter.ai"
    assert isinstance(assemblage.service.llm, ClientHybride)
    assert assemblage.service.llm.local is llm and assemblage.service.llm.taille_contexte == 2048
    # la passerelle de l'assemblage n'est pas modifiée
    assert assemblage.passerelle.config.profils.modele_externe.regles == []


def test_tester_connexion_reussite_et_echec() -> None:
    import httpx2  # noqa: TID251 (tests : transport factice)

    def ok(requete: Any) -> Any:
        corps = json.loads(requete.content)
        assert corps["max_tokens"] == 1
        fin = {"choices": [{"index": 0, "delta": {}, "finish_reason": "length"}]}
        return httpx2.Response(200, content=f"data: {json.dumps(fin)}\n\ndata: [DONE]\n".encode())

    journal = JournalMemoire()
    r = connexion_testee(
        {**DEFAUT, "actif": True},
        SecretStr(CLE),
        _passerelle(journal),
        transport_interne=httpx2.MockTransport(ok),
    )
    assert r["reussi"] is True and isinstance(r["latence_ms"], int)
    assert [e.profil for e in journal.lister()] == ["modele-externe"]

    def refus(requete: Any) -> Any:
        return httpx2.Response(401, json={"error": {"message": "<corps-erreur-factice>"}})

    r = connexion_testee(
        dict(DEFAUT),
        SecretStr(CLE),
        _passerelle(journal),
        transport_interne=httpx2.MockTransport(refus),
    )
    assert r == {"reussi": False, "motif": "http-401", "hote": "openrouter.ai"}
    r = connexion_testee(dict(DEFAUT), None, _passerelle(journal))
    assert r["motif"] == "cle-absente"


# --- Indicateur de Mode et À propos -----------------------------------------------------


def test_mode_et_a_propos_portent_l_hote() -> None:
    assert "modele_externe" not in PontMode(Mode()).etat()
    assert PontMode(Mode(), modele_externe="openrouter.ai").etat()["modele_externe"] == (
        "openrouter.ai"
    )
    pont = PontReglages(modele_externe={"hote": "openrouter.ai", "modele": "<modele-factice>"})
    assert pont.a_propos()["modele_externe"] == {
        "hote": "openrouter.ai",
        "modele": "<modele-factice>",
    }
    assert PontReglages().a_propos()["modele_externe"] is None


# --- Traçabilité -------------------------------------------------------------------------


class FluxAvecModele:
    def __init__(self) -> None:
        self._flux = iter([Jeton(texte="<réponse-factice-1>"), Fin(raison="terminee")])
        self.modele_repondant = "externe:openrouter.ai/<modele-factice>"

    def __iter__(self) -> FluxAvecModele:
        return self

    def __next__(self) -> Any:
        return next(self._flux)


class Service:
    def __init__(self, flux: Any) -> None:
        self.flux = flux

    def repondre(self, tache: str, messages: Any, options: Any) -> Any:
        return self.flux


def _pousses(service: Service, modele_local: str | None) -> list[dict[str, Any]]:
    lots: list[dict[str, Any]] = []
    fini = threading.Event()

    def pousser(lot: list[dict[str, Any]]) -> None:
        lots.extend(lot)

    conversation = Conversation(service, pousser, modele_local=modele_local)  # type: ignore[arg-type]
    conversation.envoyer("Q", [{"role": "user", "content": "<question-factice>"}])
    conversation.attendre(5)
    fini.set()
    return lots


def test_fin_porte_le_modele_repondant() -> None:
    lots = _pousses(Service(FluxAvecModele()), "slm")
    assert lots[-1]["modele_repondant"] == "externe:openrouter.ai/<modele-factice>"
    flux = iter([Jeton(texte="<réponse-factice-1>"), Fin(raison="terminee")])
    assert _pousses(Service(flux), "slm")[-1]["modele_repondant"] == "local:slm"
    flux = iter([Fin(raison="terminee")])
    assert "modele_repondant" not in _pousses(Service(flux), None)[-1]


def test_historique_et_retours_consignent_le_modele(stockage: Stockage) -> None:
    messages = [
        {"role": "user", "content": "<question-factice>"},
        {
            "role": "assistant",
            "content": "<réponse-factice-1>",
            "modele_repondant": "externe:openrouter.ai/<modele-factice>",
        },
    ]
    historique = PontHistorique(stockage)
    r = historique.appeler("enregistrer", "Q", messages, [], None)
    assert r["ok"] is True
    lu = historique.appeler("ouvrir", r["id"])["conversation"]["messages"][1]
    assert lu["modele_repondant"] == "externe:openrouter.ai/<modele-factice>"
    invalide = [messages[0], {**messages[1], "modele_repondant": 3}]
    assert historique.appeler("enregistrer", "Q", invalide, [], None)["ok"] is False

    assert PontRetours(stockage).appeler("noter", r["id"], 1, "pouce_haut") == {"ok": True}
    retour = stockage.lister_retours()[0]
    assert retour["modele_repondant"] == "externe:openrouter.ai/<modele-factice>"
    export = json.loads(construire_export(stockage, prenoms=frozenset()).contenu)
    assert export["retours"][0]["modele_repondant"] == "externe:openrouter.ai/<modele-factice>"


def test_migration_additive_des_retours(tmp_path: Path) -> None:
    import sqlite3
    from contextlib import closing

    chemin = tmp_path / "ancienne.sqlite"
    Stockage(chemin).enregistrer_retour(
        tache="Q", question="<q-factice>", reponse="<r-factice>", sources=[], pouce="haut"
    )
    with closing(sqlite3.connect(chemin)) as connexion, connexion:
        connexion.execute("ALTER TABLE retours DROP COLUMN modele_repondant")
    stockage = Stockage(chemin)
    assert "modele_repondant" not in stockage.lister_retours()[0]
    assert len(stockage.lister_retours()) == 1
