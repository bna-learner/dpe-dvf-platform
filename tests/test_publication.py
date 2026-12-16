from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from types import TracebackType
from typing import Any, Self

import pytest

from dpe_dvf.base_complete import publication
from dpe_dvf.base_complete.publication import (
    PublicationError,
    date_publication,
    derniere_modification,
    fichiers_de_la_base,
    main,
)
from tests.test_extraction import PREFIXES, fausse_base

# Dates relevées sur la publication du 1er décembre 2026.
PUBLICATION = {
    "dpe/part-0.parquet": "Tue, 01 Dec 2026 01:39:25 GMT",
    "dpe_t_adresse/part-0.parquet": "Tue, 01 Dec 2026 01:39:15 GMT",
    "dpe.duckdb": "Tue, 01 Dec 2026 01:43:51 GMT",
}


class FausseReponse:
    def __init__(self, entetes: dict[str, str]) -> None:
        self.headers = entetes

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        type_erreur: type[BaseException] | None,
        erreur: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        return None


def faux_serveur(dates: dict[str, str], methodes: list[str] | None = None) -> Callable[..., Any]:
    """Doublure de urlopen : répond l'en-tête Last-Modified enregistré pour chaque URL."""

    def ouvrir(requete: Any, timeout: float) -> FausseReponse:
        if methodes is not None:
            methodes.append(requete.get_method())
        entete = dates.get(requete.full_url)
        return FausseReponse({} if entete is None else {"Last-Modified": entete})

    return ouvrir


def url(chemin: str) -> str:
    return f"https://exemple.fr/{chemin}"


def serveur_publication() -> Callable[..., Any]:
    return faux_serveur({url(chemin): entete for chemin, entete in PUBLICATION.items()})


def test_lit_l_en_tete_last_modified_en_utc_par_une_requete_head() -> None:
    methodes: list[str] = []
    ouvrir = faux_serveur({url("a"): "Tue, 01 Dec 2026 01:39:25 GMT"}, methodes)

    moment = derniere_modification(url("a"), ouvrir)

    assert moment.isoformat() == "2026-12-01T01:39:25+00:00"
    assert methodes == ["HEAD"]


def test_convertit_un_fuseau_horaire_en_utc() -> None:
    ouvrir = faux_serveur({url("a"): "Tue, 01 Dec 2026 02:39:25 +0100"})

    assert derniere_modification(url("a"), ouvrir).isoformat() == "2026-12-01T01:39:25+00:00"


@pytest.mark.parametrize("entete", [None, "pas une date"])
def test_en_tete_absent_ou_illisible(entete: str | None) -> None:
    dates = {} if entete is None else {url("a"): entete}

    with pytest.raises(PublicationError):
        derniere_modification(url("a"), faux_serveur(dates))


def test_fichier_inaccessible() -> None:
    def ouvrir(requete: Any, timeout: float) -> FausseReponse:
        raise OSError("connexion refusée")

    with pytest.raises(PublicationError, match="inaccessible"):
        derniere_modification(url("a"), ouvrir)


def test_date_de_la_publication_mesuree() -> None:
    urls = [url(chemin) for chemin in PUBLICATION]

    assert date_publication(urls, ouvrir=serveur_publication()) == date(2026, 12, 1)


def test_une_execution_en_retard_retombe_sur_la_meme_date() -> None:
    """Le résultat ne dépend que de la source, pas du jour où le job tourne."""
    urls = [url(chemin) for chemin in PUBLICATION]

    premiere = date_publication(urls, ouvrir=serveur_publication())
    seconde = date_publication(urls, ouvrir=serveur_publication())

    assert premiere == seconde == date(2026, 12, 1)


def test_publication_en_cours_ou_incomplete() -> None:
    ouvrir = faux_serveur(
        {
            url("dpe/part-0.parquet"): "Tue, 08 Dec 2026 01:39:25 GMT",
            url("dpe/part-1.parquet"): "Tue, 01 Dec 2026 01:39:25 GMT",
        }
    )

    with pytest.raises(PublicationError, match="en cours ou incomplète"):
        date_publication([url("dpe/part-0.parquet"), url("dpe/part-1.parquet")], ouvrir=ouvrir)


def test_ecart_tolere_parametrable() -> None:
    urls = [url(chemin) for chemin in PUBLICATION]

    with pytest.raises(PublicationError):
        date_publication(urls, ecart_max=timedelta(minutes=1), ouvrir=serveur_publication())


def test_aucun_fichier_a_dater() -> None:
    with pytest.raises(PublicationError, match="Aucun fichier"):
        date_publication([], ouvrir=faux_serveur({}))


def test_fichiers_de_la_base(tmp_path: Path) -> None:
    base = fausse_base(tmp_path)

    fichiers = fichiers_de_la_base(base, PREFIXES)

    assert fichiers[0] == base
    assert len(fichiers) == 1 + 7 * len(PREFIXES)
    assert all(f.endswith(("part-0.parquet", "part-1.parquet")) for f in fichiers[1:])


def test_main_ecrit_la_date_sur_la_sortie_standard(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(publication, "fichiers_de_la_base", lambda base: [base])
    monkeypatch.setattr(publication, "date_publication", lambda urls: date(2026, 12, 1))

    assert main([]) == 0
    assert capsys.readouterr().out == "2026-12-01\n"


def test_main_renvoie_1_si_la_date_est_illisible(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def echec(urls: list[str]) -> date:
        raise PublicationError("publication en cours")

    monkeypatch.setattr(publication, "fichiers_de_la_base", lambda base: [base])
    monkeypatch.setattr(publication, "date_publication", echec)

    assert main([]) == 1
    assert capsys.readouterr().out == ""
