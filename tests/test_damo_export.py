"""Test van de DAMO-export naar een GeoPackage."""

import sqlite3

from legger.tests.testset_opbouw import damo_export


def test_waarschuwing_komt_in_geopackage(ketendatabase, qgis_app):
    # de view vraagt om spatialite; neem daarom een code uit een eerste export
    kop, *rijen = damo_export(ketendatabase)
    code = rijen[0][[veld[0] for veld in kop["velden"]].index("CODE")]

    con = sqlite3.connect(ketendatabase)
    con.execute("UPDATE hydroobject SET waarschuwing = 'peil afgeleid' WHERE code = ?", (code,))
    con.commit()
    con.close()

    kop, *rijen = damo_export(ketendatabase)

    velden = [veld[0] for veld in kop["velden"]]
    waarschuwing = {rij[velden.index("CODE")]: rij[velden.index("waarschuwing")] for rij in rijen}
    assert waarschuwing[code] == "peil afgeleid"
    assert [w for c, w in waarschuwing.items() if c != code and w] == []
