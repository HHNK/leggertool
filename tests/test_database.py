"""Tests op het openen en bijwerken van een leggerdatabase en op de import uit DAMO."""

import datetime
import logging
import os
import sqlite3
import sys
import warnings

import pytest
from sqlalchemy import Column, Float, Integer, MetaData, String, Table, create_engine
from sqlalchemy.types import NullType

from legger.db.legger import GeselecteerdeProfielen, utc_nu
from legger.db.legger_database import LeggerDatabase
from legger.db.legger_views import update_handmatige_varianten_oude_versie
from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite, ImportMisluktError
from legger.db.spatialite import load_spatialite
from legger.db.sqlalchemy_add_columns import create_and_upgrade

NIEUWE_KOLOMMEN = ["zomer", "appel", "peer", "bodem", "water", "kade", "duiker", "gemaal"]

# lege brontabellen zoals ``ogr2ogr`` ze uit de export van DAMO maakt, met de kolommen die de import leest
BRONTABELLEN = {
    "imp_gw_pbp": "pbp_id, prw_prw_id, pbpident, osmomsch, iws_volgnr",
    "imp_iws_geo_beschr_profielpunten": "pbp_pbp_id, iws_hoogte, iws_afstand, geometry",
    "imp_gw_prw": "prw_id, pro_pro_id",
    "imp_gw_pro": "proident, osmomsch, pro_id, geometry",
    "imp_hydroobject": (
        "hydroobject_id, code, categorieoppwaterlichaam, winterpeil, zomerpeil, debiet_aanvoer, "
        "debiet_opgelegd_m3s, debiet_afvoer_prof, richting, eindpunt, diepte, bodemhoogtenap, breedte, "
        "taludvoorkeur, ws_talud_links, ws_talud_rechts, grondsoort, ws_soort_vak, geometry"
    ),
    "imp_waterdeel": "ogc_fid, shape_length, shape_area, geometry",
    "imp_peilen": "ogc_fid, code, peil_wsa, winterpeil, zomerpeil, geometry",
    "imp_duikersifonhevel": (
        "ogc_fid, code, ws_categorie, lengte, hoogteopening, breedteopening, hoogtebinnenonderkantbene, "
        "hoogtebinnenonderkantbov, vormkoker, geometry"
    ),
    "imp_debieten_3di_hr": "fid, richting, q_abs, geometry",
}


def kolomnamen(path, table):
    """Geef de kolomnamen van een tabel in de volgorde van de database.

    Parameters
    ----------
    path : str
        Pad van de database.
    table : str
        Tabelnaam.

    Returns
    -------
    list of str
        De kolomnamen.
    """
    con = sqlite3.connect(path)
    names = [row[1] for row in con.execute(f'PRAGMA table_info("{table}")')]
    con.close()
    return names


def test_ontbrekende_kolommen_komen_in_de_volgorde_van_het_model(tmp_path):
    path = str(tmp_path / "kolommen.sqlite")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE meting (id INTEGER PRIMARY KEY)")
    con.commit()
    con.close()
    metadata = MetaData()
    Table(
        "meting", metadata, Column("id", Integer, primary_key=True), *[Column(name, Float) for name in NIEUWE_KOLOMMEN]
    )

    create_and_upgrade(create_engine(f"sqlite:///{path}"), metadata)

    assert kolomnamen(path, "meting") == ["id", *NIEUWE_KOLOMMEN]


def test_kolom_die_niet_te_vergelijken_is_wordt_overgeslagen(tmp_path):
    path = str(tmp_path / "kolommen.sqlite")
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE meting (vreemd)")
    con.commit()
    con.close()
    metadata = MetaData()
    Table("meting", metadata, Column("vreemd", NullType), Column("naam", String))

    # het type van `vreemd` is niet als SQL te schrijven; dat mag het bijwerken niet afbreken
    create_and_upgrade(create_engine(f"sqlite:///{path}"), metadata)

    assert kolomnamen(path, "meting") == ["vreemd", "naam"]


def test_database_met_onbekende_virtuele_tabel_is_te_openen(testdatabase):
    # een database uit een nieuwere SpatiaLite bevat de virtuele tabel KNN2; een oudere SpatiaLite
    # kent de module daarvan niet. Nagebootst met een module die nergens bestaat.
    con = sqlite3.connect(testdatabase)
    con.execute("PRAGMA writable_schema = ON")
    con.execute(
        "INSERT INTO sqlite_master (type, name, tbl_name, rootpage, sql) "
        "VALUES ('table', 'KNN9', 'KNN9', 0, 'CREATE VIRTUAL TABLE KNN9 USING VirtualKNN9()')"
    )
    con.commit()
    con.close()
    con = sqlite3.connect(testdatabase)
    with pytest.raises(sqlite3.OperationalError, match="no such module: VirtualKNN9"):
        con.execute("PRAGMA table_info(KNN9)").fetchall()
    con.close()

    LeggerDatabase(testdatabase).create_and_check_fields()

    assert "KNN9" not in LeggerDatabase(testdatabase).get_metadata().tables


def test_handmatige_variant_met_lege_gegevens_breekt_het_openen_niet(testdatabase, caplog):
    con = load_spatialite(testdatabase)
    (hydro_id,) = con.execute("SELECT id FROM hydroobject WHERE debiet IS NOT NULL ORDER BY id").fetchone()
    variant = (
        "INSERT INTO varianten (id, hydro_id, begroeiingsvariant_id, diepte, waterbreedte, bodembreedte, talud, "
        "hydraulische_diepte, hydraulische_waterbreedte, hydraulische_bodembreedte, hydraulische_talud) "
        "VALUES (?, ?, ?, 1.0, 5.0, 2.0, 1.5, ?, 5.0, 2.5, 1.5)"
    )
    con.execute(variant, ("m_test_goed", hydro_id, 3, 0.8))
    con.execute(variant, ("m_test_zonder_begroeiing", hydro_id, None, 0.8))
    con.execute(variant, ("m_test_onbekende_begroeiing", hydro_id, 99, 0.8))
    con.execute(variant, ("m_test_zonder_diepte", hydro_id, 3, None))
    con.commit()

    with caplog.at_level(logging.WARNING):
        update_handmatige_varianten_oude_versie(con)

    verhang = dict(con.execute("SELECT id, verhang FROM varianten WHERE id LIKE 'm\\_test%' ESCAPE '\\'"))
    con.close()
    assert verhang["m_test_goed"] is not None
    overgeslagen = {"m_test_zonder_begroeiing", "m_test_onbekende_begroeiing", "m_test_zonder_diepte"}
    assert {variant_id for variant_id in overgeslagen if verhang[variant_id] is None} == overgeslagen
    assert {variant_id for variant_id in overgeslagen if variant_id in caplog.text} == overgeslagen


def test_import_zonder_brontabellen_stopt_met_een_duidelijke_melding(tmp_path):
    path = tmp_path / "legger.sqlite"
    importeur = CreateLeggerSpatialite(str(tmp_path / "bron.gdb"), str(path))
    importeur.ogr_exe = str(tmp_path / "bestaat_niet")

    with pytest.raises(ImportMisluktError) as fout:
        importeur.full_import_ogr2ogr()

    assert "HydroObject" in str(fout.value)
    assert "Peilen" in str(fout.value)
    assert not path.exists()


def test_foutuitvoer_van_ogr2ogr_komt_in_het_log(tmp_path, caplog):
    # een nagebootste ogr2ogr die meer schrijft dan er in de buffer van een pipe past
    script = tmp_path / "nep_ogr2ogr.py"
    script.write_text(
        "import sys\n"
        "sys.stdout.write('uitvoer ' * 100000)\n"
        "sys.stderr.write('vulling ' * 100000 + 'ERROR 1: kan de laag niet openen')\n"
        "sys.exit(1)\n",
        encoding="utf-8",
    )
    importeur = CreateLeggerSpatialite(str(tmp_path / "bron.gdb"), str(tmp_path / "legger.sqlite"))
    importeur.tables = ["HydroObject"]
    importeur.ogr_exe = f'{sys.executable}" "{script}'

    with caplog.at_level(logging.ERROR):
        mislukt = importeur.dump_gdb_to_spatialite()

    assert mislukt == ["HydroObject"]
    assert "ERROR 1: kan de laag niet openen" in caplog.text


def vul_brontabellen(path):
    """Zet de ``imp``-tabellen in een lege leggerdatabase, met twee hydrovakken en vier 3Di-lijnen.

    Langs elk hydrovak liggen twee 3Di-lijnen: één op 0,2 m (debiet 1) en één op 0,6 m (debiet 5).
    Bij hydrovak 1 staat de dichtste lijn als eerste in de tabel, bij hydrovak 2 als laatste.

    Parameters
    ----------
    path : str
        Pad van de leggerdatabase.
    """
    con = load_spatialite(path)
    for table, columns in BRONTABELLEN.items():
        con.execute(f"CREATE TABLE {table} ({columns})")
    for hydro_id, y in ((1, 0), (2, 100)):
        con.execute(
            "INSERT INTO imp_hydroobject (hydroobject_id, code, categorieoppwaterlichaam, winterpeil, "
            "debiet_afvoer_prof, richting, geometry) VALUES (?, ?, 1, -1.0, 0.5, 1, GeomFromText(?, 28992))",
            (hydro_id, f"H{hydro_id}", f"MULTILINESTRING((0 {y}, 100 {y}))"),
        )
    for fid, y, debiet in ((1, 0.2, 1), (2, 0.6, 5), (3, 100.6, 5), (4, 100.2, 1)):
        con.execute(
            "INSERT INTO imp_debieten_3di_hr (fid, richting, q_abs, geometry) VALUES (?, 1, ?, GeomFromText(?, 28992))",
            (fid, debiet, f"MULTILINESTRING((0 {y}, 100 {y}))"),
        )
    con.execute(
        "INSERT INTO imp_duikersifonhevel (ogc_fid, code, geometry) "
        "VALUES (1, 'D1', GeomFromText('MULTILINESTRING((50 0, 50 5))', 28992))"
    )
    con.commit()
    con.close()


def test_import_koppelt_de_dichtste_3di_lijn_aan_het_hydrovak(tmp_path):
    path = str(tmp_path / "legger.sqlite")
    importeur = CreateLeggerSpatialite("", path)
    importeur.create_spatialite()
    vul_brontabellen(path)

    importeur.vul_queries()

    con = load_spatialite(path)
    gekoppeld = con.execute("SELECT id, debiet_score_matched, score, debiet FROM hydroobject ORDER BY id").fetchall()
    duikers = con.execute("SELECT code, debiet, typeof(debiet) FROM duikersifonhevel").fetchall()
    con.close()
    # 24 punten op 0,2 m: 24 * (1 - 0,2) / 45 * 100; het rekendebiet komt uit FME (0,5 * richting)
    assert gekoppeld == [(1, 1.0, 42.67, 0.5), (2, 1.0, 42.67, 0.5)]
    assert duikers == [("D1", 0.0, "real")]


def test_export_dialoog_begint_zonder_bewaarde_map_in_de_thuismap(qgis_app, monkeypatch):
    from legger.gui import export_dialog

    gevraagd = []

    def geannuleerd(parent, titel, map_, bestandstype):
        gevraagd.append(map_)
        return "", ""

    monkeypatch.setattr(export_dialog.QFileDialog, "getSaveFileName", geannuleerd)

    assert export_dialog.export_sqlite_view_to_geopackage("bestaat_niet.sqlite") is None
    assert gevraagd == [os.path.expanduser("~")]


def test_tijdstip_van_een_keuze_is_utc_zonder_tijdzone():
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        tijdstip = GeselecteerdeProfielen.__table__.c.selected_on.default.arg(None)
        verwacht = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    assert tijdstip.tzinfo is None
    assert abs((verwacht - tijdstip).total_seconds()) < 5
    assert utc_nu().tzinfo is None


def maak_afwijkende_database(path):
    """Geef een database een kolom met een ander type dan het model en een kolom die het model niet kent.

    ``kenmerken.new_category`` (geheel getal in het model) wordt tekst en ``kenmerken`` krijgt de
    kolom ``eigen_kolom``. De bekende extra kolom ``geselecteerd.hydro_verhang`` komt er ook bij.

    Parameters
    ----------
    path : str
        Pad van de database; wordt gewijzigd.
    """
    con = load_spatialite(path)
    con.execute("ALTER TABLE kenmerken DROP COLUMN new_category")
    con.execute("ALTER TABLE kenmerken ADD COLUMN new_category TEXT")
    con.execute("ALTER TABLE kenmerken ADD COLUMN eigen_kolom FLOAT")
    con.execute("ALTER TABLE geselecteerd ADD COLUMN hydro_verhang FLOAT")
    con.commit()
    con.close()


AFWIJKINGEN = [
    "kolom kenmerken.new_category heeft in de database type TEXT, in het model INTEGER",
    "kolom kenmerken.eigen_kolom staat in de database, maar niet in het model",
]


def test_afwijkende_en_overtollige_kolom_worden_gemeld(tmp_path, caplog):
    path = str(tmp_path / "legger.sqlite")
    CreateLeggerSpatialite("", path).create_spatialite()
    maak_afwijkende_database(path)

    with caplog.at_level(logging.WARNING):
        afwijkingen = LeggerDatabase(path).create_and_check_fields()

    assert afwijkingen == AFWIJKINGEN
    assert all(afwijking in caplog.text for afwijking in AFWIJKINGEN)
    assert "hydro_verhang" not in caplog.text


def test_andere_schrijfwijze_van_hetzelfde_type_is_geen_afwijking(tmp_path):
    # zoals in oudere databases: TEXT en CHAR waar het model VARCHAR heeft, en een sleutel zonder NOT NULL
    path = str(tmp_path / "legger.sqlite")
    CreateLeggerSpatialite("", path).create_spatialite()
    con = sqlite3.connect(path)
    con.execute("DROP TABLE profielfiguren")
    con.execute(
        "CREATE TABLE profielfiguren (id_hydro INTEGER, profid VARCHAR(16), type_prof CHAR(1), coord TEXT, "
        "peil FLOAT, t_talud FLOAT, t_waterdiepte FLOAT, t_bodembreedte FLOAT, t_fit FLOAT, t_afst FLOAT, "
        "g_rest FLOAT, t_overdiepte FLOAT, t_overbreedte_l FLOAT, t_overbreedte_r FLOAT, PRIMARY KEY (profid))"
    )
    con.commit()
    con.close()

    assert LeggerDatabase(path).create_and_check_fields() == []


def test_testset_wijkt_niet_af_van_het_model(testdatabase):
    assert LeggerDatabase(testdatabase).create_and_check_fields() == []


def test_venster_waarschuwt_bij_afwijkende_database(testdatabase, iface, monkeypatch):
    from types import SimpleNamespace

    from qgis.PyQt.QtWidgets import QFileDialog

    from legger.gui.views import polder_selection

    maak_afwijkende_database(testdatabase)
    meldingen = []
    monkeypatch.setattr(
        polder_selection, "messagebar_message", lambda titel, tekst, **kwargs: meldingen.append((titel, tekst, kwargs))
    )
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (testdatabase, ""))
    venster = polder_selection.PolderSelectionWidget(
        None, iface, parent_class=None, root_tool=SimpleNamespace(polder_datasource=None)
    )

    venster.select_spatialite()
    venster.close()

    ((titel, tekst, opties),) = meldingen
    assert titel == "Leggerdatabase"
    assert tekst.startswith("2 afwijkingen van het verwachte schema")
    assert all(afwijking in tekst for afwijking in AFWIJKINGEN)
    assert "logbestand" in tekst
    assert opties == {"level": 1, "duration": 0}


def test_venster_waarschuwt_niet_bij_gewone_database(testdatabase, iface, monkeypatch):
    from types import SimpleNamespace

    from qgis.PyQt.QtWidgets import QFileDialog

    from legger.gui.views import polder_selection

    meldingen = []
    monkeypatch.setattr(polder_selection, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (testdatabase, ""))
    venster = polder_selection.PolderSelectionWidget(
        None, iface, parent_class=None, root_tool=SimpleNamespace(polder_datasource=None)
    )

    venster.select_spatialite()
    venster.close()

    assert meldingen == []


def test_nieuwe_handmatige_variant_zonder_overdiepte_houdt_haar_verhang(testdatabase):
    """Alleen een oude handmatige variant met overdiepte wordt bij het openen herberekend (punt 80)."""
    con = load_spatialite(testdatabase)
    (hydro_id,) = con.execute("SELECT id FROM hydroobject WHERE debiet IS NOT NULL ORDER BY id").fetchone()
    variant = (
        "INSERT INTO varianten (id, hydro_id, begroeiingsvariant_id, diepte, waterbreedte, bodembreedte, talud, "
        "hydraulische_diepte, hydraulische_waterbreedte, hydraulische_bodembreedte, hydraulische_talud, "
        "verhang, verhang_inlaat) VALUES (?, ?, 3, 1.0, 5.0, 2.0, 1.5, ?, 5.0, 2.0, 1.5, 12.5, 3.5)"
    )
    # zonder overdiepte zijn de twee bodembreedtes terecht gelijk
    con.execute(variant, ("m_test_zonder_overdiepte", hydro_id, 1.0))
    # een oude variant met overdiepte kreeg ten onrechte de bodembreedte als hydraulische bodembreedte
    con.execute(variant, ("m_test_oud_met_overdiepte", hydro_id, 0.8))
    # een standaardprofiel van een hydrovak waarvan de code met een M begint, is geen handmatige variant
    con.execute(variant, ("M1_stand_A1v", hydro_id, 0.8))
    con.commit()

    update_handmatige_varianten_oude_versie(con)

    rijen = {
        rij[0]: rij[1:]
        for rij in con.execute(
            "SELECT id, hydraulische_bodembreedte, verhang, verhang_inlaat FROM varianten "
            "WHERE id IN ('m_test_zonder_overdiepte', 'm_test_oud_met_overdiepte', 'M1_stand_A1v')"
        )
    }
    con.close()
    assert rijen["m_test_zonder_overdiepte"] == (2.0, 12.5, 3.5)
    assert rijen["M1_stand_A1v"] == (2.0, 12.5, 3.5)
    bodembreedte, verhang, _ = rijen["m_test_oud_met_overdiepte"]
    assert bodembreedte == pytest.approx(5.0 - 2 * 0.8 * 1.5)
    assert verhang is not None and verhang != 12.5
