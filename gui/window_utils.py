"""Losse vensters van de leggertool vóór het hoofdvenster van QGIS houden."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QWidget

try:
    from qgis.utils import iface
except Exception:
    iface = None

# een dialoog met een ouder blijft op Windows en macOS vóór die ouder staan; de extra vlaggen
# houden de knoppen voor verkleinen, vergroten en sluiten in de titelbalk
WINDOW_FLAGS = (
    Qt.Dialog | Qt.WindowTitleHint | Qt.WindowSystemMenuHint | Qt.WindowMinMaxButtonsHint | Qt.WindowCloseButtonHint
)


def keep_above_qgis(widget):
    """Hang een los venster aan het hoofdvenster van QGIS, zodat het daar vóór blijft staan.

    Het venster blijft een eigen venster, maar verdwijnt niet meer achter QGIS als de gebruiker
    in QGIS klikt. Vóór andere programma's blijft het niet staan. Zonder hoofdvenster (buiten
    QGIS, in de tests) gebeurt er niets.

    Parameters
    ----------
    widget : QWidget
        Het venster; nog niet getoond.

    Notes
    -----
    Roep de functie aan vóór ``show``: het wijzigen van de ouder verbergt een venster dat al
    zichtbaar is.
    """
    main_window = iface.mainWindow() if iface is not None else None
    if not isinstance(main_window, QWidget):
        return
    widget.setParent(main_window, WINDOW_FLAGS)
