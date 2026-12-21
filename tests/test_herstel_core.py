"""Tests bij de herstelde punten 73, 74, 76, 77 en 86 uit ``docs/plannen/bevindingen.md`` (rekenlogica)."""

import decimal
import itertools
import logging
import math
from decimal import Decimal
from unittest import mock

import pytest
import shapely.geometry

from legger.core import validate_database as vd
from legger.core.link_duikers_to_hydrovakken import link_duikers_to_hydrovakken
from legger.core.network import Graph, Line, Network, Node
from legger.core.profile_match_a import doe_profinprof, maaktabellen, mkmogelijktheoprofiel, prof_in_prof
from legger.core.theoretical_profiles import HydroObject, to_decimal
from legger.db.legger_database import load_spatialite

# twee hydrovakken uit de testset die op elkaar aansluiten: het eindpunt van A is het beginpunt van B
HYDROVAK_A = 339582
HYDROVAK_B = 339674


def punt_op_afstand(con, hydro_id, vanaf_eind, afstand):
    """Geef een punt op een hydrovak, op een afstand van het begin- of het eindpunt.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de testdatabase.
    hydro_id : int
        Id van het hydrovak; de geometrie is een rechte lijn tussen twee punten.
    vanaf_eind : bool
        Meet vanaf het eindpunt (True) of vanaf het beginpunt (False).
    afstand : float
        Afstand langs het hydrovak [m].

    Returns
    -------
    tuple of float
        De coördinaten ``(x, y)`` van het punt.
    """
    x1, y1, x2, y2 = con.execute(
        "SELECT ST_X(ST_StartPoint(geometry)), ST_Y(ST_StartPoint(geometry)), "
        "ST_X(ST_EndPoint(geometry)), ST_Y(ST_EndPoint(geometry)) FROM hydroobject WHERE id = ?",
        (hydro_id,),
    ).fetchone()
    if vanaf_eind:
        x1, y1, x2, y2 = x2, y2, x1, y1
    lengte = math.dist((x1, y1), (x2, y2))
    return x1 + (x2 - x1) * afstand / lengte, y1 + (y2 - y1) * afstand / lengte


def voeg_duiker_toe(con, duiker_id, afstand_op_a, afstand_op_b):
    """Voeg een duiker toe die over het knooppunt van hydrovak A en B ligt.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de testdatabase.
    duiker_id : int
        Id van de nieuwe duiker.
    afstand_op_a : float
        Lengte van het deel van de duiker op hydrovak A [m].
    afstand_op_b : float
        Lengte van het deel van de duiker op hydrovak B [m].
    """
    op_a = punt_op_afstand(con, HYDROVAK_A, True, afstand_op_a)
    knoop = punt_op_afstand(con, HYDROVAK_A, True, 0.0)
    op_b = punt_op_afstand(con, HYDROVAK_B, False, afstand_op_b)
    wkt = "MULTILINESTRING(({0} {1}, {2} {3}, {4} {5}))".format(*op_a, *knoop, *op_b)
    con.execute(
        "INSERT INTO duikersifonhevel (id, code, geometry) VALUES (?, ?, GeomFromText(?, 28992))",
        (duiker_id, "test-{0}".format(duiker_id), wkt),
    )


def test_duiker_op_knooppunt_gaat_naar_dichtstbijzijnde_hydrovak(testdatabase):
    # punt 77: beide duikers voldoen aan A en aan B; de ene ligt vooral op A, de andere vooral op B
    con = load_spatialite(testdatabase)
    voeg_duiker_toe(con, 900001, afstand_op_a=0.15, afstand_op_b=0.05)
    voeg_duiker_toe(con, 900002, afstand_op_a=0.05, afstand_op_b=0.15)
    con.commit()
    kandidaten = dict(
        con.execute(
            "SELECT d.id, count(*) FROM hydroobject h, duikersifonhevel d "
            "WHERE d.id IN (900001, 900002) AND ST_Intersects(h.geometry, d.geometry) "
            "AND PtDistWithin(h.geometry, ST_StartPoint(d.geometry), 0.2) "
            "AND PtDistWithin(h.geometry, ST_EndPoint(d.geometry), 0.2) GROUP BY d.id"
        )
    )
    con.close()
    # op dit knooppunt komen drie hydrovakken samen; elke duiker voldoet aan meer dan één ervan
    assert min(kandidaten[900001], kandidaten[900002]) >= 2

    link_duikers_to_hydrovakken(testdatabase)

    con = load_spatialite(testdatabase)
    gekoppeld = dict(con.execute("SELECT id, hydro_id FROM duikersifonhevel WHERE id IN (900001, 900002)"))
    con.close()
    assert gekoppeld == {900001: HYDROVAK_A, 900002: HYDROVAK_B}


def test_buren_zonder_ruimtelijke_index(testdatabase):
    # punt 76: zonder index gaf de zoekvraag op de index geen fout maar een lege uitkomst
    con = load_spatialite(testdatabase)
    met_index = vd.get_neighbours(con, [HYDROVAK_A, HYDROVAK_B])
    assert vd.has_spatial_index(con)

    con.execute("SELECT DisableSpatialIndex('hydroobject', 'geometry')")
    con.commit()
    assert not vd.has_spatial_index(con)
    zonder_index = vd.get_neighbours(con, [HYDROVAK_A, HYDROVAK_B])
    con.close()

    assert HYDROVAK_B in met_index[HYDROVAK_A]
    assert {key: sorted(value) for key, value in zonder_index.items()} == {
        key: sorted(value) for key, value in met_index.items()
    }


def test_peil_wordt_afgeleid_zonder_ruimtelijke_index(testdatabase):
    con = load_spatialite(testdatabase)
    peil = con.execute("SELECT streefpeil FROM hydroobject WHERE id = ?", (HYDROVAK_B,)).fetchone()[0]
    con.execute("UPDATE hydroobject SET streefpeil = NULL WHERE id = ?", (HYDROVAK_A,))
    con.execute("SELECT DisableSpatialIndex('hydroobject', 'geometry')")
    con.commit()

    vd.fill_missing_levels(con)

    assert con.execute("SELECT streefpeil FROM hydroobject WHERE id = ?", (HYDROVAK_A,)).fetchone()[0] == peil
    con.close()


def voeg_gemeten_profiel_toe(con, pro_id, proident, hydro_id, peil, soort="Z1"):
    """Voeg een gemeten profiel met zeven punten toe: een bak van 4 m breed en 1 m diep onder het peil.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de testdatabase.
    pro_id : int
        Id van het profiel.
    proident : str
        Naam van het profiel.
    hydro_id : int
        Id van het hydrovak waar het profiel bij hoort.
    peil : float
        Streefpeil van het hydrovak.
    soort : str, optional
        Puntsoort (``osmomsch``) van de punten.
    """
    con.execute("INSERT INTO profielen (pro_id, proident, hydro_id) VALUES (?, ?, ?)", (pro_id, proident, hydro_id))
    punten = [(0, 0.5), (1, 0.1), (1.5, -0.6), (3.5, -1.0), (5.5, -0.7), (6, 0.05), (7, 0.6)]
    for volgnr, (afstand, hoogte) in enumerate(punten):
        con.execute(
            "INSERT INTO profielpunten (pro_pro_id, iws_volgnr, iws_hoogte, osmomsch, geometry) "
            "VALUES (?, ?, ?, ?, MakePoint(?, ?, 28992))",
            (pro_id, volgnr, peil + hoogte, soort, 100000.0 + afstand, 500000.0),
        )


def profiel_in_profiel(path, caplog):
    """Voer "profiel in profiel" uit en geef de rijen van ``profielfiguren``.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.
    caplog : pytest.LogCaptureFixture
        Vangt de logregels van de rekenstap.

    Returns
    -------
    list of tuple
        Per rij ``(id_hydro, profid, type_prof)``.
    """
    con = load_spatialite(path)
    maaktabellen(con.cursor())
    with caplog.at_level(logging.WARNING, logger="legger.core.profile_match_a"):
        doe_profinprof(con.cursor(), con.cursor())
    con.commit()
    rijen = con.execute("SELECT id_hydro, profid, type_prof FROM profielfiguren").fetchall()
    con.close()
    return rijen


def test_profiel_zonder_vaste_bodem_wordt_overgeslagen(ketendatabase, caplog):
    # punt 73: een profiel zonder punten van soort Z1 gaf een KeyError met traceback in het log
    con = load_spatialite(ketendatabase)
    peil = con.execute("SELECT streefpeil FROM hydroobject WHERE id = ?", (HYDROVAK_A,)).fetchone()[0]
    voeg_gemeten_profiel_toe(con, 1, "zonder-Z1", HYDROVAK_A, peil, soort="22")
    voeg_gemeten_profiel_toe(con, 2, "met-Z1", HYDROVAK_B, peil)
    con.commit()
    aantal_varianten = con.execute("SELECT count(*) FROM varianten WHERE hydro_id = ?", (HYDROVAK_B,)).fetchone()[0]
    con.close()

    rijen = profiel_in_profiel(ketendatabase, caplog)

    assert [record for record in caplog.records if record.levelno >= logging.ERROR] == []
    assert any(
        "zonder-Z1" in record.getMessage() and "overgeslagen" in record.getMessage() for record in caplog.records
    )
    assert {rij[0] for rij in rijen} == {HYDROVAK_B}
    assert len([rij for rij in rijen if rij[2] == "t"]) == aantal_varianten > 0


def test_fout_bij_een_variant_slaat_de_volgende_niet_over(ketendatabase, caplog):
    # punt 73: een variant zonder bodembreedte gaf een fout, waarna de rest van het profiel verviel
    con = load_spatialite(ketendatabase)
    peil = con.execute("SELECT streefpeil FROM hydroobject WHERE id = ?", (HYDROVAK_B,)).fetchone()[0]
    voeg_gemeten_profiel_toe(con, 2, "met-Z1", HYDROVAK_B, peil)
    eerste = con.execute("SELECT id FROM varianten WHERE hydro_id = ? LIMIT 1", (HYDROVAK_B,)).fetchone()[0]
    con.execute("UPDATE varianten SET bodembreedte = NULL WHERE id = ?", (eerste,))
    con.commit()
    aantal_varianten = con.execute("SELECT count(*) FROM varianten WHERE hydro_id = ?", (HYDROVAK_B,)).fetchone()[0]
    con.close()

    rijen = profiel_in_profiel(ketendatabase, caplog)

    theoretisch = [rij[1] for rij in rijen if rij[2] == "t"]
    assert eerste not in theoretisch
    assert len(theoretisch) == aantal_varianten - 1
    assert any(eerste in record.getMessage() for record in caplog.records if record.levelno >= logging.ERROR)


def test_profielnaam_met_aanhalingstekens(ketendatabase, caplog):
    # punt 86: tekst stond tussen dubbele aanhalingstekens in de SQL
    naam = "P\"1'a"
    con = load_spatialite(ketendatabase)
    peil = con.execute("SELECT streefpeil FROM hydroobject WHERE id = ?", (HYDROVAK_B,)).fetchone()[0]
    voeg_gemeten_profiel_toe(con, 2, naam, HYDROVAK_B, peil)
    con.commit()
    con.close()

    rijen = profiel_in_profiel(ketendatabase, caplog)

    assert [record for record in caplog.records if record.levelno >= logging.ERROR] == []
    assert [rij[1] for rij in rijen if rij[2] == "m"] == [naam]


# Klein netwerk met drie handmatige eindpunten (lijn 3, 6 en 7) waarin twee handmatige startknopen even
# ver van knoop 3 liggen. Welke lijn dan de route naar knoop 3 wordt, hing af van de volgorde van de
# handmatige startknopen. Per lijn: (beginknoop, eindknoop, categorie, lengte, 3Di-debiet, handmatig
# eindpunt). Gevonden met willekeurige netwerken, zie bevinding 74.
NETWERK_HANDMATIGE_EINDPUNTEN = [
    (3, 2, 2, 100, 0.0, False),
    (2, 3, 2, 0, None, False),
    (3, 1, 1, 0, 0.0, True),
    (0, 3, 3, 0, 0.3, False),
    (1, 5, 2, 55.5, 0.3, False),
    (1, 0, 1, 10, -2.0, True),
    (3, 5, 1, 0, 0.3, True),
]


def richting_met_hash(hash_per_knoop):
    """Bouw het netwerk met handmatige eindpunten en bepaal de richting, met een opgelegde hash per knoop.

    Parameters
    ----------
    hash_per_knoop : dict
        Hash per id van een knoop; bepaalt de volgorde waarin een ``set`` van knopen wordt doorlopen.

    Returns
    -------
    tuple
        De ids van de handmatige startknopen in volgorde, de boom uit ``force_direction`` en per
        lijn of die een eindpunt van de boom is.
    """
    with mock.patch.object(Node, "__hash__", lambda self: hash_per_knoop[self.id]):
        nodes = [Node(oid=oid, point=(oid, 0)) for oid in range(6)]
        lines = [
            Line(
                oid=nr,
                startnode_id=start,
                endnode_id=eind,
                category=categorie,
                length=lengte,
                debiet_3di=debiet,
                debiet=None,
                debiet_modified=None,
                target_level=None,
                soort_vak=None,
                duiker_count=None,
                verhang=None,
                has_startnode=handmatig,
            )
            for nr, (start, eind, categorie, lengte, debiet, handmatig) in enumerate(NETWERK_HANDMATIGE_EINDPUNTEN)
        ]
        network = Network("", graph=Graph(nodes=nodes, lines=lines))
        tree = network.force_direction()
        return (
            [node.id for node in network.graph.manual_startnodes],
            tree,
            [line.extra_data.get("tree_end") for line in network.graph.lines],
        )


def test_volgorde_handmatige_startknopen_hangt_niet_af_van_hash():
    # punt 74: list(set(knopen)) gaf een volgorde die afhing van het geheugenadres van de knopen
    volgordes = itertools.islice(itertools.permutations(range(6)), 0, 720, 7)
    uitkomsten = {repr(richting_met_hash(dict(zip(range(6), volgorde)))) for volgorde in volgordes}

    assert len(uitkomsten) == 1
    startknopen, tree, _ = richting_met_hash(dict(zip(range(6), range(6))))
    # de uitstroomknopen van lijn 3 en 6 (allebei knoop 1) en van lijn 7 (knoop 5), in de volgorde van de lijnen
    assert startknopen == [1, 5]
    # knoop 3 ligt even ver van startknoop 1 (via lijn 3, id 2) als van startknoop 5 (via lijn 7, id 6); met
    # de startknopen in de volgorde [1, 5] loopt de route naar knoop 3 over lijn 7
    assert tree[3][0] == 6


def test_inlaatdiepte_van_precies_vijf_centimeter_voldoet(ketendatabase):
    """Bij een waterdiepte bij inlaat van precies 0,05 m wordt het verhang berekend en niet op 999 gezet (punt 70)."""
    from legger.core.theoretical_profiles import create_variants

    con = load_spatialite(ketendatabase)
    con.execute("UPDATE hydroobject SET zomerpeil = streefpeil - 0.25")
    con.commit()
    con.close()

    create_variants(ketendatabase)

    con = load_spatialite(ketendatabase)
    verhangen = [
        rij[0]
        for rij in con.execute(
            "SELECT verhang_inlaat FROM varianten "
            "WHERE id NOT LIKE '%stand%' AND round(hydraulische_diepte, 2) = 0.30 AND verhang_inlaat IS NOT NULL"
        )
    ]
    con.close()
    assert verhangen
    assert 999 not in verhangen


def test_overbreedte_bij_gemeten_profiel_breder_dan_variant():
    # punt 64: len() en een index op een MultiLineString werken niet in shapely 2; de overbreedte bleef 0
    # gemeten profiel: bak van 6 m breed op het peil (0 m), bodem van 4 m op 1 m diepte, vanaf afstand 0
    gemeten = shapely.geometry.Polygon([(0, 0), (1, -1), (5, -1), (6, 0)])
    # variant: talud 1,5, waterdiepte 0,5 m, bodembreedte 1 m, dus 2,5 m breed op het peil
    variant = mkmogelijktheoprofiel(1.5, 0.5, 1.0, 0.0)

    fit, _, _, _, links, rechts = prof_in_prof(gemeten, variant)

    assert fit == pytest.approx(1.0)
    assert links > 0
    assert rechts > 0
    # samen de breedte van het gemeten profiel min die van de variant, 1 mm onder het peil gemeten
    assert links + rechts == pytest.approx(6.0 - 2.5, abs=0.01)


def test_decimal_uit_float_is_de_bedoelde_waarde():
    # punten 70 en 79: Decimal(0.35) is 0,34999999999999997...
    assert to_decimal(0.35) == Decimal("0.35")
    assert to_decimal(2.6) == Decimal("2.6")
    # er wordt niet afgerond: een breedte die als float32 is opgeslagen blijft zoals ze is
    assert to_decimal(10.500000095367431) == Decimal("10.500000095367431")
    assert to_decimal(3) == Decimal(3)
    with pytest.raises(TypeError):
        to_decimal(None)


def test_smalste_profiel_precies_zo_breed_als_de_watergang():
    # het smalste profiel bij 0,65 m diepte is 0,2 + 2 * 1,5 * (0,65 + 0,15) = 2,6 m breed, precies de breedte
    # van de watergang. Decimal(2.6) is iets groter dan 2,6, waardoor de vergelijking ">=" niet opging
    hydrovak = HydroObject(1, "A-1", 1.0, 0.0, 2.6, 1, None, "klei", 100.0, 0.01, None)

    smalste, breedste, gelijk = hydrovak.get_minimum_and_maximum(Decimal("0.65"))

    assert smalste["water_width"] == Decimal("2.6")
    assert gelijk is True
    assert breedste is smalste


def test_rekenprecisie_geldt_alleen_binnen_de_berekening():
    # punt 79: de precisie van 8 cijfers stond globaal en gold daarmee voor heel QGIS
    with decimal.localcontext() as context:
        context.prec = 28

        breedte = HydroObject.water_width_from_bottom_width(Decimal("0.2"), Decimal("1.5"), Decimal("0.123456789"))

        assert breedte == Decimal("0.57037037")  # 0,570370367 op 8 cijfers
        assert decimal.getcontext().prec == 28
        assert Decimal(1) / Decimal(3) == Decimal("0.3333333333333333333333333333")
