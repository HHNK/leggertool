"""Het laden en uitladen van de plugin langs de weg die QGIS neemt: ``classFactory``, ``initGui``, ``unload``.

De knoppen van de werkbalk en het opruimen van de werkbalk zelf staan in
``tests/test_vensters_en_knoppen.py``; hier gaat het om de ingang ``classFactory`` en de vier
onderdelen (bevindingen, punt 119).
"""

import logging

import pytest
from qgis.PyQt.QtCore import QObject
from qgis.PyQt.QtWidgets import QApplication, QMainWindow

import legger
from legger.gui import window_utils
from legger.gui.tools.legger_network_tool import LeggerNetworkTool
from legger.gui.tools.profile_variant_calculations import ProfileCalculations
from legger.gui.tools.set_begroeiingsvariant import SetBegroeiingsvariant
from legger.gui.tools.sqlite_polder_selection import DatabaseSelection
from legger.qgistools_plugin import Legger


class Interface(QObject):
    """Nagebootste QGIS-interface met een echt hoofdvenster, zodat de werkbalk ergens staat.

    Parameters
    ----------
    canvas : QgsMapCanvas
        Het kaartvenster van de testapplicatie.
    """

    def __init__(self, canvas):
        super().__init__()
        self.main_window = QMainWindow()
        self.canvas = canvas
        self.menu = []

    def mapCanvas(self):
        """Geef het kaartvenster."""
        return self.canvas

    def mainWindow(self):
        """Geef het hoofdvenster."""
        return self.main_window

    def addToolBar(self, name):
        """Voeg een werkbalk toe aan het hoofdvenster."""
        return self.main_window.addToolBar(name)

    def addPluginToMenu(self, menu, action):
        """Onthoud de menukeuze."""
        self.menu.append((menu, action))

    def removePluginMenu(self, menu, action):
        """Vergeet de menukeuze, als hij er was."""
        if (menu, action) in self.menu:
            self.menu.remove((menu, action))

    def removeToolBarIcon(self, action):
        """Doet niets; de knoppen staan in de eigen werkbalk."""


@pytest.fixture
def interface(iface, monkeypatch):
    """Een nagebootste interface; de logging en het hoofdvenster worden na de test opgeruimd."""
    namen = ("", "legger", "PyQt5.uic")
    bewaard = {naam: (list(logging.getLogger(naam).handlers), logging.getLogger(naam).level) for naam in namen}
    interface = Interface(iface.mapCanvas())
    monkeypatch.setattr(window_utils, "iface", interface)
    yield interface
    interface.main_window.close()
    QApplication.processEvents()
    for naam, (handlers, niveau) in bewaard.items():
        logger = logging.getLogger(naam)
        for handler in list(logger.handlers):
            if handler not in handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(niveau)


def test_laden_en_uitladen_met_de_vier_onderdelen(interface):
    plugin = legger.classFactory(interface)

    assert isinstance(plugin, Legger)
    assert plugin.iface is interface
    assert plugin.polder_datasource is None

    plugin.initGui()

    assert [type(tool) for tool in plugin.tools] == [
        DatabaseSelection,
        ProfileCalculations,
        LeggerNetworkTool,
        SetBegroeiingsvariant,
    ]
    assert len(plugin.toolbar.actions()) == 4
    assert len(plugin.actions) == 4
    # alleen het kiezen van de leggerdatabase staat aan zolang er geen database is gekozen
    assert [action.isEnabled() for action in plugin.toolbar.actions()] == [True, False, False, False]

    plugin.unload()

    assert plugin.tools == []
    assert plugin.toolbar is None
    assert interface.menu == []

    # opnieuw inschakelen (herladen van de plugin) geeft weer vier onderdelen
    plugin.initGui()
    assert len(plugin.tools) == 4
    assert len(plugin.toolbar.actions()) == 4
    plugin.unload()
