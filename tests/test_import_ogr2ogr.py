"""De hele import met een echte ``ogr2ogr``, vanuit een kleine bestandsgeodatabase.

De test schrijft de brongegevens van ``tests/test_import_vullen.py`` met de OpenFileGDB-driver
van GDAL naar een ``.gdb`` en laat ``CreateLeggerSpatialite.full_import_ogr2ogr`` die inlezen
met de ``ogr2ogr`` uit de pixi-omgeving. De uitkomst moet gelijk zijn aan die van de import met
nagebouwde ``imp_``-tabellen (bevindingen, punt 119). Staat ``ogr2ogr`` niet op het zoekpad of
kan GDAL geen bestandsgeodatabase schrijven, dan worden de tests overgeslagen.

Het pad naar ``ogr2ogr`` wordt in de test gezet; hoe de plugin dat pad zelf afleidt, valt
buiten deze test.
"""

import os
import shutil

import pytest
from osgeo import ogr, osr

from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite, ImportMisluktError
from legger.tests.test_import_vullen import BRONTABELLEN, rijen, vul_brontabellen

# per nagebouwde tabel de naam van de laag in de DAMO-export en het type van de geometrie
LAGEN = {
    "imp_hydroobject": ("HydroObject", ogr.wkbMultiLineString),
    "imp_debieten_3di_hr": ("Debieten_3Di_HR", ogr.wkbMultiLineString),
    "imp_gw_pro": ("GW_PRO", ogr.wkbLineString),
    "imp_gw_prw": ("GW_PRW", ogr.wkbNone),
    "imp_gw_pbp": ("GW_PBP", ogr.wkbNone),
    "imp_iws_geo_beschr_profielpunten": ("IWS_GEO_BESCHR_PROFIELPUNTEN", ogr.wkbPoint25D),
    "imp_waterdeel": ("Waterdeel", ogr.wkbMultiPolygon),
    "imp_peilen": ("Peilen", ogr.wkbMultiPolygon),
    "imp_duikersifonhevel": ("DuikerSifonHevel", ogr.wkbMultiLineString),
}
VELDTYPEN = {int: ogr.OFTInteger, float: ogr.OFTReal, str: ogr.OFTString}
# kolommen die niet als veld worden aangemaakt: ``ogr2ogr`` maakt ``ogc_fid`` zelf en de
# bestandsgeodatabase houdt lengte en oppervlak van een vlak zelf bij
AUTOMATISCH = {"ogc_fid", "shape_length", "shape_area"}

# wat na de import gelijk moet zijn; de id's van waterdelen, peilen en duikers komen uit
# ``ogc_fid`` en de volgorde van de punten van een vlak ligt niet vast, dus die doen niet mee
VERGELIJK = (
    "SELECT id, code, categorieoppwaterlichaam, streefpeil, zomerpeil, debiet_inlaat, debiet_opgelegd, debiet_fme, "
    "richting_fme, eindpunt_geselecteerd, debiet_3di, debiet, debiet_score_matched, score, AsText(geometry) "
    "FROM hydroobject ORDER BY id",
    "SELECT id, diepte, bron_diepte, bodemhoogte, breedte, lengte, taludvoorkeur, steilste_talud, grondsoort, "
    "soort_vak, hydro_id FROM kenmerken ORDER BY id",
    "SELECT proident, bron_profiel, pro_id, hydro_id FROM profielen ORDER BY pro_id",
    "SELECT pbp_id, prw_id, pbpident, osmomsch, iws_volgnr, iws_hoogte, afstand, pro_pro_id, AsText(geometry) "
    "FROM profielpunten ORDER BY pbp_id",
    "SELECT id, debiet, AsText(geometry) FROM debiet_3di ORDER BY id",
    "SELECT shape_length, shape_area, ST_Area(geometry), ST_Perimeter(geometry) FROM waterdeel",
    "SELECT code, peil_wsa, keuze_wsa, winterpeil, zomerpeil, ST_Area(geometry) FROM peilen",
    "SELECT code, categorie, lengte, hoogteopening, breedteopening, hoogtebinnenonderkantbene, "
    "hoogtebinnenonderkantbov, vormkoker, debiet, hydro_id, AsText(geometry) FROM duikersifonhevel",
    "SELECT id, naam FROM begroeiingsvariant ORDER BY id",
    "SELECT categorie, naam FROM categorie ORDER BY categorie",
)


def maak_geodatabase(path, zonder=()):
    """Schrijf de brongegevens als lagen naar een nieuwe bestandsgeodatabase.

    Parameters
    ----------
    path : pathlib.Path
        Pad van de ``.gdb``-map die wordt aangemaakt.
    zonder : tuple of str, optional
        Namen van lagen die worden weggelaten.
    """
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(28992)
    bron = ogr.GetDriverByName("OpenFileGDB").CreateDataSource(str(path))
    assert bron is not None
    for tabel, (laagnaam, geometrietype) in LAGEN.items():
        if laagnaam in zonder:
            continue
        kolommen, data = BRONTABELLEN[tabel]
        namen = [naam.strip() for naam in kolommen.split(",")]
        opties = ["CREATE_SHAPE_AREA_AND_LENGTH_FIELDS=YES"] if geometrietype == ogr.wkbMultiPolygon else []
        laag = bron.CreateLayer(laagnaam, srs if geometrietype != ogr.wkbNone else None, geometrietype, opties)
        for index, naam in enumerate(namen):
            if naam in AUTOMATISCH:
                continue
            # het type volgt uit de eerste ingevulde waarde; een kolom zonder waarden wordt een kommagetal
            waarden = [rij[index] for rij in data if rij[index] is not None]
            laag.CreateField(ogr.FieldDefn(naam, VELDTYPEN[type(waarden[0])] if waarden else ogr.OFTReal))
        for rij in data:
            feature = ogr.Feature(laag.GetLayerDefn())
            for naam, waarde in zip(namen, rij):
                if naam not in AUTOMATISCH and waarde is not None:
                    feature.SetField(naam, waarde)
            if rij[-1] is not None:
                feature.SetGeometry(ogr.CreateGeometryFromWkt(rij[-1]))
            assert laag.CreateFeature(feature) == 0
    bron = None  # noqa: F841 (sluit de geodatabase)


@pytest.fixture(scope="module")
def ogr2ogr():
    """Pad van ``ogr2ogr``; slaat de tests over als het programma of de driver er niet is."""
    exe = shutil.which("ogr2ogr")
    if exe is None:
        pytest.skip("ogr2ogr staat niet op het zoekpad")
    driver = ogr.GetDriverByName("OpenFileGDB")
    if driver is None or driver.GetMetadataItem("DCAP_CREATE") != "YES":
        pytest.skip("deze GDAL kan geen bestandsgeodatabase schrijven (OpenFileGDB, vanaf GDAL 3.6)")
    return exe


def test_import_met_ogr2ogr_geeft_hetzelfde_als_nagebouwde_brontabellen(ogr2ogr, tmp_path):
    maak_geodatabase(tmp_path / "damo.gdb")
    echt = str(tmp_path / "legger.sqlite")
    importeur = CreateLeggerSpatialite(str(tmp_path / "damo.gdb"), echt)
    importeur.ogr_exe = ogr2ogr

    assert importeur.full_import_ogr2ogr() == []
    importeur.db.engine.dispose()

    nagebouwd = str(tmp_path / "nagebouwd.sqlite")
    vergelijking = CreateLeggerSpatialite("bestaat_niet.gdb", nagebouwd)
    vergelijking.dump_gdb_to_spatialite = lambda: vul_brontabellen(nagebouwd) or []
    assert vergelijking.full_import_ogr2ogr() == []
    vergelijking.db.engine.dispose()

    for sql in VERGELIJK:
        uitkomst = rijen(echt, sql)
        assert uitkomst, sql
        assert uitkomst == rijen(nagebouwd, sql), sql
    # de brontabellen zijn na de import weer weg
    assert rijen(echt, "SELECT name FROM sqlite_master WHERE lower(name) LIKE 'imp|_%' ESCAPE '|'") == []


def test_ontbrekende_laag_in_de_export_stopt_de_import(ogr2ogr, tmp_path):
    maak_geodatabase(tmp_path / "damo.gdb", zonder=("Peilen", "GW_PBP"))
    path = str(tmp_path / "legger.sqlite")
    importeur = CreateLeggerSpatialite(str(tmp_path / "damo.gdb"), path)
    importeur.ogr_exe = ogr2ogr

    with pytest.raises(ImportMisluktError) as fout:
        importeur.full_import_ogr2ogr()

    # de melding noemt de lagen die ontbreken, in de volgorde van de import, en er blijft geen database achter
    assert "GW_PBP, Peilen." in str(fout.value)
    assert not os.path.exists(path)
