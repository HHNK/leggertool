"""Boommodel voor de hydrovakken van de legger.

De zichtbare gegevens in de boom zijn aan te passen via de kolomdefinities in
``HORIZONTAL_HEADERS``.
"""

from PyQt5.QtGui import QFont
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QBrush, QColor, QIcon

from legger import settings
from legger.gui.formats import transform_none

from .legger_tree_fields import HORIZONTAL_HEADERS, try_float
from .tree import CHECKBOX_FIELD, INDICATION_HOVER, INDICATION_HOVER_FUNCTION, BaseTreeItem, BaseTreeModel


class LeggerTreeItem(BaseTreeItem):
    """Knoop in de boom van de legger; elke knoop is een hydrovak.

    Legt de relaties tussen ouder en kinderen vast.

    Parameters
    ----------
    data_item : hydrovak_class or None
        Het hydrovak; ``None`` voor de wortel.
    parent : LeggerTreeItem or None
        Ouder van de knoop.
    headers : sequence of dict, optional
        Kolomdefinities; standaard ``HORIZONTAL_HEADERS``.
    """

    def __init__(self, data_item, parent, headers=HORIZONTAL_HEADERS):
        super(LeggerTreeItem, self).__init__(data_item, parent, headers)

    @property
    def hydrovak(self):
        """Geef het hydrovak van deze knoop.

        Returns
        -------
        hydrovak_class or None
            Het gegevensobject van het hydrovak.
        """
        return self.data_item

    def up(self, end=None, include_point=False):
        """Geef het pad van deze knoop terug door de boom, tot aan een eindknoop.

        Vanaf elke knoop gaat het pad naar de vorige rij onder dezelfde ouder, of vanaf de eerste rij
        naar de ouder. Volgens de opbouw van de boom is dat het benedenstroomse hydrovak, waarbij de
        hoofdtak wordt gevolgd.

        Parameters
        ----------
        end : LeggerTreeItem, optional
            Knoop waar het pad stopt.
        include_point : bool, optional
            Niet gebruikt.

        Returns
        -------
        list of LeggerTreeItem
            De knopen van het pad, te beginnen bij deze knoop. De laatste is ``end`` of, als die niet
            wordt bereikt, de wortel (een knoop zonder hydrovak).
        """
        up_list = []
        node = self
        while node != end and node is not None and node.hydrovak is not None:
            up_list.append(node)
            if node.row() != 0:
                node = node.parent().child(node.row() - 1)
            else:
                node = node.parent()

        if node is not None:
            up_list.append(node)
        return up_list

    def younger(self):
        """Geef de knopen direct na deze knoop: volgens de opbouw van de boom de bovenstroomse hydrovakken.

        Returns
        -------
        list of LeggerTreeItem
            De volgende rij onder dezelfde ouder (als die er is), gevolgd door het eerste kind (als
            dat er is).
        """
        nodes = []
        if self.row() < self.parent().childCount() - 1:
            nodes.append(self.parent().child(self.row() + 1))
        if self.childCount() > 0:
            nodes.append(self.childs[0])
        return nodes

    def older(self):
        """Geef de knoop direct voor deze knoop: volgens de opbouw van de boom het benedenstroomse hydrovak.

        Returns
        -------
        LeggerTreeItem
            De vorige rij onder dezelfde ouder, of de ouder als dit de eerste rij is.
        """
        if self.row() == 0:
            return self.parent()
        else:
            return self.parent().child(self.row() - 1)


class LeggerTreeModel(BaseTreeModel):
    """Boommodel voor de legger (hydrovakken).

    Bevat functies voor de afgevlakte boomstructuur, waarin de hoofdtak op hetzelfde niveau
    blijft.

    Parameters
    ----------
    parent : QObject, optional
        Ouder voor Qt.
    root_item : LeggerTreeItem, optional
        Wortel van de boom.
    item_class : type, optional
        Klasse van de knopen.
    headers : sequence of dict, optional
        Kolomdefinities; standaard ``HORIZONTAL_HEADERS``.

    Attributes
    ----------
    sp, ep : LeggerTreeItem or None
        Startpunt en eindpunt van het geselecteerde traject.
    hover, selected : LeggerTreeItem or None
        De knoop onder de muisaanwijzer en de geselecteerde knoop.
    allCollapsed : bool
        Bepaalt het voorvoegsel (``"- "`` of ``"+ "``) in de kop van de eerste kolom.
    """

    def __init__(self, parent=None, root_item=None, item_class=LeggerTreeItem, headers=HORIZONTAL_HEADERS):

        super(LeggerTreeModel, self).__init__(parent, root_item, item_class, headers)

        # shortcuts to items (only one active at a time)
        self.ep = None
        self.sp = None
        self.hover = None
        self.selected = None

        self.allCollapsed = False

    def data(self, index, role):
        """Geef de gegevens van een veld (verplichte functie van ``QAbstractItemModel``).

        Naast de waarde levert deze methode de opmaak: tekstkleur en cursief lettertype voor
        kunstwerk- en pseudovakken (``soort_vak`` 3 en 4), en een achtergrondkleur voor geselecteerd,
        muisaanwijzer, kunstwerkvak en de mate waarin het hydrovak is ingevuld (op basis van
        ``selected_depth``, ``verhang``, ``verhang_inlaat`` en ``score``).

        Parameters
        ----------
        index : QModelIndex
            Index van rij en veld.
        role : Qt.ItemDataRole
            Soort gegevens dat gevraagd wordt (waarde of opmaak).

        Returns
        -------
        object
            De waarde voor de rol, of ``None`` als de rol niet wordt ondersteund.

        Notes
        -----
        De tak voor ``DecorationRole`` met het veld ``add`` wordt niet bereikt zolang
        ``HORIZONTAL_HEADERS`` geen veld ``add`` heeft. De controle op ``INDICATION_HOVER`` staat bij
        ``DisplayRole`` twee keer genest.
        """
        if not index.isValid():
            return None

        item = index.internalPointer()
        if role == Qt.DisplayRole:
            if self.headers[index.column()].get("field_type") == INDICATION_HOVER:
                if self.headers[index.column()].get("field_type") == INDICATION_HOVER:
                    if item.data(index.column()):
                        return "*"
                    else:
                        return None
            elif self.headers[index.column()].get("field_type") == INDICATION_HOVER_FUNCTION:
                if item.data(index.column()):
                    return "*"
                else:
                    return None
            elif self.headers[index.column()].get("field_type") != CHECKBOX_FIELD:
                return item.data(index.column())
        elif role == Qt.TextColorRole:
            if item.hydrovak.get("soort_vak") == 4:
                return QBrush(QColor(*settings.PSEUDOVAK_COLOR))
        # elif role == Qt.TextFormat:
        #     if item.hydrovak.get('soort_vak') == 4:
        #         return Qt.RichText
        elif role == Qt.FontRole:
            if item.hydrovak.get("soort_vak") in [3, 4]:
                # default font
                font = QFont()
                font.setItalic(True)
                font.setPointSize(8)
                return font

        elif role == Qt.BackgroundRole:
            if item.hydrovak.get("selected"):
                return QBrush(QColor(*settings.SELECT_COLOR))
            elif item.hydrovak.get("hover"):
                return QBrush(QColor(*settings.HOVER_COLOR))
            # kleuren voor ingevulde die een score hebben
            elif item.hydrovak.get("soort_vak") == 3:
                return QBrush(QColor(*settings.KUNSTWERKVAK_COLOR))
            elif item.hydrovak.get("soort_vak") == 4:
                return QBrush(Qt.transparent)
            elif (
                item.hydrovak.get("selected_depth") is not None
                and try_float(item.hydrovak.get("verhang")) is not None
                and item.hydrovak.get("verhang_inlaat") is not None
                and item.hydrovak.get("score") is not None
            ):
                verhang = try_float(item.hydrovak.get("verhang"))
                verhang_inlaat = try_float(item.hydrovak.get("verhang_inlaat"))

                if (
                    (verhang is not None and verhang >= 4.0)
                    or (verhang_inlaat is not None and verhang_inlaat >= 4.0)
                    or (item.hydrovak.get("score") is not None and float(item.hydrovak.get("score")) >= 0.98)
                ):
                    return QBrush(QColor(*settings.READY_COLOR))
                else:
                    return QBrush(QColor(*settings.GOOD_COLOR))
            # kleuren voor ingevulde die geen score hebben
            elif (
                item.hydrovak.get("selected_depth") is not None
                and try_float(item.hydrovak.get("verhang")) is not None
                and try_float(item.hydrovak.get("verhang_inlaat")) is not None
                and try_float(item.hydrovak.get("score")) is None
            ):
                if float(item.hydrovak.get("verhang")) <= 4.0 and float(item.hydrovak.get("verhang_inlaat")) <= 4.0:
                    return QBrush(QColor(*settings.MAYBE_COLOR))
                # alle andere ingevulde krijgen een licht oranje kleur
                else:
                    return QBrush(QColor(*settings.READY_COLOR))
            elif item.hydrovak.get("selected_depth") is not None:
                return QBrush(QColor(*settings.READY_COLOR))
            else:
                return QBrush(Qt.transparent)
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter
        elif role == Qt.CheckStateRole:
            if self.headers[index.column()].get("field_type") == CHECKBOX_FIELD:
                return item.data(index.column(), qvalue=True)
            else:
                return None
        elif role == Qt.DecorationRole and index.column() == 0:
            return item.icon()
        elif role == Qt.ToolTipRole:
            if self.headers[index.column()].get("field_type") == INDICATION_HOVER:
                return item.data(index.column())
            elif self.headers[index.column()].get("field_type") == INDICATION_HOVER_FUNCTION:
                return self.headers[index.column()].get("hover_function")(item, index.column())
        elif role == Qt.DecorationRole and HORIZONTAL_HEADERS[index.column()]["field"] == "add":
            return QIcon(":/plugins/legger/media/plus.png")
        elif role == Qt.UserRole:
            if item:
                return item
        return None

    def find_younger(self, start_index, key, value):
        """Zoek vanaf een knoop de eerste jongere knoop waarvan een veld een bepaalde waarde heeft.

        Er wordt gezocht in de volgende rijen onder dezelfde ouder en in de kinderen, zoals bij
        ``LeggerTreeItem.younger``; de startknoop zelf telt niet mee.

        Parameters
        ----------
        start_index : QModelIndex
            Index van het startpunt.
        key : str
            Veldnaam waarop gezocht wordt.
        value : object
            Gezochte waarde.

        Returns
        -------
        QModelIndex or None
            Index van de gevonden knoop, of ``None`` als er geen is.
        """

        def search(node):
            """Zoek recursief in de volgende rij en het eerste kind van ``node``.

            Parameters
            ----------
            node : LeggerTreeItem
                Knoop van waaruit gezocht wordt.

            Returns
            -------
            QModelIndex or None
                Index van de gevonden knoop, of ``None``.
            """
            if node.row() < node.parent().childCount() - 1:
                young = node.parent().child(node.row() + 1)
                if young.hydrovak.get(key) == value:
                    index = self.createIndex(young.row(), 0, young)
                    return index
                result = search(young)
                if result:
                    return result

            if node.childCount() > 0:
                child = node.child(0)
                if child.hydrovak.get(key) == value:
                    index = self.createIndex(child.row(), 0, child)
                    return index
                result = search(child)
                if result:
                    return result

        start_item = start_index.internalPointer()

        result = search(start_item)
        return result

    def find_older(self, start_index, key, value):
        """Zoek vanaf een knoop de eerste oudere knoop waarvan een veld een bepaalde waarde heeft.

        Er wordt gezocht via de vorige rij of de ouder, zoals bij ``LeggerTreeItem.older``; de
        startknoop zelf wordt als eerste bekeken.

        Parameters
        ----------
        start_index : QModelIndex
            Index van het startpunt.
        key : str
            Veldnaam waarop gezocht wordt.
        value : object
            Gezochte waarde.

        Returns
        -------
        QModelIndex or None
            Index van de gevonden knoop, of ``None`` als er geen is.
        """

        def search(node):
            """Bekijk ``node`` en zoek daarna recursief via de vorige rij of de ouder.

            Parameters
            ----------
            node : LeggerTreeItem or None
                Knoop die bekeken wordt.

            Returns
            -------
            QModelIndex or None
                Index van de gevonden knoop, of ``None``.
            """
            if node is None or node.hydrovak is None:
                return None

            if node.hydrovak.get(key) == value:
                index = self.createIndex(node.row(), 0, node)
                return index

            if node.row() > 0:
                result = search(node.parent().child(node.row() - 1))
            else:
                result = search(node.parent())
            if result:
                return result

        start_item = start_index.internalPointer()
        result = search(start_item)
        return result

    def get_open_endleaf(self, tree_widget=None):
        """Geef het eindpunt dat bereikt wordt door alle opengeklapte takken te volgen.

        Parameters
        ----------
        tree_widget : QTreeView, optional
            Boomweergave waarin gekeken wordt; standaard de weergave die met ``setTreeWidget`` is gezet.

        Returns
        -------
        LeggerTreeItem
            De gevonden eindknoop.
        """
        if tree_widget is None:
            tree_widget = self.tree_widget

        def loop(node):
            """Volg het eerste kind als de knoop is opengeklapt en anders de volgende rij.

            Parameters
            ----------
            node : LeggerTreeItem
                Knoop van waaruit verder wordt gegaan.

            Returns
            -------
            LeggerTreeItem
                De eerste knoop op dit pad die de laatste rij onder zijn ouder is en die niet is
                opengeklapt of geen kinderen heeft.
            """
            index = self.createIndex(node.row(), 0, node)
            if len(node.childs) > 0 and tree_widget and tree_widget.isExpanded(index):  # node.childCount() > 0 and :
                result = loop(node.child(0))
            elif node.parent().childCount() - 1 == node.row():
                return node
            else:
                result = loop(node.parent().child(node.row() + 1))

            if result:
                return result

        result = loop(self.rootItem.child(0))
        return result

    def find_endpoint_traject_without_legger_profile(self, sp):
        """Zoek vanaf een startpunt een traject waarin nog een profielvariant gekozen moet worden.

        Gebruikt voor de knop die het volgende eindpunt zoekt. Een hydrovak telt als nog in te vullen
        als ``selected_variant_id`` leeg is, ``variant_min_depth`` gevuld is en ``soort_vak`` niet 3
        of 4 is.

        Parameters
        ----------
        sp : LeggerTreeItem
            Startpunt van de zoektocht.

        Returns
        -------
        tuple of (bool, LeggerTreeItem)
            Of er een nog in te vullen hydrovak is gevonden, en de bijbehorende eindknoop.
        """

        def loop(node):
            """Zoek recursief het eindpunt van een traject zonder gekozen profielvariant.

            Parameters
            ----------
            node : LeggerTreeItem
                Knoop van waaruit gezocht wordt.

            Returns
            -------
            tuple of (bool, LeggerTreeItem)
                Of er een nog in te vullen hydrovak is gevonden, en de eindknoop.

            Notes
            -----
            ``end_point`` begint als ``node`` maar wordt in de lus overschreven door de uitkomst van elk
            bekeken kind; ook als die kinderen niets opleveren komt daarna die laatste waarde terug en
            niet ``node`` zelf.
            """
            end_point = node
            if node.parent().childCount() - 1 == node.row():
                childs = node.childs
            else:
                childs = [node.parent().child(node.row() + 1)] + node.childs

            for child in childs:
                none_values, end_point = loop(child)
                if none_values:
                    return True, end_point

            if node.hydrovak.get("selected_variant_id") is None and node.hydrovak.get("variant_min_depth") is not None:
                if node.hydrovak.get("soort_vak") not in (3, 4):
                    return True, end_point

            return False, end_point

        return loop(sp)

    def open_till_endpoint(self, endpoint, close_other=False, tree_widget=None):
        """Klap de boom open tot aan een eindpunt.

        Parameters
        ----------
        endpoint : LeggerTreeItem
            Knoop tot waar wordt opengeklapt.
        close_other : bool, optional
            Bedoeld om andere takken dicht te klappen; heeft nu geen effect.
        tree_widget : QTreeView, optional
            Boomweergave die wordt aangepast; standaard de weergave die met ``setTreeWidget`` is gezet.

        Raises
        ------
        KeyError
            Als er geen boomweergave is meegegeven of gezet.
        """
        tw = tree_widget if tree_widget is not None else self.tree_widget
        if tw is None:
            raise KeyError("missing 'treewidget' as argument or set on class")

        if close_other:
            pass

        def loop(node):
            """Klap de ouder open als ``node`` de eerste rij is en ga verder met de vorige knoop.

            Parameters
            ----------
            node : LeggerTreeItem
                Knoop van waaruit terug wordt gelopen.
            """
            if transform_none(node) is None or transform_none(node.parent()) is None:
                return

            parent = node.parent()
            if node.row() == 0:
                index = self.createIndex(parent.row(), 0, parent)
                tw.setExpanded(index, True)
            else:
                parent = parent.child(node.row() - 1)

            loop(parent)

        loop(endpoint)

    def headerData(self, column, orientation, role):
        """Geef de koptekst of de tooltip van een kolom; alleen voor horizontale koppen.

        De kop van de eerste kolom krijgt het voorvoegsel ``"- "`` als ``allCollapsed`` aanstaat en
        anders ``"+ "``.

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
            De koptekst (``DisplayRole``) of de ``header_tooltip`` (``ToolTipRole``); anders ``None``.
        """
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                prefix = ""
                try:
                    if column == 0:
                        if self.allCollapsed:
                            prefix = "- "
                        else:
                            prefix = "+ "

                    return prefix + self.headers[column].get("header", self.headers[column]["field"])
                except IndexError:
                    pass
            elif role == Qt.ToolTipRole:
                try:
                    return self.headers[column].get("header_tooltip")
                except IndexError:
                    pass
        return None

    def data_change_post_process(self, index, to_index):
        """Werk de snelkoppelingen bij na een wijziging.

        Bewaart de knopen onder de muisaanwijzer en de geselecteerde knoop, en het start- en eindpunt
        van het geselecteerde traject. Wordt een startpunt gezet terwijl er geen eindpunt verderop
        is, dan wordt het eindpunt van de opengeklapte takken aangevinkt; wordt een eindpunt gezet
        zonder startpunt ervoor, dan wordt de eerste knoop van de boom het startpunt. Bij ``hover``,
        ``selected`` en ``selected_depth`` worden alle cellen van de rij opnieuw getekend.

        Parameters
        ----------
        index : QModelIndex
            Index van het gewijzigde veld.
        to_index : QModelIndex
            Eindindex van het bereik; niet gebruikt.
        """
        col = self.column(index.column())

        if col["field"] == "hover":
            value = self.data(index, role=Qt.CheckStateRole)
            if value:
                self.hover = index.internalPointer()
            elif index.internalPointer() == self.hover:
                self.hover = None

            # update color background of all cells in row
            for colnr in range(0, len(HORIZONTAL_HEADERS)):
                self.tree_widget.update(self.index(index.row(), colnr, index.parent()))

        elif col["field"] == "selected":
            value = self.data(index, role=Qt.CheckStateRole)
            if value:
                self.selected = index.internalPointer()
                self.tree_widget.update(index)

            elif index.internalPointer() == self.selected:
                self.selected = None

            for colnr in range(0, len(HORIZONTAL_HEADERS)):
                self.tree_widget.update(self.index(index.row(), colnr, index.parent()))

        elif col["field"] == "selected_depth":
            # for undo - update all colors in row
            for colnr in range(0, len(HORIZONTAL_HEADERS)):
                self.tree_widget.update(self.index(index.row(), colnr, index.parent()))

        elif col["field"] == "sp":
            # if no endpoint selected, also select endpoint
            value = self.data(index, role=Qt.CheckStateRole)
            if value:
                index_ep = self.find_younger(start_index=index, key="ep", value=True)
                if index_ep is None:
                    leaf_endpoint = self.get_open_endleaf()
                    self.setDataItemKey(leaf_endpoint, "ep", Qt.Checked, role=Qt.CheckStateRole)
                else:
                    self.ep = index_ep.internalPointer()
                    self.sp = index.internalPointer()
            else:
                self.sp = None

        elif col["field"] == "ep":
            # if no startpoint selected, also select startpoint
            value = self.data(index, role=Qt.CheckStateRole)
            if value:
                index_sp = self.find_older(start_index=index, key="sp", value=True)
                if index_sp is None:
                    self.setDataItemKey(self.rootItem.child(0), "sp", Qt.Checked, role=Qt.CheckStateRole)
                else:
                    self.ep = index.internalPointer()
                    self.sp = index_sp.internalPointer()
            else:
                self.ep = None
