"""Herstel uit het onderzoek naar "profiel in profiel" (#45), vastgelegd op kleine zelfgemaakte profielen.

De gevallen hieronder komen in de volledige databases niet voor (zie
``docs/plannen/onderzoek-impact/45-profiel-in-profiel-import-en-peilen.md``), maar het bedoelde
gedrag ligt hiermee vast.
"""

import pytest
import shapely.geometry

from legger.core.profile_match_a import mkmogelijktheoprofiel, overbreedte_uit_delen, prof_in_prof


def rechthoek(links, rechts, bodem, boven=0.0):
    """Maak een rechthoekig gemeten profiel.

    Parameters
    ----------
    links, rechts : float
        Afstand van de linker- en rechterwand [m].
    bodem : float
        Hoogte van de bodem [m].
    boven : float, optional
        Hoogte van de bovenkant (het peil) [m].

    Returns
    -------
    shapely.geometry.Polygon
        Het profiel als rechthoek.
    """
    return shapely.geometry.Polygon([(links, boven), (links, bodem), (rechts, bodem), (rechts, boven)])


def test_volledig_passend_traject_vanaf_de_eerste_stap_krijgt_het_midden():
    """Past het theoretisch profiel al na de eerste stap, dan is de plek het midden van het traject.

    Gemeten profiel 1000 m breed, theoretisch profiel 1 m breed: het past van de eerste tot en met
    de 99e stap. De plek hoort dan rond het midden van het gemeten profiel te liggen, niet op de
    laatste stap waar het nog paste.
    """
    profgem = rechthoek(0.0, 1000.0, -2.0)
    proftheo = mkmogelijktheoprofiel(0.25, 1.0, 0.5, 0.0)  # 1 m breed op het peil
    stap = (1000.0 + 2 * 1.0) / 100

    fit, optimaal, _, _, _, _ = prof_in_prof(profgem, proftheo)

    assert fit == pytest.approx(1.0)
    assert abs(optimaal + 0.5 - 500.0) < stap


def test_traject_met_gelijk_grootste_overlap_vanaf_de_eerste_stap_krijgt_het_midden():
    """Is de overlap vanaf de eerste stap al het grootst en daarna even groot, dan het midden daarvan.

    Gemeten profiel 1 m breed, theoretisch profiel 1000 m breed en minder diep: het gemeten profiel
    valt vanaf de eerste stap helemaal binnen de breedte van het theoretisch profiel. De plek hoort
    dan zo te liggen dat het theoretisch profiel ongeveer midden boven het gemeten profiel ligt.
    """
    profgem = rechthoek(0.0, 1.0, -2.0)
    proftheo = mkmogelijktheoprofiel(0.0, 1.0, 1000.0, 0.0)
    stap = (1.0 + 2 * 1000.0) / 100

    fit, optimaal, _, _, _, _ = prof_in_prof(profgem, proftheo)

    assert fit == pytest.approx(1.0 / 1000.0)
    assert abs(optimaal + 500.0 - 0.5) < stap


def lijn(van, tot, hoogte=-0.001):
    """Maak een horizontaal lijnstuk.

    Parameters
    ----------
    van, tot : float
        Begin en eind van het lijnstuk [m].
    hoogte : float, optional
        Hoogte van het lijnstuk [m].

    Returns
    -------
    shapely.geometry.LineString
        Het lijnstuk.
    """
    return shapely.geometry.LineString([(van, hoogte), (tot, hoogte)])


def test_overbreedte_bij_twee_lijnstukken():
    """Twee lijnstukken: links het eerste, rechts het tweede."""
    delen = [lijn(0.0, 1.5), lijn(4.0, 6.5)]

    assert overbreedte_uit_delen(delen, 0.0, 6.5) == (1.5, 2.5)


def test_overbreedte_bij_drie_lijnstukken_is_het_eerste_en_het_laatste():
    """Drie lijnstukken (een restje in het midden): links het eerste, rechts het laatste stuk."""
    delen = [lijn(0.0, 1.5), lijn(1.5, 1.5000001), lijn(4.0, 6.5)]

    links, rechts = overbreedte_uit_delen(delen, 0.0, 6.5)

    assert links == pytest.approx(1.5)
    assert rechts == pytest.approx(2.5)


@pytest.mark.parametrize(
    "delen",
    [
        [lijn(0.5, 1.5), lijn(4.0, 6.5)],  # begint niet aan de linkerwand
        [lijn(0.0, 1.5), lijn(4.0, 6.0)],  # eindigt niet aan de rechterwand
        [lijn(0.0, 6.5)],  # één lijnstuk
        [lijn(0.0, 1.0), lijn(2.0, 3.0), lijn(4.0, 5.0), lijn(5.5, 6.5)],  # vier lijnstukken
    ],
)
def test_geen_overbreedte_als_de_lijnstukken_niet_aan_beide_wanden_liggen(delen):
    """Liggen de lijnstukken niet tegen beide wanden, of zijn het er niet twee of drie, dan 0."""
    assert overbreedte_uit_delen(delen, 0.0, 6.5) == (0.0, 0.0)


# hoogte ten opzichte van het peil per afstand; het tweede gemeten profiel is smaller en ondieper
GEMETEN_PROFIELEN = {
    1: [(0, 0.5), (1, 0.0), (2, -1.0), (6, -1.0), (7, 0.0), (8, 0.5)],
    2: [(0, 0.5), (1, 0.0), (2, -0.6), (3, -0.6), (4, 0.0), (5, 0.5)],
}


@pytest.fixture
def twee_gemeten_profielen(testdatabase):
    """Voer "profiel in profiel" uit op één hydrovak met twee gemeten profielen en twee varianten.

    Elke variant krijgt dan twee rijen van type ``t`` in ``profielfiguren`` met dezelfde ``profid``,
    één per gemeten profiel.

    Returns
    -------
    tuple of (str, dict)
        Het pad van de database en per variant de waarden van ``t_fit`` in de volgorde van opslaan.
    """
    from legger.core.profile_match_a import doe_profinprof, maaktabellen
    from legger.db.spatialite import load_spatialite

    con = load_spatialite(testdatabase)
    hydro_id, peil = con.execute(
        "SELECT id, streefpeil FROM hydroobject WHERE streefpeil IS NOT NULL ORDER BY id LIMIT 1"
    ).fetchone()
    con.execute("DELETE FROM geselecteerd")
    con.execute("DELETE FROM varianten")
    con.execute("DELETE FROM profielpunten")
    con.execute("DELETE FROM profielen")
    for naam, diepte, bodembreedte in [("smal", 0.5, 0.5), ("breed", 0.9, 3.5)]:
        con.execute(
            "INSERT INTO varianten (id, hydro_id, talud, diepte, bodembreedte) VALUES (?, ?, 1.0, ?, ?)",
            (naam, hydro_id, diepte, bodembreedte),
        )
    for pro_id, punten in GEMETEN_PROFIELEN.items():
        con.execute(
            "INSERT INTO profielen (pro_id, proident, hydro_id) VALUES (?, ?, ?)", (pro_id, "P%d" % pro_id, hydro_id)
        )
        for volgnr, (afstand, hoogte) in enumerate(punten):
            con.execute(
                "INSERT INTO profielpunten (pro_pro_id, iws_volgnr, iws_hoogte, osmomsch, geometry) "
                "VALUES (?, ?, ?, 'Z1', MakePoint(?, ?, 28992))",
                (pro_id, volgnr, peil + hoogte, 100000.0 + afstand, 500000.0 + 10 * pro_id),
            )
    con.commit()
    maaktabellen(con.cursor())
    assert doe_profinprof(con.cursor(), con.cursor()) == "klaar"
    con.commit()
    fits = {}
    for profid, t_fit in con.execute(
        "SELECT profid, t_fit FROM profielfiguren WHERE type_prof = 't' ORDER BY rowid"
    ).fetchall():
        fits.setdefault(profid, []).append(t_fit)
    con.close()
    assert {profid: len(waarden) for profid, waarden in fits.items()} == {"smal": 2, "breed": 2}
    assert fits["breed"][0] != fits["breed"][1]
    return testdatabase, fits


def test_elke_rij_van_profielfiguren_is_een_eigen_object(twee_gemeten_profielen):
    """Twee rijen met dezelfde ``profid`` worden twee objecten, niet één samengevoegd object."""
    from legger.db.legger import ProfielFiguren, Varianten
    from legger.db.legger_database import LeggerDatabase

    path, fits = twee_gemeten_profielen
    session = LeggerDatabase(path).get_session()
    try:
        for naam, verwacht in fits.items():
            variant = session.query(Varianten).filter_by(id=naam).one()
            assert [figuur.t_fit for figuur in variant.figuren] == verwacht
            rijen = session.query(ProfielFiguren).filter_by(profid=naam, type_prof="t").all()
            assert len({id(rij) for rij in rijen}) == 2
            assert sorted(rij.t_fit for rij in rijen) == sorted(verwacht)
    finally:
        session.close()


def test_sleutel_van_profielfiguren_geeft_geen_afwijking_en_geen_nieuwe_kolom(twee_gemeten_profielen, caplog):
    """De sleutel per rij (``rowid``) staat niet als kolom in de database en geeft geen afwijking.

    Bij het openen wordt ook niet geprobeerd ``rowid`` als kolom toe te voegen (dat weigert SQLite,
    met een waarschuwing in het log).
    """
    import logging
    import sqlite3

    from legger.db.legger_database import LeggerDatabase

    path, _ = twee_gemeten_profielen
    with caplog.at_level(logging.INFO):
        assert LeggerDatabase(path).create_and_check_fields() == []
    assert "rowid" not in caplog.text
    con = sqlite3.connect(path)
    kolommen = [rij[1] for rij in con.execute("PRAGMA table_info(profielfiguren)")]
    con.close()
    assert "rowid" not in kolommen
