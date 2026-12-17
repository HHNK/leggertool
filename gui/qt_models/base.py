"""Tabelmodel voor Qt waarvan de kolommen als velden in een geneste klasse ``Fields`` worden opgegeven."""

import inspect

from qgis.PyQt.QtCore import QAbstractTableModel, QModelIndex, QSize, Qt

from legger.gui.qt_models.base_fields import CHECKBOX_FIELD, COLOR_FIELD, VALUE_FIELD
from legger.gui.qt_models.base_fields import CheckboxField as OrigCheckboxField
from legger.gui.qt_models.base_fields import ColorField as OrigColorField
from legger.gui.qt_models.base_fields import ValueField as OrigValueField


class ValueField(OrigValueField):
    """Kolom met een waarde die als platte tekst getoond kan worden (tekst, geheel getal, kommagetal).

    Breidt ``base_fields.ValueField`` uit met afronding, een tooltip bij de kolomkop en een
    verwijzing naar een kleurveld.

    Parameters
    ----------
    round : int, optional
        Aantal decimalen waarop ``ModifiedBaseModel`` de waarde afrondt; ``None`` is niet afronden.
    column_tooltip : str, optional
        Tooltip bij de kolomkop.
    color_from : str, optional
        Naam van het kleurveld in dezelfde rij dat de achtergrondkleur van de cel levert.
    *args : tuple
        Doorgegeven aan ``base_fields.BaseField``.
    **kwargs : dict
        Doorgegeven aan ``base_fields.BaseField`` (``name``, ``column_name``, ``default_value``,
        ``show``, ``column_width``).
    """

    def __init__(self, round=None, column_tooltip=None, color_from=None, *args, **kwargs):
        super(ValueField, self).__init__(*args, **kwargs)
        self.round = round
        self.column_tooltip = column_tooltip
        self.color_from = color_from
        self.field_type = VALUE_FIELD


class ColorField(OrigColorField):
    """Kolom met een kleur.

    Breidt ``base_fields.ColorField`` uit met een tooltip bij de kolomkop en een verwijzing naar
    een kleurveld.

    Parameters
    ----------
    column_tooltip : str, optional
        Tooltip bij de kolomkop.
    color_from : str, optional
        Naam van het kleurveld in dezelfde rij dat de achtergrondkleur van de cel levert.
    *args : tuple
        Doorgegeven aan ``base_fields.BaseField``.
    **kwargs : dict
        Doorgegeven aan ``base_fields.BaseField`` (``name``, ``column_name``, ``default_value``,
        ``show``, ``column_width``).
    """

    def __init__(self, column_tooltip=None, color_from=None, *args, **kwargs):
        super(ColorField, self).__init__(*args, **kwargs)
        self.column_tooltip = column_tooltip
        self.color_from = color_from
        self.field_type = COLOR_FIELD


class CheckboxField(OrigCheckboxField):
    """Kolom met een aanvinkvakje.

    Breidt ``base_fields.CheckboxField`` uit met een tooltip bij de kolomkop en een verwijzing
    naar een kleurveld.

    Parameters
    ----------
    column_tooltip : str, optional
        Tooltip bij de kolomkop.
    color_from : str, optional
        Naam van het kleurveld in dezelfde rij dat de achtergrondkleur van de cel levert.
    **kwargs : dict
        Doorgegeven aan ``base_fields.BaseField`` (``name``, ``column_name``, ``default_value``,
        ``show``, ``column_width``).
    """

    def __init__(self, column_tooltip=None, color_from=None, **kwargs):
        super(CheckboxField, self).__init__(**kwargs)
        self.column_tooltip = column_tooltip
        self.color_from = color_from
        self.field_type = CHECKBOX_FIELD


class BaseModelRow(object):
    """Rij in een ``BaseModel``.

    Elk veld van het model wordt een attribuut van de rij met een ``RowFieldValue`` als waarde.

    Parameters
    ----------
    model : BaseModel, optional
        Model waar de rij bij hoort.
    **kwargs : dict
        Beginwaarde per veldnaam; velden die ontbreken krijgen ``None`` mee en daarmee de
        standaardwaarde van het veld.

    Notes
    -----
    De lijst ``_fields`` waar de rij op steunt staat niet in deze klasse; ``BaseModel`` maakt met
    ``type()`` een subklasse aan waarin die lijst is gezet.

    Opmerking uit de oorspronkelijke code (reinout, 2019-06-24), als TODO om dit op te ruimen:

    - Geen enkele klasse erft van ``BaseModelRow``.
    - ``BaseModelRow`` wordt in ``BaseModel`` dynamisch gemaakt met ``type()``, wat geen zin
      heeft als er maar één klasse is.
    - ``BaseModelRow`` roept steeds ``BaseModel`` aan; een klasse hoort van een andere klasse
      af te blijven.
    """

    def __init__(self, model=None, **kwargs):

        self.model = model
        self._plots = {}
        # ^^^ TODO: this *might* be used in tool_water_balance and tool_graph,
        # though using such a private attribute is a bit weird.

        for field_name, field_class in self._fields:
            value = None
            if field_name in list(kwargs.keys()):
                value = kwargs[field_name]

            setattr(self, field_name, field_class.create_row_field(row=self, value=value))

        # for function_name, function in self._functions:
        #    setattr(self, function_name, function)

    def get_row_nr(self):
        """Geef het rijnummer van deze rij in het model.

        Returns
        -------
        int
            Positie van de rij in ``model.rows``.
        """
        return self.model.rows.index(self)

    def __getitem__(self, item):
        """Geef de veldwaarde van de kolom met dit nummer.

        Parameters
        ----------
        item : int
            Kolomnummer.

        Returns
        -------
        RowFieldValue
            Veldwaarde van deze rij voor de kolom.
        """
        name = self.model.columns[item].name
        return getattr(self, name)

    def get_fields(self, show_only=False):
        """Geef de velden van de rij.

        Parameters
        ----------
        show_only : bool, optional
            Bij ``True`` alleen de velden waarvan ``show`` aanstaat.

        Returns
        -------
        list of tuple
            Paren van veldnaam en veld (kolomdefinitie).
        """
        if show_only:
            return [(name, column_field) for name, column_field in self._fields if column_field.show]
        else:
            return self._fields


class BaseModel(QAbstractTableModel):
    """Tabelmodel met velden die als klasse-attributen worden opgegeven.

    Een subklasse geeft de kolommen op in een geneste klasse ``Fields``. Instellingen en waarden
    worden bewaard in rijen (``BaseModelRow``), veldwaarden (``RowFieldValue``) en velden
    (``BaseField``). De kolommen staan in de volgorde waarin de velden zijn aangemaakt.

    Parameters
    ----------
    ts_datasources : object, optional
        Wordt alleen bewaard in het attribuut ``ts_datasources``.
    initial_data : list of dict, optional
        Beginrijen; elke rij is een dictionary van veldnaam naar waarde.
    parent : QObject, optional
        Ouder voor Qt.
    """

    _base_model_item_class = BaseModelRow
    class_name = "BaseModel"

    def __init__(self, ts_datasources=None, initial_data=[], parent=None):
        self._rows = []

        super().__init__(parent)

        self.ts_datasources = ts_datasources

        # create item class
        self._fields = sorted(
            [
                (name, column_field)
                for name, column_field in inspect.getmembers(self.Fields, lambda a: not (inspect.isroutine(a)))
                if not name.startswith("__") and not name.startswith("_")
            ],
            key=lambda item: item[1]._nr,  # Sort on column_field number
        )
        self.columns = [column_field for name, column_field in self._fields]

        self.item_class = type(
            self.class_name + "Row",
            (self._base_model_item_class, self.Fields),
            {"_fields": self._fields},
        )

        # initiate fields with fieldname, link to model and column_nr
        for i in range(0, len(self._fields)):
            name, field = self._fields[i]
            if hasattr(field, "contribute_to_class"):
                field.contribute_to_class(name, self, i)

        # process initial data
        self.insertRows(initial_data, signal=False)

    def _create_item(self, *args, **kwargs):
        """Maak een rij aan.

        Parameters
        ----------
        *args : tuple
            Doorgegeven aan de rijklasse, na het model zelf.
        **kwargs : dict
            Beginwaarde per veldnaam; zie de klasse ``Fields`` voor de beschikbare velden.

        Returns
        -------
        BaseModelRow
            De aangemaakte rij.
        """
        return self.item_class(self, *args, **kwargs)

    def rowCount(self, index=QModelIndex):
        """Geef het aantal rijen (verplichte functie van ``QAbstractTableModel``).

        Parameters
        ----------
        index : QModelIndex, optional
            Niet gebruikt.

        Returns
        -------
        int
            Aantal rijen.
        """
        return len(self._rows)

    def columnCount(self, index=QModelIndex):
        """Geef het aantal kolommen (verplichte functie van ``QAbstractTableModel``).

        Parameters
        ----------
        index : QModelIndex, optional
            Niet gebruikt.

        Returns
        -------
        int
            Aantal kolommen, inclusief de kolommen die niet getoond worden.
        """
        return len(self.columns)

    def index(self, row_nr, col_nr, parent=None):
        """Maak een index voor een cel (verplichte functie van ``QAbstractTableModel``).

        Parameters
        ----------
        row_nr : int
            Rijnummer.
        col_nr : int
            Kolomnummer.
        parent : QModelIndex, optional
            Niet gebruikt.

        Returns
        -------
        QModelIndex
            Index van de cel.
        """
        return self.createIndex(row_nr, col_nr)

    def data(self, index, role=Qt.DisplayRole):
        """Geef de gegevens van een cel voor de gevraagde rol.

        Parameters
        ----------
        index : QModelIndex
            Index van de cel.
        role : Qt.ItemDataRole, optional
            Rol waarvoor de gegevens worden gevraagd.

        Returns
        -------
        object
            De waarde (waardeveld, ``DisplayRole``), de kleur (kleurveld, ``BackgroundRole``), de
            vinkstatus (aanvinkveld, ``CheckStateRole``) of de uitlijning; anders ``None``.
        """
        if not index.isValid():
            return None

        row = self.rows[index.row()]

        if role == Qt.DisplayRole:
            if row[index.column()].field_type == VALUE_FIELD:
                return row[index.column()].value
        elif role == Qt.BackgroundRole:
            if row[index.column()].field_type == COLOR_FIELD:
                return row[index.column()].qvalue
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter
        elif role == Qt.CheckStateRole:
            if row[index.column()].field_type == CHECKBOX_FIELD:
                return row[index.column()].qvalue
            else:
                return None

    def headerData(self, col_nr, orientation=Qt.Horizontal, role=Qt.DisplayRole):
        """Geef de gegevens van een kolom- of rijkop.

        Parameters
        ----------
        col_nr : int
            Kolomnummer (of rijnummer bij een verticale kop).
        orientation : Qt.Orientation, optional
            ``Qt.Horizontal`` of ``Qt.Vertical``.
        role : Qt.ItemDataRole, optional
            Rol waarvoor de gegevens worden gevraagd.

        Returns
        -------
        str or QSize or None
            Horizontaal de kolomnaam bij ``DisplayRole`` en anders ``None``; verticaal een ``QSize``
            met breedte 10, zodat de grijze balk voor de rij smal blijft.

        Notes
        -----
        De verticale tak test ``if Qt.SizeHintRole`` en niet de meegegeven rol; die voorwaarde is
        altijd waar, dus de ``QSize`` komt bij elke rol terug.
        """
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.columns[col_nr].column_name
        else:
            # give grey balk at start of row a small dimension to select row
            if Qt.SizeHintRole:
                return QSize(10, 0)

    def setData(self, index, value, role):
        """Zet de waarde van een cel.

        Het signaal ``dataChanged`` wordt verstuurd door de veldwaarde zelf.

        Parameters
        ----------
        index : QModelIndex
            Index van de cel.
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole
            Niet gebruikt.

        Returns
        -------
        bool
            Altijd ``True``.
        """
        # dataChanged.emit is done within the ItemField, triggered by setting
        # the value
        self._rows[index.row()][index.column()].value = value
        return True

    def flags(self, index):
        """Geef de vlaggen van een cel; aanvinkvelden zijn aanvinkbaar en bewerkbaar.

        Parameters
        ----------
        index : QModelIndex
            Index van de cel.

        Returns
        -------
        Qt.ItemFlags
            Vlaggen van de cel.
        """
        flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if self.columns[index.column()].field_type == CHECKBOX_FIELD:
            flags |= Qt.ItemIsUserCheckable | Qt.ItemIsEditable

        return flags

    def insertRows(self, data_items, signal=True):
        """Voeg rijen toe aan het eind van het model.

        Parameters
        ----------
        data_items : list of dict
            Per rij een dictionary van veldnaam naar waarde.
        signal : bool, optional
            Bij ``False`` worden de Qt-signalen voor het invoegen niet verstuurd.
        """
        if signal:
            self.beginInsertRows(QModelIndex(), self.rowCount(), self.rowCount() + len(data_items) - 1)

        for data_item in data_items:
            item = self._create_item(**data_item)
            self._rows.append(item)

        if signal:
            self.endInsertRows()

    def removeRows(self, row, count, parent=QModelIndex()):
        """Verwijder rijen uit het model, inclusief de Qt-signalen.

        Parameters
        ----------
        row : int
            Index van de eerste rij die verdwijnt (telt vanaf 0).
        count : int
            Aantal rijen.
        parent : QModelIndex, optional
            Ouder voor de Qt-signalen.

        Notes
        -----
        De oorspronkelijke docstring vermeldde dat de telling bij rij 1 begint; de code gebruikt
        ``row`` als index in de lijst, dus vanaf 0.
        """
        # signal
        self.beginRemoveRows(parent, row, row + count - 1)

        for i in range(row + count - 1, row - 1, -1):
            del self._rows[i]

        # signal
        self.endRemoveRows()

    @property
    def rows(self):
        """Geef de rijen van het model.

        Returns
        -------
        list of BaseModelRow
            De rijen.
        """
        return self._rows

    def set_column_sizes_on_view(self, table_view):
        """Zet de kolombreedtes op een tabelweergave en verberg de kolommen die niet getoond worden.

        Parameters
        ----------
        table_view : QTableView
            Tabelweergave die dit model gebruikt.

        Raises
        ------
        RuntimeError
            Als ``table_view.model`` ``None`` is.

        Notes
        -----
        ``table_view.model`` is bij een ``QTableView`` een methode en dus nooit ``None``; de controle
        slaat daardoor niet aan.
        """
        if table_view.model is None:
            raise RuntimeError("No model set on view.")

        for col_nr in range(0, self.columnCount()):
            width = self.columns[col_nr].column_width
            if width:
                table_view.setColumnWidth(col_nr, width)
            if not self.columns[col_nr].show:
                table_view.setColumnHidden(col_nr, True)


class ModifiedBaseModel(BaseModel):
    """``BaseModel`` met afronding, achtergrondkleur uit een ander veld en tooltips bij kolomkoppen."""

    def data(self, index, role=Qt.DisplayRole):
        """Geef de gegevens van een cel voor de gevraagde rol.

        Parameters
        ----------
        index : QModelIndex
            Index van de cel.
        role : Qt.ItemDataRole, optional
            Rol waarvoor de gegevens worden gevraagd.

        Returns
        -------
        object
            Bij ``DisplayRole`` de waarde van een waardeveld, afgerond als het veld ``round`` heeft;
            bij ``BackgroundRole`` de kleur van een kleurveld of van het veld waar ``color_from`` naar
            wijst; bij ``CheckStateRole`` de vinkstatus van een aanvinkveld; verder de uitlijning of
            ``None``.
        """
        if not index.isValid():
            return None

        item = self.rows[index.row()]

        if role == Qt.DisplayRole:
            col = item[index.column()]
            if col.field_type == VALUE_FIELD:
                if self.columns[index.column()].round is not None and col.value is not None:
                    return round(float(col.value), col.round)
                else:
                    return col.value
        elif role == Qt.BackgroundRole:
            field = item[index.column()]
            if field.field_type == COLOR_FIELD:
                return field.qvalue
            elif field.color_from is not None:
                return getattr(item, field.color_from).qvalue
        elif role == Qt.TextAlignmentRole:
            return Qt.AlignVCenter
        elif role == Qt.CheckStateRole:
            if item[index.column()].field_type == CHECKBOX_FIELD:
                return item[index.column()].qvalue
            else:
                return None
        # elif role == Qt.ToolTipRole:
        #     return 'tooltip'

    def headerData(self, col_nr, orientation=Qt.Horizontal, role=Qt.DisplayRole):
        """Geef de gegevens van een kolom- of rijkop.

        Parameters
        ----------
        col_nr : int
            Kolomnummer (of rijnummer bij een verticale kop).
        orientation : Qt.Orientation, optional
            ``Qt.Horizontal`` of ``Qt.Vertical``.
        role : Qt.ItemDataRole, optional
            Rol waarvoor de gegevens worden gevraagd.

        Returns
        -------
        str or QSize or None
            Horizontaal de kolomnaam (``DisplayRole``) of de tooltip (``ToolTipRole``); verticaal een
            ``QSize`` met breedte 10, zodat de grijze balk voor de rij smal blijft.

        Notes
        -----
        De verticale tak test ``if Qt.SizeHintRole`` en niet de meegegeven rol; die voorwaarde is
        altijd waar, dus de ``QSize`` komt bij elke rol terug.
        """
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return self.columns[col_nr].column_name
            elif role == Qt.ToolTipRole:
                return self.columns[col_nr].column_tooltip
        else:
            # give grey balk at start of row a small dimension to select row
            if Qt.SizeHintRole:
                return QSize(10, 0)
