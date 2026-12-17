# -*- coding: utf-8 -*-
# (c) Nelen & Schuurmans, see LICENSE.rst.
# bewerking threedi_result_selection.py van de ThreeDiToolbox QGis plugin
"""Knop met keuzemenu om de geselecteerde hydrovakken een begroeiingsvariant te geven.

Bewerking van ``threedi_result_selection.py`` uit de QGIS-plugin ThreeDiToolbox.
"""

import logging
import os

from qgis.gui import QgsMessageBar
from qgis.PyQt.QtCore import QObject
from qgis.PyQt.QtWidgets import QAction, QMenu

from legger.db.legger import BegroeiingsVariant
from legger.db.legger_database import LeggerDatabase
from legger.gui.user_message import messagebar_message

log = logging.getLogger(__name__)


class SetBegroeiingsvariant(QObject):
    """Onderdeel van de plugin dat een menu met begroeiingsvarianten uit de leggerdatabase toont.

    Het menu wordt opnieuw gevuld als de leggerdatabase wijzigt (signaal
    ``polderDatasourceChanged`` van ``root_tool``).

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

    Notes
    -----
    ``is_active`` en ``dialog`` worden gezet maar er wordt nergens een scherm aan ``dialog``
    toegekend.
    """

    tool_name = "zet begroeiingsvariant"

    def __init__(self, iface, root_tool):
        # Save reference to the QGIS interface
        QObject.__init__(self)
        self.iface = iface
        self.root_tool = root_tool

        # initialize plugin directory
        self.plugin_dir = os.path.dirname(__file__)

        self.icon_path = ":/plugins/legger/media/calculator-icon.png"
        self.menu_text = "Zet begroeiingsvariant voor selectie"

        # add listereners
        self.root_tool.polderDatasourceChanged.connect(self.set_variant_items)

        self.is_active = False
        self.dialog = None

    def set_variant_items(self, polder_datasource):
        """Vul het keuzemenu met de begroeiingsvarianten uit de leggerdatabase.

        Een fout bij het ophalen wordt als waarschuwing gelogd.

        Parameters
        ----------
        polder_datasource : str
            Pad naar de leggerdatabase; bij een lege waarde gebeurt er niets.

        Notes
        -----
        Het menu (``popupMenu``) bestaat pas na ``get_action``. Komt het signaal eerder, dan geeft
        dat een fout die hier wordt opgevangen en gelogd. De databasesessie blijft bewaard in
        ``self.session`` en wordt niet gesloten.
        """

        def callback_factory(variant_id):
            """Maak de functie die een menukeuze koppelt aan een begroeiingsvariant.

            Parameters
            ----------
            variant_id : int
                Id van de begroeiingsvariant.

            Returns
            -------
            callable
                Functie zonder argumenten die ``attach_variant`` met dit id aanroept.
            """
            return lambda: self.attach_variant(variant_id=variant_id)

        try:
            if polder_datasource:
                self.remove_variant_items()
                db = LeggerDatabase(polder_datasource)
                self.session = db.get_session()
                for variant in self.session.query(BegroeiingsVariant):
                    action = QAction(variant.naam, self.iface.mainWindow())
                    self.popupMenu.addAction(action)
                    action.triggered.connect(callback_factory(variant.id))
        except Exception as e:
            log.warning("not able to get begroeiingsvarianten. Melding: %s", e)

    def remove_variant_items(self):
        """Haal alle keuzes uit het menu."""
        for action in self.popupMenu.actions():
            # action.triggered.connect(lambda variant_id=variant.id: self.attach_variant(variant_id))
            self.popupMenu.removeAction(action)

    def get_action(self):
        """Maak de actie met het keuzemenu van begroeiingsvarianten.

        Returns
        -------
        QAction
            De actie "zet begroeiing" met het gevulde menu.
        """
        self.action_base = QAction("zet begroeiing", self.iface.mainWindow())
        self.popupMenu = QMenu(self.iface.mainWindow())
        self.set_variant_items(self.root_tool.polder_datasource)
        self.action_base.setMenu(self.popupMenu)
        # self.iface.addToolBarIcon(self.action_base)
        return self.action_base

    def attach_variant(self, variant_id, *args, **kwargs):
        """Zet de begroeiingsvariant op de geselecteerde features van de geselecteerde lagen.

        Per laag met het veld ``begroeiingsvariant_id`` worden de geselecteerde features bijgewerkt
        en opgeslagen, gevolgd door een melding met het aantal. Bij de eerste laag zonder dat veld
        volgt een foutmelding en stopt de verwerking.

        Parameters
        ----------
        variant_id : int
            Id van de begroeiingsvariant.
        *args : tuple
            Niet gebruikt.
        **kwargs : dict
            Niet gebruikt.

        Notes
        -----
        De code gebruikt ``iface.legendInterface()``, ``layer.pendingFields()``,
        ``layer.setCacheImage()`` en ``QgsMessageBar.INFO``; die horen bij QGIS 2 en bestaan niet
        meer in QGIS 3. De toekenning ``a = 1`` wordt niet gebruikt.
        """
        a = 1
        for layer in self.iface.legendInterface().selectedLayers():
            if any([a.name() == "begroeiingsvariant_id" for a in layer.pendingFields()]):
                # if not layer.isEditable():
                #     messagebar_message('Fout', 'Laag is niet bewerkbaar', QgsMessageBar.WARNING, 15)
                #     return

                features = layer.selectedFeatures()
                layer.startEditing()
                count = 0
                for feature in features:
                    feature["begroeiingsvariant_id"] = variant_id
                    count += 1
                    layer.updateFeature(feature)

                layer.commitChanges()

                messagebar_message(
                    "Gelukt", "{0} features op begroeiingsvariant gezet.".format(count), QgsMessageBar.INFO, 15
                )

                if self.iface.mapCanvas().isCachingEnabled():
                    layer.setCacheImage(None)
                else:
                    self.iface.mapCanvas().refresh()

            else:
                pass
                # todo: select editable layer with link to begroeiingsVariant
                messagebar_message("Fout", "Laag bevat geen link naar begroeiingsVariant", QgsMessageBar.WARNING, 15)
                return

    def on_unload(self):
        """Koppel het signaal van de leggerdatabase los als de plugin wordt uitgeladen."""
        self.root_tool.polderDatasourceChanged.disconnect(self.set_variant_items)

    def on_close_dialog(self):
        """Ruim op als het scherm wordt gesloten: koppel het signaal los en laat het scherm los.

        Notes
        -----
        ``dialog`` is in deze klasse altijd ``None``; een aanroep geeft daardoor een fout.
        """
        self.dialog.closingDialog.disconnect(self.on_close_dialog)

        self.dialog = None
        self.is_active = False
