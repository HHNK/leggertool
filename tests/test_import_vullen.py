"""Het vullen van de leggertabellen uit de geïmporteerde brontabellen (``vul_queries``).

``ogr2ogr`` en een DAMO-export zijn er in de tests niet. De tabellen ``imp_<naam>`` die
``ogr2ogr`` anders aanmaakt, worden hier met de hand nagebouwd met alleen de kolommen die de
queries lezen: drie hydrovakken, twee 3Di-lijnen, twee gemeten profielen, een watervlak, een
peilgebied en een duiker. Daarna draait de rest van de import zoals in de plugin. De tests
leggen het huidige gedrag vast (bevindingen, punt 119)::

    (0,0) --H1--> (100,0) --H2--> (200,0)
                     |
                     H3
                     v
                  (100,100)
"""

import pytest

from legger.db.legger_database import load_spatialite
from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite

# per tabel de kolommen (zonder geometrie), het type van de geometrie en de rijen met als laatste de WKT
BRONTABELLEN = {
    "imp_hydroobject": (
        "hydroobject_id, code, categorieoppwaterlichaam, winterpeil, zomerpeil, debiet_aanvoer, "
        "debiet_opgelegd_m3s, debiet_afvoer_prof, richting, eindpunt, diepte, bodemhoogtenap, breedte, "
        "taludvoorkeur, ws_talud_links, ws_talud_rechts, grondsoort, ws_soort_vak",
        [
            (
                1,
                "H1",
                1,
                -1.0,
                -0.8,
                0.02,
                None,
                0.5,
                1,
                1,
                0.9,
                -1.9,
                4.0,
                1.5,
                2.0,
                1.0,
                "Veen",
                None,
                "MULTILINESTRING((0 0, 100 0))",
            ),
            (
                2,
                "H2",
                2,
                -1.0,
                -0.8,
                None,
                0.1,
                0.3,
                -1,
                0,
                0.6,
                -1.6,
                3.0,
                None,
                1.5,
                1.5,
                None,
                None,
                "MULTILINESTRING((100 0, 200 0))",
            ),
            (
                3,
                "H3",
                3,
                -1.0,
                -1.0,
                0.0,
                None,
                None,
                1,
                None,
                None,
                None,
                2.0,
                None,
                None,
                1.0,
                "Klei",
                3,
                "MULTILINESTRING((100 0, 100 100))",
            ),
        ],
    ),
    "imp_debieten_3di_hr": (
        "fid, richting, q_abs",
        [
            # over H1, in dezelfde richting getekend
            (1, 1, 0.5, "MULTILINESTRING((0 0, 100 0))"),
            # over H2, in tegengestelde richting getekend
            (2, 1, 0.3, "MULTILINESTRING((200 0, 100 0))"),
            # ver van de hydrovakken, met richting 0
            (3, 0, 0.7, "MULTILINESTRING((0 500, 100 500))"),
        ],
    ),
    "imp_gw_pro": (
        "pro_id, proident, osmomsch",
        [
            (10, "P10", "meting 2019", "LINESTRING(50 -5, 50 5)"),
            (20, "P20", "meting 2020", "LINESTRING(150 -5, 150 5)"),
            # snijdt geen hydrovak
            (30, "P30", "los", "LINESTRING(400 400, 400 410)"),
        ],
    ),
    "imp_gw_prw": (
        "prw_id, osmomsch, pro_pro_id",
        [(100, "Z1", 10, None), (101, "Z2", 10, None), (200, "Z1", 20, None)],
    ),
    "imp_gw_pbp": (
        "pbp_id, prw_prw_id, pbpident",
        [(1000 + nr, 100, f"B{nr}", None) for nr in range(1, 6)]
        + [(1100 + nr, 101, f"C{nr}", None) for nr in range(1, 5)]
        + [(2000 + nr, 200, f"D{nr}", None) for nr in range(1, 4)],
    ),
    "imp_iws_geo_beschr_profielpunten": (
        "pbp_pbp_id, iws_volgnr, iws_hoogte, iws_afstand",
        # profiel 10, meting Z1: vijf punten, laagste punt -2,2
        [
            (1000 + nr, nr, hoogte, float(nr), f"POINT Z({50} {nr - 3} {hoogte})")
            for nr, hoogte in enumerate((-1.0, -1.8, -2.2, -1.7, -1.0), start=1)
        ]
        # profiel 10, meting Z2: vier punten, laagste punt -2,5
        + [
            (1100 + nr, nr, hoogte, float(nr), f"POINT Z({50} {nr - 3} {hoogte})")
            for nr, hoogte in enumerate((-1.0, -2.5, -2.4, -1.0), start=1)
        ]
        # profiel 20, meting Z1: drie punten, laagste punt -1,4
        + [
            (2000 + nr, nr, hoogte, float(nr), f"POINT Z({150} {nr - 2} {hoogte})")
            for nr, hoogte in enumerate((-1.0, -1.4, -1.0), start=1)
        ],
    ),
    "imp_waterdeel": (
        "ogc_fid, shape_length, shape_area",
        [(7, 208.0, 400.0, "MULTIPOLYGON(((0 -2, 100 -2, 100 2, 0 2, 0 -2)))")],
    ),
    "imp_peilen": (
        "ogc_fid, code, peil_wsa, winterpeil, zomerpeil",
        [(5, "PG1", -1.0, -1.0, -0.8, "MULTIPOLYGON(((-10 -10, 210 -10, 210 110, -10 110, -10 -10)))")],
    ),
    "imp_duikersifonhevel": (
        "ogc_fid, code, ws_categorie, lengte, hoogteopening, breedteopening, hoogtebinnenonderkantbene, "
        "hoogtebinnenonderkantbov, vormkoker",
        [(9, "KDU-1", 1, 8.0, 0.8, 1.0, -1.9, -1.8, 1, "MULTILINESTRING((96 0, 104 0))")],
    ),
}


def vul_brontabellen(path):
    """Maak de tabellen ``imp_<naam>`` aan zoals ``ogr2ogr`` dat doet, met de rijen van ``BRONTABELLEN``.

    Parameters
    ----------
    path : str
        Pad van de lege leggerdatabase.
    """
    con = load_spatialite(path)
    for table, (columns, rows) in BRONTABELLEN.items():
        con.execute(f"CREATE TABLE {table} ({columns}, geometry)")
        names = [name.strip() for name in columns.split(",")]
        values = ", ".join(["?"] * len(names) + ["GeomFromText(?, 28992)"])
        con.executemany(f"INSERT INTO {table} ({', '.join(names)}, geometry) VALUES ({values})", rows)
    con.commit()
    con.close()


@pytest.fixture(scope="module")
def geimporteerd(tmp_path_factory):
    """Pad van een leggerdatabase na de hele import, met nagebouwde brontabellen in plaats van ``ogr2ogr``."""
    path = str(tmp_path_factory.mktemp("import") / "legger.sqlite")
    importeur = CreateLeggerSpatialite("bestaat_niet.gdb", path)
    importeur.dump_gdb_to_spatialite = lambda: vul_brontabellen(path) or []

    assert importeur.full_import_ogr2ogr() == []
    importeur.db.engine.dispose()
    return path


def rijen(path, sql):
    """Voer een query uit op de database en geef de rijen.

    Parameters
    ----------
    path : str
        Pad van de database.
    sql : str
        De query.

    Returns
    -------
    list of tuple
    """
    con = load_spatialite(path)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def test_hydrovakken_krijgen_debiet_uit_de_export_en_niet_uit_3di(geimporteerd):
    """``debiet_3di`` en ``debiet`` zijn ``debiet_afvoer_prof * richting`` uit de export.

    Het debiet van de 3Di-lijn die bij het hydrovak is gevonden, staat alleen in
    ``debiet_score_matched``.
    """
    kolommen = (
        "id, code, categorieoppwaterlichaam, streefpeil, zomerpeil, debiet_inlaat, debiet_opgelegd, debiet_fme, "
        "richting_fme, eindpunt_geselecteerd, debiet_3di, debiet, AsText(geometry)"
    )

    assert rijen(geimporteerd, f"SELECT {kolommen} FROM hydroobject ORDER BY id") == [
        (1, "H1", 1, -1.0, -0.8, 0.02, None, 0.5, 1, 1, 0.5, 0.5, "MULTILINESTRING((0 0, 100 0))"),
        # een leeg inlaatdebiet wordt 0; richting -1 keert het teken van het debiet om
        (2, "H2", 2, -1.0, -0.8, 0.0, 0.1, 0.3, -1, 0, -0.3, -0.3, "MULTILINESTRING((100 0, 200 0))"),
        # zonder debiet in de export blijft het debiet leeg; een leeg eindpunt wordt 0
        (3, "H3", 3, -1.0, -1.0, 0.0, None, None, 1, 0, None, None, "MULTILINESTRING((100 0, 100 100))"),
    ]


def test_3di_lijnen_worden_aan_hydrovakken_gekoppeld(geimporteerd):
    # richting 0 telt als tegen de tekenrichting in
    assert rijen(geimporteerd, "SELECT id, debiet FROM debiet_3di ORDER BY id") == [(1, 0.5), (2, 0.3), (3, -0.7)]

    # 24 punten op de lijn, elk met score 1: 24 / 45 * 100. De 3Di-lijn over H2 is andersom
    # getekend, dus het debiet krijgt het omgekeerde teken; bij H3 ligt geen 3Di-lijn.
    assert rijen(geimporteerd, "SELECT id, debiet_score_matched, score FROM hydroobject ORDER BY id") == [
        (1, 0.5, 53.33),
        (2, -0.3, 53.33),
        (3, None, None),
    ]


def test_kenmerken_met_diepte_uit_de_gemeten_profielen(geimporteerd):
    kolommen = "id, hydro_id, breedte, lengte, taludvoorkeur, steilste_talud, grondsoort, soort_vak, bron_diepte"
    assert rijen(geimporteerd, f"SELECT {kolommen} FROM kenmerken ORDER BY id") == [
        (1, 1, 4.0, 100.0, 1.5, 1.0, "Veen", None, "meting"),
        # een lege grondsoort wordt 'Onbekend'
        (2, 2, 3.0, 100.0, None, 1.5, "Onbekend", None, "meting"),
        # is een van beide taluds leeg, dan is het steilste talud ook leeg
        (3, 3, 2.0, 100.0, None, None, "Klei", 3, None),
    ]

    diepte = {
        hydro_id: (bodemhoogte, diepte)
        for hydro_id, bodemhoogte, diepte in rijen(geimporteerd, "SELECT hydro_id, bodemhoogte, diepte FROM kenmerken")
    }
    # H1: laagste punt van meting Z1 (-2,2), niet dat van Z2 (-2,5); diepte is streefpeil min bodemhoogte
    assert diepte[1] == (-2.2, pytest.approx(1.2))
    # H2: de diepte komt uit profiel 20, waarvan de punten daarna worden weggegooid (drie punten)
    assert diepte[2] == (-1.4, pytest.approx(0.4))
    # H3: geen profiel; diepte en bodemhoogte uit de export (hier leeg) blijven staan
    assert diepte[3] == (None, None)


def test_profielen_en_profielpunten(geimporteerd):
    # een profiel dat geen hydrovak snijdt, komt er zonder hydrovak in
    assert rijen(geimporteerd, "SELECT proident, bron_profiel, pro_id, hydro_id FROM profielen ORDER BY pro_id") == [
        ("P10", "meting 2019", 10, 1),
        ("P20", "meting 2020", 20, 2),
        ("P30", "los", 30, None),
    ]

    # profiel 20 heeft een meting met minder dan vier punten: al zijn punten zijn weg
    assert rijen(
        geimporteerd, "SELECT pro_pro_id, prw_id, osmomsch, count(*) FROM profielpunten GROUP BY pro_pro_id, prw_id"
    ) == [(10, 100, "Z1", 5), (10, 101, "Z2", 4)]
    # de hoogte uit de geometrie vervalt; hoogte en afstand staan in de kolommen
    assert rijen(
        geimporteerd,
        "SELECT pbp_id, pbpident, iws_volgnr, iws_hoogte, afstand, AsText(geometry) FROM profielpunten "
        "WHERE prw_id = 100 ORDER BY pbp_id LIMIT 2",
    ) == [(1001, "B1", 1, -1.0, 1.0, "POINT(50 -2)"), (1002, "B2", 2, -1.8, 2.0, "POINT(50 -1)")]


def test_overige_tabellen(geimporteerd):
    assert rijen(geimporteerd, "SELECT id, shape_length, shape_area, AsText(geometry) FROM waterdeel") == [
        (7, 208.0, 400.0, "MULTIPOLYGON(((0 -2, 100 -2, 100 2, 0 2, 0 -2)))")
    ]
    # `keuze_wsa` wordt niet gevuld
    assert rijen(geimporteerd, "SELECT id, code, peil_wsa, keuze_wsa, winterpeil, zomerpeil FROM peilen") == [
        (5, "PG1", -1.0, None, -1.0, -0.8)
    ]
    # het debiet van een duiker begint op 0; `hydro_id` wordt pas later gekoppeld
    assert rijen(
        geimporteerd,
        "SELECT id, code, categorie, lengte, hoogteopening, breedteopening, hoogtebinnenonderkantbene, "
        "hoogtebinnenonderkantbov, vormkoker, debiet, hydro_id, AsText(geometry) FROM duikersifonhevel",
    ) == [(9, "KDU-1", 1, 8.0, 0.8, 1.0, -1.9, -1.8, 1.0, 0.0, None, "MULTILINESTRING((96 0, 104 0))")]


def test_na_de_import_zijn_de_brontabellen_weg_en_de_standaardwaarden_gevuld(geimporteerd):
    brontabellen = "SELECT name FROM sqlite_master WHERE lower(name) LIKE 'imp|_%' ESCAPE '|' OR lower(name) LIKE 'idx|_imp|_%' ESCAPE '|'"
    assert rijen(geimporteerd, brontabellen) == []
    assert rijen(geimporteerd, "SELECT id, naam, is_default FROM begroeiingsvariant ORDER BY id") == [
        (1, "kwart", 0),
        (2, "half", 0),
        (3, "vol", 1),
    ]
    assert rijen(geimporteerd, "SELECT categorie, naam FROM categorie ORDER BY categorie") == [
        (1, "primair"),
        (2, "secundair"),
        (3, "tertaire"),
        (4, "overig"),
    ]
    # er is nog niets berekend of gekozen
    assert rijen(geimporteerd, "SELECT count(*) FROM varianten") == [(0,)]
    assert rijen(geimporteerd, "SELECT count(*) FROM geselecteerd") == [(0,)]
