"""Tests op de import van de brongegevens naar een leggerdatabase."""

from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite


def test_mislukte_ogr2ogr_geeft_de_tabellen_terug(tmp_path):
    importeur = CreateLeggerSpatialite(str(tmp_path / "bron.gdb"), str(tmp_path / "legger.sqlite"))
    importeur.ogr_exe = str(tmp_path / "bestaat_niet")

    mislukt = importeur.dump_gdb_to_spatialite()

    assert mislukt == importeur.tables
