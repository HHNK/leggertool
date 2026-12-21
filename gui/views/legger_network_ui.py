"""Opbouw van het hoofdvenster: widgets, indeling en het los- en vastzetten van de deelvensters."""

import logging

from qgis.PyQt.QtCore import (
    QMetaObject,
    QSize,
    Qt,
)
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDockWidget,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .flow_layout import FlowLayout
from .legger_network_controls import (
    BUTTON_BAR_SPACING,
    MIN_WIDTH_APART,
    SPLITTER_MIN_WIDTH_TOGETHER,
    TREE_MIN_WIDTH_TOGETHER,
    ExtendedCombo,
    _translate,
)
from .network_graph_widgets import LeggerPlotWidget, LeggerSideViewPlotWidget
from .network_table_widgets import (
    LeggerTreeWidget,
    StartpointTreeWidget,
    VariantenTable,
)

log = logging.getLogger(__name__)


class LeggerWidgetUi:
    """Deel van ``LeggerWidget``: opbouw van het hoofdvenster.

    Maakt de widgets en de indeling en regelt het los- en vastzetten van de
    deelvensters met de grafieken en de varianten. De klasse is een mixin en
    werkt alleen als deel van ``LeggerWidget``. Ze gebruikt van die klasse
    onder meer ``self.session``, ``self.iface``, ``self.subwindows_docked`` en
    de modellen ``area_model``, ``legger_model`` en ``variant_model``; die
    moeten bestaan voordat ``setup_ui`` wordt aangeroepen.
    """

    def setup_ui(self, dock_widget):
        """Maak de widgets van het hoofdvenster en zet ze in de indeling.

        Bouwt de knoppenbalk, de tabbladen met de gebiedenboom (startpunten)
        en de leggerboom (hydrovakken), de grafieken met het dwarsprofiel en
        het lengteprofiel, en het deel met het begroeiingsfilter, de tabel met
        varianten, het opmerkingenveld en de knop voor het kijkprofiel. Alle
        widgets worden als attribuut op ``self`` gezet.

        Parameters
        ----------
        dock_widget : QDockWidget
            Het venster waarin de inhoud geplaatst wordt; in de praktijk
            ``self``.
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

        self.graph_widget = QSplitter(Qt.Vertical, self)
        self.graph_widget.setSizePolicy(sizePolicy)
        self.graph_widget.setMinimumWidth(250)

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
        self.sideview_widget = LeggerSideViewPlotWidget(self, session=self.session, legger_model=self.legger_model)
        sizePolicy = QSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        sizePolicy.setVerticalStretch(1)
        sizePolicy.setHeightForWidth(self.sideview_widget.sizePolicy().hasHeightForWidth())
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
        """Zet de titel van het venster en de teksten op de knoppen.

        Parameters
        ----------
        dock_widget : QDockWidget
            Het venster dat de titel krijgt.
        """
        dock_widget.setWindowTitle(_translate("DockWidget", "Legger", None))
        self.show_manual_input_button.setText(_translate("DockWidget", "Voeg profiel toe", None))
        self.show_edit_manual_input_button.setText(_translate("DockWidget", "Bewerk profiel", None))
        self.undo_button.setText(_translate("DockWidget", "undo", None))
        self.redo_button.setText(_translate("DockWidget", "redo", None))
        self.clear_variant_button.setText(_translate("DockWidget", "wis", None))
        self.next_endpoint_button.setText(_translate("DockWidget", "Volgend eindpunt", None))
        self.kijk_variant_knop.setText(_translate("DockWidget", "Definieer breed kijkprofiel", None))

        self.map_search_button.setText(_translate("DockWidget", "selecteer op kaart", None))

    def on_toggle_dockable(self, *args, **kwargs):
        """Wissel tussen losse en vaste deelvensters na een klik op de knop.

        Parameters
        ----------
        *args
            Argumenten van het signaal; worden niet gebruikt.
        **kwargs
            Argumenten van het signaal; worden niet gebruikt.
        """
        self.toggle_dockable()

    def _remove_dock(self, dock):
        """Haal een gesloten deelvenster uit het hoofdvenster van QGIS en ruim het op.

        Een deelvenster dat alleen gesloten wordt, blijft verborgen in QGIS
        bestaan. Hier wordt het uit QGIS gehaald en na de lopende
        gebeurtenis verwijderd. De inhoud (grafieken of varianten) moet
        vooraf zijn teruggezet in het hoofdvenster.

        Parameters
        ----------
        dock : QDockWidget or None
            Het deelvenster; bij None gebeurt er niets.
        """
        if dock is None:
            return
        self.iface.removeDockWidget(dock)
        dock.deleteLater()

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
        """Zet de grafieken en de varianten in het hoofdvenster of in eigen deelvensters.

        Parameters
        ----------
        force_docked : bool, optional
            True om de onderdelen in eigen deelvensters (``QDockWidget``) te
            zetten, False om ze in het hoofdvenster te zetten. Zonder waarde
            wordt gewisseld ten opzichte van ``self.subwindows_docked``.

        Notes
        -----
        ``self.subwindows_docked`` is True als de onderdelen in eigen
        deelvensters staan. Die deelvensters komen onderaan in QGIS. Sluit de
        gebruiker een deelvenster, dan gaat het onderdeel terug naar het
        hoofdvenster; ``self.subwindows_docked`` en de tekst op de knop
        veranderen daarbij niet. Een gesloten deelvenster wordt uit QGIS
        verwijderd (``_remove_dock``), zodat het niet als leeg paneel
        achterblijft.
        """
        if (force_docked is not None and not force_docked) or (force_docked is None and self.subwindows_docked):
            self.hydrovak_graphSplitter.addWidget(self.graph_widget)
            self.set_minimum_widths(graphs_together=True)
            self.contentLayout.addWidget(self.variantWidget)

            self.hydrovak_graphSplitter.setStretchFactor(0, 1)
            self.hydrovak_graphSplitter.setStretchFactor(1, 1)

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
            self.graphDockWidget.setWindowTitle(_translate("DockWidget", "Grafieken", None))
            self.variantDockWidget.setWindowTitle(_translate("DockWidget", "Varianten", None))

            def onGraphClose(e):
                """Zet de grafieken terug in het hoofdvenster als het deelvenster sluit.

                Parameters
                ----------
                e : QCloseEvent
                    De sluitgebeurtenis van het deelvenster.
                """
                self.hydrovak_graphSplitter.addWidget(self.graph_widget)
                self.set_minimum_widths(graphs_together=True)
                self.hydrovak_graphSplitter.setStretchFactor(0, 1)
                self.hydrovak_graphSplitter.setStretchFactor(1, 1)
                self._remove_dock(self.graphDockWidget)
                self.graphDockWidget = None
                e.accept()

            self.graphDockWidget.closeEvent = onGraphClose

            def onVariantClose(e):
                """Zet de varianten terug in het hoofdvenster als het deelvenster sluit.

                Parameters
                ----------
                e : QCloseEvent
                    De sluitgebeurtenis van het deelvenster.
                """
                self.contentLayout.addWidget(self.variantWidget)
                self._remove_dock(self.variantDockWidget)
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

            self.make_dockable_button.setText("onderdelen bij elkaar")
            self.subwindows_docked = True
