"""Boommodel voor de peilgebieden, met de kolomdefinities in ``HORIZONTAL_HEADERS``."""

from qgis.PyQt import QtCore
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QBrush, QColor, QIcon

from legger import settings

from .tree import CHECKBOX_FIELD, BaseTreeItem, BaseTreeModel

HORIZONTAL_HEADERS = (
    {"field": "target_level", "header": "streefpeil", "column_width": 300},
    {"field": "selected", "show": False, "field_type": CHECKBOX_FIELD, "column_width": 50, "single_selection": True},
    {"field": "hover", "show": False, "field_type": CHECKBOX_FIELD, "column_width": 50},
    {"field": "weight", "header": "prioriteit", "column_width": 50},
    {"field": "distance", "header": "afstand", "column_width": 50, "show": False},
)


class area_class(object):
    """Gegevensobject van een peilgebied voor de boom; een dunne laag om een dictionary.

    Parameters
    ----------
    data_dict : dict
        Gegevens van het peilgebied per veldnaam.
    """

    def __init__(self, data_dict):

        self.data_dict = data_dict

    def __repr__(self):
        """Geef een korte omschrijving met het streefpeil.

        Returns
        -------
        str
            De omschrijving; ``"area - None"`` voor een peilgebied zonder streefpeil.
        """
        target_level = self.get("target_level")
        if target_level is None:
            return "area - None"
        return "area - %.2f" % target_level

    def data(self, column_nr, qvalue=False):
        """Geef de waarde van een kolom; gebruikt door het Qt-model.

        Parameters
        ----------
        column_nr : int
            Kolomnummer (positie in ``HORIZONTAL_HEADERS``).
        qvalue : bool, optional
            Bij ``True`` komt voor een aanvinkveld ``Qt.Checked`` of ``Qt.Unchecked`` terug.

        Returns
        -------
        object
            De waarde van het veld; ``None`` voor een kolomnummer buiten de kolommen.
        """
        # required
        if column_nr < len(HORIZONTAL_HEADERS):
            if qvalue:
                if HORIZONTAL_HEADERS[column_nr].get("field_type") == CHECKBOX_FIELD:
                    if self.get(HORIZONTAL_HEADERS[column_nr]["field"]):
                        return Qt.Checked
                    else:
                        return Qt.Unchecked
            return self.get(HORIZONTAL_HEADERS[column_nr]["field"])
        else:
            return None

    def setData(self, column, value, role):
        """Zet de waarde van een kolom; gebruikt door het Qt-model.

        Bij een aanvinkveld worden ``Qt.Checked`` en ``Qt.Unchecked`` omgezet naar ``True`` en ``False``.

        Parameters
        ----------
        column : int
            Kolomnummer (positie in ``HORIZONTAL_HEADERS``).
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole
            Niet gebruikt.

        Returns
        -------
        bool
            Of de waarde is veranderd.
        """
        if HORIZONTAL_HEADERS[column].get("field_type") == CHECKBOX_FIELD:
            if type(value) is not bool:
                if value == Qt.Checked:
                    value = True
                elif value == Qt.Unchecked:
                    value = False

        if value == self.get(HORIZONTAL_HEADERS[column]["field"]):
            return False
        else:
            return self.set(HORIZONTAL_HEADERS[column]["field"], value)

    def get(self, key, default_value=None):
        """Geef de waarde van een veld; de sleutel ``icon`` geeft een leeg pictogram.

        Parameters
        ----------
        key : str
            Veldnaam.
        default_value : object, optional
            Waarde als het veld ontbreekt.

        Returns
        -------
        object
            De waarde.
        """
        if key == "icon":
            return QIcon()
        else:
            return self.data_dict.get(key, default_value)

    def set(self, key, value):
        """Zet de waarde van een veld.

        Parameters
        ----------
        key : str
            Veldnaam.
        value : object
            Nieuwe waarde.

        Returns
        -------
        bool
            Altijd ``True``.
        """
        self.data_dict[key] = value
        return True


class AreaTreeItem(BaseTreeItem):
    """Knoop in de boom van de peilgebieden.

    Parameters
    ----------
    data_item : area_class or None
        Het peilgebied; ``None`` voor de wortel.
    parent : AreaTreeItem or None
        Ouder van de knoop.
    headers : sequence of dict, optional
        Kolomdefinities; standaard ``HORIZONTAL_HEADERS``.
    """

    def __init__(self, data_item, parent, headers=HORIZONTAL_HEADERS):
        super(AreaTreeItem, self).__init__(data_item, parent, headers)

    @property
    def area(self):
        """Geef het peilgebied van deze knoop.

        Returns
        -------
        area_class or None
            Het gegevensobject van het peilgebied.
        """
        return self.data_item


class AreaTreeModel(BaseTreeModel):
    """Boommodel voor de peilgebieden.

    De velden (kolommen) staan in ``HORIZONTAL_HEADERS`` bovenaan deze module.

    Parameters
    ----------
    parent : QObject, optional
        Ouder voor Qt.
    root_item : AreaTreeItem, optional
        Wortel van de boom.
    item_class : type, optional
        Klasse van de knopen.
    headers : sequence of dict, optional
        Kolomdefinities; standaard ``HORIZONTAL_HEADERS``.

    Notes
    -----
    De oorspronkelijke docstring beschreef een afgevlakte boom van hydrovakken met functies voor
    boven- en benedenstrooms; die functies staan niet in deze klasse.

    Attributes
    ----------
    hover, selected : AreaTreeItem or None
        De knoop onder de muisaanwijzer en de geselecteerde knoop.
    """

    def __init__(self, parent=None, root_item=None, item_class=AreaTreeItem, headers=HORIZONTAL_HEADERS):

        super(AreaTreeModel, self).__init__(parent, root_item, item_class, headers)

        # shortcuts to items (only one active at a time
        self.ep = None
        self.sp = None
        self.hover = None
        self.selected = None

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
            De waarde voor de rol, of ``None`` als de rol niet wordt ondersteund. De achtergrond
            krijgt de kleur voor geselecteerd of muisaanwijzer en is anders doorzichtig.
        """
        if not index.isValid():
            return None

        item = index.internalPointer()
        if role == QtCore.Qt.DisplayRole:
            if self.headers[index.column()].get("field_type") != CHECKBOX_FIELD:
                return item.data(index.column())
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter
        elif role == Qt.CheckStateRole:
            if self.headers[index.column()].get("field_type") == CHECKBOX_FIELD:
                return item.data(index.column(), qvalue=True)
            else:
                return None
        elif role == Qt.BackgroundRole:
            if item.area.get("selected"):
                return QBrush(QColor(*settings.SELECT_COLOR))
            elif item.area.get("hover"):
                return QBrush(QColor(*settings.HOVER_COLOR))
            else:
                return QBrush(Qt.transparent)
        elif role == QtCore.Qt.DecorationRole and index.column() == 0:
            return item.icon()
        elif role == QtCore.Qt.UserRole:
            if item:
                return item
        return None

    def data_change_post_process(self, index, to_index):
        """Bewaar na een wijziging de knoop onder de muisaanwijzer of de geselecteerde knoop.

        Gaat het vinkje uit bij de bewaarde knoop, dan wordt de verwijzing ``None``. Bij de velden
        ``hover`` en ``selected`` worden alle cellen van de rij opnieuw getekend.

        Parameters
        ----------
        index : QModelIndex
            Index van het gewijzigde veld.
        to_index : QModelIndex
            Eindindex van het bereik; niet gebruikt.
        """
        col = self.column(index.column())

        if col["field"] == "hover":
            value = self.data(index, Qt.CheckStateRole)
            if value:
                self.hover = index.internalPointer()
            elif index.internalPointer() == self.hover:
                self.hover = None

            for colnr in range(0, len(HORIZONTAL_HEADERS)):
                self.tree_widget.update(self.index(index.row(), colnr, index.parent()))

        elif col["field"] == "selected":
            value = self.data(index, Qt.CheckStateRole)
            if value:
                self.selected = index.internalPointer()
            elif index.internalPointer() == self.selected:
                self.selected = None

            for colnr in range(0, len(HORIZONTAL_HEADERS)):
                self.tree_widget.update(self.index(index.row(), colnr, index.parent()))
