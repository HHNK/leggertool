# -*- coding: utf-8 -*-
# (c) Nelen & Schuurmans, see LICENSE.rst.
# bewerking threedi_result_selection.py van de ThreeDiToolbox QGis plugin
"""Knop met keuzemenu om de geselecteerde hydrovakken een begroeiingsvariant te geven.

Bewerking van ``threedi_result_selection.py`` uit de QGIS-plugin ThreeDiToolbox.
"""

import logging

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
    action_base : QAction
        De actie "zet begroeiing" in de werkbalk; bestaat pas na ``get_action``.
    popupMenu : QMenu
        Het keuzemenu met de begroeiingsvarianten; bestaat pas na ``get_action``.
    """

    def __init__(self, iface, root_tool):
        QObject.__init__(self)
        self.iface = iface
        self.root_tool = root_tool

        # het menu volgt de gekozen leggerdatabase
        self.root_tool.polderDatasourceChanged.connect(self.set_variant_items)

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
        """Haal alle keuzes uit het menu en ruim ze op."""
        for action in self.popupMenu.actions():
            self.popupMenu.removeAction(action)
            # de keuze hangt aan het hoofdvenster van QGIS en zou anders blijven bestaan
            action.deleteLater()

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
        return self.action_base

    def attach_variant(self, variant_id):
        """Zet de begroeiingsvariant op de geselecteerde features van de geselecteerde lagen.

        Per laag met het veld ``begroeiingsvariant_id`` worden de geselecteerde features bijgewerkt
        en opgeslagen, gevolgd door een melding met het aantal features waarbij dat is gelukt. Bij de
        eerste laag zonder dat veld volgt een foutmelding en stopt de verwerking. Een laag zonder
        geselecteerde features wordt overgeslagen, met een melding.

        Parameters
        ----------
        variant_id : int
            Id van de begroeiingsvariant.

        Notes
        -----
        De geselecteerde lagen zijn de lagen die in het lagenpaneel zijn aangeklikt. Lukt het
        opslaan van een laag niet, dan worden de wijzigingen teruggedraaid en volgt een foutmelding.
        Staat een laag al in bewerking, dan wordt er niets gewijzigd: opslaan of terugdraaien zou
        ook de eigen bewerkingen van de gebruiker raken.
        """
        for layer in self.iface.layerTreeView().selectedLayers():
            if not hasattr(layer, "fields") or layer.fields().indexFromName("begroeiingsvariant_id") < 0:
                messagebar_message("Fout", "Laag bevat geen link naar begroeiingsVariant", 1, 15)
                return

            if layer.isEditable():
                messagebar_message(
                    "Fout",
                    "Laag '{0}' staat in bewerking; sla de bewerking eerst op of annuleer haar.".format(layer.name()),
                    1,
                    15,
                )
                return

            features = layer.selectedFeatures()
            if not features:
                messagebar_message(
                    "Let op",
                    "Geen hydrovakken geselecteerd in laag '{0}'; er is niets gewijzigd.".format(layer.name()),
                    1,
                    15,
                )
                continue

            layer.startEditing()
            count = 0
            for feature in features:
                feature["begroeiingsvariant_id"] = variant_id
                if layer.updateFeature(feature):
                    count += 1

            if not layer.commitChanges():
                layer.rollBack()
                messagebar_message("Fout", "Begroeiingsvariant kon niet worden opgeslagen in de laag", 2, 15)
                return

            messagebar_message("Gelukt", "{0} features op begroeiingsvariant gezet.".format(count), 0, 15)
            layer.triggerRepaint()

    def on_unload(self):
        """Koppel het signaal van de leggerdatabase los als de plugin wordt uitgeladen."""
        self.root_tool.polderDatasourceChanged.disconnect(self.set_variant_items)
