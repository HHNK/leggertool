"""Tests bij de herstelde punten van #43 (standaardprofielen, ``core/automatic_fill_legger.py``)."""

import logging
import sqlite3

import pytest

from legger.core import validate_database as vd
from legger.core.automatic_fill_legger import AutomaticFillLegger, automatic_fill_legger
from legger.db.spatialite import load_spatialite


def twee_hydrovakken_met_standaardprofielen(con):
    """Geef twee hydrovakken uit de testset die standaardprofielen hebben.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met een kopie van de testdatabase ná de rekenketen.

    Returns
    -------
    list of tuple
        Twee keer ``(id, code)``, oplopend op id; alleen hydrovakken met ``soort_vak`` leeg.
    """
    return con.execute(
        "SELECT DISTINCT h.id, h.code FROM hydroobject h JOIN kenmerken k ON k.hydro_id = h.id "
        "JOIN varianten v ON v.hydro_id = h.id WHERE k.soort_vak IS NULL AND v.standaard_profiel_code IS NOT NULL "
        "ORDER BY h.id LIMIT 2"
    ).fetchall()


def standaardvarianten(con, hydro_id):
    """Geef de standaardvarianten van een hydrovak.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase.
    hydro_id : int
        Id van het hydrovak.

    Returns
    -------
    list of tuple
        ``(id, verhang, verhang_inlaat)`` per standaardvariant, gesorteerd op id.
    """
    return con.execute(
        "SELECT id, verhang, verhang_inlaat FROM varianten "
        "WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL ORDER BY id",
        (hydro_id,),
    ).fetchall()


def test_dubbele_code_overschrijft_eerste_hydrovak_niet(ketendatabase, caplog):
    con = load_spatialite(ketendatabase)
    (eerste, code), (tweede, _) = twee_hydrovakken_met_standaardprofielen(con)
    # zelfde grondsoort en voorkeurstalud: alle ids van de standaardprofielen botsen; een ander debiet
    # geeft een ander verhang
    con.execute(
        "UPDATE kenmerken SET (grondsoort, taludvoorkeur) = "
        "(SELECT grondsoort, taludvoorkeur FROM kenmerken WHERE hydro_id = ?) WHERE hydro_id = ?",
        (eerste, tweede),
    )
    con.execute("UPDATE hydroobject SET debiet = 0.01 WHERE id = ?", (tweede,))
    varianten_eerste = standaardvarianten(con, eerste)
    keuze_eerste = con.execute("SELECT variant_id FROM geselecteerd WHERE hydro_id = ?", (eerste,)).fetchone()
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (tweede,))
    con.execute("DELETE FROM varianten WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL", (tweede,))
    con.execute("UPDATE hydroobject SET code = ? WHERE id = ?", (code, tweede))
    con.commit()
    con.close()

    with caplog.at_level(logging.WARNING, logger="legger"):
        automatic_fill_legger(ketendatabase, add_only=True)
        automatic_fill_legger(ketendatabase, fill_where_possible=True)

    con = load_spatialite(ketendatabase)
    # de standaardprofielen van het eerste hydrovak zijn niet bijgewerkt met de debieten van het tweede
    assert standaardvarianten(con, eerste) == varianten_eerste
    assert con.execute("SELECT variant_id FROM geselecteerd WHERE hydro_id = ?", (eerste,)).fetchone() == keuze_eerste
    # het tweede hydrovak krijgt geen standaardprofielen en geen keuze
    assert standaardvarianten(con, tweede) == []
    assert con.execute("SELECT count(*) FROM geselecteerd WHERE hydro_id = ?", (tweede,)).fetchone()[0] == 0
    assert con.execute("SELECT count(*) FROM geselecteerd WHERE variant_id IS NULL").fetchone()[0] == 0
    con.close()
    assert any(str(tweede) in r.getMessage() and r.levelno == logging.WARNING for r in caplog.records)


@pytest.mark.parametrize("lege_code", ["", None])
def test_lege_code_geeft_geen_keuze_zonder_variant(ketendatabase, lege_code):
    con = load_spatialite(ketendatabase)
    hydrovakken = twee_hydrovakken_met_standaardprofielen(con)
    # zelfde grondsoort en voorkeurstalud: alle ids van de standaardprofielen botsen
    con.execute(
        "UPDATE kenmerken SET (grondsoort, taludvoorkeur) = "
        "(SELECT grondsoort, taludvoorkeur FROM kenmerken WHERE hydro_id = ?) WHERE hydro_id = ?",
        (hydrovakken[0][0], hydrovakken[1][0]),
    )
    for hydro_id, _ in hydrovakken:
        con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (hydro_id,))
        con.execute("UPDATE hydroobject SET code = ? WHERE id = ?", (lege_code, hydro_id))
    con.commit()
    con.close()

    automatic_fill_legger(ketendatabase, add_only=True)
    automatic_fill_legger(ketendatabase, fill_where_possible=True)

    con = load_spatialite(ketendatabase)
    assert con.execute("SELECT count(*) FROM geselecteerd WHERE variant_id IS NULL").fetchone()[0] == 0
    # een keuze wijst altijd naar een standaardvariant van het eigen hydrovak
    keuzes = con.execute(
        "SELECT g.hydro_id, v.hydro_id FROM geselecteerd g JOIN varianten v ON v.id = g.variant_id "
        "WHERE g.hydro_id IN (?, ?)",
        [hydro_id for hydro_id, _ in hydrovakken],
    ).fetchall()
    con.close()
    assert len(keuzes) >= 1
    assert all(eigen == van_variant for eigen, van_variant in keuzes)


def test_datacontrole_meldt_dubbele_en_lege_codes():
    con = sqlite3.connect(":memory:")
    con.executescript("""
        CREATE TABLE hydroobject (id INTEGER PRIMARY KEY, code TEXT,
            streefpeil FLOAT, zomerpeil FLOAT, debiet FLOAT);
        CREATE TABLE kenmerken (id INTEGER PRIMARY KEY, hydro_id INTEGER,
            soort_vak INTEGER, breedte FLOAT);
        CREATE TABLE varianten (id TEXT PRIMARY KEY, hydro_id INTEGER);
        INSERT INTO hydroobject VALUES (1, 'A-1', -1.45, -1.45, 0.1), (2, 'A-1', -1.45, -1.45, 0.1),
            (3, '', -1.45, -1.45, 0.1), (4, NULL, -1.45, -1.45, 0.1), (5, 'A-5', -1.45, -1.45, 0.1),
            (6, 'P-1', -1.45, -1.45, 0.1), (7, 'P-1', -1.45, -1.45, 0.1);
        INSERT INTO kenmerken VALUES (1, 1, NULL, 2.0), (2, 2, NULL, 2.0), (3, 3, NULL, 2.0),
            (4, 4, NULL, 2.0), (5, 5, NULL, 2.0), (6, 6, 3, 2.0), (7, 7, 3, 2.0);
    """)

    findings = vd.validate_database(con, fill=False)
    con.close()

    dubbel = [f for f in findings if f["title"] == vd.TITLE_DUPLICATE_CODE]
    assert len(dubbel) == 1
    assert dubbel[0]["level"] == vd.WARNING
    # pseudo-vakken (soort_vak 3) krijgen geen standaardprofielen en tellen niet mee
    assert sorted(dubbel[0]["codes"]) == ["(leeg, id 3)", "(leeg, id 4)", "A-1", "A-1"]


def test_datacontrole_testset_heeft_geen_dubbele_codes(ketendatabase):
    con = load_spatialite(ketendatabase)
    findings = vd.validate_database(con, fill=False)
    con.close()

    assert vd.TITLE_DUPLICATE_CODE not in [f["title"] for f in findings]


@pytest.mark.parametrize("grondsoort", ["veen", "VEEN", " Veen "])
def test_grondsoort_zonder_onderscheid_in_hoofdletters(grondsoort):
    af = AutomaticFillLegger("geen-database.sqlite")

    assert af.get_profile_options_for_hydrovak(grondsoort, None) == af.get_profile_options_for_hydrovak("Veen", None)


@pytest.mark.parametrize("grondsoort", [None, "", "Klei"])
def test_onbekende_grondsoort_krijgt_profielen_van_overig(grondsoort):
    af = AutomaticFillLegger("geen-database.sqlite")

    assert af.get_profile_options_for_hydrovak(grondsoort, None) == af.get_profile_options_for_hydrovak("overig", None)


def test_save_to_database_slaat_keuze_zonder_variant_id_over():
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE geselecteerd (hydro_id INTEGER UNIQUE, variant_id TEXT, selected_on TEXT)")
    af = AutomaticFillLegger("geen-database.sqlite")
    af._cursor = con.cursor()

    af.save_to_database(
        {
            1: {"hydrovak": {"id": 1}, "option": {"variant": "1", "variant_id": "A-1_stand_R1v"}},
            2: {"hydrovak": {"id": 2}, "option": {"variant": "1", "variant_id": None}},
            3: None,
        }
    )

    assert con.execute("SELECT hydro_id, variant_id FROM geselecteerd").fetchall() == [(1, "A-1_stand_R1v")]
    con.close()


def test_hydrovak_zonder_debiet_krijgt_klasse_van_inlaatdebiet(ketendatabase):
    con = load_spatialite(ketendatabase)
    (hydro_id, _), _ = twee_hydrovakken_met_standaardprofielen(con)
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (hydro_id,))
    con.execute("UPDATE hydroobject SET debiet = NULL, debiet_inlaat = 0.03 WHERE id = ?", (hydro_id,))
    # ruime watergang en geen voorkeurstalud: elk profiel uit de klasse past
    con.execute("UPDATE kenmerken SET taludvoorkeur = NULL, breedte = 50, diepte = 5 WHERE hydro_id = ?", (hydro_id,))
    con.commit()
    con.close()

    automatic_fill_legger(ketendatabase, fill_where_possible=True)

    con = load_spatialite(ketendatabase)
    (gekozen,) = con.execute(
        "SELECT v.standaard_profiel_code FROM geselecteerd g JOIN varianten v ON v.id = g.variant_id "
        "WHERE g.hydro_id = ?",
        (hydro_id,),
    ).fetchone()
    con.close()
    # 0,03 m3/s valt in klasse B (tot 0,0417 m3/s), niet in de kleinste klasse R
    assert gekozen.startswith("B")
