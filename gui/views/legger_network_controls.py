"""Constanten en hulpwidgets van het hoofdvenster.

Bevat de teksten van de begroeiingsfilters, de keuzelijst met zoekfunctie
(``ExtendedCombo``) en het kaartgereedschap om een hydrovak aan te klikken
(``clickTool``).
"""

from qgis._gui import QgsMapToolIdentify, QgsMapToolIdentifyFeature
from qgis.PyQt.QtCore import (
    QSortFilterProxyModel,
    Qt,
)
from qgis.PyQt.QtWidgets import (
    QApplication,
    QComboBox,
    QCompleter,
)

precision = 0.000001

try:
    _encoding = QApplication.UnicodeUTF8

    def _translate(context, text, disambig):
        """Vertaal een tekst via Qt.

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
        """
        return QApplication.translate(context, text, disambig, _encoding)
except AttributeError:

    def _translate(context, text, disambig):
        """Vertaal een tekst via Qt.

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
        """
        return QApplication.translate(context, text, disambig)


SHOW_ALL = "alle"
PRE_SELECTED = "opgegeven"
STANDARD = "standaard"

STRATEGY_THIS = "dit hydrovak"
STRATEGY_DONWSTREAM_ALL = "benedenstr. altijd"
STRATEGY_DONWSTREAM_LESS = "benedenstr. of meer"


class ExtendedCombo(QComboBox):
    """Keuzelijst waarin getypt kan worden om de opties te filteren.

    Het tekstveld is bewerkbaar. De getypte tekst wordt, zonder onderscheid
    tussen hoofd- en kleine letters, als filter gezet op een proxymodel dat de
    lijst met suggesties vult. De lijst met suggesties vervangt de gewone
    uitklaplijst.

    Parameters
    ----------
    parent : QWidget, optional
        Bovenliggend widget.

    Attributes
    ----------
    completer : QCompleter
        Levert de lijst met suggesties onder het tekstveld.
    pFilterModel : QSortFilterProxyModel
        Filtert het model van de keuzelijst op de getypte tekst.
    """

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
        """Zet het model van de keuzelijst, het filter en de suggesties.

        Parameters
        ----------
        model : QAbstractItemModel
            Model met de opties.
        """
        super(ExtendedCombo, self).setModel(model)
        self.pFilterModel.setSourceModel(model)
        self.completer.setModel(self.pFilterModel)

    def setModelColumn(self, column):
        """Zet de kolom van het model die getoond en doorzocht wordt.

        Parameters
        ----------
        column : int
            Nummer van de kolom.
        """
        self.completer.setCompletionColumn(column)
        self.pFilterModel.setFilterKeyColumn(column)
        super(ExtendedCombo, self).setModelColumn(column)

    def view(self):
        """Geef de lijst met suggesties als weergave van de keuzelijst.

        Returns
        -------
        QAbstractItemView
            De popup van de ``completer``.
        """
        return self.completer.popup()

    def index(self):
        """Geef de index van de gekozen optie.

        Returns
        -------
        int
            Uitkomst van ``currentIndex()``.
        """
        return self.currentIndex()

    def setTextIfCompleterIsClicked(self, text):
        """Kies de optie die in de lijst met suggesties is aangeklikt.

        Parameters
        ----------
        text : str
            Tekst van de aangeklikte suggestie. Bij een lege tekst gebeurt er niets.
        """
        if text:
            index = self.findText(text)
            self.setCurrentIndex(index)


class clickTool(QgsMapToolIdentifyFeature):
    """Kaartgereedschap dat bij een klik de objecten van een laag doorgeeft.

    Parameters
    ----------
    iface : QgisInterface
        Interface van QGIS; levert het kaartvenster.
    layer : QgsVectorLayer
        Laag waarin bij een klik gezocht wordt.
    onClick : callable
        Wordt aangeroepen met de lijst van gevonden objecten
        (``QgsMapToolIdentify.IdentifyResult``) als de klik iets raakt.

    Attributes
    ----------
    iface : QgisInterface
        Interface van QGIS.
    canvas : QgsMapCanvas
        Kaartvenster waarop het gereedschap werkt.
    layer : QgsVectorLayer
        Laag waarin gezocht wordt.
    onClick : callable
        Functie die de gevonden objecten krijgt.
    """

    # from https://gis.stackexchange.com/a/371172

    def __init__(self, iface, layer, onClick):
        self.iface = iface
        self.canvas = self.iface.mapCanvas()
        self.layer = layer
        QgsMapToolIdentifyFeature.__init__(self, self.canvas, layer)
        self.onClick = onClick

    def canvasPressEvent(self, event):
        """Zoek de objecten van de laag onder de muisklik en geef ze door aan ``onClick``.

        Parameters
        ----------
        event : QgsMapMouseEvent
            De muisklik op de kaart.
        """
        found_features = self.identify(event.x(), event.y(), [self.layer], QgsMapToolIdentify.TopDownAll)
        if found_features and len(found_features) > 0:
            self.onClick(found_features)
