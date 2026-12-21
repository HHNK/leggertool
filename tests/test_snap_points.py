"""Tests voor "punten snappen": begin- en eindpunten binnen 50 cm op elkaar leggen."""

import shutil

from legger.core.snap_points import snap_points
from legger.db.legger_database import load_spatialite
from legger.gui.views.calculating_profiles import ProfileCalculationWidget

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


def test_snappen_is_herhaalbaar(testdatabase, tmp_path):
    verschuif_beginpunt(testdatabase)

    results = [snap(shutil.copy(testdatabase, tmp_path / f"run{nr}.sqlite")) for nr in range(6)]

    assert all(result == results[0] for result in results)


# drie eindpunten op één knooppunt: A = eindpunt van 86083 (kleinste sleutel), B = eindpunt van 339582,
# C = beginpunt van 339674 (grootste sleutel)
KETEN_B = 339582
KETEN_C = 339674


def maak_keten(path):
    """Leg B op 0,4 m en C op 0,8 m van A, zodat A-B en B-C binnen 0,5 m liggen en A-C niet.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.
    """
    con = load_spatialite(path)
    con.execute(
        "UPDATE hydroobject SET geometry = SetEndPoint(geometry, "
        "MakePoint(ST_X(ST_EndPoint(geometry)) + 0.4, ST_Y(ST_EndPoint(geometry)), 28992)) WHERE id = ?",
        (KETEN_B,),
    )
    con.execute(
        "UPDATE hydroobject SET geometry = SetStartPoint(geometry, "
        "MakePoint(ST_X(ST_StartPoint(geometry)) + 0.8, ST_Y(ST_StartPoint(geometry)), 28992)) WHERE id = ?",
        (KETEN_C,),
    )
    con.commit()
    con.close()


def snap_en_tel(path):
    """Voer "punten snappen" uit en geef het aantal punten dat volgens de functie nog los ligt.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.

    Returns
    -------
    int
        De uitkomst van ``snap_points``.
    """
    con = load_spatialite(path)
    con.isolation_level = None
    aantal = snap_points(con.cursor())
    con.close()
    return aantal


def test_keten_geeft_na_een_keer_snappen_nog_losse_punten(testdatabase):
    # punt 68: C komt na één keer op de oude plek van B en ligt dan 0,4 m van A en B
    maak_keten(testdatabase)

    assert snap_en_tel(testdatabase) == 3
    assert losse_punten(testdatabase) > 0

    assert snap_en_tel(testdatabase) == 0
    assert losse_punten(testdatabase) == 0


def test_snappen_zonder_keten_meldt_geen_losse_punten(testdatabase):
    verschuif_beginpunt(testdatabase)

    assert snap_en_tel(testdatabase) == 0


def test_rekenvenster_meldt_losse_punten_na_snappen(ketendatabase, iface):
    maak_keten(ketendatabase)
    venster = ProfileCalculationWidget(None, iface, ketendatabase, ts_datasource=None, parent_class=None)

    venster.execute_snap_points()
    assert venster.feedbacktext.toPlainText() == (
        "De punten zijn gesnapt. Er liggen nog 3 begin- of eindpunten binnen 0,5 m van een ander punt "
        "zonder ermee samen te vallen. Voer 'Snap hydroobjecten' nog een keer uit."
    )

    venster.execute_snap_points()
    assert venster.feedbacktext.toPlainText() == "De punten zijn gesnapt."
    venster.close()
