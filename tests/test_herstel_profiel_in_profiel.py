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
