"""Kolommen van de leggerboom en de gegevens van één hydrovak daarin."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon

from legger.gui.formats import transform_none

from .tree import CHECKBOX_FIELD, INDICATION_HOVER, INDICATION_HOVER_FUNCTION


def to_string(value):
    """Zet een getal om naar tekst met twee decimalen.

    Parameters
    ----------
    value : float or None
        Het getal.

    Returns
    -------
    str
        Het getal met twee decimalen, of ``"-"`` bij ``None`` of als het opmaken een
        ``ValueError`` geeft.
    """
    if value is None:
        return "-"
    try:
        return "{:.2f}".format(value)
    except ValueError:
        return "-"


def try_float(value):
    """Zet een waarde om naar een kommagetal.

    Parameters
    ----------
    value : object
        De waarde.

    Returns
    -------
    float or None
        Het kommagetal, of ``None`` als omzetten niet lukt.
    """
    try:
        return float(value)
    except Exception:
        return None


def kijkprofiel_function(item, column_index):
    """Maak de tooltiptekst met het kijkprofiel van een hydrovak.

    Parameters
    ----------
    item : LeggerTreeItem
        Knoop van het hydrovak.
    column_index : int
        Kolomnummer; niet gebruikt.

    Returns
    -------
    str
        Tekst met diepte, waterbreedte, talud en reden van het kijkprofiel.
    """
    return "diepte: {} m\nwaterbreedte: {} m\ntalud: {}\nreden: {}".format(
        to_string(item.hydrovak.get("kijkp_diepte")),
        to_string(item.hydrovak.get("kijkp_breedte")),
        to_string(item.hydrovak.get("kijkp_talud")),
        item.hydrovak.get("kijkp_reden"),
    )


# field and display config of 'hydrovakken'
HORIZONTAL_HEADERS = (
    {"field": "code", "column_width": 125, "show": True},
    {"field": "hydro_id", "column_width": 100, "show": False},
    {
        "field": "sp",
        "field_type": CHECKBOX_FIELD,
        "column_width": 15,
        "single_selection": True,
        "default": False,
        "header": "s",
        "header_tooltip": "startpunt traject",
    },
    {
        "field": "ep",
        "header": "e",
        "field_type": CHECKBOX_FIELD,
        "column_width": 15,
        "single_selection": True,
        "default": False,
        "header_tooltip": "eindpunt traject",
    },
    {"field": "selected", "field_type": CHECKBOX_FIELD, "show": False, "single_selection": True, "default": False},
    {"field": "hover", "field_type": CHECKBOX_FIELD, "show": False, "column_width": 50, "default": Qt.Unchecked},
    {"field": "category", "header": "cat", "header_tooltip": "categorie waterlichaam", "column_width": 20},
    {"field": "soort_vak", "header": "srt", "show": True, "column_width": 15},
    {"field": "distance", "header": "afstand", "show": False, "column_width": 50},
    {"field": "length", "header": "leng", "round": 0, "show": True, "column_width": 25},
    {
        "field": "flow",
        "header": "Q afv",
        "header_tooltip": "debiet afvoer",
        "round": 3,
        "show": True,
        "column_width": 40,
    },
    {
        "field": "flow_inlet",
        "header": "Q inl",
        "header_tooltip": "debiet inlaat",
        "round": 3,
        "show": True,
        "column_width": 40,
    },
    {"field": "target_level", "show": False, "column_width": 50},
    {"field": "depth", "header": "diepte", "show": False, "column_width": 50},
    {
        "field": "width",
        "header": "breedte",
        "header_tooltip": "waterbreedte BGT of profiel",
        "show": True,
        "column_width": 50,
    },
    {"field": "variant_min_depth", "show": False, "column_width": 60},
    {"field": "variant_max_depth", "show": False, "column_width": 60},
    {
        "field": "selected_depth_tmp",
        "header": "sel d",
        "header_tooltip": "geselecteerde diepte tijdens hover over varianten",
        "column_width": 30,
    },
    {
        "field": "selected_depth",
        "header": "ond-dpt",
        "header_tooltip": "geselecteerde onderhoudsdiepte",
        "column_width": 50,
    },
    {
        "field": "selected_width",
        "header": "sel-breedte",
        "header_tooltip": "geselecteerde waterbreedte",
        "column_width": 50,
    },
    {
        "field": "verhang",
        "header": "verh afv",
        "round": 2,
        "header_tooltip": "verhang afvoer (cm/km)",
        "column_width": 60,
    },
    {
        "field": "verhang_inlaat",
        "header": "verh inl",
        "round": 2,
        "header_tooltip": "verhang inlaat (cm/km)",
        "column_width": 50,
    },
    {
        "field": "over_depth",
        "header": "over-dpt",
        "header_tooltip": "overdiepte (* obv theoretisch profiel)",
        "column_width": 50,
    },
    {
        "field": "over_width",
        "header": "over-brdt",
        "header_tooltip": "overbreedte (* obv theoretisch profiel)",
        "column_width": 50,
    },
    {
        "field": "begroeiingsvariant_id",
        "header": "vbeg",
        "header_tooltip": "vooraf gezette begroeiingsvariant id",
        "column_width": 50,
    },
    {
        "field": "selected_begroeiingsvariant_id",
        "header": "beg",
        "header_tooltip": "geselecteerde begroeiingsvariant id",
        "column_width": 30,
    },
    {"field": "score", "show": True, "header_tooltip": "score fit", "column_width": 40},
    {"field": "selected_variant_id", "show": False, "column_width": 100},
    {
        "field": "opmerkingen",
        "header": "opm",
        "header_tooltip": "opmerkingen bij hydrovak",
        "show": True,
        "column_width": 30,
        "field_type": INDICATION_HOVER,
    },
    {
        "field": "kijkp_breedte",
        "header": "kp",
        "header_tooltip": "kijkprofiel",
        "show": True,
        "column_width": 30,
        "field_type": INDICATION_HOVER_FUNCTION,
        "hover_function": kijkprofiel_function,
    },
)


class hydrovak_class(object):
    """Gegevensobject van een hydrovak voor de boom.

    Haalt waarden uit de feature van het hydrovak of, voor de extra velden, uit de eigen
    dictionary. Velden uit ``HORIZONTAL_HEADERS`` met een ``default`` krijgen die waarde als ze
    nog leeg zijn.

    Parameters
    ----------
    data_dict : dict
        Begingegevens voor de velden die niet in de feature staan.
    feature : QgsFeature
        Feature van het hydrovak.

    Attributes
    ----------
    field_mapping : dict
        Van veldnaam in de boom naar attribuutnaam van de feature.
    """

    def __init__(self, data_dict, feature):
        self.feature = feature

        self.feature_keys = [field.name() for field in feature.fields()]
        self.data_dict = data_dict

        self.field_mapping = {
            "category": "categorieoppwaterlichaam",
            "flow_3di": "debiet_3di",
            "flow_corrected": "debiet_aangepast",
            "flow": "debiet",
            "flow_inlet": "debiet_inlaat",
            "target_level": "streefpeil",
            "hydro_id": "id",
            "code": "code",
            "length": "lengte",
            "depth": "diepte",
            "width": "breedte",
            "soort_vak": "soort_vak",
            "duiker_count": "duiker_count",
            "variant_min_depth": "min_diepte",
            "variant_max_depth": "max_diepte",
            "selected_depth": "geselecteerd_diepte",
            "selected_width": "geselecteerd_breedte",
            "verhang": "geselecteerd_verhang",
            "verhang_inlaat": "geselecteerd_verhang_inlaat",
            "selected_variant_id": "geselecteerde_variant",
            "begroeiingsvariant_id": "begroeiingsvariant_id",
            "selected_begroeiingsvariant_id": "geselecteerde_begroeiingsvariant",
            "opmerkingen": "opmerkingen",
            "kijkp_breedte": "kijkp_breedte",
            "kijkp_diepte": "kijkp_diepte",
            "kijkp_talud": "kijkp_talud",
            "kijkp_reden": "kijkp_reden",
        }

        # set default values
        for field in HORIZONTAL_HEADERS:
            if "default" in field and self[field["field"]] is None:
                self[field["field"]] = field["default"]

    def __repr__(self):
        """Geef een korte omschrijving met de code van het hydrovak.

        Returns
        -------
        str
            De omschrijving.
        """
        return "hydrovak - %s" % (self.get("code"))

    def __getitem__(self, key, default_value=None):
        """Geef de waarde van een veld; gelijk aan ``get``.

        Parameters
        ----------
        key : str
            Veldnaam.
        default_value : object, optional
            Waarde als het veld ontbreekt.

        Returns
        -------
        object
            De waarde.
        """
        return self.get(key, default_value)

    def __setitem__(self, key, value):
        """Zet de waarde van een veld; gelijk aan ``set``.

        Parameters
        ----------
        key : str
            Veldnaam.
        value : object
            Nieuwe waarde.

        Returns
        -------
        hydrovak_class
            Het object zelf.
        """
        self.set(key, value)
        return self

    def update(self, update_dict):
        """Zet meerdere waarden tegelijk, zoals ``dict.update``.

        Parameters
        ----------
        update_dict : dict
            Van veldnaam naar nieuwe waarde.

        Returns
        -------
        hydrovak_class
            Het object zelf.
        """
        for key, value in update_dict.items():
            self.set(key, value)
        return self

    def data(self, column_nr, qvalue=False):
        """Geef de waarde van een kolom; gebruikt door het Qt-model.

        Parameters
        ----------
        column_nr : int
            Kolomnummer (positie in ``HORIZONTAL_HEADERS``).
        qvalue : bool, optional
            Bij ``True`` komt voor een aanvinkveld ``Qt.Checked`` of ``Qt.Unchecked`` terug.

        Returns
        -------
        object
            De waarde van het veld.

        Notes
        -----
        De grenscontrole gebruikt ``<=``; een kolomnummer gelijk aan het aantal kolommen geeft
        daardoor een ``IndexError`` en niet ``None``.
        """
        if column_nr <= len(HORIZONTAL_HEADERS):
            if qvalue:
                if HORIZONTAL_HEADERS[column_nr].get("field_type") == CHECKBOX_FIELD:
                    if self.get(HORIZONTAL_HEADERS[column_nr]["field"]):
                        return Qt.Checked
                    else:
                        return Qt.Unchecked
            return self.get(HORIZONTAL_HEADERS[column_nr]["field"])
        else:
            return None

    def setData(self, column, value, role=Qt.DisplayRole):
        """Zet de waarde van een kolom; gebruikt door het Qt-model.

        Bij een aanvinkveld worden ``Qt.Checked`` en ``Qt.Unchecked`` omgezet naar ``True`` en ``False``.

        Parameters
        ----------
        column : int
            Kolomnummer (positie in ``HORIZONTAL_HEADERS``).
        value : object
            Nieuwe waarde.
        role : Qt.ItemDataRole, optional
            Niet gebruikt; aanwezig om gelijk te zijn aan de Qt-functie.

        Returns
        -------
        bool
            Of de waarde is veranderd.
        """
        if HORIZONTAL_HEADERS[column].get("field_type") == CHECKBOX_FIELD:
            if type(value) is bool:
                value = value
            elif value == Qt.Checked:
                value = True
            elif value == Qt.Unchecked:
                value = False

        if value == self.get(HORIZONTAL_HEADERS[column]["field"]):
            # data not changed
            return False
        else:
            self.set(HORIZONTAL_HEADERS[column]["field"], value)
            return True

    def get(self, key, default_value=None):
        """Geef de waarde van een veld.

        De sleutel ``feature`` geeft de feature zelf, ``icon`` een pictogram op basis van
        ``end_arc_type`` (blauw rondje bij ``target``, wit rondje bij ``end``, anders leeg). Velden
        uit ``field_mapping`` die in de feature staan komen uit de feature, met Qt ``NULL`` omgezet
        naar ``None``. De rest komt uit de eigen dictionary.

        Parameters
        ----------
        key : str
            Veldnaam.
        default_value : object, optional
            Waarde als het veld niet in de eigen dictionary staat.

        Returns
        -------
        object
            De waarde.
        """
        if key == "feature":
            return self.feature
        elif key == "icon":
            if not self.data_dict.get("end_arc_type"):
                return QIcon()
            elif self.data_dict.get("end_arc_type") == "target":
                return QIcon(":/plugins/legger/media/circle_blue.png")
            elif self.data_dict.get("end_arc_type") == "end":
                return QIcon(":/plugins/legger/media/circle_white.png")
            else:
                return QIcon()
        elif key in self.field_mapping and self.field_mapping[key] in self.feature_keys:
            return transform_none(self.feature[self.field_mapping[key]])
        else:
            return self.data_dict.get(key, default_value)

    def set(self, key, value):
        """Zet de waarde van een veld.

        Velden uit ``field_mapping`` die in de feature staan worden op de feature gezet, de rest in
        de eigen dictionary. De sleutel ``icon`` wordt genegeerd.

        Parameters
        ----------
        key : str
            Veldnaam.
        value : object
            Nieuwe waarde.

        Returns
        -------
        hydrovak_class
            Het object zelf.
        """
        if key == "feature":
            self.feature = value
        elif key == "icon":
            pass
        elif key in self.field_mapping and self.field_mapping[key] in self.feature_keys:
            self.feature[self.field_mapping[key]] = value
        else:
            self.data_dict[key] = value
        return self
