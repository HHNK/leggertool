"""Schrijven naar de leggerdatabase terwijl de kaart er lagen uit tekent.

De kaart van QGIS leest de lagen uit dezelfde spatialite-database als waar de plugin naar schrijft.
Zolang dat tekenen loopt kan SQLite een commit niet afmaken en volgt na het wachten
``database is locked``. De hulpen hier stoppen het tekenen vóór het schrijven, verversen de kaart
erna en herhalen een commit één keer als de database toch vergrendeld was.
"""

import logging
import sqlite3
from contextlib import contextmanager

log = logging.getLogger(__name__)


def is_locked_error(error):
    """Geef of een fout de melding van SQLite is dat de database vergrendeld is.

    Parameters
    ----------
    error : Exception
        De opgevangen fout.

    Returns
    -------
    bool
        True bij een ``sqlite3.OperationalError`` met ``database is locked``.
    """
    return isinstance(error, sqlite3.OperationalError) and "database is locked" in str(error)


@contextmanager
def rendering_paused(iface, always_refresh=False):
    """Stop het tekenen van de kaart voor de duur van het blok en ververs de kaart daarna.

    Het tekenen wordt alleen gestopt als het loopt; ``stopRendering`` keert pas terug als het
    tekenen is gestopt. Na het blok, ook als dat met een fout eindigt, wordt de kaart ververst.

    Parameters
    ----------
    iface : QgisInterface or None
        Interface van QGIS. Zonder interface of zonder kaartvenster gebeurt er niets.
    always_refresh : bool, optional
        Ververs de kaart na het blok ook als ze vooraf niet tekende, bijvoorbeeld omdat het blok
        gegevens wijzigt die op de kaart staan. Standaard wordt alleen ververst als het tekenen
        is gestopt.

    Yields
    ------
    None
    """
    canvas = iface.mapCanvas() if iface is not None else None
    was_drawing = canvas is not None and canvas.isDrawing()
    if was_drawing:
        # does not return before the rendering has stopped
        canvas.stopRendering()
    try:
        yield
    finally:
        if canvas is not None and (was_drawing or always_refresh):
            canvas.refresh()


def commit_with_retry(connection):
    """Commit op een verbinding van ``sqlite3`` en herhaal dat één keer bij ``database is locked``.

    Na een mislukte commit staan de wijzigingen nog klaar in de verbinding; de tweede poging
    schrijft ze alsnog weg.

    Parameters
    ----------
    connection : sqlite3.Connection
        De verbinding met de wijzigingen.

    Raises
    ------
    sqlite3.OperationalError
        Als de commit om een andere reden mislukt, of ook de tweede keer.
    """
    try:
        connection.commit()
    except sqlite3.OperationalError as e:
        if not is_locked_error(e):
            raise
        log.warning("database is locked bij commit, tweede poging")
        connection.commit()
