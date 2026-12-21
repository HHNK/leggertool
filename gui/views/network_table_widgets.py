"""Tabel en bomen van het netwerkvenster: de profielvarianten, de startpunten en het netwerk van hydrovakken."""

import logging

from qgis.PyQt import QtGui, QtWidgets
from qgis.PyQt.QtCore import QEvent, QModelIndex, QPersistentModelIndex, Qt, pyqtSignal
from qgis.PyQt.QtWidgets import QTableView, QTreeView

from legger.gui.qt_models.area_tree import AreaTreeModel
from legger.gui.qt_models.legger_tree import LeggerTreeModel

log = logging.getLogger("legger." + __name__)


def last_hovered_index(persistent_index):
    """Geef de index van de rij waar de muis het laatst op stond, als die rij nog bestaat.

    De bomen bewaren die rij als ``QPersistentModelIndex``: Qt maakt zo'n index ongeldig als de rij uit
    het model verdwijnt, bijvoorbeeld als de boom opnieuw wordt opgebouwd.

    Parameters
    ----------
    persistent_index : QPersistentModelIndex or None
        De bewaarde index.

    Returns
    -------
    QModelIndex or None
        De index, of ``None`` als er geen rij is bewaard of de rij niet meer bestaat.
    """
    if persistent_index is None or not persistent_index.isValid():
        return None
    return QModelIndex(persistent_index)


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

    hoverExitAllRows = pyqtSignal()  # exit the whole widget

    def __init__(self, parent=None, variant_model=None):
        super(VariantenTable, self).__init__(parent)

        self._last_hovered_row = None

        if variant_model is not None:
            self.setModel(variant_model)

        self.setMouseTracking(True)
        self.viewport().installEventFilter(self)

        self.setStyleSheet("QTableView::item:hover{background-color:#FFFF00;}")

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
        Staat de muis onder de laatste rij, dan is het rijnummer -1; ``hover_enter`` en ``hover_exit`` slaan
        negatieve rijnummers over.
        """
        if widget is self.viewport():
            if event.type() == QEvent.MouseMove:
                row = self.indexAt(event.pos()).row()
            elif event.type() == QEvent.Leave:
                row = None
                self.hoverExitAllRows.emit()
            else:
                row = self._last_hovered_row

            if row != self._last_hovered_row:
                if self._last_hovered_row is not None:
                    try:
                        self.hover_exit(self._last_hovered_row)
                    except IndexError:
                        log.warning("Hover row index %s out of range", self._last_hovered_row)
                if row is not None:
                    try:
                        self.hover_enter(row)
                    except IndexError:
                        log.warning("Hover row index %s out of range", row)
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
        """Koppel een model aan de tabel en zet kolombreedtes en rijhoogte.

        De rijhoogte komt uit ``model.row_height`` als het model die heeft; een fout daarbij wordt
        genegeerd. Tooltips van de kolomkoppen komen uit ``headerData`` van het model.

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

    hoverExitAll = pyqtSignal()  # exit the whole widget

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
            # een rij die intussen uit het model is verdwenen, telt niet meer als laatste rij
            last_index = last_hovered_index(self._last_hovered_item)
            if event.type() == QEvent.MouseMove:
                index = self.indexAt(event.pos())
                if not index.isValid():
                    index = None
            elif event.type() == QEvent.Leave:
                index = None
                self.hoverExitAll.emit()
            else:
                index = last_index

            if index != last_index:
                if last_index is not None:
                    try:
                        self.hover_exit(last_index)
                    except IndexError:
                        log.warning("Hover row index %s out of range", last_index.row())

                if index is not None:
                    try:
                        self.hover_enter(index)
                    except IndexError:
                        log.warning("Hover row index %s out of range", index.row())
                self._last_hovered_item = QPersistentModelIndex(index) if index is not None else None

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
        """Koppel een model aan de boom en zet de kolombreedtes.

        Tooltips van de kolomkoppen zet deze methode niet; die komen uit ``headerData`` van het model, als
        het model ze geeft.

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

    hoverExitAll = pyqtSignal()  # exit the whole widget

    def __init__(self, parent=None, legger_model: LeggerTreeModel = None):
        super(LeggerTreeWidget, self).__init__(parent)

        self._last_hovered_item = None

        if legger_model is None:
            legger_model = LeggerTreeModel()
        self.setModel(legger_model)

        # set signals
        self.clicked.connect(self.click_leaf)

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
            # een rij die intussen uit het model is verdwenen, telt niet meer als laatste rij
            last_index = last_hovered_index(self._last_hovered_item)
            if event.type() == QEvent.MouseMove:
                index = self.indexAt(event.pos())
                if not index.isValid():
                    index = None
            elif event.type() == QEvent.Leave:
                index = None
                self.hoverExitAll.emit()
            else:
                index = last_index

            if index != last_index:
                if last_index is not None:
                    try:
                        self.hover_exit(last_index)
                    except IndexError:
                        log.warning("Hover row index %s out of range", last_index.row())

                if index is not None:
                    try:
                        self.hover_enter(index)
                    except IndexError:
                        log.warning("Hover row index %s out of range", index.row())
                self._last_hovered_item = QPersistentModelIndex(index) if index is not None else None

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
        """Koppel een model aan de boom en zet de kolombreedtes.

        Tooltips van de kolomkoppen zet deze methode niet; die komen uit ``headerData`` van het model, als
        het model ze geeft.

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
