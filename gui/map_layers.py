"""Laaggroepen en vaste kaartlagen van de legger in het QGIS-project."""

import logging
import os.path
import tempfile
from collections import OrderedDict, namedtuple

from qgis.core import QgsDataSourceUri, QgsProject, QgsVectorLayer

log = logging.getLogger(__name__)

LayerDefinition = namedtuple(
    "LayerDefinition", ("name", "layer_name", "field", "style", "geometry_field", "range", "is_view")
)


class LayerManager:
    """Maakt de laaggroepen van de legger aan en zet de kaartlagen uit de leggerdatabase op de kaart.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS.
    spatialite_path : str
        Pad naar de leggerdatabase (spatialite).

    Attributes
    ----------
    legger_root_name : str
        Naam van de hoofdgroep ("legger").
    legger_netwerktool_name : str
        Naam van de groep voor het leggerscherm ("aanwijzen").
    legger_maplayers_name : str
        Naam van de groep met vaste kaartlagen ("kaartlagen").
    """

    def __init__(self, iface, spatialite_path):

        self.iface = iface
        self.spatialite_path = spatialite_path

        self.legger_root_name = "legger"
        self.legger_netwerktool_name = "aanwijzen"
        self.legger_maplayers_name = "kaartlagen"

    def _get_or_create_group(self, base_group, name, position=0, open_new=True, open_existing=True, clear=False):
        """Geef een laaggroep met deze naam, en maak die aan als ze nog niet bestaat.

        Parameters
        ----------
        base_group : QgsLayerTreeGroup
            Groep waarin gezocht en aangemaakt wordt.
        name : str
            Naam van de groep.
        position : int, optional
            Positie van een nieuwe groep binnen ``base_group``.
        open_new : bool, optional
            Of een nieuwe groep opengeklapt wordt.
        open_existing : bool, optional
            Of een bestaande groep opengeklapt wordt.
        clear : bool, optional
            Bij ``True`` wordt een bestaande groep leeggemaakt.

        Returns
        -------
        tuple of (QgsLayerTreeGroup, bool)
            De groep, en of die nieuw is aangemaakt.
        """
        new = False
        group = base_group.findGroup(name)
        if group is None:
            group = base_group.insertGroup(position, name)
            new = True
            group.setExpanded(open_new)
        else:
            group.setExpanded(open_existing)
            if clear:
                group.removeAllChildren()
        return group, new

    def add_layer_to_group(self, group, vector_layer, style_path, visible=True, position=0):
        """Voeg een vectorlaag met stijl toe aan het project en zet die in een laaggroep.

        Parameters
        ----------
        group : QgsLayerTreeGroup
            Groep waarin de laag komt.
        vector_layer : QgsVectorLayer
            De laag.
        style_path : str
            Pad naar het stijlbestand (qml).
        visible : bool, optional
            Of de laag zichtbaar is.
        position : int, optional
            Positie van de laag binnen de groep.
        """
        vector_layer.loadNamedStyle(style_path)
        QgsProject.instance().addMapLayer(vector_layer, False)
        group.insertLayer(position, vector_layer)
        QgsProject.instance().layerTreeRoot().findLayer(vector_layer).setItemVisibilityChecked(visible)
        # legend = self.iface.legendInterface()
        # legend.setLayerVisible(vector_layer, visible)

    def get_or_create_legger_root(self, clear=False):
        """Geef de hoofdgroep van de legger, en maak die aan als ze nog niet bestaat.

        Parameters
        ----------
        clear : bool, optional
            Bij ``True`` wordt een bestaande groep leeggemaakt.

        Returns
        -------
        tuple of (QgsLayerTreeGroup, bool)
            De groep, en of die nieuw is aangemaakt.
        """
        root = QgsProject.instance().layerTreeRoot()
        return self._get_or_create_group(root, self.legger_root_name, clear=clear)

    def get_or_create_networktool_root(self, clear=False):
        """Geef de groep voor het leggerscherm binnen de hoofdgroep, en maak die aan als ze nog niet bestaat.

        Parameters
        ----------
        clear : bool, optional
            Bij ``True`` wordt een bestaande groep leeggemaakt.

        Returns
        -------
        tuple of (QgsLayerTreeGroup, bool)
            De groep, en of die nieuw is aangemaakt.
        """
        legger_root, new = self.get_or_create_legger_root()
        return self._get_or_create_group(legger_root, self.legger_netwerktool_name, clear=clear)

    def get_or_create_maplayers_root(self, clear=False):
        """Geef de groep met vaste kaartlagen binnen de hoofdgroep, en maak die aan als ze nog niet bestaat.

        Parameters
        ----------
        clear : bool, optional
            Bij ``True`` wordt een bestaande groep leeggemaakt.

        Returns
        -------
        tuple of (QgsLayerTreeGroup, bool)
            De groep, en of die nieuw is aangemaakt.
        """
        legger_root, new = self.get_or_create_legger_root()
        return self._get_or_create_group(legger_root, self.legger_maplayers_name, position=2, clear=clear)

    def add_layers_to_map(self):
        """Zet de vaste kaartlagen van de legger per thema in de groep met kaartlagen.

        De groep wordt eerst leeggemaakt. Per laag wordt het stijlbestand uit ``layer_styles/legger``
        gelezen, wordt ``<<variable>>`` vervangen door de veldnaam en wordt het resultaat als nieuw
        stijlbestand in de tijdelijke map gezet. Lagen die niet geldig zijn worden overgeslagen. De
        lagen staan na het toevoegen uit en de themagroepen zijn dichtgeklapt.

        Notes
        -----
        Het veld ``range`` van ``LayerDefinition`` wordt niet gebruikt. De eerste ``QgsDataSourceUri``
        (voor de tabel ``legger_source``) wordt opgebouwd maar niet gebruikt; de code die daar een
        laag van maakte staat in commentaar. Het gelezen stijlbestand wordt niet expliciet gesloten.
        """
        # {layer_name: [(name, layer, field, style, geometry_field, range, is_view), ...], ... }

        styled_layers = OrderedDict(
            [
                (
                    "basisgegevens",
                    [
                        LayerDefinition(
                            "debiet", "hydroobject", "debiet", "debiet", "geometry", "min_max_line", False
                        ),
                        LayerDefinition(
                            "taludvoorkeur",
                            "hydroobjects_kenmerken",
                            "taludvoorkeur",
                            "taludvoorkeur",
                            "geometry",
                            None,
                            False,
                        ),
                        LayerDefinition(
                            "grondsoort", "hydroobjects_kenmerken", "grondsoort", "grondsoort", "geometry", None, False
                        ),
                        LayerDefinition(
                            "categorie",
                            "hydroobject",
                            "categorieoppwaterlichaam",
                            "category",
                            "geometry",
                            "min_max_line",
                            False,
                        ),
                        # ('du debiet', 'duikersifonhevel', 'debiet', 'debiet', 'geometry', 'min_max_line'),
                    ],
                ),
                (
                    "Opstuwing",
                    [
                        LayerDefinition(
                            "Totale opstuwing",
                            "hydroobjects_selected_legger",
                            "",
                            "totaal_verhang",
                            "geometry",
                            None,
                            True,
                        )
                    ],
                ),
                (
                    "tbv begroeiingsgraad",
                    [
                        LayerDefinition(
                            "aanwijzen",
                            "hydroobject",
                            "begroeiingsvariant_id",
                            "begroeiingsvariant",
                            "geometry",
                            None,
                            False,
                        ),
                        # tijdelijk uit, kost veel tijd om te laden
                        # LayerDefinition('begroeiingsadvies', 'begroeiingsadvies', 'advies_id', 'begroeiingsvariant', 'geometry',
                        #                 None, True),
                        # LayerDefinition('begroeiingsvariant', 'begroeiingsadvies', 'aangew_bv_id', 'begroeiingsvariant',
                        #                 'geometry', None, True),
                        # ('sterk min profiel', 'ruimte_view', 'ruim', 'min_max_line', 'geometry', None),
                        # ('ruimte', 'ruimte_view', 'over_width', 'min_max_line', 'geometry', None),
                    ],
                ),
                (
                    "gekozen legger",
                    [
                        LayerDefinition(
                            "voortgang", "hydroobjects_selected_legger", "", "voortgang", "geometry", None, True
                        ),
                        LayerDefinition(
                            "laatst aangepast",
                            "hydroobjects_selected_legger",
                            "",
                            "laatst aangepast",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "verhang", "hydroobjects_selected_legger", "", "verhang", "geometry", None, True
                        ),
                        LayerDefinition(
                            "gekozen onderhouds diepte [m]",
                            "hydroobjects_selected_legger",
                            "",
                            "gekozen_diepte",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "gekozen legger diepte [m]",
                            "hydroobjects_selected_legger",
                            "",
                            "gekozen_hydraulische_diepte",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "overdiepte [m]", "hydroobjects_selected_legger", "", "overdiepte", "geometry", None, True
                        ),
                        LayerDefinition(
                            "gekozen bodembreedte [m]",
                            "hydroobjects_selected_legger",
                            "",
                            "gekozen_bodembreedte",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "gekozen waterbreedte [m]",
                            "hydroobjects_selected_legger",
                            "",
                            "gekozen_waterbreedte",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "gekozen overbreedte totaal [m]",
                            "hydroobjects_selected_legger",
                            "",
                            "overbreedte_totaal",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "gekozen begroeiingsvariant",
                            "hydroobjects_selected_legger",
                            "geselecteerde_begroeiingsvariant",
                            "begroeiingsvariant",
                            "geometry",
                            None,
                            True,
                        ),
                    ],
                ),
                (
                    "herverdelingcheck",
                    [
                        LayerDefinition(
                            "debiet 3di", "hydroobject", "debiet_3di", "debiet_3di", "geometry", "min_max_line", False
                        ),
                        LayerDefinition(
                            "punten balans - herverdeling tov origineel",
                            "graph_nodes",
                            "",
                            "punt_wb_diff",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "punten balans - gekop. 3di resultaten",
                            "graph_nodes",
                            "",
                            "punt_wb_edi",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition("koppelpunten", "graph_nodes", "", "koppelpunten", "geometry", None, True),
                        LayerDefinition(
                            "gewogen afstand vanaf eindpunt",
                            "hydroobject",
                            "",
                            "gewogen_afstand",
                            "geometry",
                            None,
                            True,
                        ),
                        LayerDefinition(
                            "debiet aangepast", "hydroobject", "", "debiet_aangepast", "geometry", None, True
                        ),
                        LayerDefinition(
                            "debiet verhouding",
                            "hydroobject",
                            "",
                            "debiet_aangepast_verhouding",
                            "geometry",
                            None,
                            True,
                        ),
                    ],
                ),
                (
                    "achtergrond",
                    [
                        LayerDefinition("watervlakken", "waterdeel", "", "waterdeel", "geometry", None, False),
                        LayerDefinition("Peilen", "peilen", "", "peilen", "geometry", None, False),
                    ],
                ),
            ]
        )

        maplayer_group, new = self.get_or_create_maplayers_root()
        maplayer_group.removeAllChildren()

        # add source stat metadata
        uri = QgsDataSourceUri()
        uri.setDatabase(self.spatialite_path.replace("\\", "/"))
        uri.setDataSource("", "legger_source", "")

        # vector_layer = QgsVectorLayer(uri.uri(), 'metadata statistiek bronnen', 'spatialite')
        # QgsProject.instance().addMapLayer(
        #     vector_layer,
        #     False)
        # stat_group.insertLayer(0, vector_layer)

        tmp_dir = tempfile.gettempdir()

        for group, layers in styled_layers.items():
            qgroup = maplayer_group.insertGroup(100, group)
            qgroup.setExpanded(False)

            for layer in layers:
                layer: LayerDefinition

                log.info("create layer %s", layer.name)

                uri = QgsDataSourceUri()
                uri.setDatabase(self.spatialite_path.replace("\\", "/"))
                if layer.is_view:
                    uri.setDataSource("", "(SELECT * FROM {})".format(layer.layer_name), layer.geometry_field)
                else:
                    uri.setDataSource("", layer.layer_name, layer.geometry_field)

                vector_layer = QgsVectorLayer(uri.uri(), layer.name, "spatialite")

                if vector_layer.isValid():
                    style_path = os.path.join(
                        os.path.dirname(os.path.realpath(__file__)),
                        os.path.pardir,
                        "layer_styles",
                        "legger",
                        layer.style + ".qml",
                    )
                    style = open(style_path, "r").read()

                    # replace by column name
                    style = style.replace("<<variable>>", layer.field)

                    new_style_path = os.path.join(tmp_dir, "cr_" + layer.style + "_" + layer.field + ".qml")

                    new_style_file = open(new_style_path, "w")
                    new_style_file.write(style)
                    new_style_file.close()

                    log.info("add layer %s", layer.name)
                    self.add_layer_to_group(qgroup, vector_layer, new_style_path, visible=False, position=100)
