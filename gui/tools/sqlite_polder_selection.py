# -*- coding: utf-8 -*-
# (c) Nelen & Schuurmans, see LICENSE.rst.
# bewerking threedi_result_selection.py van de ThreeDiToolbox QGis plugin
"""Knop in de werkbalk die het scherm opent waarin de leggerdatabase van de polder wordt gekozen.

Bewerking van ``threedi_result_selection.py`` uit de QGIS-plugin ThreeDiToolbox.
"""

from qgis.PyQt.QtCore import QObject

from legger.gui.views.polder_selection import PolderSelectionWidget
from legger.gui.window_utils import release_window


class DatabaseSelection(QObject):
    """Onderdeel van de plugin dat het scherm voor het kiezen van de leggerdatabase opent.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS, waarmee de plugin de applicatie kan aansturen.
    ref_root_tool : object
        Hoofdobject van de plugin, waar de verwijzingen naar databases en bestanden staan;
        bewaard als ``root_tool``.

    Attributes
    ----------
    icon_path : str
        Pad van het pictogram voor de werkbalk.
    menu_text : str
        Tekst bij de knop.
    is_active : bool
        Of het scherm open is.
    dialog : PolderSelectionWidget or None
        Het geopende scherm.
    """

    def __init__(self, iface, ref_root_tool):
        QObject.__init__(self)
        self.iface = iface
        self.root_tool = ref_root_tool

        self.icon_path = ":/plugins/legger/media/icon_add_datasource.png"
        self.menu_text = "Selecteer de spatialite database met de database van de hydro-objecten van de polder"

        self.is_active = False
        self.dialog = None

    def on_unload(self):
        """Sluit het scherm als de plugin wordt uitgeladen."""
        if self.dialog:
            self.dialog.close()

    def on_close_dialog(self):
        """Ruim op als het scherm wordt gesloten: koppel het signaal los en laat het scherm los."""
        self.dialog.closingDialog.disconnect(self.on_close_dialog)

        release_window(self.dialog)
        self.dialog = None
        self.is_active = False

    def run(self):
        """Open het scherm voor het kiezen van de leggerdatabase, of haal het naar voren als het al open is."""
        if not self.is_active:
            self.is_active = True

            if self.dialog is None:
                # Create the dialog (after translation) and keep reference
                self.dialog = PolderSelectionWidget(
                    parent=None, iface=self.iface, parent_class=self, root_tool=self.root_tool
                )

            # opruimen als het scherm sluit
            self.dialog.closingDialog.connect(self.on_close_dialog)

            # show the widget
            self.dialog.show()
        else:
            self.dialog.raise_()
