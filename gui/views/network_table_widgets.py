"""Tabel en bomen van het netwerkvenster: de profielvarianten, de startpunten en het netwerk van hydrovakken."""

import logging

from qgis.PyQt import QtGui, QtWidgets
from qgis.PyQt.QtCore import QEvent, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import QApplication, QTableView, QTreeView

from legger.gui.qt_models.area_tree import AreaTreeModel
from legger.gui.qt_models.legger_tree import LeggerTreeModel

log = logging.getLogger("legger." + __name__)

try:
    _encoding = QApplication.UnicodeUTF8

    def _translate(context, text, disambig):
        """Vertaal een tekst via ``QApplication.translate``.

        Parameters
        ----------
        context : str
            Context van de vertaling.
        text : str
            Te vertalen tekst.
        disambig : str or None
            Toelichting om gelijke teksten te onderscheiden.

        Returns
        -------
        str
            De vertaalde tekst.

        Notes
        -----
        Er zijn twee varianten: met de codering ``UnicodeUTF8`` als de Qt-versie die kent, anders zonder.
        """
        return QApplication.translate(context, text, disambig, _encoding)
except AttributeError:

    def _translate(context, text, disambig):
        """Vertaal een tekst via ``QApplication.translate``.

        Parameters
        ----------
        context : str
            Context van de vertaling.
        text : str
            Te vertalen tekst.
        disambig : str or None
            Toelichting om gelijke teksten te onderscheiden.

        Returns
        -------
        str
            De vertaalde tekst.

        Notes
        -----
        Er zijn twee varianten: met de codering ``UnicodeUTF8`` als de Qt-versie die kent, anders zonder.
        """
        return QApplication.translate(context, text, disambig)


class VariantenTable(QTableView):
    """Tabel met de profielvarianten van het geselecteerde hydrovak.

    Houdt bij boven welke rij de muis staat en zet dat in het veld ``hover`` van de rij, zodat de
    bijbehorende lijn in de grafiek oplicht.

    Parameters
    ----------
    parent : QWidget, optional
        Bovenliggend venster.
    variant_model : ProfileModel, optional
        Tabelmodel met de profielvarianten.

    Attributes
    ----------
    hoverExitAllRows : pyqtSignal
        Wordt afgegeven als de muis de tabel verlaat.
    """

    # hoverExitRow = pyqtSignal(int)
    hoverExitAllRows = pyqtSignal()  # exit the whole widget
    # hoverEnterRow = pyqtSignal(int)

    def __init__(self, parent=None, variant_model=None):
        super(VariantenTable, self).__init__(parent)

        self._last_hovered_row = None

        if variant_model is not None:
            self.setModel(variant_model)

        self.setMouseTracking(True)
        self.viewport().installEventFilter(self)

        self.setStyleSheet("QTableView::item:hover{background-color:#FFFF00;}")

    def destroy(self, event):
        """Zet het volgen van de muis uit en verwijder het gebeurtenisfilter.

        Parameters
        ----------
        event : QEvent
            Wordt doorgegeven aan ``QTableView.destroy`` en daarna geaccepteerd.

        Returns
        -------
        None

        Notes
        -----
        Overschrijft ``QWidget.destroy``. Die methode van Qt krijgt geen gebeurtenis maar twee booleans
        (``destroyWindow`` en ``destroySubWindows``). In de plugin wordt deze methode nergens aangeroepen.
        """
        self.setMouseTracking(False)
        self.viewport().removeEventFilter(self)
        super(VariantenTable, self).destroy(event)
        event.accept()

    def eventFilter(self, widget, event):
        """Volg de muis over de tabel en houd bij welke rij eronder ligt.

        Bij een muisbeweging over een andere rij wordt ``hover_exit`` voor de vorige en ``hover_enter`` voor de
        nieuwe rij aangeroepen. Verlaat de muis de tabel, dan wordt ook ``hoverExitAllRows`` afgegeven.

        Parameters
        ----------
        widget : QObject
            Object waar de gebeurtenis voor bestemd is; alleen de viewport van de tabel wordt gevolgd.
        event : QEvent
            De gebeurtenis.

        Returns
        -------
        bool
            Uitkomst van ``QTableView.eventFilter``.

        Notes
        -----
        De controle ``row == 0 and ... row > rowCount()`` kan nooit waar zijn. Staat de muis onder de laatste
        rij, dan is het rijnummer -1; ``hover_enter`` en ``hover_exit`` slaan negatieve rijnummers over.
        """
        if widget is self.viewport():
            if QEvent is None:
                return QTableView.eventFilter(self, widget, event)
            elif event.type() == QEvent.MouseMove:
                row = self.indexAt(event.pos()).row()
                if row == 0 and self.model() and row > self.model().rowCount():
                    row = None
            elif event.type() == QEvent.Leave:
                row = None
                self.hoverExitAllRows.emit()
            else:
                row = self._last_hovered_row

            if row != self._last_hovered_row:
                if self._last_hovered_row is not None:
                    try:
                        self.hover_exit(self._last_hovered_row)
                        # self.hoverExitRow.emit(self._last_hovered_row)
                    except IndexError:
                        log.warning("Hover row index %s out of range", self._last_hovered_row)
                if row is not None:
                    try:
                        self.hover_enter(row)
                        # self.hoverEnterRow.emit(row)
                    except IndexError:
                        (log.warning("Hover row index %s out of range", row),)
                self._last_hovered_row = row

        return QTableView.eventFilter(self, widget, event)

    def hover_exit(self, row_nr):
        """Zet ``hover`` van een rij uit en maak de kleur weer doorzichtiger.

        De alpha van de kleur gaat naar 80, behalve bij de gekozen variant.

        Parameters
        ----------
        row_nr : int
            Rijnummer in het model; negatieve nummers worden overgeslagen.

        Returns
        -------
        None
        """
        if row_nr >= 0:
            item = self.model().rows[row_nr]
            item.hover.value = False
            if not item.active.value:
                item.color.value = list(item.color.value)[:3] + [80]

    def hover_enter(self, row_nr):
        """Zet ``hover`` van een rij aan en maak de kleur minder doorzichtig.

        De alpha van de kleur gaat naar 200, behalve bij de gekozen variant.

        Parameters
        ----------
        row_nr : int
            Rijnummer in het model; negatieve nummers worden overgeslagen.

        Returns
        -------
        None
        """
        if row_nr >= 0:
            item = self.model().rows[row_nr]
            item.hover.value = True
            if not item.active.value:
                item.color.value = list(item.color.value)[:3] + [200]

    def setModel(self, model):
        """Koppel een model aan de tabel en zet kolombreedtes, rijhoogte en tooltips van de kolomkoppen.

        De rijhoogte komt uit ``model.row_height`` als het model die heeft, de tooltips uit
        ``column_tooltip`` van de kolommen. Fouten bij rijhoogte en tooltips worden genegeerd.

        Parameters
        ----------
        model : QAbstractItemModel
            Tabelmodel met de methode ``set_column_sizes_on_view``.

        Returns
        -------
        None
        """
        super(VariantenTable, self).setModel(model)

        self.resizeColumnsToContents()
        self.model().set_column_sizes_on_view(self)
        # set row height from model if provided
        try:
            row_height = getattr(self.model(), "row_height", None)
            if row_height:
                # default section size influences the vertical header (row heights)
                self.verticalHeader().setDefaultSectionSize(int(row_height))
        except Exception:
            # ignore if the view or model doesn't support this attribute
            pass
        # ensure header tooltips are present on the view header; some Qt versions
        # do not query headerData with ToolTipRole automatically for model-based
        # views. We explicitly set headerData for Qt.ToolTipRole so the header
        # shows the tooltip.
        try:
            for col_nr in range(0, self.model().columnCount()):
                tooltip = getattr(self.model().columns[col_nr], "column_tooltip", None)
                if tooltip:
                    self.model().setHeaderData(col_nr, Qt.Horizontal, tooltip, Qt.ToolTipRole)
        except Exception:
            pass


class StartpointTreeWidget(QTreeView):
    """Boom met de startpunten, gegroepeerd per gebied.

    Een klik in de eerste kolom zet ``selected`` van de rij aan of uit; de rij onder de muis krijgt
    ``hover``.

    Parameters
    ----------
    parent : QWidget, optional
        Bovenliggend venster.
    startpoint_model : AreaTreeModel, optional
        Boommodel met de startpunten; standaard een nieuw, leeg ``AreaTreeModel``.
    on_select : callable, optional
        Wordt bewaard in ``self.on_select``, maar in deze klasse niet aangeroepen.

    Attributes
    ----------
    hoverExitAll : pyqtSignal
        Wordt afgegeven als de muis de boom verlaat.
    """

    # hoverExitIndex = pyqtSignal(QModelIndex)
    hoverExitAll = pyqtSignal()  # exit the whole widget
    # hoverEnterIndex = pyqtSignal(QModelIndex)

    def __init__(self, parent=None, startpoint_model=None, on_select=None):
        super(StartpointTreeWidget, self).__init__(parent)
        self.on_select = on_select

        self._last_hovered_item = None

        if startpoint_model is None:
            startpoint_model = AreaTreeModel()
        self.setModel(startpoint_model)

        # set signals
        self.clicked.connect(self.click_leaf)

        self.setMouseTracking(True)
        self.viewport().installEventFilter(self)

        # set other
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)

    def closeEvent(self, event):
        """Koppel de signalen los, verwijder het gebeurtenisfilter en accepteer het sluiten.

        Parameters
        ----------
        event : QCloseEvent
            Gebeurtenis die het sluiten in gang zet.

        Returns
        -------
        None
        """
        self.clicked.disconnect(self.click_leaf)
        self.setMouseTracking(False)
        self.viewport().removeEventFilter(self)
        super(StartpointTreeWidget, self).closeEvent(event)
        event.accept()

    def click_leaf(self, index):
        """Zet ``selected`` van de aangeklikte rij aan of uit.

        Parameters
        ----------
        index : QModelIndex
            Index van de aangeklikte cel; alleen een klik in de eerste kolom heeft effect.

        Returns
        -------
        None
        """
        if index.column() == 0:
            item = self.model().data(index, Qt.UserRole)
            if item.area.get("selected"):
                # deselect
                self.model().setDataItemKey(item, "selected", Qt.Unchecked)
            else:
                # select
                self.model().setDataItemKey(item, "selected", Qt.Checked)

    def eventFilter(self, widget, event):
        """Volg de muis over de boom en houd bij welke rij eronder ligt.

        Bij een muisbeweging over een andere rij wordt ``hover_exit`` voor de vorige en ``hover_enter`` voor de
        nieuwe rij aangeroepen. Verlaat de muis de boom, dan wordt ook ``hoverExitAll`` afgegeven.

        Parameters
        ----------
        widget : QObject
            Object waar de gebeurtenis voor bestemd is; alleen de viewport van de boom wordt gevolgd.
        event : QEvent
            De gebeurtenis.

        Returns
        -------
        bool
            Uitkomst van ``QTreeView.eventFilter``.
        """
        if widget is self.viewport():
            if QEvent is None:
                return QTreeView.eventFilter(self, widget, event)
            elif event.type() == QEvent.MouseMove:
                index = self.indexAt(event.pos())
                if not index.isValid():
                    index = None
            elif event.type() == QEvent.Leave:
                index = None
                self.hoverExitAll.emit()
            else:
                index = self._last_hovered_item

            if index != self._last_hovered_item:
                if self._last_hovered_item is not None:
                    try:
                        # self.hoverExitIndex.emit(self._last_hovered_item)
                        self.hover_exit(self._last_hovered_item)
                    except IndexError:
                        log.warning("Hover row index %s out of range", self._last_hovered_item)

                if index is not None:
                    try:
                        self.hover_enter(index)
                        # self.hoverEnterIndex.emit(index)
                    except IndexError:
                        (log.warning("Hover row index %s out of range", index.row()),)
                self._last_hovered_item = index

        return QTreeView.eventFilter(self, widget, event)

    def hover_exit(self, index):
        """Zet ``hover`` van een rij uit.

        Parameters
        ----------
        index : QModelIndex
            Index van de rij waar de muis vanaf gaat.

        Returns
        -------
        None
        """
        item = index.internalPointer()
        self.model().setDataItemKey(item, "hover", Qt.Unchecked)

    def hover_enter(self, index):
        """Zet ``hover`` van een rij aan.

        Parameters
        ----------
        index : QModelIndex
            Index van de rij waar de muis op komt.

        Returns
        -------
        None

        Notes
        -----
        Zet de waarde ``True``, terwijl ``hover_exit`` ``Qt.Unchecked`` zet en ``LeggerTreeWidget`` hier
        ``Qt.Checked`` gebruikt.
        """
        item = index.internalPointer()
        self.model().setDataItemKey(item, "hover", True)

    def setModel(self, model):
        """Koppel een model aan de boom en zet kolombreedtes en tooltips van de kolomkoppen.

        De tooltip per kolom komt uit ``header_tooltip`` in ``model.headers`` en anders uit ``column_tooltip``
        in ``model.columns``. Fouten bij het zetten van de tooltips worden genegeerd.

        Parameters
        ----------
        model : QAbstractItemModel
            Boommodel met de methode ``set_column_sizes_on_view``.

        Returns
        -------
        None
        """
        super(StartpointTreeWidget, self).setModel(model)

        self.model().set_column_sizes_on_view(self)
        # ensure header tooltips are set for tree model
        try:
            for col_nr in range(0, self.model().columnCount()):
                tooltip = None
                # tree models use `headers` with 'header_tooltip'
                try:
                    tooltip = self.model().headers[col_nr].get("header_tooltip")
                except Exception:
                    # fall back to columns with column_tooltip
                    try:
                        tooltip = getattr(self.model().columns[col_nr], "column_tooltip", None)
                    except Exception:
                        tooltip = None
                if tooltip:
                    self.model().setHeaderData(col_nr, Qt.Horizontal, tooltip, Qt.ToolTipRole)
        except Exception:
            pass


class LeggerTreeWidget(QTreeView):
    """Boom met het netwerk van hydrovakken.

    Een klik in de eerste kolom zet ``selected`` van het hydrovak aan of uit; de rij onder de muis krijgt
    ``hover``. Een klik op de kop van de eerste kolom klapt de hele boom in of uit.

    Parameters
    ----------
    parent : QWidget, optional
        Bovenliggend venster.
    legger_model : LeggerTreeModel, optional
        Boommodel met de hydrovakken; standaard een nieuw, leeg ``LeggerTreeModel``.

    Attributes
    ----------
    hoverExitAll : pyqtSignal
        Wordt afgegeven als de muis de boom verlaat.
    """

    # hoverExitIndex = pyqtSignal(QModelIndex)
    hoverExitAll = pyqtSignal()  # exit the whole widget
    # hoverEnterIndex = pyqtSignal(QModelIndex)

    def __init__(self, parent=None, legger_model: LeggerTreeModel = None):
        super(LeggerTreeWidget, self).__init__(parent)

        self._last_hovered_item = None

        if legger_model is None:
            legger_model = LeggerTreeModel()
        self.setModel(legger_model)

        # set signals
        self.clicked.connect(self.click_leaf)
        # self.Resized.connect(self.on_resize)

        self.setMouseTracking(True)
        self.viewport().installEventFilter(self)

        # set other
        self.setAlternatingRowColors(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)

        self.header().sectionClicked.connect(self.on_header_click)
        self.header().setSectionsClickable(True)

    def on_header_click(self, column):
        """Klap de hele boom in of uit bij een klik op de kop van de eerste kolom.

        Parameters
        ----------
        column : int
            Nummer van de aangeklikte kolom; alleen kolom 0 heeft effect.

        Returns
        -------
        None

        Notes
        -----
        Als ``model.allCollapsed`` waar is wordt de boom ingeklapt, anders uitgeklapt; daarna wordt de waarde
        omgedraaid. ``allCollapsed`` geeft dus aan wat de volgende klik doet, niet de huidige toestand.
        """
        if column == 0:
            if self.model().allCollapsed:
                self.collapseAll()
            else:
                self.expandAll()

            self.model().allCollapsed = not self.model().allCollapsed

    def closeEvent(self, event):
        """Koppel de signalen los, verwijder het gebeurtenisfilter en accepteer het sluiten.

        Parameters
        ----------
        event : QCloseEvent
            Gebeurtenis die het sluiten in gang zet.

        Returns
        -------
        None

        Notes
        -----
        Anders dan in ``StartpointTreeWidget`` wordt ``closeEvent`` van de bovenliggende klasse niet aangeroepen.
        """
        self.clicked.disconnect(self.click_leaf)
        self.header().sectionClicked.disconnect(self.on_header_click)
        self.setMouseTracking(False)
        self.viewport().removeEventFilter(self)
        # super(LeggerTreeWidget, self).closeEvent(event)
        event.accept()

    def resizeEvent(self, e: QtGui.QResizeEvent) -> None:
        """Pas de kolombreedtes aan als de boom van grootte verandert.

        Parameters
        ----------
        e : QResizeEvent
            Gebeurtenis met de oude en de nieuwe grootte.

        Returns
        -------
        None
        """
        super().resizeEvent(e)
        self.do_resize()

    def do_resize(self):
        """Verdeel de kolombreedtes over de huidige breedte van de boom, als er een model is."""
        if self.model() is None:
            return
        width = self.width()
        self.model().set_column_sizes_on_view(self, width=width)

    def click_leaf(self, index):
        """Zet ``selected`` van het aangeklikte hydrovak aan of uit.

        Parameters
        ----------
        index : QModelIndex
            Index van de aangeklikte cel; alleen een klik in de eerste kolom heeft effect.

        Returns
        -------
        None

        Notes
        -----
        Pseudovakken (``soort_vak`` 3 en 4) kunnen niet worden geselecteerd.
        """
        if index.column() == 0:
            item = self.model().data(index, Qt.UserRole)
            if item.hydrovak.get("soort_vak") in [3, 4]:
                return

            if item.hydrovak.get("selected"):
                # deselect
                self.model().setDataItemKey(item, "selected", Qt.Unchecked)
            else:
                # select
                self.model().setDataItemKey(item, "selected", Qt.Checked)

    def eventFilter(self, widget, event):
        """Volg de muis over de boom en houd bij welke rij eronder ligt.

        Bij een muisbeweging over een andere rij wordt ``hover_exit`` voor de vorige en ``hover_enter`` voor de
        nieuwe rij aangeroepen. Verlaat de muis de boom, dan wordt ook ``hoverExitAll`` afgegeven.

        Parameters
        ----------
        widget : QObject
            Object waar de gebeurtenis voor bestemd is; alleen de viewport van de boom wordt gevolgd.
        event : QEvent
            De gebeurtenis.

        Returns
        -------
        bool
            Uitkomst van ``QTreeView.eventFilter``.
        """
        if widget is self.viewport():
            if QEvent is None:
                return QTreeView.eventFilter(self, widget, event)
            elif event.type() == QEvent.MouseMove:
                index = self.indexAt(event.pos())
                if not index.isValid():
                    index = None
            elif event.type() == QEvent.Leave:
                index = None
                self.hoverExitAll.emit()
            else:
                index = self._last_hovered_item

            if index != self._last_hovered_item:
                if self._last_hovered_item is not None:
                    try:
                        # self.hoverExitIndex.emit(self._last_hovered_item)
                        self.hover_exit(self._last_hovered_item)
                    except IndexError:
                        log.warning("Hover row index %s out of range", self._last_hovered_item)

                if index is not None:
                    try:
                        self.hover_enter(index)
                        # self.hoverEnterIndex.emit(index)
                    except IndexError:
                        (log.warning("Hover row index %s out of range", index.row()),)
                self._last_hovered_item = index

        return QTreeView.eventFilter(self, widget, event)

    def hover_exit(self, index):
        """Zet ``hover`` van een rij uit.

        Parameters
        ----------
        index : QModelIndex
            Index van de rij waar de muis vanaf gaat.

        Returns
        -------
        None
        """
        item = index.internalPointer()
        self.model().setDataItemKey(item, "hover", Qt.Unchecked)

    def hover_enter(self, index):
        """Zet ``hover`` van een rij aan.

        Parameters
        ----------
        index : QModelIndex
            Index van de rij waar de muis op komt.

        Returns
        -------
        None
        """
        item = index.internalPointer()
        self.model().setDataItemKey(item, "hover", Qt.Checked)

    def setModel(self, model):
        """Koppel een model aan de boom en zet kolombreedtes en tooltips van de kolomkoppen.

        De tooltip per kolom komt uit ``header_tooltip`` in ``model.headers`` en anders uit ``column_tooltip``
        in ``model.columns``. Fouten bij het zetten van de tooltips worden genegeerd.

        Parameters
        ----------
        model : QAbstractItemModel
            Boommodel met de methode ``set_column_sizes_on_view``.

        Returns
        -------
        None
        """
        super(LeggerTreeWidget, self).setModel(model)

        self.model().set_column_sizes_on_view(self)
        # ensure header tooltips are set for tree model
        try:
            for col_nr in range(0, self.model().columnCount()):
                tooltip = None
                try:
                    tooltip = self.model().headers[col_nr].get("header_tooltip")
                except Exception:
                    try:
                        tooltip = getattr(self.model().columns[col_nr], "column_tooltip", None)
                    except Exception:
                        tooltip = None
                if tooltip:
                    self.model().setHeaderData(col_nr, Qt.Horizontal, tooltip, Qt.ToolTipRole)
        except Exception:
            pass
