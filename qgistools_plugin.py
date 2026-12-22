"""Hoofdklasse van de plugin: werkbalk, menu en de knoppen in QGIS."""

import logging
import os.path

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import QCoreApplication, QObject, QTranslator, pyqtSignal
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from legger import resources  # can be essential for the tool pictograms

# Import the code of the tools
from legger.gui.tools.legger_network_tool import LeggerNetworkTool
from legger.gui.tools.profile_variant_calculations import ProfileCalculations
from legger.gui.tools.set_begroeiingsvariant import SetBegroeiingsvariant
from legger.gui.tools.sqlite_polder_selection import DatabaseSelection

resources  # noqa
# Initialize Qt resources from file resources.py

log = logging.getLogger(__name__)


class Legger(QObject):
    """Hoofdobject van de plugin: maakt de werkbalk, het menu en de knoppen aan.

    Bewaart ook het pad van de gekozen leggerdatabase, dat de onderdelen van de plugin delen.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS, waarmee de plugin de applicatie kan aansturen.

    Attributes
    ----------
    polderDatasourceChanged : pyqtSignal
        Wordt afgegeven met het nieuwe pad als ``polder_datasource`` een waarde krijgt.
    plugin_dir : str
        De map boven de map van dit bestand.
    tools : list
        De onderdelen van de plugin; bestaat na ``initGui``.
    database_actions : list of QAction
        De knoppen die een leggerdatabase nodig hebben; ze staan uit zolang er geen is gekozen.
        Bestaat na ``initGui``.

    Notes
    -----
    Bij het aanmaken wordt een vertaalbestand ``i18n/legger_<taal>.qm`` gezocht onder ``plugin_dir``
    en geladen als het bestaat. ``plugin_dir`` is de map boven de plugin en de plugin heeft geen map
    ``i18n``; er wordt dus geen vertaling geladen.
    """

    polderDatasourceChanged = pyqtSignal(object)

    def __init__(self, iface):
        log.debug("Legger init")

        super(Legger, self).__init__(iface)

        self.iface = iface

        # initialize plugin directory
        self.plugin_dir = os.path.join(os.path.dirname(__file__), os.path.pardir)

        # initialize locale
        # de instelling kan ontbreken
        locale = (QgsSettings().value("locale/userLocale") or "")[0:2]
        locale_path = os.path.join(self.plugin_dir, "i18n", "legger_{}.qm".format(locale))

        if os.path.exists(locale_path):
            self.translator = QTranslator()
            self.translator.load(locale_path)
            QCoreApplication.installTranslator(self.translator)

        self.polder_datasource = None

    @property
    def polder_datasource(self):
        """Pad naar de gekozen leggerdatabase; een wijziging geeft het signaal ``polderDatasourceChanged``."""
        return self._polder_datasource

    @polder_datasource.setter
    def polder_datasource(self, value):
        self._polder_datasource = value
        self.polderDatasourceChanged.emit(value)

    # noinspection PyMethodMayBeStatic
    def tr(self, message):
        """Vertaal een tekst via de vertaalfunctie van Qt, in de context ``legger``.

        Parameters
        ----------
        message : str
            Te vertalen tekst.

        Returns
        -------
        str
            De vertaalde tekst; zonder geladen vertaling de tekst zelf.
        """
        # noinspection PyTypeChecker,PyArgumentList,PyCallByClass
        return QCoreApplication.translate("legger", message)

    def add_action(
        self,
        icon_path,
        text,
        callback,
        enabled_flag=True,
        add_to_menu=True,
        add_to_toolbar=True,
        status_tip=None,
        whats_this=None,
        parent=None,
    ):
        """Maak een actie en zet die in de werkbalk en in het menu van de plugin.

        Parameters
        ----------
        icon_path : str
            Pad van het pictogram: een pad in de Qt-resources (``:/plugins/...``) of een bestand.
        text : str
            Tekst van de actie in het menu.
        callback : callable
            Functie die wordt aangeroepen als de actie wordt gekozen.
        enabled_flag : bool, optional
            Of de actie aan staat.
        add_to_menu : bool, optional
            Of de actie in het menu van de plugin komt.
        add_to_toolbar : bool, optional
            Of de actie in de werkbalk komt.
        status_tip : str, optional
            Tekst voor de statusbalk als de muis op de actie staat.
        whats_this : str, optional
            Tekst voor "Wat is dit?".
        parent : QWidget, optional
            Ouder van de actie.

        Returns
        -------
        QAction
            De aangemaakte actie; die staat ook in ``self.actions``.
        """

        icon = QIcon(icon_path)
        action = QAction(icon, text, parent)
        action.triggered.connect(callback)
        action.setEnabled(enabled_flag)

        if status_tip is not None:
            action.setStatusTip(status_tip)

        if whats_this is not None:
            action.setWhatsThis(whats_this)

        if add_to_toolbar:
            self.toolbar.addAction(action)

        if add_to_menu:
            self.iface.addPluginToMenu(self.menu, action)

        self.actions.append(action)
        return action

    def initGui(self):
        """Maak de werkbalk "Legger", de onderdelen van de plugin en hun knoppen aan.

        QGIS roept deze methode aan bij het laden van de plugin. Een onderdeel met ``get_action``
        levert zelf zijn actie voor de werkbalk; voor de andere onderdelen komt er een actie in de
        werkbalk en in het menu van de plugin die ``run`` van het onderdeel aanroept.

        Alle knoppen behalve die voor het kiezen van de leggerdatabase staan uit zolang er geen
        leggerdatabase is gekozen.
        """
        log.info("Legger initGui")

        self.actions = []
        self.menu = self.tr("&legger")

        # Set toolbar and init a few toolbar widgets
        self.toolbar = self.iface.addToolBar("Legger")
        self.toolbar.setObjectName("Legger")

        # Init tools
        self.read_database = DatabaseSelection(self.iface, self)
        self.load_profiles = ProfileCalculations(self.iface, self)
        self.network_tool = LeggerNetworkTool(self.iface, self)
        self.set_begroeiingsvariant = SetBegroeiingsvariant(self.iface, self)

        self.tools = []
        self.tools.append(self.read_database)
        self.tools.append(self.load_profiles)
        self.tools.append(self.network_tool)
        self.tools.append(self.set_begroeiingsvariant)

        self.database_actions = []
        for tool in self.tools:
            if hasattr(tool, "get_action"):
                action = tool.get_action()
                self.actions.append(action)
                self.toolbar.addAction(action)

            else:
                action = self.add_action(
                    tool.icon_path,
                    text=self.tr(tool.menu_text),
                    callback=tool.run,
                    parent=self.iface.mainWindow(),
                )
            if tool is not self.read_database:
                self.database_actions.append(action)

        self.polderDatasourceChanged.connect(self.update_database_actions)
        self.update_database_actions(self.polder_datasource)

    def update_database_actions(self, polder_datasource):
        """Zet de knoppen die een leggerdatabase nodig hebben aan of uit.

        Parameters
        ----------
        polder_datasource : str or None
            Pad van de gekozen leggerdatabase; zonder pad gaan de knoppen uit.
        """
        for action in self.database_actions:
            action.setEnabled(bool(polder_datasource))

    def unload(self):
        """Haal de acties uit menu en werkbalk, laat elk onderdeel opruimen en verwijder de werkbalk.

        QGIS roept deze methode aan bij het uitladen van de plugin.
        """
        log.info("Legger unload")

        self.polderDatasourceChanged.disconnect(self.update_database_actions)

        for action in self.actions:
            self.iface.removePluginMenu(self.menu, action)
            self.iface.removeToolBarIcon(action)
            self.toolbar.removeAction(action)

        for tool in self.tools:
            tool.on_unload()

        self.tools = []
        self.database_actions = []

        # verwijderen, niet alleen verbergen: anders komt er bij opnieuw inschakelen een tweede werkbalk bij
        self.iface.mainWindow().removeToolBar(self.toolbar)
        self.toolbar.deleteLater()
        self.toolbar = None
