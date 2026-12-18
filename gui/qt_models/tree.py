"""Basisklassen voor boommodellen in Qt."""

from PyQt5.QtWidgets import QTreeView
from qgis.PyQt import QtCore
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QBrush

from legger.gui.formats import transform_none, try_round

CHECKBOX_FIELD = 1
INDICATION_HOVER = 2
INDICATION_HOVER_FUNCTION = 3


class BaseTreeItem(object):
    """Knoop in een boom: levert de gegevens per rij en kolom en houdt ouder en kinderen bij.

    Parameters
    ----------
    data_item : object
        Gegevensobject van de knoop, met de methoden ``data``, ``setData`` en ``get``; ``None``
        voor de wortel.
    parent : BaseTreeItem or None
        Ouder van de knoop.
    headers : sequence of dict, optional
        Kolomdefinities; standaard een lege lijst.
    """

    def __init__(self, data_item, parent, headers=None):

        if headers is None:
            headers = []
        self.headers = headers
        self.data_item = data_item
        self.parent_item = parent
        self.childs = []

    def __repr__(self):
        """Geef een korte omschrijving met het gegevensobject en het aantal kinderen.

        Returns
        -------
        str
            De omschrijving.
        """
        return "%s - %i childs" % (self.data_item, len(self.childs))

    def appendChild(self, item):
        """Voeg een kind achteraan toe en zet deze knoop als ouder van het kind.

        Parameters
        ----------
        item : BaseTreeItem
            Het kind.
        """
        self.childs.append(item)
        if item.parent() != self:
            item.setParent(self)

    def insertChild(self, index, item):
        """Voeg een kind in op een positie en zet deze knoop als ouder van het kind.

        Parameters
        ----------
        index : int
            Positie in de lijst met kinderen.
        item : BaseTreeItem
            Het kind.
        """
        self.childs.insert(index, item)
        if item.parent() != self:
            item.setParent(self)

    def clearChilds(self):
        """Verwijder alle kinderen van deze knoop."""
        self.childs = []

    def setParent(self, parent_item):
        """Zet de ouder van deze knoop.

        Parameters
        ----------
        parent_item : BaseTreeItem
            De nieuwe ouder.

        Notes
        -----
        Staat deze knoop nog niet bij de kinderen van de nieuwe ouder, dan roept de code
        ``self.appendChild(self)`` aan: de knoop komt dan in zijn eigen lijst met kinderen en niet in
        die van de ouder.
        """
        self.parent_item = parent_item
        if self not in parent_item.childs:
            self.appendChild(self)

    def child(self, row):
        """Geef het kind op een rij.

        Parameters
        ----------
        row : int
            Rijnummer onder deze knoop.

        Returns
        -------
        BaseTreeItem
            Het kind.
        """
        return self.childs[row]

    def childCount(self):
        """Geef het aantal kinderen.

        Returns
        -------
        int
            Aantal kinderen.
        """
        return len(self.childs)

    def columnCount(self):
        """Geef het aantal kolommen.

        Returns
        -------
        int
            Aantal kolomdefinities.
        """
        return len(self.headers)

    def data(self, column, qvalue=False):
        """Geef de waarde van een kolom, afgerond als de kolomdefinitie ``round`` heeft.

        Parameters
        ----------
        column : int
            Kolomnummer.
        qvalue : bool, optional
            Bij ``True`` de waarde in een vorm voor Qt (vinkstatus bij aanvinkvelden).

        Returns
        -------
        object
            De waarde. Voor de wortel (zonder gegevensobject) ``"root"`` in kolom 0, een lege tekst
            in kolom 1 en anders ``None``.
        """
        if self.data_item is None:
            if column == 0:
                return "root"
            if column == 1:
                return ""
        else:
            value = self.data_item.data(column, qvalue)
            if self.headers[column].get("round") is not None:
                value = try_round(value, self.headers[column].get("round"))
            return value

        return None

    def setData(self, column, value, role, signal=True):
        """Zet de waarde van een kolom op het gegevensobject.

        Parameters
        ----------
        column : int
            Kolomnummer.
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole
            Doorgegeven aan het gegevensobject.
        signal : bool, optional
            Niet gebruikt.

        Returns
        -------
        bool
            Wat het gegevensobject teruggeeft: of de waarde is veranderd.
        """
        ret = self.data_item.setData(column, value, role)
        # if signal and ret:
        #     if self.item.model:
        #         index = self.item.model.index(
        #             self.item.get_row_nr(), self.field.column_nr)
        #         self.item.model.dataChanged.emit(index, index)
        return ret

    def icon(self):
        """Geef het pictogram van de knoop.

        Returns
        -------
        QIcon
            Het pictogram uit het gegevensobject.
        """
        return self.data_item.get("icon")

    def parent(self):
        """Geef de ouder van de knoop.

        Returns
        -------
        BaseTreeItem or None
            De ouder.
        """
        return self.parent_item

    def row(self):
        """Geef het rijnummer van de knoop onder zijn ouder.

        Returns
        -------
        int
            Het rijnummer; 0 als de knoop geen ouder heeft.
        """
        if self.parent_item:
            return self.parent_item.childs.index(self)
        return 0


class BaseTreeModel(QtCore.QAbstractItemModel):
    """Basis voor boommodellen.

    Parameters
    ----------
    parent : QObject, optional
        Ouder voor Qt.
    root_item : BaseTreeItem, optional
        Wortel van de boom; zonder opgave wordt een lege wortel van ``item_class`` gemaakt.
    item_class : type, optional
        Klasse van de knopen.
    headers : sequence of dict, optional
        Kolomdefinities. Gebruikte sleutels: ``field`` (veldnaam), ``header`` (koptekst),
        ``header_tooltip``, ``column_width`` (standaard 70, minimaal 10), ``show``, ``field_type``,
        ``round``, ``single_selection``, ``default`` en ``hover_function``.
    """

    def __init__(self, parent=None, root_item=None, item_class=BaseTreeItem, headers=None):
        super(BaseTreeModel, self).__init__(parent)

        if headers is None:
            headers = []

        self.headers = headers
        self.headers_dict = dict([(h["field"], h) for h in headers])
        # allow smaller column widths (some headers define small values like 10 or 15)
        # use a sensible minimum (10) rather than forcing 70 as minimum
        self.total_width = sum([max(h.get("column_width", 70), 10) for h in headers if h.get("show", True)])

        self.item_class = item_class
        if root_item:
            self.rootItem = root_item
        else:
            self.rootItem = item_class(None, None)
        self.parents = {0: self.rootItem}
        self.tree_widget = None

    def setTreeWidget(self, widget):
        """Bewaar een verwijzing naar de boomweergave, zodat de toestand ervan opgevraagd kan worden.

        Parameters
        ----------
        widget : QTreeView
            De boomweergave.
        """
        self.tree_widget = widget

    def columnCount(self, parent=None):
        """Geef het aantal kolommen (verplichte functie van ``QAbstractItemModel``).

        Parameters
        ----------
        parent : QModelIndex, optional
            Index van een rij.

        Returns
        -------
        int
            Aantal kolommen van de knoop achter ``parent``, of van het model als ``parent`` ontbreekt
            of ongeldig is.
        """
        if parent and parent.isValid():
            return parent.internalPointer().columnCount()
        else:
            return len(self.headers)

    def data(self, index, role):
        """Geef de gegevens van een veld (verplichte functie van ``QAbstractItemModel``).

        Parameters
        ----------
        index : QModelIndex
            Index van rij en veld.
        role : Qt.ItemDataRole
            Soort gegevens dat gevraagd wordt (waarde of opmaak).

        Returns
        -------
        object
            De waarde voor de rol, of ``None`` als de rol niet wordt ondersteund. Velden met een
            aanwijzing (``INDICATION_HOVER`` en ``INDICATION_HOVER_FUNCTION``) tonen ``"*"`` als ze
            een waarde hebben en geven de tekst als tooltip. Bij ``UserRole`` komt de knoop zelf terug.

        Notes
        -----
        Bij ``BackgroundRole`` komt altijd een rode kwast terug; subklassen overschrijven deze methode.
        """
        if not index.isValid():
            return None

        item = index.internalPointer()
        if role == QtCore.Qt.DisplayRole:
            if self.headers[index.column()].get("field_type") in (INDICATION_HOVER, INDICATION_HOVER_FUNCTION):
                if item.data(index.column()):
                    return "*"
                else:
                    return None
            elif self.headers[index.column()].get("field_type") != CHECKBOX_FIELD:
                return item.data(index.column())
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter
        elif role == Qt.CheckStateRole:
            if self.headers[index.column()].get("field_type") == CHECKBOX_FIELD:
                return item.data(index.column(), qvalue=True)
            else:
                return None
        elif role == Qt.BackgroundRole:
            return QBrush(Qt.red)
            # return QBrush(Qt.transparent)
        # elif role == QtCore.Qt.DecorationRole and index.column() == 0:
        #     return item.icon()
        elif role == Qt.ToolTipRole:
            if self.headers[index.column()].get("field_type") == INDICATION_HOVER:
                return item.data(index.column())
            elif self.headers[index.column()].get("field_type") == INDICATION_HOVER_FUNCTION:
                return self.headers[index.column()].get("hover_function")(item, index.column())
        elif role == QtCore.Qt.UserRole:
            if item:
                return item
        return None

    def setData(self, index, value, role=Qt.DisplayRole, signal=True):
        """Zet de waarde van een veld en verstuur de signalen (verplichte functie van ``QAbstractItemModel``).

        Is de kolom een ``single_selection`` en wordt het veld aangevinkt, dan gaat het vinkje in
        alle andere rijen van die kolom uit. Na een wijziging wordt ``data_change_post_process``
        aangeroepen.

        Parameters
        ----------
        index : QModelIndex
            Index van rij en veld.
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole, optional
            Doorgegeven aan de knoop; er wordt niet op gecontroleerd.
        signal : bool, optional
            Bij ``True`` wordt ``dataChanged`` verstuurd als de waarde is veranderd.

        Returns
        -------
        bool or None
            Of de waarde is veranderd; ``None`` bij een ongeldige index.
        """
        if not index.isValid():
            return None

        item = index.internalPointer()

        # dataChanged.emit is done within the ItemField, triggered by setting the value
        # todo: add check on Qt Role
        changed = item.setData(index.column(), value, role)
        if changed:
            if self.headers[index.column()].get("single_selection") and value in [True, Qt.Checked]:
                self.set_column_value(index.column(), Qt.Unchecked, skip=index)
            # hook to implement custom logic
            self.data_change_post_process(index, index)

            if signal:
                self.dataChanged.emit(index, index)
        return changed

    def get_column_nr(self, key):
        """Geef het kolomnummer van een veldnaam.

        Parameters
        ----------
        key : str
            Veldnaam.

        Returns
        -------
        int
            Het kolomnummer.

        Raises
        ------
        ValueError
            Als de veldnaam niet in de kolomdefinities staat.
        """
        header = self.headers_dict.get(key)
        column_nr = self.headers.index(header)
        return column_nr

    def setDataItemKey(self, item, key, value, role=Qt.DisplayRole, signal=True):
        """Zet de waarde van een veld van een knoop op basis van de veldnaam.

        Parameters
        ----------
        item : BaseTreeItem
            Knoop waarvan het veld wordt gewijzigd.
        key : str
            Veldnaam.
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole, optional
            Soort gegevens dat gezet wordt.
        signal : bool, optional
            Of ``dataChanged`` wordt verstuurd.

        Raises
        ------
        ValueError
            Als de veldnaam niet in de kolomdefinities staat.
        """
        try:
            column_nr = self.get_column_nr(key)
        except ValueError:
            raise ValueError("Key {} niet gevonden in kolom configuratie".format(key))
        index = self.createIndex(item.row(), column_nr, item)
        self.setData(index, value, role, signal)

    def set_column_value(self, column, value, skip=None, signal=True):
        """Zet alle waarden in een kolom op dezelfde waarde.

        Parameters
        ----------
        column : int or str
            Kolomnummer of veldnaam.
        value : object
            Nieuwe waarde voor de kolom.
        skip : QModelIndex, optional
            Index van de knoop die wordt overgeslagen.
        signal : bool, optional
            Of ``dataChanged`` per gewijzigd veld wordt verstuurd.

        Returns
        -------
        bool
            Of er velden zijn gewijzigd.

        Notes
        -----
        Binnen één niveau wordt ``changed`` per kind overschreven; de returnwaarde zegt daardoor
        alleen iets over het laatst behandelde kind en de knopen daaronder.
        """
        if type(column) is not int:
            column = self.headers.index(self.headers_dict.get(column))

        def loop_nodes(node):
            """Zet de waarde bij alle knopen onder ``node``, recursief.

            Parameters
            ----------
            node : BaseTreeItem
                Knoop waarvan de kinderen worden doorlopen.

            Returns
            -------
            bool
                Of er iets is gewijzigd (zie de opmerking bij ``set_column_value``).
            """
            changed = False
            for child in node.childs:
                index = self.createIndex(child.row(), column, child)
                if index != skip:
                    changed = self.setData(index, value, signal=signal)

                if child.childCount() > 0:
                    changed_child = loop_nodes(child)
                    changed = changed or changed_child
            return changed

        changed = loop_nodes(self.parents[0])
        return changed

    def setNewTree(self, root_children):
        """Vervang de boom door een nieuwe boom.

        Parameters
        ----------
        root_children : list of BaseTreeItem
            Kinderen van de wortel.

        Notes
        -----
        ``beginInsertRows`` krijgt als laatste rij ``len(root_children)`` mee, één meer dan het
        laatste rijnummer.
        """
        self.clear()
        self.beginInsertRows(QtCore.QModelIndex(), 0, len(root_children))
        for child in root_children:
            self.rootItem.appendChild(child)
        self.endInsertRows()

    def flags(self, index):
        """Geef de vlaggen van een veld (verplichte functie van ``QAbstractItemModel``).

        Parameters
        ----------
        index : QModelIndex
            Index van knoop en veld.

        Returns
        -------
        Qt.ItemFlags
            Vlaggen; aanvinkvelden zijn aanvinkbaar en bewerkbaar.
        """
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.headers[index.column()].get("field_type") == CHECKBOX_FIELD:
            flags |= Qt.ItemIsUserCheckable | Qt.ItemIsEditable

        return flags

    def clear(self):
        """Maak de boom leeg.

        Notes
        -----
        ``beginRemoveRows`` krijgt als laatste rij het aantal kinderen mee, één meer dan het laatste
        rijnummer.
        """
        self.beginRemoveRows(QtCore.QModelIndex(), 0, self.rootItem.childCount())
        self.rootItem.clearChilds()
        self.endRemoveRows()

    def headerData(self, column, orientation, role):
        """Geef de koptekst van een kolom; alleen voor horizontale koppen.

        Parameters
        ----------
        column : int
            Kolomnummer.
        orientation : Qt.Orientation
            ``Qt.Horizontal`` of ``Qt.Vertical``.
        role : Qt.ItemDataRole
            Soort gegevens dat gevraagd wordt.

        Returns
        -------
        str or None
            De koptekst (``header``, anders de veldnaam) bij een horizontale kop en ``DisplayRole``;
            anders ``None``.
        """
        if orientation == QtCore.Qt.Horizontal and role == QtCore.Qt.DisplayRole:
            try:
                return self.headers[column].get("header", self.headers[column]["field"])
            except IndexError:
                pass
        return None

    def index(self, row, column, parent):
        """Maak een index voor een veld van een knoop.

        Parameters
        ----------
        row : int
            Rijnummer onder de ouder.
        column : int
            Kolomnummer.
        parent : QModelIndex
            Index van de ouder; een ongeldige index staat voor de wortel.

        Returns
        -------
        QModelIndex
            Index van het veld; een lege index als de rij of kolom niet bestaat.
        """
        if not self.hasIndex(row, column, parent):
            return QtCore.QModelIndex()

        if not parent.isValid():
            parentItem = self.rootItem
        else:
            parentItem = parent.internalPointer()

        childItem = parentItem.child(row)
        if childItem:
            return self.createIndex(row, column, childItem)
        else:
            return QtCore.QModelIndex()

    def parent(self, index):
        """Geef de index van de ouder van een knoop.

        Parameters
        ----------
        index : QModelIndex
            Index van de knoop.

        Returns
        -------
        QModelIndex
            Index van de ouder; een lege index als de index ongeldig is, als er geen ouder is of als
            de ouder de wortel is.
        """
        if not index.isValid():
            return QtCore.QModelIndex()

        childItem = index.internalPointer()
        if not childItem:
            return QtCore.QModelIndex()

        parentItem = childItem.parent()

        if transform_none(parentItem) is None:
            return QtCore.QModelIndex()

        if parentItem == self.rootItem:
            return QtCore.QModelIndex()

        return self.createIndex(parentItem.row(), 0, parentItem)

    def rowCount(self, parent=QtCore.QModelIndex()):
        """Geef het aantal kinderen van een knoop.

        Parameters
        ----------
        parent : QModelIndex, optional
            Index van de knoop; een ongeldige index staat voor de wortel.

        Returns
        -------
        int
            Aantal kinderen; 0 als de index naar een andere kolom dan de eerste wijst.
        """
        if parent.column() > 0:
            return 0
        if not parent.isValid():
            p_item = self.rootItem
        else:
            p_item = parent.internalPointer()
        return p_item.childCount()

    # def searchModel(self, hydrovak):
    #     """
    #     get the modelIndex for a given
    #     """
    #
    #     def searchNode(node):
    #         """
    #         a function called recursively, looking at all nodes beneath node
    #         """
    #         for child in node.childs:
    #             if hydrovak == child.hydrovak:
    #                 index = self.createIndex(child.row(), 0, child)
    #                 return index
    #
    #             if child.childCount() > 0:
    #                 result = searchNode(child)
    #                 if result:
    #                     return result
    #
    #     retarg = searchNode(self.parents[0])
    #     return retarg

    def column(self, column_nr):
        """Geef de definitie van een kolom.

        Parameters
        ----------
        column_nr : int
            Kolomnummer.

        Returns
        -------
        dict
            De kolomdefinitie.
        """
        return self.headers[column_nr]

    @property
    def columns(self):
        """Geef de definities van alle kolommen.

        Returns
        -------
        sequence of dict
            De kolomdefinities.
        """
        return self.headers

    def set_column_sizes_on_view(self, tree_view: QTreeView, width: float = None):
        """Zet de kolombreedtes op een boomweergave en verberg de kolommen die niet getoond worden.

        Parameters
        ----------
        tree_view : QTreeView
            Boomweergave die dit model gebruikt.
        width : float, optional
            Beschikbare breedte. Is die groter dan de som van de kolombreedtes, dan worden de
            kolommen naar verhouding breder gemaakt; er gaat 40 pixels af voor de schuifbalk.
        """
        factor = 1
        if width and width > self.total_width:
            # minus scrollbar
            factor = (width - 40) / self.total_width

        for i, col in enumerate(self.headers):
            # use configured column_width (fallback 70) but allow small values (min 10)
            width = max(col.get("column_width", 70), 10)
            show = col.get("show", True)
            if show:
                tree_view.setColumnWidth(i, round(float(width) * factor))
            else:
                tree_view.setColumnHidden(i, True)

    def data_change_post_process(self, index, to_index):
        """Haak voor eigen bewerkingen na het wijzigen van een waarde; doet hier niets.

        Parameters
        ----------
        index : QModelIndex
            Index van het gewijzigde veld.
        to_index : QModelIndex
            Eindindex van het gewijzigde bereik.
        """
        pass
