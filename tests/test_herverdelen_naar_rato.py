r"""Legt het huidige gedrag vast van de verdeling naar rato in ``Network.re_distribute_flow``.

De tests zeggen niets over de juistheid van de uitkomst; ze bewaken dat het gedrag niet
ongemerkt verandert (bevindingen, punt 119). Het netwerk is steeds een aanvoer (lijn 1) naar
een splitsing A met een primaire lijn (2) en een zijtak (3), en daarachter een tweede splitsing
B. De getallen zijn de 3Di-debieten, de pijlen de stroomrichting::

    S -1(5,0)-> A -2(3,0)-> B -4-> D
                |           \-5-> E
                3(2,0)
                v
                C -6-> F
"""

import pytest

from legger.core.network import min_flow
from legger.tests.netwerk_opbouw import bouw_netwerk

S, A, B, C, D, E, F, G, H = (0, 0), (1, 0), (2, 0), (1, 1), (3, 0), (2, -1), (1, 2), (0, 1), (3, 1)


def lijn(oid, van, naar, debiet, categorie):
    """Beschrijf een lijn voor ``bouw_netwerk``.

    Parameters
    ----------
    oid : int
        Id van de lijn.
    van, naar : tuple of (float, float)
        Begin- en eindpunt; het water stroomt bij een positief debiet van ``van`` naar ``naar``.
    debiet : float or None
        3Di-debiet.
    categorie : int
        Categorie van de watergang; 1 is primair.

    Returns
    -------
    dict
    """
    return {
        "id": oid,
        "debiet": debiet,
        "direction": 1,
        "categorieoppwaterlichaam": categorie,
        "geometry": (van, naar),
    }


AANVOER = [lijn(1, S, A, 5.0, 1), lijn(2, A, B, 3.0, 1), lijn(3, A, C, 2.0, 3)]


def herverdeel(rows):
    """Bouw het netwerk, leg de richting vast en herverdeel de debieten.

    Parameters
    ----------
    rows : list of dict
        Lijnbeschrijvingen, zie ``lijn``.

    Returns
    -------
    dict
        Per lijn-id de lijn na het herverdelen.
    """
    network = bouw_netwerk(rows)
    network.force_direction()
    assert network.re_distribute_flow() == (True, [])
    return {line.id: line for line in network.graph.lines}


def test_primaire_lijn_krijgt_alles_en_zijtak_het_minimum():
    lines = herverdeel(AANVOER + [lijn(4, B, D, 2.0, 2), lijn(5, B, E, 1.0, 3), lijn(6, C, F, 2.0, 3)])

    assert lines[1].debiet_modified == 5.0
    assert lines[2].debiet_modified == 5.0
    assert lines[3].debiet_modified == min_flow
    assert lines[6].debiet_modified == min_flow
    assert [oid for oid, line in lines.items() if line.reversed or line.forced_direction] == []


def test_verdeling_naar_rato_over_niet_primaire_lijnen():
    """Achter B liggen twee niet-primaire lijnen met 3Di-debiet 2,0 en 1,0: de 5,0 gaat 2 : 1."""
    lines = herverdeel(AANVOER + [lijn(4, B, D, 2.0, 2), lijn(5, B, E, 1.0, 3), lijn(6, C, F, 2.0, 3)])

    assert lines[4].debiet_modified == pytest.approx(10 / 3, rel=1e-12)
    assert lines[5].debiet_modified == pytest.approx(5 / 3, rel=1e-12)
    assert (lines[4].surplus, lines[5].surplus) == (0.0, 0.0)


def test_verdeling_naar_rato_over_primaire_lijnen():
    """Achter B liggen twee primaire lijnen (2,0 en 1,0) en een niet-primaire (0,5).

    De boom wordt nu vanaf de primaire uitstroompunten opgebouwd: de zijtakken 3, 6 en 7 worden
    omgekeerd en krijgen het minimum, met hun 3Di-debiet als surplus. Dat surplus gaat bij A van
    de aanvoer af, zodat lijn 2 op 3,0 uitkomt in plaats van 5,0; de primaire lijnen verdelen
    die 3,0 in de verhouding 2 : 1.
    """
    lines = herverdeel(
        AANVOER + [lijn(4, B, D, 2.0, 1), lijn(5, B, E, 1.0, 1), lijn(7, B, H, 0.5, 3), lijn(6, C, F, 2.0, 3)]
    )

    assert lines[1].debiet_modified == 5.0
    assert lines[2].debiet_modified == pytest.approx(3.0, rel=1e-12)
    assert lines[4].debiet_modified == pytest.approx(2.0, rel=1e-12)
    assert lines[5].debiet_modified == pytest.approx(1.0, rel=1e-12)
    for oid, surplus in ((3, 2.0), (6, 2.0), (7, 0.5)):
        assert lines[oid].debiet_modified == min_flow, oid
        assert lines[oid].surplus == pytest.approx(surplus + min_flow, rel=1e-12), oid
    assert sorted(oid for oid, line in lines.items() if line.reversed) == [3, 6, 7]
    assert sorted(oid for oid, line in lines.items() if line.forced_direction) == [3, 6, 7]


def test_lijn_zonder_3di_debiet_krijgt_het_minimum():
    """Lijn 5 heeft geen 3Di-debiet: hij krijgt het minimum en lijn 4 de rest.

    Bij B komt volgens 3Di 3,0 binnen en gaat 2,0 weg; dat verschil van 1,0 gaat van de 5,0 af.
    """
    lines = herverdeel(AANVOER + [lijn(4, B, D, 2.0, 2), lijn(5, B, E, None, 3), lijn(6, C, F, 2.0, 3)])

    assert lines[5].debiet_modified == min_flow
    assert lines[4].debiet_modified == pytest.approx(4.0 * 2.0 / (2.0 + min_flow), rel=1e-12)


def test_twee_lijnen_achter_een_zijtak_krijgen_nul():
    """Huidig gedrag van bevindingen, punt 63: achter de zijtak blijft precies 0,0 over.

    Bij C komt alleen het minimum binnen. Dat is minder dan het minimum voor twee lijnen, dus
    de factor wordt 0 en beide lijnen krijgen ``3Di-debiet * 0``, met surplus 0. De docstring
    van ``re_distribute_flow`` zegt dat een debiet nooit precies nul wordt.
    """
    lines = herverdeel(
        AANVOER + [lijn(4, B, D, 2.0, 2), lijn(5, B, E, 1.0, 3), lijn(6, C, F, 1.5, 3), lijn(8, C, G, 0.5, 3)]
    )

    assert lines[3].debiet_modified == min_flow
    assert (lines[6].debiet_modified, lines[6].surplus) == (0.0, 0.0)
    assert (lines[8].debiet_modified, lines[8].surplus) == (0.0, 0.0)
