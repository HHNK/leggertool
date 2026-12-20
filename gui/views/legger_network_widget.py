"""Hoofdvenster van de legger: bomen met gebieden en hydrovakken, grafieken en de keuze van profielen.

``LeggerWidget`` is opgebouwd uit vier delen (mixins) in de modules
``legger_network_ui``, ``legger_network_undo``, ``legger_network_tree`` en
``legger_network_variants``. Deze module bevat het opstarten, de selectie van
hydrovakken, de koppeling met de kaart en het afsluiten.
"""

import logging
from collections import OrderedDict

from PyQt5.QtGui import QStandardItem, QStandardItemModel
from qgis.core import QgsProject
from qgis.PyQt.QtCore import (
    Qt,
    pyqtSignal,
)
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QDockWidget,
)

from legger.core.undo_stack import UndoStack
from legger.db.legger import (
    BegroeiingsVariant,
    HydroObject,
)
from legger.db.legger_database import LeggerDatabase
from legger.gui.legger_map_manager import LeggerMapManager
from legger.gui.network_tree import TreeNetwork
from legger.gui.qt_models.area_tree import AreaTreeItem, AreaTreeModel, area_class
from legger.gui.qt_models.legger_tree import LeggerTreeItem, LeggerTreeModel
from legger.gui.qt_models.profile import ProfileModel
from legger.gui.user_message import messagebar_message
from legger.gui.views.input_widget import NewWindow
from legger.gui.views.kijk_legger_popup import KijkProfielPopup
from legger.gui.window_utils import release_window

from .legger_network_controls import (
    PRE_SELECTED,
    SHOW_ALL,
    STANDARD,
    clickTool,
)
from .legger_network_handlers import LeggerWidgetHandlers
from .legger_network_tree import LeggerWidgetTree
from .legger_network_ui import LeggerWidgetUi
from .legger_network_undo import LeggerWidgetUndo
from .legger_network_variants import LeggerWidgetVariants

log = logging.getLogger("legger." + __name__)


class LeggerWidget(
    QDockWidget, LeggerWidgetUi, LeggerWidgetUndo, LeggerWidgetTree, LeggerWidgetVariants, LeggerWidgetHandlers
):
    """Hoofdvenster van de legger.

    Het venster bevat de gebiedenboom (startpunten), de leggerboom met
    hydrovakken, het dwarsprofiel, het lengteprofiel en de tabel waarin per
    hydrovak een profielvariant gekozen wordt. Bij het openen wordt de
    leggerdatabase gelezen, worden de kaartlagen toegevoegd, wordt het netwerk
    opgebouwd en wordt het eerste gebied geselecteerd.

    De klasse erft van ``QDockWidget`` en van vier delen die samen een klasse
    vormen en elkaars attributen via ``self`` gebruiken: ``LeggerWidgetUi``
    (opbouw van de widgets), ``LeggerWidgetUndo`` (ongedaan maken, opnieuw en
    wissen), ``LeggerWidgetTree`` (doorlopen en bijwerken van de boom) en
    ``LeggerWidgetVariants`` (beschikbare varianten en de keuze daaruit).

    Parameters
    ----------
    parent : QWidget, optional
        Bovenliggend widget.
    iface : QgisInterface, optional
        Interface van QGIS.
    path_legger_db : str, optional
        Pad naar de leggerdatabase. Zonder pad wordt een fout gegeven.

    Attributes
    ----------
    closingWidget : pyqtSignal
        Wordt afgegeven als het venster sluit.
    session : sqlalchemy.orm.Session
        Sessie op de leggerdatabase.
    network : TreeNetwork
        Het netwerk van hydrovakken waaruit de bomen worden opgebouwd.
    area_model : AreaTreeModel
        Model van de gebiedenboom (startpunten).
    legger_model : LeggerTreeModel
        Model van de leggerboom met hydrovakken.
    variant_model : ProfileModel
        Model van de tabel met profielvarianten van het geselecteerde hydrovak.
    selected_hydrovak : LeggerTreeItem or None
        Item van het hydrovak waarvoor de varianten getoond worden.
    selected_hydrovak_db : HydroObject or None
        Het bijbehorende hydrovak uit de database.
    current_area_line_nr : int or None
        ``line_nr`` van de startlijn van het gebied dat in de leggerboom staat.
    category_filter : int
        Hoogste categorie van hydrovakken die in de leggerboom getoond wordt.
    active_begroeiings_variant : str
        Tekst van de keuze in het begroeiingsfilter.
    change_cache : list of dict
        Wijzigingen van de profielkeuze die op dat moment wordt doorgevoerd.
    undo_stack : UndoStack
        Stapel met profielkeuzes voor ongedaan maken en opnieuw uitvoeren.
    track_nodes : list of LeggerTreeItem
        Items van het traject tussen startpunt (``sp``) en eindpunt (``ep``).
    init_width, init_depth, init_talud, init_reason : float, float, int, str
        Laatst gebruikte invoer van het venster voor het kijkprofiel.

    Raises
    ------
    Exception
        Als er geen pad naar een leggerdatabase is opgegeven of als de
        database geen hydrovakken bevat.
    """

    closingWidget = pyqtSignal()

    def __init__(self, parent=None, iface=None, path_legger_db=None):
        super(LeggerWidget, self).__init__(parent)

        log.warning("starting: init LeggerWidget")
        # store arguments
        self.iface = iface
        self.path_legger_db = path_legger_db
        self.subwindows_docked = False

        self._new_window = None

        # init parameters
        self.variant_model = ProfileModel()
        self.legger_model = LeggerTreeModel()
        self.area_model = AreaTreeModel()

        if not path_legger_db:
            messagebar_message("Database selectie", "Selecteer eerst een legger database", level=1)
            raise Exception("Selecteer eerst een legger database")

        # create session (before setup_ui)
        db = LeggerDatabase(path_legger_db)
        log.warning("starting: get session")
        self.session = db.get_session()
        # todo: request something to test connection and through error message otherwise
        hydro_object_count = self.session.query(HydroObject).count()

        if hydro_object_count == 0:
            messagebar_message("Database selectie", "Database bevat geen hydrovakken", level=1)
            raise Exception("Database bevat geen hydrovakken")

        # initial values
        self.selected_hydrovak = None
        # undo/redo of profile selections
        self.change_cache = []
        self.undo_stack = UndoStack()
        # line_nr of start arc of the area shown in the legger tree
        self.current_area_line_nr = None
        self.active_begroeiings_variant = SHOW_ALL

        # setup ui
        log.warning("starting: setup ui")
        self.setup_ui(self)

        log.info("starting: set data and models for ui")
        self.legger_model.setTreeWidget(self.legger_tree_widget)
        self.area_model.setTreeWidget(self.startpoint_tree_widget)

        self.category_combo.insertItems(0, ["4", "3", "2", "1"])
        self.category_combo.setCurrentIndex(0)
        self.category_filter = 4

        self.begroeiings_varianten = OrderedDict(
            [
                (SHOW_ALL, "all"),
                (STANDARD, "standard"),
                (PRE_SELECTED, "pre_selected"),
            ]
            + [(v.naam, v) for v in self.session.query(BegroeiingsVariant)]
        )

        self.begroeiings_combo.insertItems(0, self.begroeiings_varianten.keys())

        self.begroeiings_variant_strategies = OrderedDict(
            (
                ("alle bovenstroomse hydrovakken", "all_upstream"),
                ("alleen dit hydrovak", "only_this_hydrovak"),
            )
        )

        self.begroeiings_strategy_combo.insertItems(0, self.begroeiings_variant_strategies.keys())
        self.begroeiings_strategy_combo.setCurrentIndex(0)

        self.child_selection_strategies = OrderedDict(
            (
                ("gekozen traject tot waarde", "selected_branch_till_value"),
                ("gekozen traject tot eind", "selected_branch_till_end"),
                ("alleen dit hydrovak", "selected_hydrovak"),
                ("bovenstrooms (met zijtakken) tot waarde ", "upstream_till_value"),
                ("bovenstrooms (met zijtakken) tot eind", "upstream_till_end"),
            )
        )

        self.child_selection_strategy_combo.insertItems(0, self.child_selection_strategies.keys())
        default_child_strategy = "alleen dit hydrovak"
        if default_child_strategy in self.child_selection_strategies:
            self.child_selection_strategy_combo.setCurrentIndex(
                list(self.child_selection_strategies.keys()).index(default_child_strategy)
            )
        else:
            self.child_selection_strategy_combo.setCurrentIndex(0)

        log.warning("starting: create line layer and add to map")
        # create line layer and add to map
        self.layer_manager = LeggerMapManager(self.iface, self.path_legger_db)

        # self.line_layer = self.layer_manager.get_line_layer(add_to_map=False)
        self.line_layer = self.layer_manager.get_line_layer(add_to_map=True)
        self.vl_tree_layer = self.layer_manager.get_virtual_tree_layer(add_to_map=True)
        self.vl_endpoint_layer = self.layer_manager.get_endpoint_layer(add_to_map=True)
        self.vl_track_layer = self.layer_manager.get_track_layer(add_to_map=True)
        self.vl_hover_layer = self.layer_manager.get_hover_layer(add_to_map=True)
        self.vl_selected_layer = self.layer_manager.get_selected_layer(add_to_map=True)
        self.vl_startpoint_hover_layer = self.layer_manager.get_hover_startpoint_layer(add_to_map=True)

        log.warning("starting: clickTool")
        self.clickTool = clickTool(iface, self.line_layer, self.onMapClick)
        self.click_tool_active = False
        self.last_map_tool = None

        # init network
        # line_direct = self.layer_manager.get_line_layer(geometry_col='line')
        # field_nr = line_direct.fields().indexFromName('direction')
        # director = QgsVectorLayerDirector(
        #     line_direct, field_nr, '2', '1', '3', 3)

        log.warning("starting: init network")
        # this is where the data is read
        self.network = TreeNetwork(
            spatialite_path=path_legger_db,
            full_line_layer=self.line_layer,
            virtual_tree_layer=self.vl_tree_layer,
            endpoint_layer=self.vl_endpoint_layer,
        )
        log.warning("starting: add listeners")
        # add listeners
        self.category_combo.currentIndexChanged.connect(self.category_change)
        self.variant_model.dataChanged.connect(self.data_changed_variant)
        self.legger_model.dataChanged.connect(self.data_changed_legger_tree)
        self.area_model.dataChanged.connect(self.data_changed_area_model)
        self.show_manual_input_button.clicked.connect(self.show_manual_input_window)
        self.show_edit_manual_input_button.clicked.connect(self.show_edit_manual_input_window)
        self.next_endpoint_button.clicked.connect(self.set_next_endpoint)
        self.begroeiings_combo.currentIndexChanged.connect(self.onSelectBegroeiingsVariant)
        self.search_hydrovak.currentIndexChanged.connect(self.search_hydrovak_combo)
        self.map_search_button.clicked.connect(self.toggleMapTool)
        self.undo_button.clicked.connect(self.do_undo)
        self.redo_button.clicked.connect(self.do_redo)
        self.clear_variant_button.clicked.connect(self.clear_active_variant)

        self.kijk_variant_knop.clicked.connect(self.open_kijkprofiel_dialog)

        self.make_dockable_button.clicked.connect(self.on_toggle_dockable)

        # self.begroeiings_strategy_combo.currentIndexChanged.connect(self.onSelectBegroeiingsVariantStrategy)

        # create and init startpoint (AreaTree) model
        def loop_over(parent, data):
            """Zet de gebieden uit ``data`` als items onder ``parent``, met alle onderliggende gebieden.

            Parameters
            ----------
            parent : AreaTreeItem
                Item waaronder de gebieden komen.
            data : dict
                Gebied met onder ``"children"`` de onderliggende gebieden.
            """
            for child in data["children"]:
                area = area_class(child)
                item = AreaTreeItem(area, parent)
                parent.appendChild(item)
                loop_over(item, child)

        log.warning("starting: get startingpoints and select first")
        # get startingpoints and select first
        sp_tree = self.network.get_start_arc_tree()

        root = AreaTreeItem(None, None)
        loop_over(root, sp_tree)
        self.area_model.setNewTree(root.childs)

        log.warning("starting: initial, select first area")
        # initial, select first area
        first_area = root.child(0)
        self.area_model.setDataItemKey(first_area, "selected", True)

        self.hydrovak_model = QStandardItemModel()
        self.hydrovak_model.appendRow(QStandardItem(""))
        for hline in self.network.arc_tree.values():
            item = QStandardItem(hline.get("code"))
            self.hydrovak_model.appendRow(item)

        self.search_hydrovak.setModel(self.hydrovak_model)

        self.track_nodes = []
        self._kijkprofiel_popup = None

        self.init_width = 1.0
        self.init_depth = 0.8
        self.init_talud = 2
        self.init_reason = ""
        self.selected_hydrovak_db = None

        log.warning("starting: ready init LeggerWidget")
        return

    def onMapClick(self, identifyFeatures):
        """Verwerk een klik op de kaart: selecteer het aangeklikte hydrovak.

        Parameters
        ----------
        identifyFeatures : list of QgsMapToolIdentify.IdentifyResult
            Objecten onder de klik; alleen het eerste wordt gebruikt.
        """
        if len(identifyFeatures):
            hydro_id = identifyFeatures[0].mFeature.attribute("id")
            log.info("click on hydro_id: {}".format(hydro_id))
            self.select_hydrovak(hydro_id)

    def select_hydrovak(self, hydro_id):
        """Zoek een hydrovak op, selecteer het in de leggerboom en maak het zichtbaar.

        Staat het hydrovak in de getoonde boom, dan worden de bovenliggende
        takken opengeklapt, wordt het hydrovak geselecteerd en schuift de boom
        ernaartoe. Staat het er niet in, dan wordt eerst het gebied gekozen
        waarin het hydrovak ligt (dat bouwt de leggerboom opnieuw op) en wordt
        daarna opnieuw gezocht. Na een geslaagde selectie gaat het
        kaartgereedschap voor aanklikken uit als het aan stond.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.

        Notes
        -----
        Wordt het hydrovak, de startlijn of het gebied niet gevonden, dan
        gebeurt er niets en volgt er geen melding.
        """

        def find_child(node, line_nr):
            """Zoek in de gebiedenboom het item met de gegeven startlijn.

            Parameters
            ----------
            node : AreaTreeItem
                Item vanaf waar gezocht wordt.
            line_nr : int
                ``line_nr`` van de startlijn van het gebied.

            Returns
            -------
            AreaTreeItem or None
                Het gevonden item, of None.
            """
            if node.data_item and node.data_item.get("line_nr") == line_nr:
                # self.startpoint_tree_widget.setExpanded(index, True)
                return node
            for child in node.childs:
                found = find_child(child, line_nr)
                if found:
                    return found
            return None

        node = self.legger_model.rootItem.child(0)
        index = self.legger_model.find_younger(
            self.legger_model.createIndex(node.row(), 0, node), "hydro_id", hydro_id
        )
        if index:
            self.open_parents_recursive(index)
            node = index.internalPointer()
            self.legger_model.setDataItemKey(node, "selected", Qt.Checked)
            self.legger_tree_widget.scrollTo(index, QAbstractItemView.EnsureVisible)

            if self.click_tool_active:
                self.toggleMapTool()
        else:
            arc = self.network.get_arc_by_id(hydro_id)
            if not arc:
                return
            start_arc = self.network.get_start_arc_of_arc(arc)
            if not start_arc:
                return
            # find child in tree
            item = find_child(self.area_model.rootItem, start_arc["line_nr"])
            if not item:
                return
            index = self.area_model.createIndex(item.row(), 0, item)

            self.area_model.setDataItemKey(item, "selected", Qt.Checked)
            self.startpoint_tree_widget.scrollTo(index, QAbstractItemView.EnsureVisible)

            node = self.legger_model.rootItem.child(0)
            index = self.legger_model.find_younger(
                self.legger_model.createIndex(node.row(), 0, node), "hydro_id", hydro_id
            )
            if index:
                self.open_parents_recursive(index)
                node = index.internalPointer()
                self.legger_model.setDataItemKey(node, "selected", Qt.Checked)
                self.legger_tree_widget.scrollTo(index, QAbstractItemView.EnsureVisible)

                if self.click_tool_active:
                    self.toggleMapTool()

    def toggleMapTool(self):
        """Zet het kaartgereedschap voor het aanklikken van een hydrovak aan of uit.

        Bij het aanzetten wordt het actieve kaartgereedschap onthouden; bij
        het uitzetten wordt dat teruggezet.
        """
        if self.click_tool_active:
            self.iface.mapCanvas().unsetMapTool(self.clickTool)
            self.click_tool_active = False
            if self.last_map_tool:
                self.iface.mapCanvas().setMapTool(self.last_map_tool)
                self.last_map_tool = None
        else:
            self.last_map_tool = self.iface.mapCanvas().mapTool()
            self.iface.mapCanvas().setMapTool(self.clickTool)
            self.click_tool_active = True

    def open_parents_recursive(self, index):
        """Klap in de leggerboom het item en alle bovenliggende items open.

        Parameters
        ----------
        index : QModelIndex
            Index van het item in de leggerboom.
        """
        self.legger_tree_widget.setExpanded(index, True)
        parent = index.parent()
        if parent and parent.internalPointer():
            self.open_parents_recursive(parent)

    def open_parents_recursive_area(self, index):
        """Klap in de gebiedenboom het item en alle bovenliggende items open.

        Parameters
        ----------
        index : QModelIndex
            Index van het item in de gebiedenboom.
        """
        self.startpoint_tree_widget.setExpanded(index, True)
        parent = index.parent()
        if parent and parent.internalPointer():
            self.open_parents_recursive_area(parent)

    def search_hydrovak_combo(self):
        """Zoek het hydrovak met de code uit het zoekveld en selecteer het.

        Wordt er geen hydrovak met die code gevonden, dan gebeurt er niets.
        """
        code = self.search_hydrovak.currentText()
        arc = self.network.get_arc_by_hydro_id(code)
        log.info("search_hydrovak_combo: %s, %s", code, str(arc))
        if arc:
            self.select_hydrovak(arc["id"])

    def _close_kijkprofiel_popup(self):
        """Sluit het kijkprofielvenster als dat er is, ruim het op en laat de verwijzing los."""
        if self._kijkprofiel_popup:
            self._kijkprofiel_popup.close()
            release_window(self._kijkprofiel_popup)
            self._kijkprofiel_popup = None

    def open_kijkprofiel_dialog(self):
        """Open het venster om het kijkprofiel van het geselecteerde hydrovak vast te leggen.

        Een kijkprofielvenster dat nog open staat, wordt eerst gesloten.
        """
        self._close_kijkprofiel_popup()
        self._kijkprofiel_popup = KijkProfielPopup(self, self.iface, self)
        self._kijkprofiel_popup.show()

    def category_change(self, nr):
        """Bouw de leggerboom opnieuw op voor het gekozen categoriefilter.

        De boom bevat de hydrovakken tot en met de gekozen categorie. Na het
        opbouwen zet ``loop_tree`` met ``initial=True`` de opgeslagen
        profielkeuzes in de boom.

        Parameters
        ----------
        nr : int
            Index van de gekozen optie in de keuzelijst. Wordt niet gebruikt;
            de categorie wordt uit de tekst van de keuzelijst gelezen.
        """
        self.category_filter = int(self.category_combo.currentText())
        root = LeggerTreeItem(None, None)
        # set tree data
        self.network.get_tree_data(root, self.category_filter)
        self.legger_model.setNewTree(root.childs)
        self.legger_model.set_column_sizes_on_view(self.legger_tree_widget)
        if len(root.childs) > 0:
            self.loop_tree(root.childs[0], initial=True)

    def show_edit_manual_input_window(self):
        """Open het venster voor handmatige invoer met de gekozen variant van het hydrovak.

        Staat het venster al open, dan wordt het naar voren gehaald. Bij
        opslaan in het venster wordt ``update_available_profiles``
        aangeroepen voor het geselecteerde hydrovak.
        """
        if self._new_window:
            self._new_window.show()
            self._new_window.raise_()
            return

        # get selected variant of hydrovak
        variant_id = self.legger_model.selected.hydrovak.get("selected_variant_id")

        self._new_window = NewWindow(
            self.legger_model.selected.hydrovak.get("hydro_id"),
            self.path_legger_db,
            callback_on_save=lambda calc_out: self.update_available_profiles(self.legger_model.selected, calc_out),
            variant_id=variant_id,
        )

        def on_close():
            """Laat de verwijzing naar het invoervenster los als het sluit."""
            self._new_window.closeSignal.disconnect(on_close)
            release_window(self._new_window)
            self._new_window = None

        # connect to destroy event to set reference to null
        self._new_window.closeSignal.connect(on_close)

        self._new_window.show()

    def show_manual_input_window(self):
        """Open het venster voor handmatige invoer van een nieuw profiel.

        Staat het venster al open, dan wordt het naar voren gehaald. Bij
        opslaan in het venster wordt ``update_available_profiles``
        aangeroepen voor het geselecteerde hydrovak.
        """
        if self._new_window:
            self._new_window.show()
            self._new_window.raise_()
            return

        self._new_window = NewWindow(
            self.legger_model.selected.hydrovak.get("hydro_id"),
            self.path_legger_db,
            callback_on_save=lambda calc_out: self.update_available_profiles(self.legger_model.selected, calc_out),
        )

        def on_close():
            """Laat de verwijzing naar het invoervenster los als het sluit."""
            self._new_window.closeSignal.disconnect(on_close)
            release_window(self._new_window)
            self._new_window = None

        # connect to destroy event to set reference to null
        self._new_window.closeSignal.connect(on_close)

        self._new_window.show()

    def set_next_endpoint(self):
        """Kies als eindpunt het eind van een traject waar nog een profielkeuze ontbreekt.

        Hoort bij de knop "Volgend eindpunt". Vanaf het startpunt (``sp``)
        wordt een traject gezocht met hydrovakken zonder gekozen variant. De
        boom wordt tot het gevonden eindpunt opengeklapt en het eindpunt
        (``ep``) wordt gezet. Zonder startpunt, of als er geen traject met een
        ontbrekende keuze is, volgt een melding.
        """
        sp = self.legger_model.sp
        if sp is None:
            messagebar_message(
                "Fout",
                "Selecteer eerst een startpunt (kolom sp)",
                level=1,  # Warning
                duration=15,
            )
            return

        missing_values, endpoint = self.legger_model.find_endpoint_traject_without_legger_profile(sp)
        if not missing_values or endpoint is None:
            messagebar_message(
                "Eindpunt selectie",
                "Geen traject gevonden met ontbrekende legger",
                duration=15,
            )
        else:
            self.legger_model.open_till_endpoint(endpoint, close_other=True)
            self.legger_model.setDataItemKey(endpoint, "ep", True)

    def closeEvent(self, event):
        """Sluit het venster af.

        Slaat de opmerking op, sluit het venster voor het kijkprofiel, het
        venster voor handmatige invoer en de losse deelvensters, haalt de
        kaartlagen van het venster uit het project, koppelt de signalen los,
        zet het kaartgereedschap uit en geeft ``closingWidget`` af.

        Parameters
        ----------
        event : QCloseEvent
            De sluitgebeurtenis; wordt geaccepteerd.

        Notes
        -----
        De signalen van de knoppen voor ongedaan maken, opnieuw uitvoeren,
        wissen en het los- en vastzetten van de deelvensters worden niet
        losgekoppeld.
        """
        self.save_remarks()
        self._close_kijkprofiel_popup()

        if self._new_window:
            self._new_window.close()

        if self.vl_tree_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_tree_layer)
        if self.line_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.line_layer)
        if self.vl_endpoint_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_endpoint_layer)
        if self.vl_track_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_track_layer)
        if self.vl_hover_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_hover_layer)
        if self.vl_selected_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_selected_layer)
        if self.vl_startpoint_hover_layer in QgsProject.instance().mapLayers().values():
            QgsProject.instance().removeMapLayer(self.vl_startpoint_hover_layer)

        self.category_combo.currentIndexChanged.disconnect(self.category_change)
        self.show_manual_input_button.clicked.disconnect(self.show_manual_input_window)
        self.show_edit_manual_input_button.clicked.disconnect(self.show_edit_manual_input_window)
        self.next_endpoint_button.clicked.disconnect(self.set_next_endpoint)
        self.variant_model.dataChanged.disconnect(self.data_changed_variant)
        self.legger_model.dataChanged.disconnect(self.data_changed_legger_tree)
        self.area_model.dataChanged.disconnect(self.data_changed_area_model)
        self.begroeiings_combo.currentIndexChanged.disconnect(self.onSelectBegroeiingsVariant)
        self.kijk_variant_knop.clicked.disconnect(self.open_kijkprofiel_dialog)
        self.search_hydrovak.currentIndexChanged.disconnect(self.search_hydrovak_combo)
        self.map_search_button.clicked.disconnect(self.toggleMapTool)

        self.legger_model.setTreeWidget(None)

        if self.graphDockWidget:
            self.graphDockWidget.close()
        if self.variantDockWidget:
            self.variantDockWidget.close()

        if self.click_tool_active:
            self.toggleMapTool()

        self.closingWidget.emit()
        event.accept()
