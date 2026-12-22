"""Tests op de losse vensters en de knoppen in de werkbalk (herstelpunten 100 tot en met 111)."""

import logging
import sqlite3
from types import SimpleNamespace

import pytest
from qgis.core import QgsFeature, QgsVectorLayer
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QModelIndex, QObject, QPersistentModelIndex, QSettings
from qgis.PyQt.QtGui import QCloseEvent
from qgis.PyQt.QtWidgets import QApplication, QFileDialog, QLabel, QMainWindow, QToolBar

from legger.db.legger_database import load_spatialite
from legger.gui import legger_map_manager, window_utils
from legger.gui.kaart import commit_with_retry, rendering_paused
from legger.gui.tools import legger_network_tool, set_begroeiingsvariant
from legger.gui.tools.set_begroeiingsvariant import SetBegroeiingsvariant
from legger.gui.views import calculating_profiles, kijk_legger_popup, polder_selection
from legger.gui.views.calculating_profiles import ProfileCalculationWidget
from legger.gui.views.input_widget import NewWindow
from legger.gui.views.network_table_widgets import last_hovered_index
from legger.gui.views.polder_selection import PolderSelectionWidget
from legger.gui.views.validation_dialog import ValidationDialog
from legger.qgistools_plugin import Legger
from legger.tests.test_scenarios import HYDROVAK, gekozen_profiel, query


class _Interface(QObject):
    """Nagebootste QGIS-interface met een hoofdvenster, werkbalken en een pluginmenu."""

    def __init__(self, main_window, canvas=None):
        super().__init__()
        self._main_window = main_window
        self._canvas = canvas
        self.dock_widgets = []

    def mapCanvas(self):
        """Geef het kaartvenster."""
        return self._canvas

    def mainWindow(self):
        """Geef het hoofdvenster."""
        return self._main_window

    def addToolBar(self, name):
        """Voeg een werkbalk toe aan het hoofdvenster."""
        return self._main_window.addToolBar(name)

    def addPluginToMenu(self, menu, action):
        """Doet niets; het pluginmenu wordt niet nagebootst."""

    def removePluginMenu(self, menu, action):
        """Doet niets; het pluginmenu wordt niet nagebootst."""

    def removeToolBarIcon(self, action):
        """Doet niets; de knoppen staan in de eigen werkbalk."""

    def addDockWidget(self, area, dock_widget):
        """Onthoud het dockvenster."""
        self.dock_widgets.append(dock_widget)


@pytest.fixture
def plugin(iface, monkeypatch):
    """De plugin met werkbalk en knoppen, op een eigen hoofdvenster."""
    main_window = QMainWindow()
    interface = _Interface(main_window, iface.mapCanvas())
    monkeypatch.setattr(window_utils, "iface", interface)
    legger = Legger(interface)
    legger.initGui()
    yield legger
    if legger.tools:
        legger.unload()
    main_window.close()
    QApplication.processEvents()


def verwerk_opruimen():
    """Laat Qt de objecten opruimen die met ``deleteLater`` zijn aangemeld."""
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def ander_hydrovak(venster):
    """Selecteer een ander hydrovak dan ``HYDROVAK`` en geef het id.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.

    Returns
    -------
    int
        Id van het hydrovak dat nu is geselecteerd.
    """
    for (hydro_id,) in query(
        venster.path_legger_db, "SELECT id FROM hydroobject WHERE id != ? ORDER BY id", (HYDROVAK,)
    ):
        venster.select_hydrovak(hydro_id)
        selected = venster.selected_hydrovak
        if selected is not None and selected.hydrovak.get("hydro_id") == hydro_id:
            return hydro_id
    raise AssertionError("geen tweede hydrovak te selecteren")


def kijkprofiel(path, hydro_id):
    """Geef het opgeslagen kijkprofiel van een hydrovak.

    Parameters
    ----------
    path : str
        Pad van de leggerdatabase.
    hydro_id : int
        Id van het hydrovak.

    Returns
    -------
    tuple
        Breedte, diepte, talud en reden.
    """
    return query(
        path, "SELECT kijkp_breedte, kijkp_diepte, kijkp_talud, kijkp_reden FROM hydroobject WHERE id = ?", (hydro_id,)
    )[0]


# 100: de opgeslagen reden staat in het venster, zodat opslaan hem niet leegmaakt


def test_kijkprofiel_toont_opgeslagen_reden(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.open_kijkprofiel_dialog()
    popup = hoofdvenster._kijkprofiel_popup
    popup.input_width.setValue(4.0)
    popup.input_depth.setValue(1.0)
    popup.input_talud.setValue(2)
    popup.input_reason.setCurrentText("Baggeren")
    popup.save()
    assert kijkprofiel(path, HYDROVAK) == (4.0, 1.0, 2, "Baggeren")

    hoofdvenster.open_kijkprofiel_dialog()
    popup = hoofdvenster._kijkprofiel_popup

    assert popup.input_reason.currentText() == "Baggeren"
    popup.save()
    assert kijkprofiel(path, HYDROVAK) == (4.0, 1.0, 2, "Baggeren")


# 101: het venster hoort bij het hydrovak waarvoor het is geopend


def test_kijkprofiel_slaat_op_bij_hydrovak_van_openen(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.open_kijkprofiel_dialog()
    popup = hoofdvenster._kijkprofiel_popup
    ander = ander_hydrovak(hoofdvenster)
    voor = kijkprofiel(path, ander)

    popup.input_width.setValue(5.5)
    popup.input_depth.setValue(1.2)
    popup.input_talud.setValue(3)
    popup.input_reason.setCurrentText("Maaien")
    popup.save()

    assert kijkprofiel(path, HYDROVAK) == (5.5, 1.2, 3, "Maaien")
    assert kijkprofiel(path, ander) == voor


# 102: "profiel bewerken" volgt het talud van de opgeslagen variant


def test_profiel_bewerken_houdt_eigen_talud(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.show_manual_input_window()
    invoer = hoofdvenster._new_window
    invoer.input_ditch_width.setValue(4.0)
    invoer.input_waterdepth.setValue(0.5)
    standaard_talud = invoer.input_ditch_slope.value()
    eigen_talud = standaard_talud + 1.0
    invoer.custom_talud.setChecked(True)
    invoer.input_ditch_slope.setValue(eigen_talud)
    invoer.save_and_close()
    QApplication.processEvents()
    eerste = gekozen_profiel(path)
    maten = (
        "SELECT talud, bodembreedte, hydraulische_bodembreedte, verhang, verhang_inlaat FROM varianten WHERE id = ?"
    )
    opgeslagen = query(path, maten, (eerste,))
    assert opgeslagen[0][0] == eigen_talud

    hoofdvenster.show_edit_manual_input_window()
    bewerken = hoofdvenster._new_window

    # het venster toont het opgeslagen talud, met het vinkje aan
    assert bewerken.custom_talud.isChecked()
    assert bewerken.input_ditch_slope.isEnabled()
    assert bewerken.input_ditch_slope.value() == eigen_talud

    bewerken.save_and_close()
    QApplication.processEvents()

    # opslaan zonder wijziging geeft een variant met dezelfde maten
    tweede = gekozen_profiel(path)
    assert tweede != eerste
    assert query(path, maten, (tweede,)) == opgeslagen


def test_profiel_bewerken_zonder_eigen_talud_laat_vinkje_uit(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.show_manual_input_window()
    invoer = hoofdvenster._new_window
    invoer.input_ditch_width.setValue(4.0)
    invoer.input_waterdepth.setValue(0.5)
    talud = invoer.input_ditch_slope.value()
    invoer.save_and_close()
    QApplication.processEvents()

    hoofdvenster.show_edit_manual_input_window()
    bewerken = hoofdvenster._new_window

    assert not bewerken.custom_talud.isChecked()
    assert not bewerken.input_ditch_slope.isEnabled()
    assert bewerken.input_ditch_slope.value() == talud
    bewerken.close()


# 103: de onthouden begroeiingsgraad hoort bij de varianten van deze database


def test_onthouden_begroeiingsgraad_uit_andere_database(ketendatabase, iface):
    QSettings("leggertool", "new_profile").setValue("begroeiingsgraad", "bestaat hier niet")

    venster = NewWindow(HYDROVAK, ketendatabase)

    standaard = query(ketendatabase, "SELECT naam FROM begroeiingsvariant WHERE is_default")[0][0]
    assert venster.begroeiings_combo.currentText() == standaard
    venster.close()


def test_invoervenster_zonder_begroeiingsvarianten(ketendatabase, iface):
    from legger.db.spatialite import load_spatialite

    con = load_spatialite(ketendatabase)
    con.execute("DELETE FROM begroeiingsvariant")
    con.commit()
    con.close()

    venster = NewWindow(HYDROVAK, ketendatabase)

    assert [label.text() for label in venster.findChildren(QLabel)] == [
        "Geen begroeiingsvarianten in de leggerdatabase."
    ]
    assert venster.close() is True


# 104: sluiten met het kruisje doet hetzelfde als de knop


def test_invoervenster_sluiten_met_kruisje(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.show_manual_input_window()
    invoer = hoofdvenster._new_window
    gesloten = []
    invoer.closeSignal.connect(lambda: gesloten.append(True))

    # het kruisje geeft een sluitgebeurtenis, zonder de methode ``close`` van Python
    QApplication.sendEvent(invoer, QCloseEvent())
    QApplication.processEvents()

    assert gesloten == [True]
    assert hoofdvenster._new_window is None
    # de invoervelden zijn losgekoppeld: een wijziging rekent niet meer
    berekend = []
    invoer.calculate_and_set_values = lambda: berekend.append(True)
    invoer.custom_talud.setChecked(True)
    assert berekend == []

    # een nieuw venster openen werkt daarna gewoon
    hoofdvenster.show_manual_input_window()
    assert hoofdvenster._new_window is not None and hoofdvenster._new_window is not invoer


# 105: knoppen uit zolang er geen leggerdatabase is; open vensters na een wissel


def knoppen_werkbalk(legger):
    """Geef per knop in de werkbalk of hij aan staat.

    Parameters
    ----------
    legger : Legger
        De plugin.

    Returns
    -------
    dict
        Tekst van de knop en of hij aan staat.
    """
    return {action.text(): action.isEnabled() for action in legger.toolbar.actions()}


def test_knoppen_werkbalk_uit_zonder_leggerdatabase(plugin, ketendatabase):
    kiezen = plugin.read_database.menu_text
    assert knoppen_werkbalk(plugin) == {
        kiezen: True,
        plugin.load_profiles.menu_text: False,
        plugin.network_tool.menu_text: False,
        "zet begroeiing": False,
    }

    plugin.polder_datasource = ketendatabase
    assert set(knoppen_werkbalk(plugin).values()) == {True}

    plugin.polder_datasource = None
    assert knoppen_werkbalk(plugin)[kiezen] is True
    assert list(knoppen_werkbalk(plugin).values()).count(False) == 3


def knoppen_rekenvenster(venster):
    """Geef de knoppen van het rekenvenster die aan staan en die uit staan.

    Parameters
    ----------
    venster : ProfileCalculationWidget
        Het rekenvenster.

    Returns
    -------
    tuple of (list of str, list of str)
        Teksten van de knoppen die aan staan en van de knoppen die uit staan.
    """
    from qgis.PyQt.QtWidgets import QPushButton

    knoppen = venster.findChildren(QPushButton)
    return (
        sorted(knop.text() for knop in knoppen if knop.isEnabled()),
        sorted(knop.text() for knop in knoppen if not knop.isEnabled()),
    )


def test_rekenvenster_zonder_leggerdatabase_heeft_stappen_uit(ketendatabase, iface):
    venster = ProfileCalculationWidget(None, iface, None, parent_class=None)

    aan, uit = knoppen_rekenvenster(venster)
    assert venster.cancel_button.text() in aan
    assert len(uit) == 9
    assert not venster.step3_button.isEnabled()

    venster.set_polder_datasource(ketendatabase)

    assert knoppen_rekenvenster(venster)[1] == []
    assert venster.polder_filename.text() == ketendatabase
    venster.close()


def test_open_rekenvenster_volgt_databasewissel(plugin, ketendatabase, tmp_path, monkeypatch):
    import shutil

    andere = str(shutil.copy(ketendatabase, tmp_path / "andere.sqlite"))
    plugin.polder_datasource = ketendatabase
    plugin.load_profiles.run()
    venster = plugin.load_profiles.dialog
    paden = []
    monkeypatch.setattr(calculating_profiles, "calc_gradient", paden.append)

    plugin.polder_datasource = andere
    venster.post_process()

    assert venster.polder_filename.text() == andere
    assert paden == [andere]
    venster.close()


def test_open_leggerscherm_sluit_bij_databasewissel(plugin, ketendatabase, tmp_path, monkeypatch):
    import shutil

    meldingen = []
    monkeypatch.setattr(legger_network_tool, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))
    andere = str(shutil.copy(ketendatabase, tmp_path / "andere.sqlite"))
    plugin.polder_datasource = ketendatabase
    plugin.network_tool.run()
    scherm = plugin.network_tool.dock_widget
    assert scherm is not None

    # dezelfde database opnieuw kiezen laat het scherm open
    plugin.polder_datasource = ketendatabase
    assert plugin.network_tool.dock_widget is scherm

    plugin.polder_datasource = andere
    QApplication.processEvents()

    assert plugin.network_tool.dock_widget is None
    assert [melding[0] for melding in meldingen] == ["Leggerdatabase gewijzigd"]

    plugin.network_tool.run()
    assert plugin.network_tool.dock_widget.path_legger_db == andere
    plugin.network_tool.dock_widget.close()


# 106: een fout in een rekenstap komt in het tekstvak


@pytest.mark.parametrize(
    "functie, methode, melding",
    [
        ("redirect_flows", "execute_redirect_flows", "fout bij herverdelen van de debieten: kapot"),
        ("maaktabellen", "execute_step5", "fout bij berekenen van de fit: kapot"),
        ("snap_points", "execute_snap_points", "fout bij snappen van de hydro-objecten: kapot"),
        ("calc_gradient", "post_process", "fout bij berekenen van de opstuwing: kapot"),
    ],
)
def test_fout_in_rekenstap_komt_in_tekstvak(ketendatabase, iface, monkeypatch, functie, methode, melding):
    def kapot(*args, **kwargs):
        raise RuntimeError("kapot")

    monkeypatch.setattr(calculating_profiles, functie, kapot)
    venster = ProfileCalculationWidget(None, iface, ketendatabase, parent_class=None)

    getattr(venster, methode)()

    assert venster.feedbacktext.toPlainText() == melding
    venster.close()


# 107: "Aanmaken" en "Kies" zetten het pad pas als het kan


def maak_keuzevenster(iface):
    """Maak het venster voor het kiezen van de leggerdatabase, met een nagebootst hoofdobject.

    Parameters
    ----------
    iface : QgisInterface
        De nagebootste interface.

    Returns
    -------
    tuple of (PolderSelectionWidget, SimpleNamespace)
        Het venster en het hoofdobject met ``polder_datasource``.
    """
    root_tool = SimpleNamespace(polder_datasource=None)
    return PolderSelectionWidget(parent=None, iface=iface, parent_class=None, root_tool=root_tool), root_tool


def test_aanmaken_zonder_damo_map_laat_pad_en_instelling_staan(iface, tmp_path, monkeypatch):
    monkeypatch.setattr(polder_selection, "messagebar_message", lambda *args, **kwargs: None)
    nieuw = str(tmp_path / "nieuw" / "legger.sqlite")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (nieuw, ""))
    venster, root_tool = maak_keuzevenster(iface)
    venster.var_text_DAMO.setText(str(tmp_path / "bestaat_niet.gdb"))
    tekst_voor = venster.var_text_leggerdatabase.text()

    with pytest.raises(Exception, match="Geselecteerde DAMO database mist"):
        venster.create_spatialite_database()

    assert venster.var_text_leggerdatabase.text() == tekst_voor
    assert QSettings("leggertool", "filepaths").value("last_used_legger_spatialite_path") is None
    assert root_tool.polder_datasource is None
    venster.close()


def test_aanmaken_met_ontbrekende_brontabel_geeft_melding(iface, tmp_path, monkeypatch):
    """Stopt de import op een ontbrekende brontabel, dan volgt een melding en is er geen database gekozen (punt 83)."""
    meldingen = []
    monkeypatch.setattr(polder_selection, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))

    def mislukt(self):
        raise polder_selection.ImportMisluktError("deze tabellen zijn niet ingelezen: imp_hydroobject")

    monkeypatch.setattr(polder_selection.CreateLeggerSpatialite, "full_import_ogr2ogr", mislukt)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *args, **kwargs: (str(tmp_path / "legger.sqlite"), ""))
    venster, root_tool = maak_keuzevenster(iface)
    damo = tmp_path / "damo.gdb"
    damo.mkdir()
    venster.var_text_DAMO.setText(str(damo))
    tekst_voor = venster.var_text_leggerdatabase.text()

    venster.create_spatialite_database()

    assert meldingen == [("Aanmaken leggerdatabase mislukt", "deze tabellen zijn niet ingelezen: imp_hydroobject")]
    assert venster.var_text_leggerdatabase.text() == tekst_voor
    assert root_tool.polder_datasource is None
    venster.close()


def test_kiezen_meldt_database_pas_na_bijwerken(ketendatabase, iface, monkeypatch):
    volgorde = []

    class _RootTool:
        """Hoofdobject dat bijhoudt wanneer het pad wordt gezet."""

        _pad = None

        @property
        def polder_datasource(self):
            return self._pad

        @polder_datasource.setter
        def polder_datasource(self, value):
            volgorde.append("pad gezet")
            self._pad = value

    class _Database:
        """Nagebootste leggerdatabase die bijhoudt wanneer hij wordt bijgewerkt."""

        def __init__(self, path):
            pass

        def create_and_check_fields(self):
            volgorde.append("bijgewerkt")

    monkeypatch.setattr(polder_selection, "LeggerDatabase", _Database)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *args, **kwargs: (ketendatabase, ""))
    root_tool = _RootTool()
    venster = PolderSelectionWidget(parent=None, iface=iface, parent_class=None, root_tool=root_tool)
    volgorde.clear()

    venster.select_spatialite()

    assert volgorde == ["bijgewerkt", "pad gezet"]
    assert root_tool.polder_datasource == ketendatabase
    assert venster.var_text_leggerdatabase.text() == ketendatabase
    venster.close()


# 108: één rapportvenster voor "Controleer data"


def test_controleer_data_houdt_een_rapportvenster(ketendatabase, iface, qgis_app):
    hoofd = QMainWindow()
    venster = ProfileCalculationWidget(hoofd, iface, ketendatabase, parent_class=None)

    venster.execute_validate_data()
    eerste = venster.validation_dialog
    venster.execute_validate_data()
    verwerk_opruimen()

    assert sip.isdeleted(eerste)
    assert venster.findChildren(ValidationDialog) == [venster.validation_dialog]
    assert venster.validation_dialog.isVisible()
    venster.close()
    hoofd.close()


# 109: de laatst aangewezen rij overleeft een nieuwe boom niet


def test_aangewezen_rij_vervalt_als_de_boom_opnieuw_wordt_opgebouwd(hoofdvenster):
    boom = hoofdvenster.legger_tree_widget
    hoofdvenster.select_hydrovak(HYDROVAK)
    model = boom.model()
    index = model.index(0, 0, QModelIndex())
    assert index.isValid()

    # zoals een muisbeweging over de eerste rij
    boom._last_hovered_item = QPersistentModelIndex(index)
    assert last_hovered_index(boom._last_hovered_item).internalPointer() is index.internalPointer()

    hoofdvenster.category_change(0)
    QApplication.processEvents()

    assert last_hovered_index(boom._last_hovered_item) is None
    # een gebeurtenis in de boom na de wissel geeft geen fout
    QApplication.sendEvent(boom.viewport(), QEvent(QEvent.Leave))


# 110: de knop voor de begroeiingsvariant


def maak_laag():
    """Maak een geheugenlaag met drie hydrovakken met het veld ``begroeiingsvariant_id``.

    Returns
    -------
    QgsVectorLayer
        De laag.
    """
    laag = QgsVectorLayer("LineString?crs=EPSG:28992&field=begroeiingsvariant_id:integer", "aanwijzen", "memory")
    laag.dataProvider().addFeatures([QgsFeature(laag.fields()) for _ in range(3)])
    return laag


def maak_knop(lagen, monkeypatch):
    """Maak de knop voor de begroeiingsvariant en vang de meldingen op.

    Parameters
    ----------
    lagen : list of QgsVectorLayer
        De lagen die in het lagenpaneel zijn geselecteerd.
    monkeypatch : pytest.MonkeyPatch
        Om de meldingen op te vangen.

    Returns
    -------
    tuple of (SetBegroeiingsvariant, list)
        De knop en de lijst waarin de meldingen komen als ``(titel, tekst)``.
    """
    meldingen = []
    monkeypatch.setattr(
        set_begroeiingsvariant, "messagebar_message", lambda titel, tekst, *args: meldingen.append((titel, tekst))
    )
    iface = SimpleNamespace(
        layerTreeView=lambda: SimpleNamespace(selectedLayers=lambda: lagen), mainWindow=lambda: None
    )
    root_tool = SimpleNamespace(
        polderDatasourceChanged=SimpleNamespace(connect=lambda functie: None), polder_datasource=None
    )
    return SetBegroeiingsvariant(iface, root_tool), meldingen


def test_begroeiingsvariant_zonder_selectie_geeft_melding(qgis_app, monkeypatch):
    laag = maak_laag()
    knop, meldingen = maak_knop([laag], monkeypatch)

    knop.attach_variant(variant_id=2)

    assert meldingen == [("Let op", "Geen hydrovakken geselecteerd in laag 'aanwijzen'; er is niets gewijzigd.")]
    assert not laag.isEditable()


def test_begroeiingsvariant_telt_alleen_gelukte_wijzigingen(qgis_app, monkeypatch):
    laag = maak_laag()
    laag.selectAll()
    gelukt = iter([True, False, True])
    monkeypatch.setattr(laag, "updateFeature", lambda feature: next(gelukt), raising=False)
    knop, meldingen = maak_knop([laag], monkeypatch)

    knop.attach_variant(variant_id=2)

    assert meldingen == [("Gelukt", "2 features op begroeiingsvariant gezet.")]


def test_menukeuzes_worden_opgeruimd_bij_databasewissel(qgis_app, ketendatabase, monkeypatch):
    knop, _ = maak_knop([], monkeypatch)
    hoofd = QMainWindow()
    knop.iface.mainWindow = lambda: hoofd
    knop.get_action()
    knop.set_variant_items(ketendatabase)
    eerste = knop.popupMenu.actions()
    assert len(eerste) > 0

    knop.set_variant_items(ketendatabase)
    verwerk_opruimen()

    assert all(sip.isdeleted(action) for action in eerste)
    assert len(knop.popupMenu.actions()) == len(eerste)
    knop.session.close()
    hoofd.close()


# 111: de werkbalk verdwijnt bij uitladen; de taalinstelling mag ontbreken


def test_uitladen_verwijdert_de_werkbalk(plugin):
    hoofd = plugin.iface.mainWindow()
    assert [werkbalk.objectName() for werkbalk in hoofd.findChildren(QToolBar)] == ["Legger"]

    plugin.unload()
    verwerk_opruimen()

    assert hoofd.findChildren(QToolBar) == []

    # opnieuw inschakelen geeft weer één werkbalk
    plugin.initGui()
    assert [werkbalk.objectName() for werkbalk in hoofd.findChildren(QToolBar)] == ["Legger"]


def test_plugin_start_zonder_taalinstelling(qgis_app, monkeypatch):
    from legger import qgistools_plugin

    class _Instellingen:
        """Instellingen van QGIS zonder ``locale/userLocale``."""

        def value(self, key):
            return None

    monkeypatch.setattr(qgistools_plugin, "QgsSettings", _Instellingen)

    legger = Legger(_Interface(None))

    assert legger.polder_datasource is None


# 134: schrijven terwijl de kaart dezelfde database leest


class KaartDieTekent:
    """Kaartvenster dat doet alsof het tekent en bijhoudt wat ermee gebeurt.

    Parameters
    ----------
    stappen : list of str
        Lijst waarin de aanroepen in volgorde komen.
    tekent : bool, optional
        Of de kaart aan het tekenen is.
    """

    def __init__(self, stappen, tekent=True):
        self._stappen = stappen
        self._tekent = tekent

    def isDrawing(self):
        """Geef of de kaart tekent."""
        return self._tekent

    def stopRendering(self):
        """Leg vast dat het tekenen is gestopt."""
        self._stappen.append("tekenen gestopt")

    def refresh(self):
        """Leg vast dat de kaart opnieuw tekent."""
        self._stappen.append("kaart ververst")


def interface_met_kaart(stappen, tekent=True):
    """Geef een nagebootste interface met een kaart die bijhoudt wat ermee gebeurt.

    Parameters
    ----------
    stappen : list of str
        Lijst waarin de aanroepen in volgorde komen.
    tekent : bool, optional
        Of de kaart aan het tekenen is.

    Returns
    -------
    SimpleNamespace
        Interface met alleen ``mapCanvas``.
    """
    kaart = KaartDieTekent(stappen, tekent)
    return SimpleNamespace(mapCanvas=lambda: kaart)


def test_tekenen_stopt_voor_het_blok_en_de_kaart_ververst_erna():
    stappen = []
    with rendering_paused(interface_met_kaart(stappen)):
        stappen.append("schrijven")
    assert stappen == ["tekenen gestopt", "schrijven", "kaart ververst"]

    # ook na een fout in het blok
    stappen.clear()
    with pytest.raises(RuntimeError):
        with rendering_paused(interface_met_kaart(stappen)):
            raise RuntimeError("kapot")
    assert stappen == ["tekenen gestopt", "kaart ververst"]

    # een kaart die niet tekent blijft met rust, tenzij verversen is gevraagd
    stappen.clear()
    with rendering_paused(interface_met_kaart(stappen, tekent=False)):
        pass
    with rendering_paused(None):
        pass
    assert stappen == []
    with rendering_paused(interface_met_kaart(stappen, tekent=False), always_refresh=True):
        pass
    assert stappen == ["kaart ververst"]


def test_kaartlagen_worden_pas_weggehaald_als_het_tekenen_is_gestopt(monkeypatch):
    # een stijl met een aggregaat (maximum() in "laatst aangepast") gebruikt tijdens het tekenen de
    # laag zelf; die laag weghalen terwijl de kaart tekent, kan QGIS laten crashen
    stappen = []

    class _LayerManager:
        """Nagebootst laagbeheer dat bijhoudt wanneer de groepen worden leeggemaakt."""

        def __init__(self, path):
            pass

        def add_layers_to_map(self):
            stappen.append("vaste kaartlagen opnieuw")

        def get_or_create_networktool_root(self, clear=False):
            stappen.append("groep leeggemaakt" if clear else "groep")
            return None, False

    monkeypatch.setattr(legger_map_manager, "LayerManager", _LayerManager)

    legger_map_manager.LeggerMapManager(interface_met_kaart(stappen), "legger.sqlite")

    assert stappen == ["tekenen gestopt", "vaste kaartlagen opnieuw", "groep leeggemaakt", "kaart ververst"]


def test_commit_wordt_een_keer_herhaald_bij_vergrendeling():
    class _Verbinding:
        """Verbinding waarvan de eerste commits mislukken."""

        def __init__(self, fouten):
            self.fouten = list(fouten)
            self.pogingen = 0

        def commit(self):
            self.pogingen += 1
            if self.fouten:
                raise self.fouten.pop(0)

    vergrendeld = sqlite3.OperationalError("database is locked")
    verbinding = _Verbinding([vergrendeld])
    commit_with_retry(verbinding)
    assert verbinding.pogingen == 2

    verbinding = _Verbinding([vergrendeld, vergrendeld])
    with pytest.raises(sqlite3.OperationalError):
        commit_with_retry(verbinding)
    assert verbinding.pogingen == 2

    # een andere fout wordt niet herhaald
    verbinding = _Verbinding([sqlite3.OperationalError("disk I/O error")])
    with pytest.raises(sqlite3.OperationalError):
        commit_with_retry(verbinding)
    assert verbinding.pogingen == 1


def open_kijkprofiel(hoofdvenster, monkeypatch):
    """Open het kijkprofiel van ``HYDROVAK`` met een korte wachttijd op een vergrendelde database.

    Parameters
    ----------
    hoofdvenster : LeggerWidget
        Het hoofdvenster.
    monkeypatch : pytest.MonkeyPatch
        Om de wachttijd van de verbinding te verkorten.

    Returns
    -------
    tuple of (KijkProfielPopup, list)
        Het venster, met ingevulde waarden, en de lijst waarin de meldingen komen.
    """

    def verbinding(path):
        con = load_spatialite(path)
        # wacht per poging 0,3 s in plaats van 5 s
        con.execute("PRAGMA busy_timeout = 300")
        return con

    meldingen = []
    monkeypatch.setattr(kijk_legger_popup, "load_spatialite", verbinding)
    monkeypatch.setattr(kijk_legger_popup, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.open_kijkprofiel_dialog()
    popup = hoofdvenster._kijkprofiel_popup
    popup.input_width.setValue(6.0)
    popup.input_depth.setValue(1.5)
    popup.input_talud.setValue(2)
    popup.input_reason.setCurrentText("Vaarwegen")
    return popup, meldingen


def test_kijkprofiel_stopt_het_tekenen_voor_het_schrijven(hoofdvenster, monkeypatch):
    popup, _ = open_kijkprofiel(hoofdvenster, monkeypatch)
    stappen = []
    popup.iface = interface_met_kaart(stappen)

    popup.save()

    assert stappen == ["tekenen gestopt", "kaart ververst"]
    assert kijkprofiel(hoofdvenster.path_legger_db, HYDROVAK) == (6.0, 1.5, 2, "Vaarwegen")


def test_kijkprofiel_herhaalt_opslaan_als_de_database_even_vergrendeld_is(
    hoofdvenster, monkeypatch, vergrendeld_tot_tweede_poging
):
    path = hoofdvenster.path_legger_db
    popup, meldingen = open_kijkprofiel(hoofdvenster, monkeypatch)
    # een andere lezer houdt de database vast tot na de eerste poging
    tweede_pogingen = vergrendeld_tot_tweede_poging(path)

    popup.save()

    assert kijkprofiel(path, HYDROVAK) == (6.0, 1.5, 2, "Vaarwegen")
    assert meldingen == []
    assert not popup.isVisible()
    assert tweede_pogingen


def test_kijkprofiel_meldt_het_als_de_database_vergrendeld_blijft(hoofdvenster, monkeypatch):
    path = hoofdvenster.path_legger_db
    voor = kijkprofiel(path, HYDROVAK)
    popup, meldingen = open_kijkprofiel(hoofdvenster, monkeypatch)
    popup.show()
    lezer = sqlite3.connect(path)
    cursor = lezer.execute("SELECT * FROM varianten")
    cursor.fetchone()

    popup.save()
    cursor.close()
    lezer.close()

    # geen Python-fout: een melding, het venster blijft open en er is niets opgeslagen
    assert [melding[1] for melding in meldingen] == [
        "Het kijkprofiel is niet opgeslagen: de leggerdatabase is in gebruik. Probeer het opnieuw."
    ]
    assert popup.isVisible()
    assert kijkprofiel(path, HYDROVAK) == voor
    assert hoofdvenster.selected_hydrovak.hydrovak.get("kijkp_reden") == voor[3]

    # daarna lukt het alsnog
    popup.save()
    assert kijkprofiel(path, HYDROVAK) == (6.0, 1.5, 2, "Vaarwegen")


@pytest.mark.parametrize(
    "functie, knop",
    [
        ("snap_points", "snap_points_button"),
        ("redirect_flows", "step_redirect_flow_button"),
        ("create_variants", "step3_button"),
        ("automatic_fill_legger", "step4_button"),
        ("run_validation", "validate_data_button"),
        ("automatic_fill_legger", "step_optional_fill_button"),
        ("maaktabellen", "step5_button"),
        ("calc_gradient", "run_post_process_button"),
    ],
)
def test_rekenstap_loopt_terwijl_de_kaart_niet_tekent(ketendatabase, monkeypatch, functie, knop):
    stappen = []

    def stap(*args, **kwargs):
        stappen.append("stap")
        raise RuntimeError("kapot")

    monkeypatch.setattr(calculating_profiles, functie, stap)
    venster = ProfileCalculationWidget(None, interface_met_kaart(stappen), ketendatabase, parent_class=None)

    # een klik op de knop, zoals de gebruiker; de fout in de stap wordt door de stap zelf afgehandeld
    getattr(venster, knop).click()

    assert stappen == ["tekenen gestopt", "stap", "kaart ververst"]
    assert "out" in venster.feedbacktext.toPlainText()
    venster.close()


# 111/126: in het logbestand staat met welke pakketten de plugin draait


def test_herkomst_van_de_pakketten(caplog, monkeypatch, tmp_path):
    import legger

    caplog.set_level(logging.INFO)
    herkomst = legger.log_package_origins(("sqlalchemy", "bestaat_niet_xyz"))

    import sqlalchemy

    assert herkomst[0][:2] == ("sqlalchemy", sqlalchemy.__version__)
    assert herkomst[0][3] == sqlalchemy.__file__
    assert herkomst[1] == ("bestaat_niet_xyz", None, "niet gevonden", None)
    regels = [record.getMessage() for record in caplog.records if record.getMessage().startswith("pakket ")]
    assert regels == [
        f"pakket sqlalchemy {sqlalchemy.__version__} komt uit {herkomst[0][2]}: {sqlalchemy.__file__}",
        "pakket bestaat_niet_xyz: niet gevonden",
    ]

    # de herkomst volgt uit het pad: onder external/ of elders
    monkeypatch.setattr(legger, "EXTERNAL_DEPENDENCY_DIR", tmp_path)
    assert legger.log_package_origins(("sqlalchemy",))[0][2] == "elders"
    from pathlib import Path

    monkeypatch.setattr(legger, "EXTERNAL_DEPENDENCY_DIR", Path(sqlalchemy.__file__).parent.parent)
    assert legger.log_package_origins(("sqlalchemy",))[0][2] == "external"


def test_laden_van_de_plugin_zet_de_pakketten_in_het_logbestand(iface):
    import legger
    from legger.gui.qlogging import logfile_path

    namen = ("", "legger", "PyQt5.uic")
    bewaard = {naam: (list(logging.getLogger(naam).handlers), logging.getLogger(naam).level) for naam in namen}
    try:
        legger.classFactory(_Interface(None))
        for handler in logging.getLogger("").handlers:
            handler.flush()
        with open(logfile_path(), encoding="utf-8") as logbestand:
            regels = [regel for regel in logbestand if "pakket " in regel]
    finally:
        for naam, (handlers, niveau) in bewaard.items():
            logger = logging.getLogger(naam)
            for handler in list(logger.handlers):
                if handler not in handlers:
                    logger.removeHandler(handler)
                    handler.close()
            logger.setLevel(niveau)

    assert [regel.split("pakket ")[1].split(" ")[0] for regel in regels] == ["pyqtgraph", "sqlalchemy", "geoalchemy2"]
    assert all(" INFO " in regel or "INFO" in regel for regel in regels)


# zonder onthouden map beginnen de dialogen in de thuismap


def test_dialogen_beginnen_in_de_thuismap_zonder_onthouden_map(iface, monkeypatch):
    import os

    beginmappen = []

    def dialoog_met_filter(parent, titel, beginmap, filter_):
        beginmappen.append(beginmap)
        return "", ""

    def dialoog_voor_map(parent, titel, beginmap):
        beginmappen.append(beginmap)
        return ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", dialoog_met_filter)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", dialoog_met_filter)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", dialoog_voor_map)
    venster, _ = maak_keuzevenster(iface)

    venster.select_DAMO()
    venster.select_spatialite()
    venster.create_spatialite_database()

    assert beginmappen == [os.path.expanduser("~")] * 3

    # een onthouden map gaat voor
    QSettings("leggertool", "filepaths").setValue("last_used_DAMO_path", "/een/map")
    venster.select_DAMO()
    assert beginmappen[-1] == "/een/map"
    venster.close()
