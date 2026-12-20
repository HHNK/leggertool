# -*- coding: utf-8 -*-
# (c) Nelen & Schuurmans, see LICENSE.rst.
# bewerking threedi_result_selection.py van de ThreeDiToolbox QGis plugin
"""Knop in de werkbalk die het scherm opent waarmee de profielvarianten worden berekend.

Bewerking van ``threedi_result_selection.py`` uit de QGIS-plugin ThreeDiToolbox.
"""

import logging
import os

from qgis.PyQt.QtCore import QObject, Qt
from qgis.utils import plugins

from legger.gui.views.calculating_profiles import ProfileCalculationWidget
from legger.gui.window_utils import release_window

log = logging.getLogger(__name__)


class ProfileCalculations(QObject):
    """Onderdeel van de plugin dat het scherm voor het berekenen van profielvarianten opent.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS, waarmee de plugin de applicatie kan aansturen.
    root_tool : object
        Hoofdobject van de plugin, waar de verwijzingen naar databases en bestanden staan.

    Attributes
    ----------
    icon_path : str
        Pad van het pictogram voor de werkbalk.
    menu_text : str
        Tekst bij de knop.
    is_active : bool
        Of het scherm open is.
    dialog : ProfileCalculationWidget or None
        Het geopende scherm.
    """

    tool_name = "profile_variant_calculations"

    def __init__(self, iface, root_tool):
        # Save reference to the QGIS interface
        QObject.__init__(self)
        self.iface = iface
        self.root_tool = root_tool

        # initialize plugin directory
        self.plugin_dir = os.path.dirname(__file__)

        self.icon_path = ":/plugins/legger/media/calculator-icon.png"
        self.menu_text = "Bereken de mogelijke leggerprofiel varianten"

        self.is_active = False
        self.dialog = None

    def on_unload(self):
        """Sluit het scherm als de plugin wordt uitgeladen."""
        # disconnects
        if self.dialog:
            self.dialog.close()

    def on_close_dialog(self):
        """Ruim op als het scherm wordt gesloten: koppel het signaal los en laat het scherm los."""
        self.dialog.closingDialog.disconnect(self.on_close_dialog)

        release_window(self.dialog)
        self.dialog = None
        self.is_active = False

    def run(self):
        """Open het scherm voor het berekenen van profielvarianten, of haal het naar voren als het al open is.

        Notes
        -----
        De 3Di-gegevensbron komt uit de plugin ThreeDiToolbox. Lukt dat niet, om welke reden ook,
        dan gaat in plaats van de gegevensbron een tekst met een aanwijzing voor
        de gebruiker als ``ts_datasource`` naar het scherm.
        """
        try:
            tdi_plugin = plugins["ThreeDiToolbox"]
            ts_datasource = tdi_plugin.ts_datasource
        except Exception:
            ts_datasource = "Kies eerst 3Di output (model, simulatie (nc), sqlite1)"

        if not self.is_active:
            self.is_active = True

            if self.dialog is None:
                # Create the dialog (after translation) and keep reference
                self.dialog = ProfileCalculationWidget(
                    parent=None,
                    iface=self.iface,
                    polder_datasource=self.root_tool.polder_datasource,
                    ts_datasource=ts_datasource,
                    parent_class=self,
                )

            # connect to provide cleanup on closing of dockwidget
            self.dialog.closingDialog.connect(self.on_close_dialog)

            # show the widget
            self.dialog.show()
        else:
            self.dialog.setWindowState(self.dialog.windowState() & ~Qt.WindowMinimized | Qt.WindowActive)
            self.dialog.raise_()
