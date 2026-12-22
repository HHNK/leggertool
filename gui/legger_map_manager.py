# -*- coding: utf-8 -*-
"""Kaartlagen voor het leggerscherm: de hydrovakken en de tijdelijke lagen voor selectie en muisaanwijzer."""

import logging
import os
import time

from qgis.core import QgsDataSourceUri, QgsField, QgsVectorLayer
from qgis.PyQt.QtCore import QMetaType

from legger.gui.kaart import rendering_paused
from legger.gui.map_layers import LayerManager

log = logging.getLogger(__name__)


class LeggerMapManager(object):
    """Beheert de kaartlagen van het leggerscherm.

    Bij het aanmaken worden de vaste kaartlagen van de legger aan de kaart toegevoegd en wordt de
    laaggroep van het leggerscherm leeggemaakt. Tekent de kaart op dat moment, dan wordt het
    tekenen eerst gestopt en de kaart daarna ververst (``rendering_paused``), zodat er geen laag
    verdwijnt terwijl die getekend wordt. De tijdelijke lagen staan in het geheugen en
    worden bij de eerste aanvraag gemaakt.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS.
    path_legger_db : str
        Pad naar de leggerdatabase (sqlite).

    Attributes
    ----------
    map_manager : LayerManager
        Beheer van de laaggroepen en vaste kaartlagen.
    network_layer_group : QgsLayerTreeGroup
        Laaggroep waarin de lagen van het leggerscherm komen.
    style_path : str
        Map met de stijlbestanden van de lagen.
    """

    def __init__(self, iface, path_legger_db):

        self.path_legger_db = path_legger_db
        self.iface = iface

        self.map_manager = LayerManager(self.path_legger_db)
        # Het opnieuw opbouwen haalt bestaande lagen weg. Een stijl met een aggregaat (maximum() in
        # "laatst aangepast") gebruikt tijdens het tekenen de laag zelf; die laag weghalen terwijl
        # de kaart tekent, kan QGIS laten crashen. Daarom eerst het tekenen stoppen.
        with rendering_paused(self.iface):
            self.map_manager.add_layers_to_map()
            self.network_layer_group, new = self.map_manager.get_or_create_networktool_root(clear=True)
        self.style_path = os.path.join(os.path.dirname(__file__), os.pardir, "layer_styles", "legger")

        self._virtual_tree_layer = None
        self._endpoint_layer = None
        self._track_layer = None
        self._hover_layer = None
        self._hover_startpoint_layer = None
        self._selected_layer = None
        self._crs = None

    def _get_crs(self):
        """Geef het coördinatenstelsel van de hydrovakken, voor de geheugenlagen.

        Bij de eerste aanroep wordt het stelsel gelezen uit een nieuwe laag op
        ``hydroobjects_kenmerken`` (``get_line_layer``) en bewaard; latere aanroepen geven de
        bewaarde waarde.

        Returns
        -------
        str
            Code van het coördinatenstelsel, bijvoorbeeld ``"EPSG:28992"``.
        """
        if self._crs is None:
            self._crs = self.get_line_layer().crs().authid()
        return self._crs

    def get_line_layer(self, add_to_map=False, geometry_col="GEOMETRY"):
        """Geef de tabel ``hydroobjects_kenmerken`` (hydrovakken met kenmerken) als vectorlaag.

        Elke aanroep maakt een nieuwe laag; de duur komt in het logboek.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met de standaardstijl in de laaggroep van het leggerscherm; de
            tabel wordt dan als subquery geladen.
        geometry_col : str, optional
            Kolom die als geometrie wordt gebruikt.

        Returns
        -------
        QgsVectorLayer
            Vectorlaag van de tabel.
        """

        def get_layer(spatialite_path, table_name, geom_column=""):
            """Maak een vectorlaag van een tabel in een spatialite-database.

            Parameters
            ----------
            spatialite_path : str
                Pad naar de database.
            table_name : str
                Naam van de tabel; ook de naam van de laag.
            geom_column : str, optional
                Naam van de geometriekolom.

            Returns
            -------
            QgsVectorLayer
                De vectorlaag.
            """
            uri2 = QgsDataSourceUri()
            uri2.setDatabase(spatialite_path)
            uri2.setDataSource(
                "", '(SELECT * FROM "{}")'.format(table_name) if add_to_map else table_name, geom_column
            )

            return QgsVectorLayer(uri2.uri(), table_name, "spatialite")

        start = time.perf_counter()
        layer = get_layer(self.path_legger_db, "hydroobjects_kenmerken", geometry_col)
        seconds_open = time.perf_counter() - start

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group, layer, os.path.join(self.style_path, "hydroobjects_kenmerken.qml")
            )

        log.info(
            "kaartlaag 'hydroobjects_kenmerken' (%s): %.2f s (openen %.2f s)",
            "op de kaart" if add_to_map else "niet op de kaart",
            time.perf_counter() - start,
            seconds_open,
        )

        return layer

    def get_virtual_tree_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Verbonden hydrovakken" met de lijnen van de actieve boom.

        De laag wordt bij de eerste aanroep gemaakt, met velden voor onder meer gewicht, hydrovak-id,
        dieptes, streefpeil en categorie. Het vullen gebeurt elders, als de boom of het startpunt
        wijzigt.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De lijnenlaag in het geheugen.
        """
        if not self._virtual_tree_layer:
            # create_layer
            crs = self._get_crs()
            self._virtual_tree_layer = QgsVectorLayer(
                "linestring?crs={0}".format(crs), "Verbonden hydrovakken", "memory"
            )

            self._virtual_tree_layer.dataProvider().addAttributes(
                [
                    QgsField("weight", QMetaType.Type.Double),
                    QgsField("line_id", QMetaType.Type.LongLong),
                    QgsField("hydro_id", QMetaType.Type.LongLong),
                    QgsField("min_depth", QMetaType.Type.Double),
                    QgsField("var_min_depth", QMetaType.Type.Double),
                    QgsField("var_max_depth", QMetaType.Type.Double),
                    QgsField("target_level", QMetaType.Type.Double),
                    QgsField("category", QMetaType.Type.Int),
                ]
            )

            self._virtual_tree_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group,
                self._virtual_tree_layer,
                os.path.join(self.style_path, "verbonden_hydrovakken.qml"),
            )
        return self._virtual_tree_layer

    def get_endpoint_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Eindpunten" met de eindpunten van de boom.

        De laag wordt bij de eerste aanroep gemaakt, met de velden ``id``, ``hydro_id``, ``typ`` en
        ``vertex_id``.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De puntenlaag in het geheugen.
        """
        if not self._endpoint_layer:
            # create_layer
            crs = self._get_crs()
            self._endpoint_layer = QgsVectorLayer("point?crs={0}".format(crs), "Eindpunten", "memory")

            self._endpoint_layer.dataProvider().addAttributes(
                [
                    QgsField("id", QMetaType.Type.LongLong),
                    QgsField("hydro_id", QMetaType.Type.QString),
                    QgsField("typ", QMetaType.Type.QString),
                    QgsField("vertex_id", QMetaType.Type.LongLong),
                ]
            )

            self._endpoint_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group, self._endpoint_layer, os.path.join(self.style_path, "end_points.qml")
            )

        return self._endpoint_layer

    def get_track_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Geselecteerde traject" voor het traject tussen start- en eindpunt.

        De laag wordt bij de eerste aanroep gemaakt, met het veld ``line_id``.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De lijnenlaag in het geheugen.
        """
        if not self._track_layer:
            # create_layer
            crs = self._get_crs()
            self._track_layer = QgsVectorLayer("linestring?crs={0}".format(crs), "Geselecteerde traject", "memory")

            self._track_layer.dataProvider().addAttributes([QgsField("line_id", QMetaType.Type.LongLong)])

            self._track_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group, self._track_layer, os.path.join(self.style_path, "selected_traject.qml")
            )

        return self._track_layer

    def get_hover_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Muisaanwijzer" voor het hydrovak onder de muisaanwijzer.

        De laag wordt bij de eerste aanroep gemaakt, met het veld ``line_id``.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De lijnenlaag in het geheugen.
        """
        if not self._hover_layer:
            # create_layer
            crs = self._get_crs()
            self._hover_layer = QgsVectorLayer("linestring?crs={0}".format(crs), "Muisaanwijzer", "memory")

            self._hover_layer.dataProvider().addAttributes([QgsField("line_id", QMetaType.Type.LongLong)])

            self._hover_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group, self._hover_layer, os.path.join(self.style_path, "hover_hydro.qml")
            )

        return self._hover_layer

    def get_selected_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Geselecteerd hydroobject" voor het geselecteerde hydrovak.

        De laag wordt bij de eerste aanroep gemaakt, met het veld ``line_id``.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De lijnenlaag in het geheugen.
        """
        if not self._selected_layer:
            # create_layer
            crs = self._get_crs()
            self._selected_layer = QgsVectorLayer(
                "linestring?crs={0}".format(crs), "Geselecteerd hydroobject", "memory"
            )

            self._selected_layer.dataProvider().addAttributes([QgsField("line_id", QMetaType.Type.LongLong)])

            self._selected_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group, self._selected_layer, os.path.join(self.style_path, "selected_hydro.qml")
            )

        return self._selected_layer

    def get_hover_startpoint_layer(self, add_to_map=False):
        """Geef de geheugenlaag "Startpunt" voor het startpunt onder de muisaanwijzer.

        De laag wordt bij de eerste aanroep gemaakt, met het veld ``line_id``.

        Parameters
        ----------
        add_to_map : bool, optional
            Bij ``True`` komt de laag met stijl in de laaggroep van het leggerscherm.

        Returns
        -------
        QgsVectorLayer
            De puntenlaag in het geheugen.
        """
        if not self._hover_startpoint_layer:
            # create_layer
            crs = self._get_crs()
            self._hover_startpoint_layer = QgsVectorLayer("point?crs={0}".format(crs), "Startpunt", "memory")

            self._hover_startpoint_layer.dataProvider().addAttributes([QgsField("line_id", QMetaType.Type.LongLong)])

            self._hover_startpoint_layer.updateFields()

        if add_to_map:
            self.map_manager.add_layer_to_group(
                self.network_layer_group,
                self._hover_startpoint_layer,
                os.path.join(self.style_path, "hover_startpoint.qml"),
            )

        return self._hover_startpoint_layer
