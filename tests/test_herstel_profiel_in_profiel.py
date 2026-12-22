"""Herstel uit het onderzoek naar "profiel in profiel" (#45), vastgelegd op kleine zelfgemaakte profielen.

De gevallen hieronder komen in de volledige databases niet voor (zie
``docs/plannen/onderzoek-impact/45-profiel-in-profiel-import-en-peilen.md``), maar het bedoelde
gedrag ligt hiermee vast.
"""

import pytest
import shapely.geometry

from legger.core.profile_match_a import mkmogelijktheoprofiel, prof_in_prof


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
