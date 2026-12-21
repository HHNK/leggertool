"""Herstelde fouten in het hoofdvenster (bevindingen 33 en 90 tot en met 99).

Elke test doet wat een gebruiker doet en legt het gevolg vast; de nummers verwijzen naar
``docs/plannen/bevindingen.md``.
"""

import sqlite3
import sys
import threading

import pytest
from qgis.core import QgsProject
from qgis.gui import QgsMapToolPan
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QCoreApplication, QEvent, Qt
from qgis.PyQt.QtWidgets import QApplication
from sqlalchemy import event

from legger.db.spatialite import load_spatialite
from legger.gui.qt_models.legger_tree import LeggerTreeItem
from legger.gui.qt_models.legger_tree_fields import hydrovak_class
from legger.tests.test_scenarios import ANDER_PROFIEL, GEKOZEN, HYDROVAK, gekozen_profiel, kies_profiel, query

# het eerste hydrovak van het eerste gebied (categorie 1) en het hydrovak erboven
EERSTE_HYDROVAK = 339674
# hydrovak van categorie 2 in een zijtak, met bovenstrooms nog andere hydrovakken
HYDROVAK_ZIJTAK = 1700938


def alle_keuzes(path):
    """Geef de gekozen variant van alle hydrovakken.

    Parameters
    ----------
    path : str
        Pad van de database.

    Returns
    -------
    dict
        Id van de gekozen variant per hydrovak.
    """
    return dict(query(path, "SELECT hydro_id, variant_id FROM geselecteerd"))


def kies_filter(venster, tekst):
    """Kies een optie in het begroeiingsfilter.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.
    tekst : str
        Tekst van de optie.
    """
    venster.begroeiings_combo.setCurrentIndex(venster.begroeiings_combo.findText(tekst))
    QApplication.processEvents()


def sla_handmatig_profiel_op(venster):
    """Voer in het invoervenster een profiel van 3,0 bij 0,5 m in en sla het op.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster, met een geselecteerd hydrovak.
    """
    venster.show_manual_input_window()
    invoer = venster._new_window
    invoer.input_ditch_width.setValue(3.0)
    invoer.input_waterdepth.setValue(0.5)
    QApplication.processEvents()
    invoer.save_and_close()
    QApplication.processEvents()


@pytest.mark.parametrize("filter_tekst", ["standaard", "kwart"])
def test_handmatig_profiel_opslaan_met_filter_dat_het_verbergt(hoofdvenster, filter_tekst):
    # 90: het nieuwe profiel (begroeiing "vol", geen standaardprofiel) valt buiten het filter
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    kies_filter(hoofdvenster, filter_tekst)

    sla_handmatig_profiel_op(hoofdvenster)

    assert gekozen_profiel(path) == "m_169326_0.50_3"
    # het filter staat op "alle", zodat het gekozen profiel in de tabel staat
    assert hoofdvenster.begroeiings_combo.currentText() == "alle"
    assert [row.name.value for row in hoofdvenster.variant_model.rows if row.active.value] == ["m_169326_0.50_3"]


def test_eerste_hydrovak_van_gebied_is_te_selecteren(hoofdvenster):
    # 91
    hoofdvenster.select_hydrovak(EERSTE_HYDROVAK)

    assert hoofdvenster.legger_model.selected.hydrovak.get("hydro_id") == EERSTE_HYDROVAK
    assert hoofdvenster.selected_hydrovak.hydrovak.get("hydro_id") == EERSTE_HYDROVAK
    assert len(hoofdvenster.variant_model.rows) > 0


def test_categoriefilter_wisselen_laat_selectie_los(hoofdvenster):
    # 92: zonder herstel bleef de variantentabel van het hydrovak uit de oude boom staan en
    # wijzigde "bovenstrooms doortrekken" hydrovakken die niet in de getoonde boom staan
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK_ZIJTAK)
    hoofdvenster.selected_variant_remark.setPlainText("opmerking voor het wisselen")
    node = hoofdvenster._find_tree_node(HYDROVAK_ZIJTAK)
    hoofdvenster.legger_model.setDataItemKey(node, "sp", Qt.Checked)
    assert hoofdvenster.legger_model.sp is not None and hoofdvenster.legger_model.ep is not None
    voor = alle_keuzes(path)

    hoofdvenster.category_combo.setCurrentIndex(hoofdvenster.category_combo.findText("1"))
    QApplication.processEvents()

    # het hydrovak staat niet meer in de boom: niets geselecteerd, geen varianten om aan te vinken
    assert hoofdvenster._find_tree_node(HYDROVAK_ZIJTAK) is None
    assert hoofdvenster.legger_model.selected is None
    assert hoofdvenster.legger_model.sp is None and hoofdvenster.legger_model.ep is None
    assert hoofdvenster.legger_model.hover is None
    assert hoofdvenster.selected_hydrovak is None
    assert hoofdvenster.variant_model.rows == []
    assert not hoofdvenster.show_manual_input_button.isEnabled()
    assert not hoofdvenster.selected_variant_remark.isEnabled()
    # de opmerking is bij het deselecteren opgeslagen
    assert query(path, "SELECT opmerkingen FROM hydroobject WHERE id = ?", (HYDROVAK_ZIJTAK,)) == [
        ("opmerking voor het wisselen",)
    ]
    assert alle_keuzes(path) == voor


def test_categoriefilter_wisselen_houdt_selectie_van_hydrovak_dat_blijft_staan(hoofdvenster):
    # 92: staat het hydrovak ook in de nieuwe boom, dan is het daar weer geselecteerd
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(EERSTE_HYDROVAK)
    hoofdvenster.child_selection_strategy_combo.setCurrentText("bovenstrooms (met zijtakken) tot eind")
    voor = alle_keuzes(path)

    hoofdvenster.category_combo.setCurrentIndex(hoofdvenster.category_combo.findText("1"))
    QApplication.processEvents()

    node = hoofdvenster._find_tree_node(EERSTE_HYDROVAK)
    assert hoofdvenster.legger_model.selected is node
    assert hoofdvenster.selected_hydrovak is node

    # een keuze met doortrekken wijzigt alleen hydrovakken uit de getoonde boom, en de boom toont de keuze
    kies_profiel(hoofdvenster, "339674_0.25-1")
    na = alle_keuzes(path)
    gewijzigd = {hydro_id for hydro_id in na if na[hydro_id] != voor.get(hydro_id)}
    assert EERSTE_HYDROVAK in gewijzigd
    assert gewijzigd <= {EERSTE_HYDROVAK, 339582}
    assert node.hydrovak.get("selected_variant_id") == "339674_0.25-1"


@pytest.mark.gelogde_fout_verwacht
def test_mislukte_opslag_zet_ook_de_variantentabel_terug(hoofdvenster, monkeypatch):
    # 93
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)

    def mislukt():
        raise RuntimeError("database is vergrendeld")

    monkeypatch.setattr(hoofdvenster, "_commit", mislukt)
    kies_profiel(hoofdvenster, ANDER_PROFIEL)
    monkeypatch.undo()

    assert gekozen_profiel(path) == GEKOZEN
    assert hoofdvenster._find_tree_node(HYDROVAK).hydrovak.get("selected_variant_id") == GEKOZEN
    assert [row.name.value for row in hoofdvenster.variant_model.rows if row.active.value] == [GEKOZEN]
    assert hoofdvenster.undo_stack.undo_count == 0


def test_hover_op_verdwenen_variant_geeft_geen_fout(hoofdvenster, monkeypatch):
    # 95: de varianten zijn herberekend terwijl het venster open staat
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    node = hoofdvenster._find_tree_node(HYDROVAK)
    hoofdvenster.legger_model.setDataItemKey(node, "sp", Qt.Checked)
    assert hoofdvenster.legger_model.ep is not None
    con = load_spatialite(path)
    con.execute("DELETE FROM varianten WHERE id = ?", (ANDER_PROFIEL,))
    con.commit()
    con.close()
    row = next(row for row in hoofdvenster.variant_model.rows if row.name.value == ANDER_PROFIEL)

    # een fout in een handler van een signaal komt niet als uitzondering in de test terug
    fouten = []
    monkeypatch.setattr(sys, "excepthook", lambda *args: fouten.append(args))
    row.hover.value = True
    QApplication.processEvents()

    assert fouten == []

    # geen filter op de kaartlaag met de boom
    assert hoofdvenster.vl_tree_layer.subsetString() == ""


def test_knop_bewerk_profiel_volgt_wissen_en_undo(hoofdvenster):
    # 96
    hoofdvenster.select_hydrovak(HYDROVAK)
    assert hoofdvenster.show_edit_manual_input_button.isEnabled()

    hoofdvenster.clear_active_variant()
    assert not hoofdvenster.show_edit_manual_input_button.isEnabled()

    hoofdvenster.do_undo()
    assert hoofdvenster.show_edit_manual_input_button.isEnabled()

    hoofdvenster.do_redo()
    assert not hoofdvenster.show_edit_manual_input_button.isEnabled()


def lagen_van_venster(venster):
    """Geef de id's van de kaartlagen van het hoofdvenster.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster, nog open.

    Returns
    -------
    list of str
        Id's van de zeven lagen in het project.
    """
    return [
        layer.id()
        for layer in (
            venster.vl_tree_layer,
            venster.line_layer,
            venster.vl_endpoint_layer,
            venster.vl_track_layer,
            venster.vl_hover_layer,
            venster.vl_selected_layer,
            venster.vl_startpoint_hover_layer,
        )
    ]


def nieuw_hoofdvenster(path, iface):
    """Open een hoofdvenster dat de test zelf sluit.

    Parameters
    ----------
    path : str
        Pad van de database.
    iface : QgisInterface
        De nagebootste interface.

    Returns
    -------
    LeggerWidget
        Het venster, getoond.
    """
    from legger.gui.views.legger_network_widget import LeggerWidget

    venster = LeggerWidget(parent=None, iface=iface, path_legger_db=path)
    venster.show()
    QApplication.processEvents()
    return venster


def test_sluiten_ruimt_op_als_opmerking_opslaan_mislukt(ketendatabase, iface, monkeypatch, zonder_tekenen):
    # 97
    venster = nieuw_hoofdvenster(ketendatabase, iface)
    venster.select_hydrovak(HYDROVAK)
    lagen = lagen_van_venster(venster)
    assert set(lagen) <= set(QgsProject.instance().mapLayers())
    gesloten = []
    venster.closingWidget.connect(lambda: gesloten.append(True))

    def mislukt():
        raise RuntimeError("database is vergrendeld")

    monkeypatch.setattr(venster, "save_remarks", mislukt)
    sessie = venster.session
    venster.close()
    QApplication.processEvents()

    assert gesloten == [True]
    # de lagen zijn uit het project en de verbinding met de database is dicht
    assert not set(lagen) & set(QgsProject.instance().mapLayers())
    assert not sessie.in_transaction()


def test_sluiten_sluit_de_sessie(ketendatabase, iface, zonder_tekenen):
    # 97
    venster = nieuw_hoofdvenster(ketendatabase, iface)
    venster.select_hydrovak(HYDROVAK)
    sessie = venster.session
    assert sessie.in_transaction()

    venster.close()
    QApplication.processEvents()

    assert not sessie.in_transaction()


def test_ander_kaartgereedschap_zet_selecteren_op_kaart_uit(hoofdvenster):
    # 98
    canvas = hoofdvenster.iface.mapCanvas()
    hoofdvenster.toggleMapTool()
    assert canvas.mapTool() is hoofdvenster.clickTool
    assert hoofdvenster.click_tool_active

    # de gebruiker kiest in QGIS zelf een ander gereedschap
    ander = QgsMapToolPan(canvas)
    canvas.setMapTool(ander)
    assert not hoofdvenster.click_tool_active

    # de volgende klik op "selecteer op kaart" zet het gereedschap weer aan
    hoofdvenster.toggleMapTool()
    assert canvas.mapTool() is hoofdvenster.clickTool
    assert hoofdvenster.click_tool_active

    # en uitzetten zet het vorige gereedschap terug
    hoofdvenster.toggleMapTool()
    assert canvas.mapTool() is ander
    assert not hoofdvenster.click_tool_active


def test_losse_deelvensters_worden_verwijderd(hoofdvenster, monkeypatch):
    # 99
    verwijderd = []
    monkeypatch.setattr(hoofdvenster.iface, "removeDockWidget", verwijderd.append)

    hoofdvenster.toggle_dockable()
    grafieken, varianten = hoofdvenster.graphDockWidget, hoofdvenster.variantDockWidget
    assert grafieken is not None and varianten is not None

    hoofdvenster.toggle_dockable()
    QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()

    assert hoofdvenster.graphDockWidget is None and hoofdvenster.variantDockWidget is None
    assert set(verwijderd) == {grafieken, varianten}
    assert sip.isdeleted(grafieken) and sip.isdeleted(varianten)
    # de onderdelen staan weer in het hoofdvenster
    assert not sip.isdeleted(hoofdvenster.graph_widget)
    assert hoofdvenster.graph_widget.parent() is hoofdvenster.hydrovak_graphSplitter
    assert hoofdvenster.variantWidget.isVisibleTo(hoofdvenster)


def test_opbouw_selecteert_eerste_gebied_zonder_overbodige_signalen(ketendatabase, iface, monkeypatch, zonder_tekenen):
    # 33: tijdens de opbouw wordt alleen het eerste gebied gekozen; het zoekveld zoekt niet
    from legger.gui.views.legger_network_widget import LeggerWidget

    aanroepen = []
    monkeypatch.setattr(
        LeggerWidget, "search_hydrovak_combo", lambda self, *args: aanroepen.append("zoekveld"), raising=True
    )
    origineel = LeggerWidget.data_changed_area_model

    def gebied(self, index, to_index):
        aanroepen.append("gebied")
        origineel(self, index, to_index)

    monkeypatch.setattr(LeggerWidget, "data_changed_area_model", gebied)
    monkeypatch.setattr(LeggerWidget, "category_change", lambda self, nr: aanroepen.append("categorie"))
    monkeypatch.setattr(LeggerWidget, "onSelectBegroeiingsVariant", lambda self, *args: aanroepen.append("begroeiing"))

    venster = LeggerWidget(parent=None, iface=iface, path_legger_db=ketendatabase)

    # (het uitvinken van de andere gebieden komt ook bij de handler van de gebiedenboom langs)
    assert set(aanroepen) == {"gebied"}
    assert venster.current_area_line_nr == 42
    assert venster.legger_model.rootItem.child(0).hydrovak.get("hydro_id") == EERSTE_HYDROVAK
    venster.close()
    QApplication.processEvents()


def test_traject_op_kaart_bevat_hydrovak_onder_splitsing_met_drie_aftakkingen(hoofdvenster):
    # 94: een boom met de hoofdtak A - J - U0 en op J twee zijtakken: U1 en, onder de regel "tak 2", U2
    model = hoofdvenster.legger_model

    def hydrovak(hydro_id):
        return hoofdvenster._find_tree_node(hydro_id).hydrovak

    h_a, h_j, h_u0, h_u1, h_u2 = (hydrovak(i) for i in (339674, 339582, 1526240, 1526239, 1678556))
    root = LeggerTreeItem(None, None)
    a = LeggerTreeItem(h_a, root)
    root.appendChild(a)
    j = LeggerTreeItem(h_j, root)
    root.appendChild(j)
    u0 = LeggerTreeItem(h_u0, root)
    root.appendChild(u0)
    u1 = LeggerTreeItem(h_u1, j)
    j.appendChild(u1)
    tak = LeggerTreeItem(hydrovak_class({"hydro_id": "tak 2", "tak": True, "distance": 0}, feature=h_u2["feature"]), j)
    j.insertChild(0, tak)
    u2 = LeggerTreeItem(h_u2, tak)
    tak.appendChild(u2)
    model.setNewTree(root.childs)

    def traject(eindpunt):
        # het startpunt wordt vanzelf het eerste hydrovak van de boom (A)
        model.setDataItemKey(eindpunt, "ep", Qt.Checked)
        assert model.sp is a and model.ep is eindpunt
        # het zetten van eind- en startpunt tekent het traject twee keer; het gaat om welke hydrovakken
        return sorted({feature.attributes()[0] for feature in hoofdvenster.vl_track_layer.getFeatures()})

    def ids(*hydrovakken):
        return sorted(h["feature"]["id"] for h in hydrovakken)

    # eindpunt in de derde aftakking (onder "tak 2") en in de tweede aftakking: J hoort erbij
    assert traject(u2) == ids(h_a, h_j, h_u2)
    assert traject(u1) == ids(h_a, h_j, h_u1)
    # eindpunt op de hoofdtak: ongewijzigd
    assert traject(u0) == ids(h_a, h_j, h_u0)


class KaartDieTekent:
    """Kaartvenster dat doet alsof het tekent en bijhoudt wat ermee gebeurt.

    Parameters
    ----------
    canvas : QgsMapCanvas
        Het echte kaartvenster; alles wat hier niet is nagebootst gaat daarheen.
    stappen : list of str
        Lijst waarin de aanroepen in volgorde komen.
    """

    def __init__(self, canvas, stappen):
        self._canvas = canvas
        self._stappen = stappen

    def __getattr__(self, name):
        return getattr(self._canvas, name)

    def isDrawing(self):
        """Geef aan dat de kaart tekent."""
        return True

    def stopRendering(self):
        """Leg vast dat het tekenen is gestopt."""
        self._stappen.append("tekenen gestopt")

    def refresh(self):
        """Leg vast dat de kaart opnieuw tekent."""
        self._stappen.append("kaart ververst")


def test_commit_stopt_eerst_het_tekenen_van_de_kaart(hoofdvenster, monkeypatch):
    # 134: de kaart leest dezelfde database; het tekenen stopt vóór de commit en begint daarna opnieuw
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    stappen = []
    kaart = KaartDieTekent(hoofdvenster.iface.mapCanvas(), stappen)
    monkeypatch.setattr(hoofdvenster.iface, "mapCanvas", lambda: kaart)
    event.listen(hoofdvenster.session, "after_commit", lambda session: stappen.append("commit"))

    kies_profiel(hoofdvenster, ANDER_PROFIEL)
    hoofdvenster.do_undo()
    hoofdvenster.clear_active_variant()
    hoofdvenster.selected_variant_remark.setPlainText("opmerking")
    hoofdvenster.save_remarks()
    monkeypatch.undo()

    assert stappen == ["tekenen gestopt", "commit", "kaart ververst"] * 4
    assert gekozen_profiel(path) is None


def test_commit_wordt_herhaald_als_de_database_even_vergrendeld_is(hoofdvenster, caplog):
    # 134: een andere lezer houdt de database vast tot na de eerste poging; de tweede poging lukt.
    # Zonder de herhaling mislukte de keuze en werd ze teruggedraaid.
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    # wacht per poging 0,3 s in plaats van 5 s
    event.listen(
        hoofdvenster.session.get_bind(), "connect", lambda con, record: con.execute("PRAGMA busy_timeout = 300")
    )
    hoofdvenster.session.close()

    lezer = sqlite3.connect(path, check_same_thread=False)
    cursor = lezer.execute("SELECT * FROM varianten")
    cursor.fetchone()
    loslaten = threading.Timer(0.45, cursor.close)
    loslaten.start()

    kies_profiel(hoofdvenster, ANDER_PROFIEL)
    loslaten.join()
    lezer.close()

    assert gekozen_profiel(path) == ANDER_PROFIEL
    assert hoofdvenster.undo_stack.undo_count == 1
    # de eerste poging is mislukt en herhaald
    assert [record.getMessage() for record in caplog.records if "tweede poging" in record.getMessage()]
