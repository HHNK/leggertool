"""Tests voor "punten snappen": begin- en eindpunten binnen 50 cm op elkaar leggen."""

import shutil

import pytest

from legger.sql_models.legger_database import load_spatialite
from legger.utils.snap_points import snap_points

# hydrovak waarvan het beginpunt in de test 30 cm wordt verschoven
VERSCHOVEN = 86050


def verschuif_beginpunt(path):
    """Verschuif het beginpunt van één hydrovak 30 cm, zodat het los ligt van de aansluitende hydrovakken.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.
    """
    con = load_spatialite(path)
    con.execute(
        "UPDATE hydroobject SET geometry = SetStartPoint(geometry, "
        "MakePoint(ST_X(ST_StartPoint(geometry)) + 0.3, ST_Y(ST_StartPoint(geometry)), 28992)) WHERE id = ?",
        (VERSCHOVEN,),
    )
    con.commit()
    con.close()


def snap(path):
    """Voer "punten snappen" uit en geef de geometrie per hydrovak.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.

    Returns
    -------
    dict
        WKT van de geometrie per hydro_id.
    """
    con = load_spatialite(path)
    con.isolation_level = None
    snap_points(con.cursor())
    con.close()

    con = load_spatialite(path)
    result = dict(con.execute("SELECT id, AsText(geometry) FROM hydroobject"))
    con.close()
    return result


def losse_punten(path):
    """Tel de begin- en eindpunten die dichter dan 50 cm bij een ander punt liggen zonder samen te vallen.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.

    Returns
    -------
    int
        Aantal paren punten.
    """
    con = load_spatialite(path)
    (count,) = con.execute("""
        WITH punten AS (
            SELECT ST_StartPoint(geometry) AS punt FROM hydroobject
            UNION ALL
            SELECT ST_EndPoint(geometry) AS punt FROM hydroobject
        )
        SELECT count(*) FROM punten a, punten b
        WHERE ST_Distance(a.punt, b.punt) < 0.5 AND ST_Distance(a.punt, b.punt) > 0
    """).fetchone()
    con.close()
    return count


def test_snappen_legt_losse_punten_op_elkaar(testdatabase):
    verschuif_beginpunt(testdatabase)
    assert losse_punten(testdatabase) > 0

    snap(testdatabase)

    assert losse_punten(testdatabase) == 0


def test_snappen_zonder_losse_punten_wijzigt_niets(testdatabase):
    con = load_spatialite(testdatabase)
    before = dict(con.execute("SELECT id, AsText(geometry) FROM hydroobject"))
    con.close()

    assert snap(testdatabase) == before


@pytest.mark.skip(
    reason="punten snappen kiest willekeurig welk punt blijft liggen, de uitkomst is niet herhaalbaar "
    "(docs/plannen/bevindingen.md, punt 14); aanzetten zodra dat is opgelost"
)
def test_snappen_is_herhaalbaar(testdatabase, tmp_path):
    verschuif_beginpunt(testdatabase)

    results = [snap(shutil.copy(testdatabase, tmp_path / f"run{nr}.sqlite")) for nr in range(6)]

    assert all(result == results[0] for result in results)
