"""Legt het huidige gedrag van "profiel in profiel" vast op een klein nagebouwd gemeten profiel.

``doe_profinprof`` legt elke variant van een hydrovak in het gemeten profiel en schrijft fit,
plaats, overdiepte en overbreedte naar ``profielfiguren`` (bevindingen, punt 119). Het gemeten
profiel is een bak onder het peil: 6 m breed op het peil, taluds 1:1, bodem van 4 m op 1 m
diepte (natte doorsnede 5 m²)::

    afstand   0     1     2 ......... 6     7     8
    hoogte  +0,5    0    -1          -1     0   +0,5     (ten opzichte van het peil)
"""

import pytest

from legger.core.profile_match_a import doe_profinprof, maaktabellen
from legger.db.spatialite import load_spatialite

PUNTEN = [(0, 0.5), (1, 0.0), (2, -1.0), (6, -1.0), (7, 0.0), (8, 0.5)]

# naam, talud, waterdiepte, bodembreedte
VARIANTEN = [
    ("past", 1.0, 0.5, 2.0),  # 3 m breed op het peil, 1,25 m²
    ("te_diep", 1.0, 1.5, 1.0),  # 4 m breed op het peil, 0,5 m dieper dan de gemeten bodem
    ("te_breed", 1.0, 0.5, 8.0),  # 9 m breed op het peil
    ("precies", 1.0, 1.0, 4.0),  # dezelfde maten als het gemeten profiel
]


@pytest.fixture(scope="module")
def figuren(lege_testdatabase, tmp_path_factory):
    """Voer "profiel in profiel" uit op één hydrovak met één gemeten profiel en vier varianten.

    Returns
    -------
    tuple of (float, dict)
        Het streefpeil van het hydrovak en per ``profid`` de rij uit ``profielfiguren`` als dict.
    """
    import shutil

    path = str(shutil.copy(lege_testdatabase, tmp_path_factory.mktemp("profinprof") / "testset.sqlite"))
    con = load_spatialite(path)
    hydro_id, peil = con.execute(
        "SELECT id, streefpeil FROM hydroobject WHERE streefpeil IS NOT NULL ORDER BY id LIMIT 1"
    ).fetchone()
    con.execute("DELETE FROM geselecteerd")
    con.execute("DELETE FROM varianten")
    for naam, talud, diepte, bodembreedte in VARIANTEN:
        con.execute(
            "INSERT INTO varianten (id, hydro_id, talud, diepte, bodembreedte) VALUES (?, ?, ?, ?, ?)",
            (naam, hydro_id, talud, diepte, bodembreedte),
        )
    con.execute("INSERT INTO profielen (pro_id, proident, hydro_id) VALUES (1, 'P1', ?)", (hydro_id,))
    for volgnr, (afstand, hoogte) in enumerate(PUNTEN):
        con.execute(
            "INSERT INTO profielpunten (pro_pro_id, iws_volgnr, iws_hoogte, osmomsch, geometry) "
            "VALUES (1, ?, ?, 'Z1', MakePoint(?, ?, 28992))",
            (volgnr, peil + hoogte, 100000.0 + afstand, 500000.0),
        )
    con.commit()

    maaktabellen(con.cursor())
    assert doe_profinprof(con.cursor(), con.cursor()) == "klaar"
    con.commit()

    cursor = con.execute("SELECT * FROM profielfiguren")
    kolommen = [kolom[0] for kolom in cursor.description]
    rijen = {rij[1]: dict(zip(kolommen, rij)) for rij in cursor.fetchall()}
    assert {rij["id_hydro"] for rij in rijen.values()} == {hydro_id}
    con.close()
    return peil, rijen


def maten(rij):
    """Geef de uitkomsten van een variant uit ``profielfiguren``.

    Parameters
    ----------
    rij : dict
        Rij uit ``profielfiguren``.

    Returns
    -------
    tuple of float
        Fit, plaats, rest van het gemeten profiel, overdiepte, overbreedte links en rechts.
    """
    return tuple(
        rij[kolom] for kolom in ("t_fit", "t_afst", "g_rest", "t_overdiepte", "t_overbreedte_l", "t_overbreedte_r")
    )


def test_gemeten_profiel_is_de_natte_doorsnede_onder_het_peil(figuren):
    peil, rijen = figuren

    assert sorted(rijen) == ["P1", "past", "precies", "te_breed", "te_diep"]
    gemeten = rijen["P1"]
    assert gemeten["type_prof"] == "m"
    assert gemeten["peil"] == peil
    # de punten boven het peil vallen weg; de doorsnede loopt van afstand 1 tot 7
    assert gemeten["coord"] == f"POLYGON ((1 {peil:g}, 2 {peil - 1:g}, 6 {peil - 1:g}, 7 {peil:g}, 1 {peil:g}))"
    assert maten(gemeten) == (None, None, None, None, None, None)
    assert {rijen[naam]["type_prof"] for naam, *_ in VARIANTEN} == {"t"}


def test_variant_die_past(figuren):
    """De variant past helemaal en ligt (op een stap na) in het midden van het gemeten profiel."""
    fit, plaats, rest, overdiepte, links, rechts = maten(figuren[1]["past"])

    assert fit == pytest.approx(1.0)
    # het midden zou 2,5 zijn; de stap van het schuiven is (6 + 2 * 3) / 200 = 0,06 m
    assert plaats == pytest.approx(2.53, abs=1e-5)
    # 1,25 m² van de 5 m² is bedekt
    assert rest == pytest.approx(0.75)
    # onder de bodem van de variant (0,5 m onder het peil) ligt nog 0,5 m water
    assert overdiepte == pytest.approx(0.5)
    # samen de 6 m van het gemeten profiel min de 3 m van de variant
    assert (links, rechts) == pytest.approx((1.53, 1.47), abs=1e-5)


def test_variant_die_te_diep_is(figuren):
    """De variant steekt 0,5 m onder de gemeten bodem: 3,0 van de 3,75 m² past.

    Die overlap is over een heel traject even groot. De variant komt dan niet in het midden
    van dat traject (plaats 2,0) maar aan het rechter eind, tegen de rechteroever.
    """
    fit, plaats, rest, overdiepte, links, rechts = maten(figuren[1]["te_diep"])

    assert fit == pytest.approx(0.8)
    assert plaats == pytest.approx(2.985, abs=1e-5)
    assert rest == pytest.approx(0.4)
    assert overdiepte == 0.0
    assert (links, rechts) == pytest.approx((1.985, 0.015), abs=1e-5)


def test_variant_die_te_breed_is(figuren):
    """De variant is breder dan het gemeten profiel: er is geen overbreedte."""
    fit, plaats, rest, overdiepte, links, rechts = maten(figuren[1]["te_breed"])

    # 2,75 van de 4,25 m² past
    assert fit == pytest.approx(2.75 / 4.25, abs=1e-6)
    assert plaats == pytest.approx(-0.5, abs=1e-5)
    assert rest == pytest.approx(0.45)
    assert overdiepte == pytest.approx(0.28125)
    assert (links, rechts) == (0.0, 0.0)


def test_variant_met_de_maten_van_het_gemeten_profiel(figuren):
    """Een variant die precies even groot is als het gemeten profiel, past niet helemaal.

    Het schuiven gaat in stappen van (6 + 2 * 6) / 200 = 0,09 m en komt niet precies op de
    plaats 1,0 uit; de beste stap ligt 0,075 m ernaast en geeft een fit van 0,994.
    """
    fit, plaats, rest, overdiepte, links, rechts = maten(figuren[1]["precies"])

    assert fit == pytest.approx(0.994, abs=1e-6)
    assert plaats == pytest.approx(1.075, abs=1e-5)
    assert rest == pytest.approx(0.006, abs=1e-6)
    assert overdiepte == 0.0
    assert (links, rechts) == (0.0, 0.0)
