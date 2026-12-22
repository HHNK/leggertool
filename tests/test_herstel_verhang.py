"""Tests bij de herstelde punten van ticket #41 (verhang), zie ``docs/plannen/onderzoek-impact/41-verhang.md``."""

import pytest

from legger.core.calc_gradient import calc_gradient, calc_gradient_for_network
from legger.db.spatialite import load_spatialite
from legger.tests.netwerk_opbouw import bouw_netwerk
from legger.tests.test_gradient_graph import EENVOUDIG_NETWERK, NETWERK_MET_LUS


def test_niet_bereikt_hydrovak_krijgt_lege_waarde(ketendatabase):
    """Een hydrovak dat de berekening niet bereikt, krijgt NULL en niet de tekst ``'NULL'``.

    Met één handmatig eindpunt start de berekening alleen daar. Het eindpunt ligt op een
    hydrovak met een los uiteinde, zodat de meeste hydrovakken geen uitkomst krijgen.
    """
    con = load_spatialite(ketendatabase)
    hydro_id = con.execute("""
        SELECT g.hydro_id FROM geselecteerd g JOIN graph_lines gl ON gl.hydro_id = g.hydro_id
        WHERE (SELECT count(*) FROM graph_lines o
               WHERE gl.startnode_id IN (o.startnode_id, o.endnode_id)) = 1
        ORDER BY g.hydro_id LIMIT 1
    """).fetchone()[0]
    con.execute("UPDATE hydroobject SET eindpunt_geselecteerd = 1 WHERE id = ?", (hydro_id,))
    con.commit()
    con.close()

    calc_gradient(ketendatabase)

    con = load_spatialite(ketendatabase)
    types = dict(con.execute("SELECT typeof(tot_verhang), count(*) FROM geselecteerd GROUP BY 1").fetchall())
    con.close()
    assert types.get("real", 0) < sum(types.values()), "de test heeft een niet bereikt hydrovak nodig"
    assert "text" not in types


def calc_recursief(line, tot_verhang, target_level):
    """Bereken de totale opstuwing met de recursieve versie van vóór het herstel van punt 67.

    Kopie van ``calc_and_set_tot_verhang`` zoals die tot december 2026 was, om de versie zonder
    recursie mee te vergelijken. De functie roept zichzelf aan voor elk bovenstrooms hydrovak.

    Parameters
    ----------
    line : Line
        Hydrovak waarvoor de opstuwing wordt bepaald; de uitkomst komt in ``line.tot_verhang``.
    tot_verhang : float
        Totale opstuwing [m] tot aan dit hydrovak.
    target_level : float or None
        Streefpeil van het benedenstroomse hydrovak.
    """
    line_target_level = line.target_level
    if target_level != line_target_level:
        tot_verhang = 0
    if line.soort_vak not in (3, 4) and line.verhang is not None:
        tot_verhang = tot_verhang + line.length * line.verhang / 100000
    if line.duiker_count:
        tot_verhang = tot_verhang + line.duiker_count * 0.01
    if line.tot_verhang is not None and line.tot_verhang <= tot_verhang:
        return
    line.tot_verhang = tot_verhang
    upstream_node = line.inflow_node(modus=line.DEBIET_DB)
    for line_upstream in upstream_node.inflow(modus=line.DEBIET_DB):
        calc_recursief(line_upstream, tot_verhang, line_target_level)


def keten(aantal, verhang=2):
    """Beschrijf een rechte keten van hydrovakken van 1000 m, die naar het eerste hydrovak stromen.

    Parameters
    ----------
    aantal : int
        Aantal hydrovakken.
    verhang : float, optional
        Verhang per hydrovak [cm/km].

    Returns
    -------
    list of dict
        Lijnbeschrijvingen voor ``bouw_netwerk``; hydrovak 1 ligt het meest benedenstrooms.
    """
    return [
        {
            "id": i,
            "streefpeil": 1,
            "debiet": 1.0,
            "verhang": verhang,
            "direction": 1,
            "categorieoppwaterlichaam": 1,
            "geometry": [(0, i * 1000), (0, (i - 1) * 1000)],
        }
        for i in range(1, aantal + 1)
    ]


def verhang_per_lijn(rows, rekenwijze, bijzonder=False):
    """Bouw een netwerk, bereken de totale opstuwing en geef die per hydrovak.

    Parameters
    ----------
    rows : list of dict
        Lijnbeschrijvingen, zie ``bouw_netwerk``.
    rekenwijze : {"herstel", "recursief"}
        ``"herstel"`` gebruikt ``calc_gradient_for_network``; ``"recursief"`` doet hetzelfde met
        ``calc_recursief``.
    bijzonder : bool, optional
        Geef hydrovak 2 twee duikers, maak hydrovak 4 een pseudovak en hydrovak 5 een
        kunstwerkvak.

    Returns
    -------
    dict
        Totale opstuwing per hydrovak-id.
    """
    network = bouw_netwerk(rows)
    if bijzonder:
        for line in network.graph.lines:
            if line.id == 2:
                line.duiker_count = 2
            elif line.id == 4:
                line.soort_vak = 4
            elif line.id == 5:
                line.soort_vak = 3
    if rekenwijze == "herstel":
        calc_gradient_for_network(network)
    else:
        for start_node in network.graph.get_startnodes():
            for start_line in start_node.inflow(modus=start_node.DEBIET_DB):
                calc_recursief(start_line, 0, start_line.target_level)
    return {line.id: line.tot_verhang for line in network.graph.lines}


def test_lange_keten_zonder_recursion_error():
    """Een keten van 1200 hydrovakken, langer dan de recursielimiet van Python, lukt."""
    tot_verhang = verhang_per_lijn(keten(1200), "herstel")

    assert tot_verhang[1] == pytest.approx(0.02)
    assert tot_verhang[1200] == pytest.approx(24.0)


@pytest.mark.parametrize(
    "rows",
    [
        keten(5),
        EENVOUDIG_NETWERK,
        NETWERK_MET_LUS,
        # een lijn zonder verhang en een peilovergang
        [
            {**row, "streefpeil": 2 if row["id"] > 3 else 1, "verhang": None if row["id"] == 6 else 2}
            for row in keten(8)
        ],
    ],
    ids=["keten", "eenvoudig", "lus", "bijzonder"],
)
def test_zelfde_uitkomst_als_recursieve_versie(rows):
    """De versie zonder recursie geeft exact dezelfde uitkomst als de recursieve versie."""
    for bijzonder in (False, True):
        herstel = verhang_per_lijn(rows, "herstel", bijzonder)
        recursief = verhang_per_lijn(rows, "recursief", bijzonder)
        assert None not in recursief.values()
        assert herstel == recursief
