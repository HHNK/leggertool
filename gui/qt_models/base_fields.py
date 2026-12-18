"""Velden (kolomdefinities) en veldwaarden voor ``BaseModel``."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor

VALUE_FIELD = 0
CHECKBOX_FIELD = 10
COLOR_FIELD = 20


field_nr = 0


def get_field_nr():
    """Geef het volgende volgnummer voor een veld.

    Het nummer loopt op per aanroep binnen de module en legt de volgorde vast waarin velden
    zijn aangemaakt.

    Returns
    -------
    int
        Het volgnummer.
    """
    global field_nr
    field_nr += 1
    return field_nr


class RowFieldValue(object):
    """Waarde van één kolom (veld) in één rij.

    Het veld is de ``BaseField`` (dus eigenlijk de kolom), de rij is een ``BaseModelRow``. De
    waarde is op te vragen in een vorm die Qt begrijpt.

    Parameters
    ----------
    row : BaseModelRow
        Rij waar deze veldwaarde bij hoort.
    field : BaseField
        Veld (kolomdefinitie).
    value : object, optional
        Beginwaarde. Bij ``None`` geldt de standaardwaarde van het veld; is die aanroepbaar, dan
        wordt ze aangeroepen met deze veldwaarde als argument.
    """

    def __init__(self, row, field, value=None):
        self.row = row
        self.field = field
        self._value = None

        if value is not None:
            self._value = value
        else:
            # TODO: use iscallable()?
            if hasattr(self.field.default_value, "__call__"):
                self._value = self.field.default_value(self)
            else:
                self._value = self.field.default_value

    @property
    def value(self):
        """Geef de huidige waarde.

        Returns
        -------
        object
            De waarde.
        """
        return self._value

    @value.setter
    def value(self, value):
        """Zet een nieuwe waarde.

        Bij een aanvinkveld worden ``Qt.Checked`` en ``Qt.Unchecked`` omgezet naar ``True`` en
        ``False``; een waarde die geen bool en geen van die twee is, wordt genegeerd.

        Parameters
        ----------
        value : object
            Nieuwe waarde.

        Returns
        -------
        object
            De waarde na het zetten (de returnwaarde van een property-setter wordt door Python niet
            doorgegeven).
        """
        if self.field.field_type == CHECKBOX_FIELD:
            if type(value) is bool:
                self._set_value(value)
            elif value == Qt.Checked:
                self._set_value(True)
            elif value == Qt.Unchecked:
                self._set_value(False)
        else:
            self._set_value(value)

        return self._value

    def _set_value(self, value, signal=True):
        """Zet de waarde als die verandert en verstuur ``dataChanged`` via het model.

        Parameters
        ----------
        value : object
            Nieuwe waarde.
        signal : bool, optional
            Bij ``True`` wordt ``dataChanged`` verstuurd als de waarde is veranderd en de rij een
            model heeft.
        """
        if value == self._value:
            # No need to set it and fire a signal and so.
            return
        self._value = value
        if signal:
            if self.row.model:
                index = self.row.model.index(self.row.get_row_nr(), self.field.column_nr)
                self.row.model.dataChanged.emit(index, index)

    @property
    def qvalue(self):
        """Geef de huidige waarde in een vorm voor Qt.

        Returns
        -------
        object
            ``Qt.Checked`` of ``Qt.Unchecked`` bij een aanvinkveld, een ``QColor`` bij een kleurveld
            (``None`` als er geen kleur is) en anders de waarde zelf.
        """
        if self.field.field_type == CHECKBOX_FIELD:
            if self.value:
                return Qt.Checked
            else:
                return Qt.Unchecked
        elif self.field.field_type == COLOR_FIELD:
            if self.value is not None:
                # make sure all values are int
                return QColor(*[int(v) for v in self.value])
        else:
            return self._value

    def __getattr__(self, prop_name):
        """Geef een eigenschap van het bijbehorende veld, rechtstreeks via deze veldwaarde.

        Hiermee zijn bijvoorbeeld ``default_value``, ``column_width`` en ``column_name`` van de
        ``BaseField`` op te vragen.

        Parameters
        ----------
        prop_name : str
            Naam van de eigenschap.

        Returns
        -------
        object
            Waarde van de eigenschap van het veld.

        Raises
        ------
        AttributeError
            Als het veld de eigenschap niet heeft.
        """
        if hasattr(self.field, prop_name):
            return getattr(self.field, prop_name)
        else:
            raise AttributeError


class BaseField(object):
    """Instellingen van een kolom: wat voor soort veld is het.

    Van belang is ``create_row_field()``, die een ``RowFieldValue`` maakt: de waarde van een rij
    voor deze kolom.

    Parameters
    ----------
    name : str, optional
        Naam van het veld; wordt bij het koppelen aan een model overschreven door de naam van het
        attribuut in ``Fields``.
    column_name : str, optional
        Tekst in de kolomkop; standaard de veldnaam.
    default_value : object or callable, optional
        Standaardwaarde, of een functie die de standaardwaarde levert.
    show : bool, optional
        Of de kolom getoond wordt.
    column_width : int, optional
        Kolombreedte in pixels; 0 is geen vaste breedte.
    """

    field_type = None

    def __init__(
        self,
        name=None,
        column_name=None,
        default_value=None,
        show=False,
        column_width=0,
    ):

        self.type = None
        self.name = name
        self.column_name = column_name
        self.default_value = default_value
        self.show = show
        self.column_width = column_width

        # get nr on creation to determine order in code, which will be equal
        # to the order of the columns
        self.column_nr = None
        self._nr = get_field_nr()
        self.model = None

    def contribute_to_class(self, name, model, column_nr):
        """Koppel het veld aan een model.

        Parameters
        ----------
        name : str
            Naam van het veld in het model.
        model : BaseModel
            Model waar het veld bij hoort.
        column_nr : int
            Kolomnummer van het veld in het model.
        """
        self.name = name
        if self.column_name is None:
            self.column_name = name
        self.model = model
        self.column_nr = column_nr

    def create_row_field(self, row, value=None):
        """Maak de veldwaarde van een rij voor deze kolom.

        Parameters
        ----------
        row : BaseModelRow
            Rij waar de veldwaarde bij hoort.
        value : object, optional
            Beginwaarde.

        Returns
        -------
        RowFieldValue
            De veldwaarde.
        """
        return RowFieldValue(row, field=self, value=value)


class ValueField(BaseField):
    """Veld voor waarden die als platte tekst getoond kunnen worden (tekst, geheel getal, kommagetal)."""

    field_type = VALUE_FIELD


class ColorField(BaseField):
    """Veld voor kleuren."""

    field_type = COLOR_FIELD


class CheckboxField(BaseField):
    """Veld voor booleans, getoond als aanvinkvakje."""

    field_type = CHECKBOX_FIELD
