"""Date de publication de la base complète de l'ADEME (ADR-0006).

La photographie est datée par la publication de la source, et non par l'horloge du
runner : une exécution retardée, lancée en double ou un autre jour retombe sur la même
date, et le workflow n'a alors rien à refaire.

Mesure du 1er décembre 2026 : les fichiers Parquet des tables dpe et dpe_t_adresse ont
été réécrits en 15 secondes, le fichier dpe.duckdb 4 minutes plus tard. Un écart de plus
d'une heure entre les fichiers signale une publication en cours ou incomplète : on
n'extrait pas une base à moitié mise à jour.
"""

import argparse
import email.utils
import logging
import sys
import urllib.request
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from typing import Any

import duckdb

from dpe_dvf.base_complete.extraction import (
    PREFIXES,
    TABLES_PARTITIONNEES,
    ExtractionError,
    definition_vue,
    lister_fichiers,
)
from dpe_dvf.config import Settings

logger = logging.getLogger(__name__)

ECART_MAX = timedelta(hours=1)
DELAI_REQUETE_SECONDES = 30


class PublicationError(Exception):
    """Date de publication illisible, ou publication en cours ou incomplète."""


def _litteral(texte: str) -> str:
    """Chaîne SQL entre apostrophes, avec les apostrophes internes doublées."""
    return "'" + texte.replace("'", "''") + "'"


def derniere_modification(
    url: str, ouvrir: Callable[..., Any] = urllib.request.urlopen
) -> datetime:
    """Date de dernière modification d'un fichier distant (en-tête Last-Modified), en UTC."""
    requete = urllib.request.Request(url, method="HEAD")
    try:
        with ouvrir(requete, timeout=DELAI_REQUETE_SECONDES) as reponse:
            entete = reponse.headers.get("Last-Modified")
    except OSError as erreur:
        raise PublicationError(f"Fichier inaccessible : {url} ({erreur})") from erreur
    if not entete:
        raise PublicationError(f"En-tête Last-Modified absent : {url}")
    try:
        moment = email.utils.parsedate_to_datetime(entete)
    except ValueError as erreur:
        raise PublicationError(f"En-tête Last-Modified illisible : {entete!r}") from erreur
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    return moment.astimezone(UTC)


def date_publication(
    urls: Iterable[str],
    ecart_max: timedelta = ECART_MAX,
    ouvrir: Callable[..., Any] = urllib.request.urlopen,
) -> date:
    """Jour (UTC) de la dernière publication, si tous les fichiers en font partie.

    Lève PublicationError si un fichier ne peut pas être daté, ou si les fichiers ont été
    modifiés à plus de `ecart_max` d'intervalle (publication en cours ou incomplète).
    """
    moments = [derniere_modification(url, ouvrir) for url in urls]
    if not moments:
        raise PublicationError("Aucun fichier à dater")
    premier, dernier = min(moments), max(moments)
    if dernier - premier > ecart_max:
        raise PublicationError(
            "Publication en cours ou incomplète : fichiers modifiés entre "
            f"{premier:%Y-%m-%d %H:%M:%S} et {dernier:%Y-%m-%d %H:%M:%S} UTC"
        )
    logger.info(
        "Base publiée le %s : %d fichiers modifiés entre %s et %s UTC",
        dernier.date(),
        len(moments),
        f"{premier:%H:%M:%S}",
        f"{dernier:%H:%M:%S}",
    )
    return dernier.date()


def fichiers_de_la_base(base: str, prefixes: str = PREFIXES) -> list[str]:
    """La base elle-même, puis les fichiers part-X de chaque table extraite."""
    fichiers = [base]
    con = duckdb.connect()
    try:
        con.execute(f"ATTACH {_litteral(base)} AS ademe (READ_ONLY)")
        for table in TABLES_PARTITIONNEES:
            fichiers.extend(lister_fichiers(definition_vue(con, table), prefixes).values())
    finally:
        con.close()
    return fichiers


def main(argv: Sequence[str] | None = None) -> int:
    """Commande dpe-date-publication : écrit la date (AAAA-MM-JJ) sur la sortie standard.

    Le journal part sur la sortie d'erreur, pour que le workflow ne lise que la date.
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s : %(message)s",
    )
    argparse.ArgumentParser(
        description="Date de la dernière publication de la base complète des DPE."
    ).parse_args(argv)

    settings = Settings()
    try:
        jour = date_publication(fichiers_de_la_base(settings.base_complete_url))
    except (PublicationError, ExtractionError):
        logger.exception("Date de publication de la base complète illisible")
        return 1
    print(jour.isoformat())
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
