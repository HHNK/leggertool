# -*- coding: utf-8 -*-
"""Een SQLite-database openen met de SpatiaLite-extensie geladen."""

import logging
import sqlite3

logger = logging.getLogger(__name__)


def load_spatialite_base(con, connection_record):
    """Laad de SpatiaLite-extensie op een SQLite-verbinding.

    Probeert achtereenvolgens een aantal bibliotheeknamen en stopt bij de eerste die laadt. Werkwijze
    volgens https://geoalchemy-2.readthedocs.io/en/latest/spatialite_tutorial.html.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding waarop de extensie wordt geladen.
    connection_record : object
        Wordt door SQLAlchemy meegegeven bij de gebeurtenis ``connect``; wordt hier niet gebruikt.

    Raises
    ------
    RuntimeError
        Als geen van de bibliotheken geladen kan worden.
    """
    import sqlite3

    con.enable_load_extension(True)
    cur = con.cursor()
    libs = [
        # SpatiaLite >= 4.2 and Sqlite >= 3.7.17, should work on all platforms
        ("mod_spatialite", "sqlite3_modspatialite_init"),
        # SpatiaLite >= 4.2 and Sqlite < 3.7.17 (Travis)
        ("mod_spatialite.so", "sqlite3_modspatialite_init"),
        # SpatiaLite < 4.2 (linux)
        ("libspatialite.so", "sqlite3_extension_init"),
    ]
    found = False
    for lib, entry_point in libs:
        try:
            cur.execute("select load_extension('{}', '{}')".format(lib, entry_point))
        except sqlite3.OperationalError:
            logger.info("Loading extension %s from %s failed, trying the next", entry_point, lib)
            continue
        else:
            logger.info("Successfully loaded extension %s from %s.", entry_point, lib)
            found = True
            break
    if not found:
        raise RuntimeError("Cannot find any suitable spatialite module")
    cur.close()
    con.enable_load_extension(False)


def load_spatialite(path: str):
    """Open een SQLite-database met de SpatiaLite-extensie geladen.

    Parameters
    ----------
    path : str
        Pad van de database.

    Returns
    -------
    sqlite3.Connection
        Verbinding met de database.
    """
    con = sqlite3.connect(path)
    load_spatialite_base(con, "")
    return con
