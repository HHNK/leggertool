"""Tests bij fouten uit ``docs/plannen/bevindingen-docstrings.md`` die zijn hersteld."""

import csv
from pathlib import Path
from types import SimpleNamespace

from qgis.core import QgsFeature, QgsFields
from qgis.PyQt.QtWidgets import QApplication, QFileDialog, QLabel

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
STANDAARDPROFIELEN = Path(__file__).parent.parent / "core" / "standaard_profielen.csv"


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


def test_keuze_voor_verdwenen_variant_laat_gekozen_profiel_staan(hoofdvenster, ketendatabase):
    hoofdvenster.select_hydrovak(HYDROVAK)
    QApplication.processEvents()
    node = hoofdvenster._find_tree_node(HYDROVAK)
    gekozen = node.hydrovak.get("selected_variant_id")
    opgeslagen = "SELECT hydro_id, variant_id, selected_on, tot_verhang FROM geselecteerd ORDER BY hydro_id"
    con = load_spatialite(ketendatabase)
    vooraf = con.execute(opgeslagen).fetchall()
    con.close()

    hoofdvenster.loop_tree(node, variant_id="bestaat_niet")
    hoofdvenster.session.commit()

    assert gekozen is not None
    assert node.hydrovak.get("selected_variant_id") == gekozen
    # ook in de database is geen keuze gewijzigd
    con = load_spatialite(ketendatabase)
    assert (HYDROVAK, gekozen) in [rij[:2] for rij in vooraf]
    assert con.execute(opgeslagen).fetchall() == vooraf
    con.close()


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
    gesloten = []
    venster.closeSignal.connect(lambda: gesloten.append(True))

    # het venster toont alleen de melding; de invoervelden bestaan niet
    assert [label.text() for label in venster.findChildren(QLabel)] == ["Hydrovak niet gevonden."]
    assert not hasattr(venster, "input_waterdepth")

    assert venster.close() is True
    venster.close()

    # het sluiten is afgehandeld en het signaal is één keer afgegeven, ook bij twee keer sluiten
    assert gesloten == [True]
    assert not venster.isVisible()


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


def standaardprofielen_na_invullen(path, wis_ook_inlaat):
    """Haal bij één hydrovak het debiet weg, vul de standaardprofielen in en geef de uitkomst.

    Parameters
    ----------
    path : str
        Pad van een database ná de rekenketen; wordt gewijzigd.
    wis_ook_inlaat : bool
        Als True worden ook het inlaatdebiet en het voorkeurstalud leeggemaakt, zodat alleen het
        ontbrekende debiet de debietklasse bepaalt en geen klasse op talud afvalt.

    Returns
    -------
    tuple of (list of tuple, tuple or None, str)
        De toegevoegde standaardprofielen als ``(standaard_profiel_code, verhang)``, het gekozen
        profiel uit ``geselecteerd`` als ``(standaard_profiel_code, verhang)`` en de grondsoort.
    """
    con = load_spatialite(path)
    hydro_id, code = con.execute(
        "SELECT h.id, h.code FROM hydroobject h JOIN kenmerken k ON k.hydro_id = h.id "
        "JOIN varianten v ON v.hydro_id = h.id WHERE k.soort_vak IS NULL AND v.standaard_profiel_code IS NOT NULL "
        "ORDER BY h.id LIMIT 1"
    ).fetchone()
    con.execute("DELETE FROM geselecteerd WHERE hydro_id = ?", (hydro_id,))
    con.execute("DELETE FROM varianten WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL", (hydro_id,))
    con.execute("UPDATE hydroobject SET debiet = NULL WHERE id = ?", (hydro_id,))
    if wis_ook_inlaat:
        con.execute("UPDATE hydroobject SET debiet_inlaat = NULL WHERE id = ?", (hydro_id,))
        con.execute("UPDATE kenmerken SET taludvoorkeur = NULL WHERE hydro_id = ?", (hydro_id,))
    con.commit()
    con.close()

    automatic_fill_legger(path, add_only=True)
    automatic_fill_legger(path, fill_where_possible=True)

    con = load_spatialite(path)
    toegevoegd = con.execute(
        "SELECT standaard_profiel_code, verhang FROM varianten "
        "WHERE hydro_id = ? AND standaard_profiel_code IS NOT NULL ORDER BY id",
        (hydro_id,),
    ).fetchall()
    gekozen = con.execute(
        "SELECT v.standaard_profiel_code, v.verhang FROM geselecteerd g JOIN varianten v ON v.id = g.variant_id "
        "WHERE g.hydro_id = ?",
        (hydro_id,),
    ).fetchone()
    (grondsoort,) = con.execute("SELECT grondsoort FROM kenmerken WHERE hydro_id = ?", (hydro_id,)).fetchone()
    con.close()
    return toegevoegd, gekozen, grondsoort


def test_standaardprofielen_ook_voor_hydrovak_zonder_debiet(ketendatabase):
    toegevoegd, gekozen, _ = standaardprofielen_na_invullen(ketendatabase, wis_ook_inlaat=False)

    assert len(toegevoegd) > 0
    # een ontbrekend debiet telt als 0: elk toegevoegd profiel heeft verhang 0
    assert {verhang for _, verhang in toegevoegd} == {0}
    # er is ook een profiel gekozen, en dat is een van de toegevoegde standaardprofielen
    assert gekozen in toegevoegd


def test_hydrovak_zonder_debiet_en_inlaat_krijgt_profiel_uit_kleinste_debietklasse(ketendatabase):
    toegevoegd, gekozen, grondsoort = standaardprofielen_na_invullen(ketendatabase, wis_ook_inlaat=True)

    with open(STANDAARDPROFIELEN, encoding="utf-8", newline="") as f:
        alle_regels = list(csv.DictReader(f))
    # een grondsoort die niet in het bestand staat, krijgt de profielen van `overig`
    regels = [regel for regel in alle_regels if regel["grondsoort"] == grondsoort] or [
        regel for regel in alle_regels if regel["grondsoort"] == "overig"
    ]
    kleinste = min(float(regel["debiet"]) for regel in regels)
    codes_kleinste_klasse = {regel["profiel_code"] for regel in regels if float(regel["debiet"]) == kleinste}

    assert gekozen in toegevoegd
    assert gekozen[0] in codes_kleinste_klasse
