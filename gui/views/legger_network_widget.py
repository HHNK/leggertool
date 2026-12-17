import logging
from collections import OrderedDict

from PyQt5.QtGui import QStandardItem, QStandardItemModel
from qgis._core import QgsFields
from qgis.core import QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsProject
from qgis.PyQt.QtCore import (
    Qt,
    QVariant,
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
from legger.gui.network_utils import LeggerMapVisualisation
from legger.gui.qt_models.area_tree import AreaTreeItem, AreaTreeModel, area_class
from legger.gui.qt_models.legger_tree import LeggerTreeItem, LeggerTreeModel
from legger.gui.qt_models.profile import ProfileModel
from legger.gui.user_message import messagebar_message
from legger.gui.views.input_widget import NewWindow
from legger.gui.views.kijk_legger_popup import KijkProfielPopup

from .legger_network_controls import (
    PRE_SELECTED,
    SHOW_ALL,
    STANDARD,
    clickTool,
)
from .legger_network_tree import LeggerWidgetTree
from .legger_network_ui import LeggerWidgetUi
from .legger_network_undo import LeggerWidgetUndo
from .legger_network_variants import LeggerWidgetVariants

log = logging.getLogger("legger." + __name__)


class LeggerWidget(QDockWidget, LeggerWidgetUi, LeggerWidgetUndo, LeggerWidgetTree, LeggerWidgetVariants):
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

        log.warning("starting: map_visualisation")
        self.map_visualisation = LeggerMapVisualisation(self.iface, self.line_layer.crs())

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
            callback_on_save=lambda calc_out: self.update_available_profiles(self.legger_model.selected, calc_out),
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
            callback_on_save=lambda calc_out: self.update_available_profiles(self.legger_model.selected, calc_out),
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
                    self.legger_model.setDataItemKey(node.younger()[1], "selected", Qt.Checked)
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
                self.on_select_edit_hydrovak(self.legger_model.data(index, role=Qt.UserRole))
                self.show_manual_input_button.setDisabled(False)
                if node.hydrovak.get("selected_variant_id"):
                    self.show_edit_manual_input_button.setDisabled(False)

            elif (
                self.legger_model.selected is None
                or self.legger_model.data(index, role=Qt.UserRole) == self.legger_model.selected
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
                    self.legger_model.setDataItemKey(node.younger()[1], "ep", Qt.Checked)
                if self.legger_model.columns[index.column()].get("field") == "sp":
                    self.legger_model.setDataItemKey(node.younger()[1], "sp", Qt.Checked)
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

                feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*node.area.get("point"))))
                feat.setAttributes([node.area.get("vertex_id")])
                features.append(feat)

                self.vl_startpoint_hover_layer.dataProvider().addFeatures(features)

            self.vl_startpoint_hover_layer.commitChanges()
            self.vl_startpoint_hover_layer.updateExtents()
            self.vl_startpoint_hover_layer.triggerRepaint()

    def on_select_edit_hydrovak(self, item):
        """
        set elements after selection of a hydrovak for profile selection

        item (LeggerTreeItem): selected hydrovak LeggerTreeItem
        return: -
        """

        hydro_object = self.session.query(HydroObject).filter_by(id=item.hydrovak.get("hydro_id")).first()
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
                "geen streefpeil bekend. De profielen worden getekend ten opzichte van de waterlijn.",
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
        hydro_object = self.session.query(HydroObject).filter(HydroObject.id == hydro_id).first()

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
