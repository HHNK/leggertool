"""Tijdelijke markeringen op de kaart voor een route door het netwerk."""

from qgis.core import Qgis, QgsCoordinateTransform, QgsDistanceArea, QgsPoint
from qgis.gui import QgsRubberBand, QgsVertexMarker
from qgis.PyQt.QtCore import Qt


class LeggerMapVisualisation(object):
    """Tekent een route en losse punten op de kaart met een lijn en markeringen.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS.
    source_crs : QgsCoordinateReferenceSystem
        Coördinatenstelsel van de brongegevens; de punten worden omgezet naar het stelsel van
        de kaart.

    Attributes
    ----------
    rb : QgsRubberBand
        Rode lijn van de actieve route.
    point_markers : list of QgsVertexMarker
        Markeringen van de punten op de route.
    hover_marker : QgsVertexMarker
        Kruisje op de plek die bij de muisaanwijzer in de grafiek hoort.
    active_route : object or None
        De route die nu getekend is.

    Notes
    -----
    ``set_sideview_route`` en ``hover_graph`` gebruiken ``mapCanvas().mapRenderer()``; die methode
    hoort bij QGIS 2 en bestaat niet meer in QGIS 3.
    """

    # self.line_layer.crs()
    def __init__(self, iface, source_crs):
        self.iface = iface

        self.source_crs = source_crs

        # temp layer for side profile trac
        self.rb = QgsRubberBand(self.iface.mapCanvas())
        self.rb.setColor(Qt.red)
        self.rb.setWidth(2)

        # temp layer for last selected point
        self.point_markers = []
        self.active_route = None

        self.hover_marker = QgsVertexMarker(self.iface.mapCanvas())
        self.hover_marker.setIconType(QgsVertexMarker.ICON_X)
        self.hover_marker.setColor(Qt.red)
        self.hover_marker.setPenWidth(6)

        self.dist_calc = QgsDistanceArea()

    def close(self):
        """Haal alle markeringen van de kaart, ook het kruisje van de muisaanwijzer."""
        self.reset()
        self.iface.mapCanvas().scene().removeItem(self.hover_marker)

    def set_sideview_route(self, route):
        """Teken een route op de kaart: de lijn en een rondje per punt.

        Parameters
        ----------
        route : object
            Route met ``path_vertexes`` (de punten van de lijn) en ``path_points`` (tuples van punt,
            punt-id en afstand).
        """
        self.reset()

        self.active_route = route
        transform = QgsCoordinateTransform(self.source_crs, self.iface.mapCanvas().mapRenderer().destinationCrs())

        for pnt in route.path_vertexes:
            t_pnt = transform.transform(pnt)
            self.rb.addPoint(t_pnt)

        for point, point_id, dist in route.path_points:
            marker = QgsVertexMarker(self.iface.mapCanvas())
            marker.setIconType(QgsVertexMarker.ICON_CIRCLE)
            marker.setColor(Qt.red)
            marker.setPenWidth(4)
            marker.setCenter(transform.transform(point))
            self.point_markers.append(marker)

    def reset(self):
        """Wis de lijn en de punten van de route en zet het kruisje op coördinaat (0, 0)."""
        self.rb.reset()
        self.active_route = None

        for marker in self.point_markers:
            self.iface.mapCanvas().scene().removeItem(marker)

        self.point_markers = []

        self.hover_marker.setCenter(QgsPoint(0.0, 0.0))

    def hover_graph(self, meters_from_start):
        """Zet het kruisje op de plek van de route die bij een afstand vanaf het begin hoort.

        Zonder actieve route gebeurt er niets. De afstand wordt begrensd op het bereik van de route.

        Parameters
        ----------
        meters_from_start : float
            Afstand vanaf het begin van de route in meters.

        Notes
        -----
        Van elk deel van ``route.path`` gebruikt de code de posities 0 (beginafstand), 1
        (eindafstand), 3 (richting; 1 is met de lijn mee) en 4 (de feature met de geometrie). De
        afstand op de lijn wordt omgerekend van meters naar graden.
        """
        transform = QgsCoordinateTransform(self.source_crs, self.iface.mapCanvas().mapRenderer().destinationCrs())

        if self.active_route is None:
            return

        if meters_from_start < 0.0:
            meters_from_start = 0.0
        elif len(self.active_route.path) > 0 and meters_from_start > self.active_route.path[-1][-1][1]:
            meters_from_start = self.active_route.path[-1][-1][1]

        for route_part in self.active_route.path:
            if meters_from_start <= route_part[-1][1]:
                for part in route_part:
                    if meters_from_start <= part[1]:
                        if part[3] == 1:
                            distance_on_line = meters_from_start - part[0]
                        else:
                            distance_on_line = part[1] - meters_from_start

                        length, unit_type = self.dist_calc.convertMeasurement(
                            distance_on_line, Qgis.Meters, Qgis.Degrees, False
                        )  # QGis.Degrees

                        point = part[4].geometry().interpolate(length)
                        self.hover_marker.setCenter(transform.transform(point.asPoint()))
                        return

    def hover_map(self, point_geometry):
        """Niet uitgewerkt; doet niets.

        Parameters
        ----------
        point_geometry : object
            Niet gebruikt.
        """
        pass

    def show_selectable_points(self, graph_tree):
        """Niet uitgewerkt; doet niets.

        Parameters
        ----------
        graph_tree : object
            Niet gebruikt.
        """
        pass

    def hide_selectable_points(self):
        """Niet uitgewerkt; doet niets."""
        pass
