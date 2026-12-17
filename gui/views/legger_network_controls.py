"""Constanten en hulpwidgets van het hoofdvenster."""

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
        return QApplication.translate(context, text, disambig, _encoding)
except AttributeError:

    def _translate(context, text, disambig):
        return QApplication.translate(context, text, disambig)


SHOW_ALL = "alle"
PRE_SELECTED = "opgegeven"
STANDARD = "standaard"

STRATEGY_THIS = "dit hydrovak"
STRATEGY_DONWSTREAM_ALL = "benedenstr. altijd"
STRATEGY_DONWSTREAM_LESS = "benedenstr. of meer"


class ExtendedCombo(QComboBox):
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
        super(ExtendedCombo, self).setModel(model)
        self.pFilterModel.setSourceModel(model)
        self.completer.setModel(self.pFilterModel)

    def setModelColumn(self, column):
        self.completer.setCompletionColumn(column)
        self.pFilterModel.setFilterKeyColumn(column)
        super(ExtendedCombo, self).setModelColumn(column)

    def view(self):
        return self.completer.popup()

    def index(self):
        return self.currentIndex()

    def setTextIfCompleterIsClicked(self, text):
        if text:
            index = self.findText(text)
            self.setCurrentIndex(index)


class clickTool(QgsMapToolIdentifyFeature):
    # from https://gis.stackexchange.com/a/371172

    def __init__(self, iface, layer, onClick):
        self.iface = iface
        self.canvas = self.iface.mapCanvas()
        self.layer = layer
        QgsMapToolIdentifyFeature.__init__(self, self.canvas, layer)
        self.onClick = onClick

    def canvasPressEvent(self, event):
        found_features = self.identify(event.x(), event.y(), [self.layer], QgsMapToolIdentify.TopDownAll)
        if found_features and len(found_features) > 0:
            self.onClick(found_features)
