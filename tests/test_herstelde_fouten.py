"""Tests bij fouten uit ``docs/plannen/bevindingen-docstrings.md`` die zijn hersteld."""

from types import SimpleNamespace

from qgis.core import QgsFeature, QgsFields
from qgis.PyQt.QtWidgets import QApplication, QFileDialog

from legger.core.automatic_fill_legger import automatic_fill_legger
from legger.core.profile_match_a import haal_meetprofielen1
from legger.core.theoretical_profiles import create_variants
from legger.db.legger_database import load_spatialite
from legger.gui.qt_models import area_tree, legger_tree_fields
from legger.gui.qt_models.area_tree import area_class
from legger.gui.qt_models.legger_tree_fields import hydrovak_class
from legger.gui.views.calculating_profiles import ProfileCalculationWidget
from legger.gui.views.input_widget import NewWindow
from legger.gui.views.polder_selection import PolderSelectionWidget

HYDROVAK = 169326


def geannuleerd(*args, **kwargs):
    """Antwoord van een bestandsdialoog die de gebruiker annuleert."""
    return "", ""


def test_annuleren_bij_kiezen_leggerdatabase_laat_keuze_staan(ketendatabase, iface, monkeypatch):
    root_tool = SimpleNamespace(polder_datasource=ketendatabase)
    widget = PolderSelectionWidget(None, iface, parent_class=None, root_tool=root_tool)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", geannuleerd)

    widget.select_spatialite()

    assert root_tool.polder_datasource == ketendatabase
    assert widget.var_text_leggerdatabase.text() == ketendatabase
    widget.close()


def test_annuleren_bij_nieuwe_leggerdatabase_doet_niets(ketendatabase, iface, monkeypatch):
    root_tool = SimpleNamespace(polder_datasource=ketendatabase)
    widget = PolderSelectionWidget(None, iface, parent_class=None, root_tool=root_tool)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", geannuleerd)

    widget.create_spatialite_database()

    assert root_tool.polder_datasource == ketendatabase
    assert widget.var_text_leggerdatabase.text() == ketendatabase
    widget.close()


def test_export_meldt_geen_succes_na_annuleren(ketendatabase, iface, monkeypatch):
    widget = ProfileCalculationWidget(None, iface, ketendatabase, ts_datasource=None, parent_class=None)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", geannuleerd)

    widget.export_to_gpkg()

    assert widget.feedbacktext.toPlainText() == "Geen bestand gekozen, er is niets geëxporteerd."
    widget.close()


def test_export_meldt_succes_na_schrijven(ketendatabase, iface, monkeypatch, tmp_path):
    widget = ProfileCalculationWidget(None, iface, ketendatabase, ts_datasource=None, parent_class=None)
    doel = str(tmp_path / "export.gpkg")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (doel, ""))

    widget.export_to_gpkg()

    assert widget.feedbacktext.toPlainText() == "Export gelukt."
    assert (tmp_path / "export.gpkg").exists()
    widget.close()


def test_profiel_in_profiel_met_filter_op_profiel_geeft_geldige_query(testdatabase):
    con = load_spatialite(testdatabase)

    assert haal_meetprofielen1(con.cursor(), filter_profiel_id=1) == {}
    con.close()


def test_keuze_voor_verdwenen_variant_laat_gekozen_profiel_staan(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    QApplication.processEvents()
    node = hoofdvenster._find_tree_node(HYDROVAK)
    gekozen = node.hydrovak.get("selected_variant_id")

    hoofdvenster.loop_tree(node, variant_id="bestaat_niet")

    assert gekozen is not None
    assert node.hydrovak.get("selected_variant_id") == gekozen


def test_varianten_berekenen_zonder_hydrovakken_om_te_berekenen(ketendatabase):
    con = load_spatialite(ketendatabase)
    con.execute("UPDATE kenmerken SET soort_vak = 1")
    con.commit()
    voor = con.execute("SELECT count(*) FROM varianten").fetchone()
    con.close()

    create_variants(ketendatabase)

    con = load_spatialite(ketendatabase)
    assert con.execute("SELECT count(*) FROM varianten").fetchone() == voor
    con.close()


def test_invoervenster_zonder_hydrovak_sluit_zonder_fout(ketendatabase, iface):
    venster = NewWindow(-1, ketendatabase)

    venster.close()


def test_kolomnummer_buiten_de_kolommen_geeft_geen_waarde(iface):
    peilgebied = area_class({})
    hydrovak = hydrovak_class({}, QgsFeature(QgsFields()))

    assert peilgebied.data(len(area_tree.HORIZONTAL_HEADERS)) is None
    assert hydrovak.data(len(legger_tree_fields.HORIZONTAL_HEADERS)) is None


def test_variantlijnen_opnieuw_tekenen_geeft_geen_dubbele_lijnen(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    QApplication.processEvents()
    grafiek = hoofdvenster.plot_widget
    assert len(grafiek.variant_model.rows) > 0
    aantal = len(grafiek.listDataItems())

    grafiek.add_variant_lines(None)

    assert len(grafiek.listDataItems()) == aantal


def test_standaardprofielen_ook_voor_hydrovak_zonder_debiet(ketendatabase):
    con = load_spatialite(ketendatabase)
    hydro_id, code = con.execute(
        "SELECT h.id, h.code FROM hydroobject h JOIN kenmerken k ON k.hydro_id = h.id "
        "JOIN varianten v ON v.hydro_id = h.id WHERE k.soort_vak IS NULL AND v.standaard_profiel_code IS NOT NULL "
        "ORDER BY h.id LIMIT 1"
    ).fetchone()
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (hydro_id,))
    con.execute("DELETE FROM varianten WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL", (hydro_id,))
    con.execute("UPDATE hydroobject SET debiet = NULL WHERE id = ?", (hydro_id,))
    con.commit()
    con.close()

    automatic_fill_legger(ketendatabase, add_only=True)
    automatic_fill_legger(ketendatabase, fill_where_possible=True)

    con = load_spatialite(ketendatabase)
    (aantal,) = con.execute(
        "SELECT count(*) FROM varianten WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL", (hydro_id,)
    ).fetchone()
    con.close()
    assert aantal > 0
