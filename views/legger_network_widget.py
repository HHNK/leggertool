import datetime
import logging
from collections import OrderedDict
from qgis.PyQt.QtCore import (
    QMetaObject,
    QSize,
    Qt,
    pyqtSignal,
    QVariant,
    QSortFilterProxyModel,
)
from qgis.PyQt.QtWidgets import (
    QApplication,
    QAbstractItemView,
    QComboBox,
    QCompleter,
    QDockWidget,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qgis._core import QgsFields
from qgis._gui import QgsMapToolIdentifyFeature, QgsMapToolIdentify
from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsField, QgsPointXY

from PyQt5.QtGui import QStandardItemModel, QStandardItem
from PyQt5.QtWidgets import QSplitter
from legger.qt_models.area_tree import AreaTreeItem, AreaTreeModel, area_class
from legger.qt_models.legger_tree import LeggerTreeItem, LeggerTreeModel
from legger.qt_models.profile import ProfileModel
from legger.sql_models.legger import (
    BegroeiingsVariant,
    HydroObject,
    Varianten,
)
from legger.sql_models.legger_database import LeggerDatabase, load_spatialite
from legger.utils.formats import try_round
from legger.utils.legger_map_manager import LeggerMapManager
from legger.utils.network import Network
from legger.utils.network_utils import LeggerMapVisualisation
from legger.utils.selected_profile import set_selected_variant
from legger.utils.undo_stack import UndoStack
from legger.utils.user_message import messagebar_message
from legger.views.input_widget import DEFAULT_REMARK, NewWindow
from legger.views.kijk_legger_popup import KijkProfielPopup
from sqlalchemy import and_, or_

from .flow_layout import FlowLayout
from .network_graph_widgets import LeggerPlotWidget, LeggerSideViewPlotWidget
from .network_table_widgets import (
    LeggerTreeWidget,
    StartpointTreeWidget,
    VariantenTable,
)

log = logging.getLogger("legger." + __name__)

precision = 0.000001

try:
    _encoding = QApplication.UnicodeUTF8

    def _translate(context, text, disambig):
        return QApplication.translate(context, text, disambig, _encoding)
except AttributeError:

    def _translate(context, text, disambig):
        return QApplication.translate(context, text, disambig)


# minimale breedte van de boom met hydrovakken en de splitter eromheen, met en zonder de
# grafieken ernaast
TREE_MIN_WIDTH_TOGETHER = 850
SPLITTER_MIN_WIDTH_TOGETHER = 1100
MIN_WIDTH_APART = 300
# ruimte tussen de knoppen van de knoppenbalk, gelijk aan die van de vroegere QHBoxLayout
BUTTON_BAR_SPACING = 6

SHOW_ALL = "alle"
PRE_SELECTED = "opgegeven"
STANDARD = "standaard"

STRATEGY_THIS = "dit hydrovak"
STRATEGY_DONWSTREAM_ALL = "benedenstr. altijd"
STRATEGY_DONWSTREAM_LESS = "benedenstr. of meer"


class ExtendedCombo(QComboBox):
    def __init__(self, parent=None):
        super(ExtendedCombo, self).__init__(parent)

        self.setFocusPolicy(Qt.StrongFocus)
        self.setEditable(True)
        self.completer = QCompleter(self)

        # always show all completions
        self.completer.setCompletionMode(QCompleter.UnfilteredPopupCompletion)
        self.pFilterModel = QSortFilterProxyModel(self)
        self.pFilterModel.setFilterCaseSensitivity(Qt.CaseInsensitive)

        self.completer.setPopup(self.view())

        self.setCompleter(self.completer)

        self.lineEdit().textEdited.connect(self.pFilterModel.setFilterFixedString)
        self.completer.activated.connect(self.setTextIfCompleterIsClicked)

    def setModel(self, model):
        super(ExtendedCombo, self).setModel(model)
        self.pFilterModel.setSourceModel(model)
        self.completer.setModel(self.pFilterModel)

    def setModelColumn(self, column):
        self.completer.setCompletionColumn(column)
        self.pFilterModel.setFilterKeyColumn(column)
        super(ExtendedCombo, self).setModelColumn(column)

    def view(self):
        return self.completer.popup()

    def index(self):
        return self.currentIndex()

    def setTextIfCompleterIsClicked(self, text):
        if text:
            index = self.findText(text)
            self.setCurrentIndex(index)


class clickTool(QgsMapToolIdentifyFeature):
    # from https://gis.stackexchange.com/a/371172

    def __init__(self, iface, layer, onClick):
        self.iface = iface
        self.canvas = self.iface.mapCanvas()
        self.layer = layer
        QgsMapToolIdentifyFeature.__init__(self, self.canvas, layer)
        self.onClick = onClick

    def canvasPressEvent(self, event):
        found_features = self.identify(
            event.x(), event.y(), [self.layer], QgsMapToolIdentify.TopDownAll
        )
        if found_features and len(found_features) > 0:
            self.onClick(found_features)


def interpolated_color(value, color_map, alpha=255):
    if value is None:
        return [0, 0, 0, alpha]
    for i, cm in enumerate(color_map):
        if value <= cm[0]:
            if i == 0:
                return list(cm[1]) + [alpha]
            else:
                prev = color_map[i - 1]
                fraction = (value - prev[0]) / (cm[0] - prev[0])
                return [
                    p * (1 - fraction) + n * fraction for p, n in zip(prev[1], cm[1])
                ] + [alpha]
    return list(color_map[-1][1]) + [alpha]


class LeggerWidget(QDockWidget):
    """Main Legger Network widget with:
    - tree tables;
    - crosssection;
    - sideview; and
    - legger profile selection
    """

    closingWidget = pyqtSignal()

    def __init__(self, parent=None, iface=None, path_legger_db=None):
        """Constructor."""
        super(LeggerWidget, self).__init__(parent)

        log.warning("starting: init LeggerWidget")
        # store arguments
        self.iface = iface
        self.path_legger_db = path_legger_db
        self.subwindows_docked = False

        self._new_window = None

        # init parameters
        self.measured_model = ProfileModel()
        self.variant_model = ProfileModel()
        self.legger_model = LeggerTreeModel()
        self.area_model = AreaTreeModel()

        if not path_legger_db:
            messagebar_message(
                "Database selectie", "Selecteer eerst een legger database", level=1
            )
            raise Exception("Selecteer eerst een legger database")

        # create session (before setup_ui)
        db = LeggerDatabase(path_legger_db)
        log.warning("starting: get session")
        self.session = db.get_session()
        # todo: request something to test connection and through error message otherwise
        hydro_object_count = self.session.query(HydroObject).count()

        if hydro_object_count == 0:
            messagebar_message(
                "Database selectie", "Database bevat geen hydrovakken", level=1
            )
            raise Exception("Database bevat geen hydrovakken")

        # initial values
        self.selected_hydrovak = None
        # undo/redo of profile selections
        self.change_cache = []
        self.undo_stack = UndoStack()
        # line_nr of start arc of the area shown in the legger tree
        self.current_area_line_nr = None
        self.active_begroeiings_variant = SHOW_ALL
        self.active_begroeiings_variant_strategy = None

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

        self.begroeiings_strategy_combo.insertItems(
            0, self.begroeiings_variant_strategies.keys()
        )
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

        self.child_selection_strategy_combo.insertItems(
            0, self.child_selection_strategies.keys()
        )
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
        self.vl_startpoint_hover_layer = self.layer_manager.get_hover_startpoint_layer(
            add_to_map=True
        )

        log.warning("starting: map_visualisation")
        self.map_visualisation = LeggerMapVisualisation(
            self.iface, self.line_layer.crs()
        )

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
        self.network = Network(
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
        self.show_edit_manual_input_button.clicked.connect(
            self.show_edit_manual_input_window
        )
        self.next_endpoint_button.clicked.connect(self.set_next_endpoint)
        self.begroeiings_combo.currentIndexChanged.connect(
            self.onSelectBegroeiingsVariant
        )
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
        if len(identifyFeatures):
            hydro_id = identifyFeatures[0].mFeature.attribute("id")
            log.info("click on hydro_id: {}".format(hydro_id))
            self.select_hydrovak(hydro_id)

    def select_hydrovak(self, hydro_id):
        def find_child(node, line_nr):
            if node.data_item and node.data_item.get("line_nr") == line_nr:
                index = self.area_model.createIndex(node.row(), 0, node)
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
        self.legger_tree_widget.setExpanded(index, True)
        parent = index.parent()
        if parent and parent.internalPointer():
            self.open_parents_recursive(parent)

    def open_parents_recursive_area(self, index):
        self.startpoint_tree_widget.setExpanded(index, True)
        parent = index.parent()
        if parent and parent.internalPointer():
            self.open_parents_recursive_area(parent)

    def search_hydrovak_combo(self):
        code = self.search_hydrovak.currentText()
        arc = self.network.get_arc_by_hydro_id(code)
        log.info("search_hydrovak_combo: %s, %s", code, str(arc))
        if arc:
            self.select_hydrovak(arc["id"])

    def open_kijkprofiel_dialog(self):
        self._kijkprofiel_popup = KijkProfielPopup(self, self.iface, self)
        self._kijkprofiel_popup.show()

    def category_change(self, nr):
        """
        filters the tree and re-initialize legger tree
        nr: nr of selected option (hydrovak category) of combobox
        return: -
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
        if self._new_window:
            self._new_window.show()
            self._new_window.raise_()
            return

        # get selected variant of hydrovak
        variant_id = self.legger_model.selected.hydrovak.get("selected_variant_id")

        self._new_window = NewWindow(
            self.legger_model.selected.hydrovak.get("hydro_id"),
            self.path_legger_db,
            callback_on_save=lambda calc_out: self.update_available_profiles(
                self.legger_model.selected, calc_out
            ),
            variant_id=variant_id,
        )

        def on_close():
            self._new_window.closeSignal.disconnect(on_close)
            self._new_window = None

        # connect to destroy event to set reference to null
        self._new_window.closeSignal.connect(on_close)

        self._new_window.show()

    def show_manual_input_window(self):
        if self._new_window:
            self._new_window.show()
            self._new_window.raise_()
            return

        self._new_window = NewWindow(
            self.legger_model.selected.hydrovak.get("hydro_id"),
            self.path_legger_db,
            callback_on_save=lambda calc_out: self.update_available_profiles(
                self.legger_model.selected, calc_out
            ),
        )

        def on_close():
            self._new_window.closeSignal.disconnect(on_close)
            self._new_window = None

        # connect to destroy event to set reference to null
        self._new_window.closeSignal.connect(on_close)

        self._new_window.show()

    def set_next_endpoint(self):
        """
        select the next endpoint in a traject with no selected variant
        called by the next_endpoint_button

        returns: -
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

        missing_values, endpoint = (
            self.legger_model.find_endpoint_traject_without_legger_profile(sp)
        )
        if not missing_values or endpoint is None:
            messagebar_message(
                "Eindpunt selectie",
                "Geen traject gevonden met ontbrekende legger",
                duration=15,
            )
        else:
            self.legger_model.open_till_endpoint(endpoint, close_other=True)
            self.legger_model.setDataItemKey(endpoint, "ep", True)

    def _find_tree_node(self, hydro_id):
        """Zoek het hydrovak in de huidige leggerboom.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.

        Returns
        -------
        LeggerTreeItem or None
            Het item in de boom, of None als het hydrovak niet in de huidige
            boom staat.
        """
        if self.legger_model.rootItem.childCount() == 0:
            return None

        root_node = self.legger_model.rootItem.child(0)
        if root_node.hydrovak.get("hydro_id") == hydro_id:
            return root_node

        index = self.legger_model.find_younger(
            self.legger_model.createIndex(root_node.row(), 0, root_node),
            "hydro_id",
            hydro_id,
        )
        if index is None:
            return None
        return self.legger_model.data(index, role=Qt.UserRole)

    def _update_tree_node(self, node, variant, depth=None):
        """Vul of leeg de kolommen van de gekozen variant in de leggerboom.

        Parameters
        ----------
        node : LeggerTreeItem
            Item van het hydrovak in de boom.
        variant : Varianten or None
            Gekozen variant, of None om de kolommen te legen.
        depth : float, optional
            Te tonen diepte. Standaard de diepte van de variant.
        """
        if variant is None:
            values = {
                "selected_width": None,
                "selected_variant_id": None,
                "selected_begroeiingsvariant_id": None,
                "verhang": None,
                "verhang_inlaat": None,
                "score": None,
                "over_depth": None,
                "over_width": None,
            }
            depth = None
        else:
            if depth is None:
                depth = variant.diepte
            width = variant.waterbreedte

            over_depth = (
                node.hydrovak.get("depth") - depth
                if node.hydrovak.get("depth") is not None
                else None
            )
            over_width = (
                node.hydrovak.get("width") - width
                if node.hydrovak.get("width") is not None
                else None
            )

            figuren = variant.figuren
            score = "{0:.2f}".format(figuren[0].t_fit) if len(figuren) > 0 else None

            values = {
                "selected_width": width,
                "selected_variant_id": variant.id,
                "selected_begroeiingsvariant_id": variant.begroeiingsvariant_id,
                "verhang": try_round(variant.verhang, 1, "-"),
                "verhang_inlaat": try_round(variant.verhang_inlaat, 1, "-"),
                "score": score,
                "over_depth": "{}".format(try_round(over_depth, 2, "-")),
                "over_width": "{}".format(try_round(over_width, 2, "-")),
            }

        for key, value in values.items():
            self.legger_model.setDataItemKey(node, key, value)
        # selected depth as last, because this triggers redraw of colors of full line
        self.legger_model.setDataItemKey(node, "selected_depth", depth)

    def _refresh_tree_node(self, hydro_id, variant_id):
        """Werk de leggerboom bij naar de gekozen variant van een hydrovak.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.
        variant_id : str or None
            Id van de gekozen variant, of None als de keuze is gewist.

        Returns
        -------
        bool
            True als het hydrovak in de huidige boom staat en is bijgewerkt.
        """
        node = self._find_tree_node(hydro_id)
        if node is None:
            return False

        variant = None
        if variant_id is not None:
            variant = (
                self.session.query(Varianten).filter(Varianten.id == variant_id).first()
            )
        self._update_tree_node(node, variant)
        return True

    def _undo_context(self):
        """Geef de boom waarin een wijziging wordt gedaan.

        Returns
        -------
        dict
            Startpunt van het gebied (``area_line_nr``) en het categoriefilter
            (``category``) van de huidige leggerboom.
        """
        return {
            "area_line_nr": self.current_area_line_nr,
            "category": self.category_filter,
        }

    def loop_tree(
        self,
        node,
        depth=None,
        initial=False,
        hover=False,
        begroeiingsvariant=None,
        variant_id=None,
        child_strategy="selected_branch_till_value",
        begroeiings_strategy="pre_selected",
        traject_nodes=None,
    ):
        """
        recursive loop over younger items where depth can be applied according to
        available profiles

        initial (bool): initiele loop om aantal berekende velden te bepalen
        child_strategy (str):
                options:
                   - 'selected_branch_till_value',
                   - 'selected_branch_till_end',
                   - 'selected_hydrovak',
                   - 'upstream_till_value',
                   - 'upstream_till_end'
        begroeiings_strategy (str):
                options:
                    - 'only_this_hydrovak'
                    - 'all_upstream'
                    - 'minimum' --> not implemented yet
                    - 'maximum' --> not implemented yet
        :return:
        """
        profile_variant_count = None

        output_hydrovakken = [node]
        if initial:
            variant_id = node.hydrovak.get("selected_variant_id")
            depth = node.hydrovak.get("selected_depth")
        elif (
            variant_id is None
            and child_strategy in ["selected_branch_till_value", "upstream_till_value"]
            and node.hydrovak.get("selected_variant_id")
        ):
            # stop here, already value there
            return

        did_select_depth = False
        if initial and variant_id is None:
            pass
        elif node.hydrovak["variant_min_depth"] is None or node.hydrovak.get(
            "soort_vak"
        ) in [3, 4]:
            # no variants available, so skip this one and continue downstream
            # pseudovak or structure, continue downstream
            pass
        else:
            # get selected variant. if variant_id is None, try based on depth and begroeiingsvariant
            if variant_id is not None:
                profile_variant = self.session.query(Varianten).filter(
                    Varianten.id == variant_id
                )
                if (
                    begroeiingsvariant is None
                    or begroeiingsvariant == "all"
                    and profile_variant.count()
                ):
                    begroeiingsvariant = profile_variant[0].begroeiingsvariant_id
            else:
                # use given begroeiingsvariant if stategy is all_upstream otherwise use begroeiingsgraad
                # set on hydrovak or the default begroeiingsgraad
                # (correct begroeiingsvariant of first hydrovak is selected by setting variant_id)
                #  "type(begroeiingsvariant) != str" is to filter out setting 'all'
                if (
                    begroeiings_strategy == "all_upstream"
                    and begroeiingsvariant is not None
                    and type(begroeiingsvariant) != str
                ):
                    if type(begroeiingsvariant) == int:
                        begroeiingsvariant_int = begroeiingsvariant
                    else:
                        begroeiingsvariant_int = begroeiingsvariant.id

                    profile_variant = self.session.query(Varianten).filter(
                        Varianten.hydro_id == node.hydrovak.get("hydro_id"),
                        Varianten.begroeiingsvariant_id.like(begroeiingsvariant_int),
                        Varianten.diepte < depth + precision,
                        Varianten.diepte > depth - precision,
                    )
                else:
                    profile_variant = self.session.query(Varianten).filter(
                        Varianten.hydro_id == node.hydrovak.get("hydro_id"),
                        or_(
                            Varianten.hydro.has(
                                HydroObject.begroeiingsvariant_id
                                == Varianten.begroeiingsvariant_id
                            ),
                            and_(
                                Varianten.hydro.has(
                                    HydroObject.begroeiingsvariant_id == None
                                ),
                                Varianten.begroeiingsvariant.has(is_default=True),
                            ),
                        ),
                        Varianten.diepte < depth + precision,
                        Varianten.diepte > depth - precision,
                    )

            profile_variants = profile_variant.all()
            profile_variant_count = len(profile_variants) if profile_variants else 0

            if profile_variant_count > 0:
                if hover:
                    # self.legger_model.setDataItemKey(node, 'sel d', depth)
                    self.legger_model.setDataItemKey(node, "selected_depth_tmp", depth)
                    did_select_depth = True
                else:
                    profilev = profile_variants[0]
                    self._update_tree_node(node, profilev, depth=depth)

                    if not initial:
                        hydro_id = node.hydrovak.get("hydro_id")
                        selected_on = datetime.datetime.now()
                        old = set_selected_variant(
                            self.session, hydro_id, profilev.id, selected_on
                        )
                        self.change_cache.append(
                            {
                                "hydro_id": hydro_id,
                                "old": old,
                                "new": {
                                    "variant_id": profilev.id,
                                    "selected_on": selected_on,
                                },
                            }
                        )
            elif not initial:
                # no variant which fits criteria. stop iteration here
                return

        if begroeiings_strategy == "only_this_hydrovak":
            begroeiingsvariant = None
        elif begroeiings_strategy == "all_upstream":
            # keep variant as it is
            pass
        # elif begroeiings_strategy == 'minimum':
        #     pass
        # elif begroeiings_strategy == 'maximum':
        #     pass

        if child_strategy == "selected_hydrovak":
            loop_childs = []
        elif child_strategy in ["upstream_till_value", "upstream_till_end"] or initial:
            loop_childs = node.younger()
        else:  # 'selected_branch_till_value', 'selected_branch_till_end'
            if traject_nodes is None or len(traject_nodes) == 0:
                loop_childs = []
            else:
                child = traject_nodes.pop(0)
                loop_childs = [child]

        for young in loop_childs:
            hydrovakken = self.loop_tree(
                young,
                depth=depth,
                initial=initial,
                hover=hover,
                begroeiingsvariant=begroeiingsvariant,
                child_strategy=child_strategy,
                begroeiings_strategy=begroeiings_strategy,
                traject_nodes=traject_nodes,
            )
            if hydrovakken is not None:
                output_hydrovakken += hydrovakken

        return output_hydrovakken

    def data_changed_legger_tree(self, index, to_index):
        """
        changes during selection and hover of hydrovak / legger tree
        index (QIndex): index of changed field
        """

        # activate draw
        node = self.legger_model.data(index, role=Qt.UserRole)

        if self.legger_model.columns[index.column()].get("field") == "hover":
            ids = [feat.id() for feat in self.vl_hover_layer.getFeatures()]
            self.vl_hover_layer.dataProvider().deleteFeatures(ids)

            if node.hydrovak.get("hover"):
                features = []

                feat = QgsFeature()
                feat.setGeometry(node.hydrovak.get("feature").geometry())

                try:
                    feat.setAttributes([node.hydrovak.get("feature")["id"]])

                    features.append(feat)
                    self.vl_hover_layer.dataProvider().addFeatures(features)
                except KeyError:
                    pass

            self.vl_hover_layer.commitChanges()
            self.vl_hover_layer.updateExtents()
            self.vl_hover_layer.triggerRepaint()

        elif self.legger_model.columns[index.column()].get("field") == "selected":
            if self.legger_model.data(index, role=Qt.CheckStateRole) == Qt.Unchecked:
                self.save_remarks()
                # no hydrovak selected anymore: prevent that a later save_remarks
                # (on close) overwrites the remark with the emptied text field
                # compare on id: after a category change the selected item can be
                # an item of the previous tree
                if self.selected_hydrovak is not None and node.hydrovak.get(
                    "hydro_id"
                ) == self.selected_hydrovak.hydrovak.get("hydro_id"):
                    self.selected_hydrovak = None
                    self.selected_hydrovak_db = None

                if self._new_window is not None:
                    self._new_window.close()
                self.selected_variant_remark.setPlainText("")
                self.selected_variant_remark.setDisabled(True)
                self.kijk_variant_knop.setDisabled(True)

                ids = [feat.id() for feat in self.vl_selected_layer.getFeatures()]
                self.vl_selected_layer.dataProvider().deleteFeatures(ids)

            if node.hydrovak.get("selected"):
                if node.hydrovak.get("tak"):
                    self.legger_model.setDataItemKey(
                        node.younger()[1], "selected", Qt.Checked
                    )
                else:
                    features = []

                    feat = QgsFeature()
                    feat.setGeometry(node.hydrovak.get("feature").geometry())

                    feat.setAttributes([node.hydrovak.get("feature")["id"]])

                    features.append(feat)
                    self.vl_selected_layer.dataProvider().addFeatures(features)

            self.vl_selected_layer.commitChanges()
            self.vl_selected_layer.updateExtents()
            self.vl_selected_layer.triggerRepaint()

            if node.hydrovak.get("tak"):
                pass
            elif node.hydrovak.get("selected"):
                self.on_select_edit_hydrovak(
                    self.legger_model.data(index, role=Qt.UserRole)
                )
                self.show_manual_input_button.setDisabled(False)
                if node.hydrovak.get("selected_variant_id"):
                    self.show_edit_manual_input_button.setDisabled(False)

            elif (
                self.legger_model.selected is None
                or self.legger_model.data(index, role=Qt.UserRole)
                == self.legger_model.selected
            ):
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.show_manual_input_button.setDisabled(True)
                self.show_edit_manual_input_button.setDisabled(True)
                self.clear_variant_button.setDisabled(True)

        elif self.legger_model.columns[index.column()].get("field") in ["ep", "sp"]:
            # clear current track
            if self.legger_model.sp is None or self.legger_model.ep is None:
                self.track_nodes = []

                ids = [feat.id() for feat in self.vl_track_layer.getFeatures()]
                self.vl_track_layer.dataProvider().deleteFeatures(ids)
                self.vl_track_layer.commitChanges()
                self.vl_track_layer.triggerRepaint()
            elif node.hydrovak.get("tak"):
                if self.legger_model.columns[index.column()].get("field") == "ep":
                    self.legger_model.setDataItemKey(
                        node.younger()[1], "ep", Qt.Checked
                    )
                if self.legger_model.columns[index.column()].get("field") == "sp":
                    self.legger_model.setDataItemKey(
                        node.younger()[1], "sp", Qt.Checked
                    )
            elif self.legger_model.sp and self.legger_model.ep:
                features = []
                nodes = []

                fields = QgsFields()
                fields.append(QgsField("id", QVariant.Int))

                def loop_rec(node):
                    if node.hydrovak.get("tak"):
                        node = node.older()
                    else:
                        feat = QgsFeature(fields)
                        feat.setGeometry(node.hydrovak.get("feature").geometry())

                        feat.setAttributes([node.hydrovak.get("feature")["id"]])

                        features.append(feat)
                        nodes.append(node)

                    if node != self.legger_model.sp:
                        loop_rec(node.older())

                loop_rec(self.legger_model.ep)

                self.track_nodes = nodes
                self.vl_track_layer.dataProvider().addFeatures(features)
                self.vl_track_layer.commitChanges()
                self.vl_track_layer.updateExtents()
                self.vl_track_layer.triggerRepaint()

            if self.legger_model.sp is not None:
                self.next_endpoint_button.setDisabled(False)
            else:
                self.next_endpoint_button.setDisabled(True)

    def data_changed_area_model(self, index, to_index):
        """
        changes during selection and hover of area (start point) table

        index (QIndex): index of changed field
        """

        if self.area_model.columns[index.column()].get("field") == "selected":
            # clear display elements

            if self.area_model.data(index, role=Qt.CheckStateRole) == Qt.Checked:
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.legger_model.set_column_value("hover", False)
                self.legger_model.set_column_value("selected", False)
                self.legger_model.set_column_value("ep", False)
                self.legger_model.set_column_value("sp", False)

                if self._new_window is not None:
                    self._new_window.close()

                area_item = self.area_model.data(index, role=Qt.UserRole)

                self.current_area_line_nr = area_item.area.get("line_nr")
                self.network.set_tree_start_arc(self.current_area_line_nr)

                self.legger_model.clear()

                root = LeggerTreeItem(None, None)
                self.network.get_tree_data(root, self.category_filter)
                self.legger_model.setNewTree(root.childs)
                self.legger_model.set_column_sizes_on_view(self.legger_tree_widget)
                if len(root.childs) > 0:
                    self.loop_tree(root.childs[0], initial=True)

                canvas = self.iface.mapCanvas()
                extent = self.vl_tree_layer.extent()
                if extent:
                    extent.scale(1.2)
                    canvas.setExtent(extent)
        elif self.area_model.columns[index.column()].get("field") == "hover":
            ids = [feat.id() for feat in self.vl_startpoint_hover_layer.getFeatures()]
            self.vl_startpoint_hover_layer.dataProvider().deleteFeatures(ids)

            value = self.area_model.data(index, role=Qt.DisplayRole)

            if self.area_model.data(index, role=Qt.CheckStateRole) == Qt.Checked:
                features = []

                node = self.area_model.data(index, role=Qt.UserRole)
                feat = QgsFeature()

                feat.setGeometry(
                    QgsGeometry.fromPointXY(QgsPointXY(*node.area.get("point")))
                )
                feat.setAttributes([node.area.get("vertex_id")])
                features.append(feat)

                self.vl_startpoint_hover_layer.dataProvider().addFeatures(features)

            self.vl_startpoint_hover_layer.commitChanges()
            self.vl_startpoint_hover_layer.updateExtents()
            self.vl_startpoint_hover_layer.triggerRepaint()

    def data_changed_variant(self, index):
        """
        changes during selection and hover of variant table

        index (QIndex): index of changed field
        """
        item = self.variant_model.rows[index.row()]
        if self.variant_model.columns[index.column()].name == "active":
            if item.active.value:
                self.show_edit_manual_input_button.setDisabled(False)
                self.clear_variant_button.setDisabled(False)

                # only one selected at the time
                item.color.value = list(item.color.value)[:3] + [255]
                for row in self.variant_model.rows:
                    if row.active.value and row != item:
                        row.active.value = False

                depth = item.depth.value
                selected_variant_id = item.name.value
                traject = []

                child_strategy = self.get_child_selection_strategy()

                if self.legger_model.ep:
                    traject = self.legger_model.ep.up(self.legger_model.selected)
                    traject.reverse()
                    if len(traject) > 0:
                        traject.pop(0)
                else:
                    if child_strategy in [
                        "selected_branch_till_value",
                        "selected_branch_till_end",
                    ]:
                        messagebar_message(
                            "Traject nodig",
                            "Selecteer eerst een traject (sp en ep) voordat diepte kan worden doorgetrokken.",
                            1,
                            15,
                        )
                        child_strategy = "selected_hydrovak"

                self.change_cache = []
                try:
                    self.loop_tree(
                        self.legger_model.selected,
                        depth=depth,
                        initial=False,
                        variant_id=selected_variant_id,
                        begroeiingsvariant=self.get_begroeiings_variant(),
                        child_strategy=child_strategy,
                        begroeiings_strategy=self.get_begroeiings_strategy(),
                        traject_nodes=traject,
                    )
                    self.session.commit()
                except Exception as e:
                    log.exception(e)
                    self.session.rollback()
                    # set tree back to the values in the database
                    for change in reversed(self.change_cache):
                        self._refresh_tree_node(
                            change["hydro_id"], change["old"]["variant_id"]
                        )
                    messagebar_message(
                        "Profielkeuze",
                        "Opslaan van de profielkeuze is mislukt, de keuze is "
                        "teruggedraaid. Zie het log voor details.",
                        2,
                        15,
                    )
                else:
                    # add changes to undo stack
                    self.undo_stack.push(self.change_cache, self._undo_context())
                finally:
                    self.change_cache = []
                # todo: update here the cumulative slope calculation

                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(
                    self.sideview_widget._get_data()
                )
                self.update_undo_buttons()
            else:
                # self.show_edit_manual_input_button.setDisabled(True)
                item.color.value = list(item.color.value)[:3] + [20]
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(
                    self.sideview_widget._get_data()
                )

        elif self.variant_model.columns[index.column()].name == "hover":
            if item.hover.value:
                # only one selected at the time
                item.color.value = list(item.color.value)[:3] + [255]
                for row in self.variant_model.rows:
                    if row.hover.value and row != item:
                        row.hover.value = False

                depth = item.depth.value
                selected_variant_id = item.name.value
                traject = []
                self.legger_model.set_column_value("selected_depth_tmp", None)

                if self.legger_model.ep:
                    traject = self.legger_model.ep.up(self.legger_model.selected)
                    traject.reverse()
                    if len(traject) > 0:
                        traject.pop(0)

                else:
                    messagebar_message(
                        "Traject nodig",
                        "Selecteer eerst een traject (sp en ep) voordat diepte kan worden doorgetrokken.",
                        1,
                        15,
                    )
                    return

                hydrovakken = self.loop_tree(
                    self.legger_model.selected,
                    depth=depth,
                    initial=False,
                    hover=True,
                    variant_id=selected_variant_id,
                    begroeiingsvariant=self.get_begroeiings_variant(),
                    child_strategy=self.get_child_selection_strategy(),
                    begroeiings_strategy=self.get_begroeiings_strategy(),
                    traject_nodes=traject,
                )

                # set map visualisation of selected hydrovakken
                self.network._virtual_tree_layer.setSubsetString(
                    "\"hydro_id\" in ('{ids}')".format(
                        ids="','".join(
                            [
                                str(hydrovak.hydrovak["hydro_id"])
                                for hydrovak in hydrovakken
                            ]
                        )
                    )
                )
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(
                    self.sideview_widget._get_data()
                )
            else:
                self.legger_model.set_column_value("selected_depth_tmp", None)
                # reset map visualisation
                self.network._virtual_tree_layer.setSubsetString("")
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(
                    self.sideview_widget._get_data()
                )

    def on_select_edit_hydrovak(self, item):
        """
        set elements after selection of a hydrovak for profile selection

        item (LeggerTreeItem): selected hydrovak LeggerTreeItem
        return: -
        """

        hydro_object = (
            self.session.query(HydroObject)
            .filter_by(id=item.hydrovak.get("hydro_id"))
            .first()
        )
        if hydro_object is None:
            self.selected_variant_remark.setPlainText("")
            self.selected_variant_remark.setDisabled(True)
            self.kijk_variant_knop.setDisabled(True)
            return None

        self.selected_hydrovak = item
        self.selected_hydrovak_db = hydro_object

        if hydro_object.streefpeil is None:
            # for information only: the user of this tool cannot solve it here
            messagebar_message(
                "Let op, hydrovak {0}".format(hydro_object.code),
                "geen streefpeil bekend. De profielen worden getekend ten opzichte "
                "van de waterlijn.",
                0,
                15,
            )

        self.selected_variant_remark.setDisabled(False)
        self.kijk_variant_knop.setDisabled(False)
        remark = item.hydrovak.get("opmerkingen") or ""
        self.selected_variant_remark.setPlainText(remark)
        self.update_available_variants()


    def _merge_hydroobject_remarks(self, existing_text, new_text):
        current = (existing_text or "").strip()
        incoming = (new_text or "").strip()

        if not incoming:
            return current
        if not current:
            return incoming

        parts = [part.strip() for part in current.split(",") if part.strip()]
        if incoming not in parts:
            parts.append(incoming)
        return ", ".join(parts)

    def save_remarks(self):
        if not self.selected_hydrovak:
            return

        hydro_id = self.selected_hydrovak.hydrovak["id"]
        txt = self.selected_variant_remark.toPlainText().strip()
        hydro_object = (
            self.session.query(HydroObject)
            .filter(HydroObject.id == hydro_id)
            .first()
        )

        if hydro_object is None:
            return

        # The remark field in the widget is the authoritative value for this hydrovak.
        # It should replace the previous text, not append to it. The concatenate logic is
        # kept only for manual profile creation elsewhere in the tool.
        hydro_object.opmerkingen = txt
        self.session.commit()

        # update tree, if the hydrovak is (still) part of the shown tree
        node = self._find_tree_node(hydro_id)
        if node is not None:
            self.legger_model.setDataItemKey(node, "opmerkingen", txt)

    def update_available_variants(self):
        item = self.selected_hydrovak
        hydro_object = self.selected_hydrovak_db

        self.variant_model.removeRows(0, len(self.variant_model.rows))

        if hydro_object is None:
            return

        selected_variant_id = item.hydrovak.get("selected_variant_id")

        var = (
            self.session.query(Varianten)
            .join(BegroeiingsVariant)
            .filter(Varianten.hydro == hydro_object)
            .order_by(Varianten.diepte)
        )

        if self.active_begroeiings_variant == SHOW_ALL:
            pass
        elif self.active_begroeiings_variant == PRE_SELECTED:
            var = var.filter(
                or_(
                    Varianten.begroeiingsvariant == hydro_object.begroeiingsvariant,
                    Varianten.id == selected_variant_id,
                )
            )
        elif self.active_begroeiings_variant == STANDARD:
            var = (
                self.session.query(Varianten)
                .join(BegroeiingsVariant)
                .filter(Varianten.hydro == hydro_object)
                .filter(Varianten.standaard_profiel_code != None)
                .order_by(Varianten.diepte)
            )
        elif self.active_begroeiings_variant is not None:
            var = var.filter(
                or_(
                    BegroeiingsVariant.naam == self.active_begroeiings_variant,
                    Varianten.id == selected_variant_id,
                )
            )

        from legger import settings

        verhang = 3.0
        color_map = (
            (1.0, settings.LOW_COLOR),
            (3.0, settings.OK_COLOR),
            (4.0, settings.HIGH_COLOR),
        )
        # without target level the profiles are drawn relative to the waterline
        streefpeil = (
            hydro_object.streefpeil if hydro_object.streefpeil is not None else 0.0
        )
        profs = []
        for profile in var.all():
            active = selected_variant_id == profile.id
            over_width = None
            over_depth = None

            if (
                profile.hydro.kenmerken
                and profile.hydro.kenmerken[0].diepte is not None
                and profile.diepte is not None
            ):
                over_depth = profile.hydro.kenmerken[0].diepte - profile.diepte
            if (
                profile.hydro.kenmerken
                and profile.hydro.kenmerken[0].breedte is not None
                and profile.waterbreedte is not None
            ):
                over_width = profile.hydro.kenmerken[0].breedte - profile.waterbreedte

            prof_verhang = profile.verhang
            if prof_verhang is None or (
                profile.verhang_inlaat is not None
                and prof_verhang < profile.verhang_inlaat
            ):
                prof_verhang = profile.verhang_inlaat

            if profile.standaard_profiel_code:
                bv_value = profile.standaard_profiel_code
                bv_color = [150, 150, 150]
            elif profile.id.startswith("m_"):
                bv_value = f"{profile.begroeiingsvariant.naam} (hand)"
                bv_color = [150, 255, 150]
            else:
                bv_value = profile.begroeiingsvariant.naam
                bv_color = [255, 255, 255]

            if over_width is None:
                over_width_color = [100, 100, 100]
            elif over_width < 0:
                over_width_color = [255, 0, 0]
            else:
                over_width_color = [255, 255, 255]

            profs.append(
                {
                    "is_standaard": True if profile.standaard_profiel_code else False,
                    "name": profile.id,
                    "active": active,  # digits differ far after the
                    "depth": profile.diepte,
                    "hydrau_depth": profile.diepte
                    if profile.hydraulische_diepte is None
                    else profile.hydraulische_diepte,
                    "hydrau_bottom_width": profile.hydraulische_bodembreedte,
                    "talud": profile.talud,
                    "width": profile.waterbreedte,
                    "begroeiingsvariant": bv_value,
                    "begroeiingsvariant_color": bv_color,
                    "over_depth": over_depth if over_depth is not None else None,
                    "over_width": over_width if over_depth is not None else None,
                    "over_width_color": over_width_color,
                    "verhang": profile.verhang,
                    "color": interpolated_color(
                        value=prof_verhang,
                        color_map=color_map,
                        alpha=(255 if active else 80),
                    ),
                    "verhang_inlaat": profile.verhang_inlaat,
                    "color_inlaat": interpolated_color(
                        value=profile.verhang_inlaat,
                        color_map=color_map,
                        alpha=(255 if active else 80),
                    ),
                    "score": profile.figuren[0].t_fit if profile.figuren else None,
                    "points": [
                        (-0.5 * profile.waterbreedte, streefpeil),
                        (-0.5 * profile.bodembreedte, streefpeil - profile.diepte),
                        (0.5 * profile.bodembreedte, streefpeil - profile.diepte),
                        (0.5 * profile.waterbreedte, streefpeil),
                    ],
                }
            )
        self.variant_model.insertRows(profs)
        
        # Update button state: enable if any variant is active
        has_active_variant = any(prof["active"] for prof in profs)
        self.clear_variant_button.setDisabled(not has_active_variant)

    def update_available_profiles(self, item, calc_out):
        """
        used for updating ranges after adding a profile manually
        """
        # first save
        if not calc_out.get("water_depth") or not calc_out.get("water_width"):
            return

        remark = (calc_out.get("opmerking") or "").strip()

        hydro_object = (
            self.session.query(HydroObject)
            .filter(HydroObject.id == item.hydrovak.get("hydro_id"))
            .first()
        )
        if hydro_object is not None:
            hydro_object.opmerkingen = self._merge_hydroobject_remarks(
                hydro_object.opmerkingen,
                remark,
            )

        found = False
        i = 0

        id_value_org = "m_{hydro_id}_{depth}_{begroeiingsvariant_id}".format(
            hydro_id=item.hydrovak.get("hydro_id"),
            depth=try_round(calc_out.get("water_depth"), 2),
            begroeiingsvariant_id=calc_out.get("begroeiingsvariant_id"),
        )
        id_value = id_value_org
        while not found:
            if i > 0:
                id_value = f"{id_value_org}_{i}"

            count = (
                self.session.query(Varianten).filter(Varianten.id == id_value).count()
            )

            if count == 0:
                found = True
            else:
                i += 1

        variant = Varianten(
            id=id_value,
            diepte=calc_out.get("water_depth"),
            waterbreedte=calc_out.get("water_width"),
            bodembreedte=calc_out.get("bottom_width"),
            talud=calc_out.get("talud"),
            hydraulische_diepte=calc_out.get("hydraulic_depth"),
            hydraulische_waterbreedte=calc_out.get("water_width"),
            hydraulische_bodembreedte=calc_out.get("hydraulic_bottom_width"),
            hydraulische_talud=calc_out.get("talud"),
            verhang=calc_out.get("gradient"),
            verhang_inlaat=calc_out.get("gradient_inlet"),
            afvoer_leidend=calc_out.get("gradient_inlet") > calc_out.get("gradient")
            if calc_out.get("gradient_inlet") is not None
            and calc_out.get("gradient") is not None
            else False,
            opmerkingen=remark or DEFAULT_REMARK,
            begroeiingsvariant_id=calc_out.get("begroeiingsvariant_id"),
            hydro_id=item.hydrovak.get("hydro_id"),
        )

        self.session.add(variant)
        self.session.commit()

        if item is not None:
            self.legger_model.setDataItemKey(item, "opmerkingen", hydro_object.opmerkingen if hydro_object is not None else remark)

        # update variant table
        self.on_select_edit_hydrovak(item)
        diepte = float(variant.diepte)

        if item.hydrovak.get("variant_max_depth") is None or diepte > item.hydrovak.get(
            "variant_max_depth"
        ):
            self.legger_model.setDataItemKey(item, "variant_max_depth", diepte)

        if item.hydrovak.get("variant_min_depth") is None or diepte < item.hydrovak.get(
            "variant_min_depth"
        ):
            self.legger_model.setDataItemKey(item, "variant_min_depth", diepte)

        # select variant
        # get item with id id_value
        from legger.views.input_widget import first

        variant = first(self.variant_model.rows, lambda x: x.name.value == id_value)
        row_index = self.variant_model.rows.index(variant)
        col_index = None
        for i, col in enumerate(self.variant_model.columns):
            if col.name == "active":
                col_index = i
                break
        index = self.variant_model.index(row_index, col_index)
        self.variant_model.setData(index, True, Qt.CheckStateRole)

    def onSelectBegroeiingsVariant(self):
        self.active_begroeiings_variant = self.begroeiings_combo.currentText()
        self.update_available_variants()

    def get_begroeiings_variant(self):
        return self.begroeiings_varianten[self.begroeiings_combo.currentText()]

    def get_begroeiings_strategy(self):
        return self.begroeiings_variant_strategies[
            self.begroeiings_strategy_combo.currentText()
        ]

    def get_child_selection_strategy(self):
        return self.child_selection_strategies[
            self.child_selection_strategy_combo.currentText()
        ]

    def on_toggle_dockable(self, *args, **kwargs):
        self.toggle_dockable()

    def set_minimum_widths(self, graphs_together):
        """Zet de minimale breedte van de boom met hydrovakken en de splitter eromheen.

        Met de grafieken naast de boom geldt een ruime minimale breedte, zodat de grafieken leesbaar
        blijven. Staan de grafieken in een eigen deelvenster, dan mag het leggerscherm veel smaller,
        zodat het naast of achter andere panelen past in plaats van eroverheen te tekenen.

        Parameters
        ----------
        graphs_together : bool
            True als de grafieken in het leggerscherm staan, False als ze in een eigen deelvenster
            staan.
        """
        if graphs_together:
            self.tree_table_tab.setMinimumWidth(TREE_MIN_WIDTH_TOGETHER)
            self.hydrovak_graphSplitter.setMinimumWidth(SPLITTER_MIN_WIDTH_TOGETHER)
        else:
            self.tree_table_tab.setMinimumWidth(MIN_WIDTH_APART)
            self.hydrovak_graphSplitter.setMinimumWidth(MIN_WIDTH_APART)

    def toggle_dockable(self, force_docked=None):
        if (force_docked is not None and not force_docked) or (
            force_docked is None and self.subwindows_docked
        ):
            self.hydrovak_graphSplitter.addWidget(self.graph_widget)
            self.set_minimum_widths(graphs_together=True)
            self.contentLayout.addWidget(self.variantWidget)

            self.hydrovak_graphSplitter.setStretchFactor(0, 1)
            self.hydrovak_graphSplitter.setStretchFactor(1, 1)
            # self.graph_widget.setMinimumSize()

            if self.variantDockWidget:
                self.variantDockWidget.close()
            if self.graphDockWidget:
                self.graphDockWidget.close()
            self.variantDockWidget = None
            self.graphDockWidget = None
            self.make_dockable_button.setText("onderdelen los")
            self.subwindows_docked = False
        else:
            self.graphDockWidget = QDockWidget(self)
            self.variantDockWidget = QDockWidget(self)
            self.graphDockWidget.setWindowTitle(
                _translate("DockWidget", "Grafieken", None)
            )
            self.variantDockWidget.setWindowTitle(
                _translate("DockWidget", "Varianten", None)
            )

            def onGraphClose(e):
                self.hydrovak_graphSplitter.addWidget(self.graph_widget)
                self.set_minimum_widths(graphs_together=True)
                self.hydrovak_graphSplitter.setStretchFactor(0, 1)
                self.hydrovak_graphSplitter.setStretchFactor(1, 1)
                self.graphDockWidget = None
                e.accept()

            self.graphDockWidget.closeEvent = onGraphClose

            def onVariantClose(e):
                self.contentLayout.addWidget(self.variantWidget)
                self.variantDockWidget = None
                e.accept()

            self.variantDockWidget.closeEvent = onVariantClose

            self.graphDockWidget.setWidget(self.graph_widget)
            self.variantDockWidget.setWidget(self.variantWidget)
            # zonder grafieken mag het leggerscherm smaller, zodat het naast of achter andere
            # panelen past zonder eroverheen te tekenen
            self.set_minimum_widths(graphs_together=False)
            self.iface.addDockWidget(Qt.BottomDockWidgetArea, self.graphDockWidget)
            self.iface.addDockWidget(Qt.BottomDockWidgetArea, self.variantDockWidget)

            self.make_dockable_button.setText("onderdelen bijelkaar")
            self.subwindows_docked = True

    def on_variantdockwidget_close(self):
        self.contentLayout.addWidget(self.variantWidget)

    def on_graph_dockwidget_close(self):
        self.contentLayout.addWidget(self.graph_widget)

    def update_undo_buttons(self):
        """Zet de undo- en redo-knop aan of uit op basis van de undo-stapel."""
        undo_count = self.undo_stack.undo_count
        redo_count = self.undo_stack.redo_count

        self.undo_button.setEnabled(undo_count > 0)
        self.undo_button.setText(f"undo ({undo_count})" if undo_count else "undo")

        self.redo_button.setEnabled(redo_count > 0)
        self.redo_button.setText(f"redo ({redo_count})" if redo_count else "redo")

    def _find_area_item(self, line_nr):
        """Zoek een gebied (startpunt) in de gebiedenboom.

        Parameters
        ----------
        line_nr : int
            ``line_nr`` van de startlijn van het gebied.

        Returns
        -------
        AreaTreeItem or None
            Het item van het gebied, of None als het niet gevonden is.
        """

        def search(node):
            for child in node.childs:
                if child.area is not None and child.area.get("line_nr") == line_nr:
                    return child
                found = search(child)
                if found is not None:
                    return found
            return None

        return search(self.area_model.rootItem)

    def _switch_to_context(self, context):
        """Toon de leggerboom (gebied en categorie) waarin een undo-stap is gezet.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.

        Returns
        -------
        bool
            True als de gevraagde boom nu getoond wordt.
        """
        if context.get("area_line_nr") != self.current_area_line_nr:
            item = self._find_area_item(context.get("area_line_nr"))
            if item is not None:
                self.area_model.setDataItemKey(item, "selected", Qt.Checked)
                index = self.area_model.createIndex(item.row(), 0, item)
                self.open_parents_recursive_area(index)
                self.startpoint_tree_widget.scrollTo(
                    index, QAbstractItemView.EnsureVisible
                )

        if context.get("category") != self.category_filter:
            combo_index = self.category_combo.findText(str(context.get("category")))
            if combo_index >= 0:
                # category_change keeps the selection of the old tree, so deselect
                # first (as is done when switching to another area)
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.legger_model.set_column_value("hover", False)
                self.legger_model.set_column_value("selected", False)
                self.legger_model.set_column_value("ep", False)
                self.legger_model.set_column_value("sp", False)
                # triggers category_change, which rebuilds the legger tree
                self.category_combo.setCurrentIndex(combo_index)

        return context == self._undo_context()

    def _switch_question(self, context, count, undo):
        """Maak de vraag of naar de boom van een undo-stap geschakeld moet worden.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.
        count : int
            Aantal hydrovakken dat de stap wijzigt.
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.

        Returns
        -------
        str
            Tekst van de vraag.
        """
        other_area = context.get("area_line_nr") != self.current_area_line_nr
        other_category = context.get("category") != self.category_filter
        if other_area and other_category:
            where = "in een ander gebied, met categoriefilter {0}".format(
                context.get("category")
            )
            target = "dat gebied"
        elif other_area:
            where = "in een ander gebied"
            target = "dat gebied"
        else:
            where = "met categoriefilter {0} (nu staat het filter op {1})".format(
                context.get("category"), self.category_filter
            )
            target = "dat filter"

        return (
            "Deze stap wijzigt {count} {where}.\n\n"
            "Naar {target} gaan en de stap {action}?".format(
                count="1 hydrovak" if count == 1 else "{0} hydrovakken".format(count),
                where=where,
                target=target,
                action="ongedaan maken" if undo else "opnieuw uitvoeren",
            )
        )

    def _confirm_switch(self, context, count, undo):
        """Vraag of naar de boom van een undo-stap geschakeld mag worden.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.
        count : int
            Aantal hydrovakken dat de stap wijzigt.
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.

        Returns
        -------
        bool
            True als de gebruiker wil schakelen.
        """
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Ongedaan maken" if undo else "Opnieuw uitvoeren")
        box.setText(self._switch_question(context, count, undo))
        go_button = box.addButton("Ga daarheen", QMessageBox.AcceptRole)
        box.addButton("Annuleren", QMessageBox.RejectRole)
        box.setDefaultButton(go_button)
        box.exec_()
        return box.clickedButton() is go_button

    def _apply_history(self, undo):
        """Voer een stap van de undo-stapel door in de database en de boom.

        Eerst gaan alle wijzigingen naar de database. Pas als dat gelukt is
        worden de leggerboom en de undo-stapel bijgewerkt, zodat die bij een
        fout niet uiteen gaan lopen.

        Parameters
        ----------
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.
        """
        step = self.undo_stack.peek_undo() if undo else self.undo_stack.peek_redo()
        if step is None:
            return

        action = "Ongedaan maken" if undo else "Opnieuw uitvoeren"
        key = "old" if undo else "new"
        changes = list(reversed(step["changes"])) if undo else list(step["changes"])

        # check if all variants still exist (they can be removed by a recalculation)
        variant_ids = set(
            c[key]["variant_id"] for c in changes if c[key]["variant_id"] is not None
        )
        if variant_ids:
            found = self.session.query(Varianten.id).filter(
                Varianten.id.in_(variant_ids)
            )
            if found.count() != len(variant_ids):
                self.undo_stack.clear()
                self.update_undo_buttons()
                messagebar_message(
                    action,
                    "Een profielvariant uit de undo-geschiedenis bestaat niet meer. "
                    "De undo-geschiedenis is gewist.",
                    1,
                    15,
                )
                return

        # the step was done in another tree: ask to go there first
        switched = False
        if step["context"] != self._undo_context():
            if not self._confirm_switch(step["context"], len(changes), undo):
                return
            # remarks are saved by the deselect that is part of switching trees
            switched = self._switch_to_context(step["context"])

        # 1: database
        try:
            for change in changes:
                set_selected_variant(
                    self.session,
                    change["hydro_id"],
                    change[key]["variant_id"],
                    change[key]["selected_on"],
                )
            self.session.commit()
        except Exception as e:
            log.exception(e)
            self.session.rollback()
            messagebar_message(
                action,
                "Doorvoeren is mislukt, er is niets gewijzigd. Zie het log voor "
                "details.",
                2,
                15,
            )
            return

        # 2: undo stack and legger tree
        if undo:
            self.undo_stack.commit_undo()
        else:
            self.undo_stack.commit_redo()

        not_in_tree = 0
        for change in changes:
            if not self._refresh_tree_node(
                change["hydro_id"], change[key]["variant_id"]
            ):
                not_in_tree += 1

        # 3: variant table of the selected hydrovak
        changed_ids = [change["hydro_id"] for change in changes]
        if switched:
            # show the hydrovak where the change was started
            self.select_hydrovak(step["changes"][0]["hydro_id"])
        else:
            # compare on id: after a category change the selected item can be
            # an item of the previous tree
            selected = self.selected_hydrovak
            if (
                selected is not None
                and self.legger_model.selected is not None
                and selected.hydrovak.get("hydro_id") in changed_ids
            ):
                self.update_available_variants()

        self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
        self.update_undo_buttons()

        if not_in_tree:
            messagebar_message(
                action,
                "{0} hydrovak(ken) buiten de getoonde boom zijn gewijzigd.".format(
                    not_in_tree
                ),
                1,
                15,
            )

    def do_undo(self):
        """Maak de laatste profielkeuze ongedaan."""
        self._apply_history(undo=True)

    def do_redo(self):
        """Voer de laatst ongedaan gemaakte profielkeuze opnieuw uit."""
        self._apply_history(undo=False)

    def clear_active_variant(self):
        """Wis het gekozen profiel van het geselecteerde hydrovak.

        De rij wordt verwijderd uit ``geselecteerd`` en de actie komt op de
        undo-stapel, zodat het wissen ongedaan gemaakt kan worden.
        """
        node = self.legger_model.selected
        if not node:
            return

        hydro_id = node.hydrovak.get("hydro_id")

        try:
            old = set_selected_variant(self.session, hydro_id, None)
            self.session.commit()
        except Exception as e:
            log.exception(e)
            self.session.rollback()
            messagebar_message(
                "Wissen",
                "Wissen is mislukt, er is niets gewijzigd. Zie het log voor details.",
                2,
                15,
            )
            return

        self._update_tree_node(node, None)
        self.undo_stack.push(
            [
                {
                    "hydro_id": hydro_id,
                    "old": old,
                    "new": {"variant_id": None, "selected_on": None},
                }
            ],
            self._undo_context(),
        )

        # refresh the variant table and trigger repaint
        self.update_available_variants()
        self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
        self.update_undo_buttons()

    def closeEvent(self, event):
        """
        close event for widget, including removal of layers and disconnection of listeners
        event: close event
        return: None
        """
        self.save_remarks()
        if self._kijkprofiel_popup:
            self._kijkprofiel_popup.close()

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
        self.show_edit_manual_input_button.clicked.disconnect(
            self.show_edit_manual_input_window
        )
        self.next_endpoint_button.clicked.disconnect(self.set_next_endpoint)
        self.variant_model.dataChanged.disconnect(self.data_changed_variant)
        self.legger_model.dataChanged.disconnect(self.data_changed_legger_tree)
        self.area_model.dataChanged.disconnect(self.data_changed_area_model)
        self.begroeiings_combo.currentIndexChanged.disconnect(
            self.onSelectBegroeiingsVariant
        )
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

    def setup_ui(self, dock_widget):
        """
        initiate main Qt building blocks of interface
        :param dock_widget: QDockWidget instance
        """

        dock_widget.setObjectName("dock_widget")
        dock_widget.setAttribute(Qt.WA_DeleteOnClose)

        self.dock_widget_content = QWidget(self)
        self.dock_widget_content.setObjectName("dockWidgetContent")

        self.main_vlayout = QVBoxLayout(self)
        self.dock_widget_content.setLayout(self.main_vlayout)
        # knoppenbalk breekt af naar een volgende rij als het venster smaller is dan alle knoppen
        self.button_bar_hlayout = FlowLayout(spacing=BUTTON_BAR_SPACING)
        self.button_bar_hlayout.setContentsMargins(0, 0, 0, 0)
        self.contentLayout = QHBoxLayout(self)
        self.hydrovak_graphSplitter = QSplitter(Qt.Horizontal, self)
        self.hydrovak_graphSplitter.setMinimumWidth(SPLITTER_MIN_WIDTH_TOGETHER)
        self.contentLayout.addWidget(self.hydrovak_graphSplitter)

        # ------------ buttonbar -----------------
        # add button to add objects to graphs
        self.button_bar_hlayout.addWidget(QLabel("filter t/m categorie:"))
        self.category_combo = QComboBox(self)
        self.button_bar_hlayout.addWidget(self.category_combo)

        self.next_endpoint_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.next_endpoint_button)
        self.next_endpoint_button.setDisabled(True)

        self.search_hydrovak = ExtendedCombo(self)
        self.search_hydrovak.setFixedWidth(200)
        self.button_bar_hlayout.addWidget(self.search_hydrovak)

        self.map_search_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.map_search_button)

        self.child_selection_strategy_combo = QComboBox(self)
        self.button_bar_hlayout.addWidget(QLabel("doortrekken tot:"))
        self.button_bar_hlayout.addWidget(self.child_selection_strategy_combo)

        self.show_manual_input_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.show_manual_input_button)
        self.show_manual_input_button.setDisabled(True)

        self.show_edit_manual_input_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.show_edit_manual_input_button)
        self.show_edit_manual_input_button.setDisabled(True)

        self.undo_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.undo_button)
        self.undo_button.setDisabled(True)

        self.redo_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.redo_button)
        self.redo_button.setDisabled(True)

        self.clear_variant_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.clear_variant_button)
        self.clear_variant_button.setDisabled(True)

        self.make_dockable_button = QPushButton(self)
        self.button_bar_hlayout.addWidget(self.make_dockable_button)

        self.main_vlayout.addLayout(self.button_bar_hlayout)

        # ------------------- hydrovak table -----------------------
        # add tabWidget for graphWidgets
        self.tree_table_tab = QTabWidget(self)
        sizePolicy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(1)
        # sizePolicy.setHeightForWidth(False)
        self.tree_table_tab.setSizePolicy(sizePolicy)
        self.tree_table_tab.setMinimumWidth(TREE_MIN_WIDTH_TOGETHER)

        # startpointTree
        self.startpoint_tree_widget = StartpointTreeWidget(self, self.area_model)
        self.tree_table_tab.addTab(self.startpoint_tree_widget, "startpunten")

        # LeggerTree
        self.legger_tree_widget = LeggerTreeWidget(self, self.legger_model)
        self.tree_table_tab.addTab(self.legger_tree_widget, "hydrovakken")

        self.hydrovak_graphSplitter.addWidget(self.tree_table_tab)
        # ------------------- graphs -----------------------
        # graphs

        sizePolicy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        sizePolicy.setHorizontalStretch(1)
        sizePolicy.setVerticalStretch(1)
        # sizePolicy.setHeightForWidth(False)

        self.graph_widget = QSplitter(Qt.Vertical, self)
        self.graph_widget.setSizePolicy(sizePolicy)
        self.graph_widget.setMinimumWidth(250)

        # self.graph_widget.addWidget(self.graph_vlayout)

        self.plot_widget = LeggerPlotWidget(
            self,
            session=self.session,
            legger_model=self.legger_model,
            variant_model=self.variant_model,
        )

        sizePolicy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(False)
        self.plot_widget.setSizePolicy(sizePolicy)
        self.plot_widget.setMinimumSize(QSize(250, 150))
        self.graph_widget.addWidget(self.plot_widget)

        # Sideview Graph
        self.sideview_widget = LeggerSideViewPlotWidget(
            self, session=self.session, legger_model=self.legger_model
        )
        sizePolicy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(
            self.sideview_widget.sizePolicy().hasHeightForWidth()
        )
        self.sideview_widget.setSizePolicy(sizePolicy)
        self.sideview_widget.setMinimumSize(QSize(250, 150))

        self.graph_widget.addWidget(self.sideview_widget)

        # -------------- varianten ----------------
        self.variantWidget = QWidget(self)
        self.variantVstack = QVBoxLayout(self)

        sizePolicy = QSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        sizePolicy.setHorizontalStretch(0)
        sizePolicy.setVerticalStretch(0)

        self.variantWidget.setSizePolicy(sizePolicy)
        self.variantWidget.setMinimumWidth(600)

        self.variantWidget.setLayout(self.variantVstack)

        self.begroeiings_combo = QComboBox(self)
        self.begroeiings_strategy_combo = QComboBox(self)
        self.groupBox_begroeiings = QGroupBox(self)
        self.groupBox_begroeiings.setTitle("begroeiingsfilter en voor welk deel")
        vbox_strat = QVBoxLayout()
        vbox_strat.addWidget(self.begroeiings_combo)
        vbox_strat.addWidget(self.begroeiings_strategy_combo)
        self.groupBox_begroeiings.setLayout(vbox_strat)
        self.variantVstack.addWidget(self.groupBox_begroeiings)

        # variantentable
        self.plot_item_table = VariantenTable(self, variant_model=self.variant_model)

        self.variantVstack.addWidget(self.plot_item_table)

        self.selected_variant_remark = QPlainTextEdit(self)
        self.selected_variant_remark.setFixedHeight(100)
        self.selected_variant_remark.setDisabled(True)
        self.variantVstack.addWidget(self.selected_variant_remark)

        self.kijk_variant_knop = QPushButton(self)
        self.kijk_variant_knop.setDisabled(True)
        self.variantVstack.addWidget(self.kijk_variant_knop)

        # initialize dockable state
        self.graphDockWidget = None
        self.variantDockWidget = None
        self.toggle_dockable(self.subwindows_docked)

        # --------------- combine everything -----------------

        self.main_vlayout.addLayout(self.contentLayout)

        # add dockwidget
        dock_widget.setWidget(self.dock_widget_content)
        self.retranslate_ui(dock_widget)
        QMetaObject.connectSlotsByName(dock_widget)

    def retranslate_ui(self, dock_widget):
        dock_widget.setWindowTitle(_translate("DockWidget", "Legger", None))
        self.show_manual_input_button.setText(
            _translate("DockWidget", "Voeg profiel toe", None)
        )
        self.show_edit_manual_input_button.setText(
            _translate("DockWidget", "Bewerk profiel", None)
        )
        self.undo_button.setText(_translate("DockWidget", "undo", None))
        self.redo_button.setText(_translate("DockWidget", "redo", None))
        self.clear_variant_button.setText(_translate("DockWidget", "wis", None))
        self.next_endpoint_button.setText(
            _translate("DockWidget", "Volgend eindpunt", None)
        )
        self.kijk_variant_knop.setText(
            _translate("DockWidget", "Definieer brede kijkprofiel", None)
        )

        self.map_search_button.setText(
            _translate("DockWidget", "selecteer op kaart", None)
        )
