"""Tests bij de herstelde punten van ticket #41 (verhang), zie ``docs/plannen/onderzoek-impact/41-verhang.md``."""

from legger.core.calc_gradient import calc_gradient
from legger.db.spatialite import load_spatialite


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
