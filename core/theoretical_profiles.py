"""Berekening van theoretische profielvarianten en het verhang per hydrovak.

Per hydrovak wordt voor een reeks dieptes en voor elke begroeiingsvariant het smalste
profiel gezocht waarvan het verhang binnen de norm blijft. Het verhang wordt berekend
met de formule van Pitlo en Griffioen. Taluds en overdieptes volgen uit de grondsoort
en de waterbreedte (zie ``HydroObject``). De uitkomsten komen in de tabel ``varianten``.

Eenheden: breedtes en dieptes in m, debiet in m3/s, verhang in cm/km.
"""

import logging
import os
import sqlite3
import typing
from decimal import Decimal, getcontext
from math import sqrt

try:
    from legger.db.legger import Varianten, get_or_create
    from legger.db.legger_database import load_spatialite
except ImportError:
    from db.legger_database import load_spatialite

log = logging.getLogger("legger." + __name__)

getcontext().prec = 8

"""
Boundary Conditions
"""
Km = 25  # Manning coefficient in m**(1/3/s)
Kb = 23  # Bos and Bijkerk coefficient in 1/s

DEFAULT_MINIMAL_WATER_DEPTH = Decimal(0.3)
DEFAULT_MINIMAL_BOTTOM_WIDTH = Decimal(0.2)  # (m) Ditch bottom width can not be smaller dan 0,2m.


def sorter_none_last(a):
    """Geef een sorteersleutel waarbij None achteraan komt.

    Parameters
    ----------
    a : float, Decimal or None
        Te sorteren waarde.

    Returns
    -------
    float or Decimal
        De waarde zelf, of oneindig als de waarde None is.
    """
    if a is None:
        return float("inf")
    return a


"""
Slope functions
"""


def get_gradient_norm(grondsoort):
    """Geef de norm voor het verhang bij een grondsoort.

    Parameters
    ----------
    grondsoort : str
        Naam van de grondsoort; hoofdletters maken niet uit.

    Returns
    -------
    float
        Maximaal toegestaan verhang [cm/km]: 2,0 voor veen en 3,0 voor alle andere grondsoorten
        (``HydroObject.gradient_norm_table``).

    Notes
    -----
    Een grondsoort None geeft een ``AttributeError``; daar wordt niet op gecontroleerd.
    """
    if grondsoort.lower() == "veen":
        return HydroObject.gradient_norm_table["veen"]
    return HydroObject.gradient_norm_table["default"]


def calc_pitlo_griffioen(
    flow, ditch_bottom_width, water_depth, slope, friction_manning, friction_begroeiing, begroeiingsdeel
):
    """Bereken het verhang van de waterspiegel volgens Pitlo en Griffioen.

    Het profiel is een trapezium. Een deel van de natte doorsnede is begroeid; door het open deel
    stroomt het water volgens Manning en door het begroeide deel evenredig met het verhang.

    Parameters
    ----------
    flow : float or None
        Debiet [m3/s]. Er wordt met de absolute waarde gerekend.
    ditch_bottom_width : float or Decimal
        Bodembreedte van het (hydraulische) profiel [m].
    water_depth : float or Decimal
        Waterdiepte van het (hydraulische) profiel [m].
    slope : float or Decimal
        Talud als 1:``slope`` (meters horizontaal per meter verticaal).
    friction_manning : float
        Ruwheid volgens Manning (km) voor het open deel [m^(1/3)/s].
    friction_begroeiing : float
        Weerstandscoëfficiënt van het begroeide deel.
    begroeiingsdeel : float
        Deel van de natte doorsnede dat begroeid is (0 tot 1).

    Returns
    -------
    float
        Verhang [cm/km]. 0.0 als het debiet None is, 99999999 als er geen begroeid deel is
        (``B == 0``) en 99999 als de berekening een ``TypeError`` geeft.

    Notes
    -----
    De berekening zoals die in de code staat:

    - waterbreedte ``W = b + 2 * d * talud``;
    - natte doorsnede ``A = 0.5 * (W - b) * d + b * d``;
    - open deel ``A1 = (1 - begroeiingsdeel) * A``, begroeid deel ``A2 = begroeiingsdeel * A``;
    - omtrek ``P = W + 2 * (1 - begroeiingsdeel) * d`` (dus met de waterbreedte, niet met de
      lengte van bodem en taluds);
    - hydraulische straal ``R = A1 / P``;
    - ``C = friction_manning * A1 * R^(2/3)`` en ``B = A2 * friction_begroeiing``.

    Het debiet is ``Q = C * sqrt(i) + B * i``. Opgelost naar het verhang ``i`` [m/m]::

        i = (2*B*Q + C^2 - C * sqrt(4*B*Q + C^2)) / (2 * B^2)

    De uitkomst wordt met 100000 vermenigvuldigd om van m/m naar cm/km te gaan.

    Bij ``begroeiingsdeel == 0`` of ``friction_begroeiing == 0`` is ``B`` nul en volgt de
    vaste waarde 99999999; er wordt dan niet teruggevallen op de formule van Manning.
    """
    if flow is None:
        return 0.0
    flow = abs(flow)
    water_depth = float(water_depth)
    ditch_bottom_width = float(ditch_bottom_width)
    slope = float(slope)

    width_at_waterlevel = ditch_bottom_width + 2 * water_depth * slope

    ditch_circumference = width_at_waterlevel + 2 * (1 - begroeiingsdeel) * water_depth

    total_cross_section_area = (
        0.5 * (width_at_waterlevel - ditch_bottom_width) * water_depth + ditch_bottom_width * water_depth
    )

    A_1 = (1 - begroeiingsdeel) * total_cross_section_area
    A_2 = begroeiingsdeel * total_cross_section_area
    R = A_1 / ditch_circumference
    B = A_2 * friction_begroeiing
    C = friction_manning * A_1 * (R**0.66666666666667)

    if B == 0:
        gradient = 99999999
    else:
        try:
            gradient = 100000 * (2 * B * flow + C**2 - C * sqrt(4 * B * flow + C**2)) / (2 * B**2)
        except TypeError:
            gradient = 99999

    return gradient


def calc_hydraulic_radius(ditch_bottom_width, water_depth, slope):
    """Bereken natte omtrek, natte doorsnede en hydraulische straal van een trapeziumprofiel.

    Parameters
    ----------
    ditch_bottom_width : float
        Bodembreedte [m].
    water_depth : float
        Waterdiepte [m].
    slope : float
        Talud als 1:``slope`` (meters horizontaal per meter verticaal).

    Returns
    -------
    ditch_circumference : float
        Natte omtrek [m]: bodembreedte plus de lengte van beide taluds,
        ``b + 2 * sqrt(d^2 + (talud * d)^2)``.
    ditch_cross_section_area : float
        Natte doorsnede [m2]: ``b * d + talud * d^2``.
    hydraulic_radius : float
        Hydraulische straal [m]: natte doorsnede gedeeld door natte omtrek.
    """
    ditch_circumference = (
        ditch_bottom_width
        + (sqrt(water_depth**2 + (slope * water_depth) ** 2))
        + (sqrt(water_depth**2 + (slope * water_depth) ** 2))
    )

    ditch_cross_section_area = (
        ditch_bottom_width * water_depth
        + (0.5 * (water_depth * slope) * water_depth)
        + (0.5 * (water_depth * slope) * water_depth)
    )

    # Formule: Hydraulische Straal = Nat Oppervlak/ Natte Omtrek
    hydraulic_radius = ditch_cross_section_area / ditch_circumference
    return ditch_circumference, ditch_cross_section_area, hydraulic_radius


def calc_bos_bijkerk(normative_flow, ditch_bottom_width, water_depth, slope, friction_bos_bijkerk=Kb):
    """Bereken het verhang van de waterspiegel volgens De Bos en Bijkerk.

    Parameters
    ----------
    normative_flow : float
        Maatgevend debiet [m3/s].
    ditch_bottom_width : float
        Bodembreedte [m].
    water_depth : float
        Waterdiepte [m].
    slope : float
        Talud als 1:``slope`` (meters horizontaal per meter verticaal).
    friction_bos_bijkerk : float, optional
        Coëfficiënt van De Bos en Bijkerk [1/s]; standaard ``Kb`` (23).

    Returns
    -------
    float
        Verhang [cm/km].

    Notes
    -----
    Formule, met ``A`` en ``R`` uit ``calc_hydraulic_radius``::

        verhang = (Q / (A * Kb * d^(1/3) * R^(1/2)))^2 * 100000

    Wordt nergens in de plugin aangeroepen.
    """
    ditch_circumference, ditch_cross_section_area, hydraulic_radius = calc_hydraulic_radius(
        ditch_bottom_width, water_depth, slope
    )

    # Formule: Gradient = Q / (((A*Kb*(waterdiepte^1/3))*(hydraulische straal^1/2)^2)*100000)
    gradient_bos_bijkerk = (
        (
            normative_flow
            / (ditch_cross_section_area * friction_bos_bijkerk * (water_depth**0.333333) * (hydraulic_radius**0.5))
        )
        ** 2
    ) * 100000

    return gradient_bos_bijkerk


def calc_manning(normative_flow, ditch_bottom_width, water_depth, slope, friction_manning=Km):
    """Bereken het verhang van de waterspiegel volgens Manning.

    Parameters
    ----------
    normative_flow : float
        Maatgevend debiet [m3/s].
    ditch_bottom_width : float
        Bodembreedte [m].
    water_depth : float
        Waterdiepte [m].
    slope : float
        Talud als 1:``slope`` (meters horizontaal per meter verticaal).
    friction_manning : float, optional
        Ruwheid volgens Manning [m^(1/3)/s]; standaard ``Km`` (25).

    Returns
    -------
    float
        Verhang [cm/km].

    Notes
    -----
    Formule, met ``A`` en ``R`` uit ``calc_hydraulic_radius``::

        verhang = (Q / (A * Km * R^(2/3)))^2 * 100000

    Wordt nergens in de plugin aangeroepen.
    """
    ditch_circumference, ditch_cross_section_area, hydraulic_radius = calc_hydraulic_radius(
        ditch_bottom_width, water_depth, slope
    )

    # Formule: Verhang = ((Q / (A*Km*(hydraulische straal^(2/3)))^2)*100000
    gradient_manning = (
        (normative_flow / (ditch_cross_section_area * friction_manning * (hydraulic_radius**0.666667))) ** 2
    ) * 100000

    return gradient_manning


def get_depth_list(from_depth, to_depth):
    """Geef de dieptes waarvoor profielvarianten worden berekend.

    De stap is 0,05 m tot 1 m diepte, 0,10 m tot 2 m en daarboven 0,20 m.
    Er wordt met exacte decimalen gerekend, zodat de reeks niet afhangt van
    afrondingsfouten van floats.

    Parameters
    ----------
    from_depth : float or Decimal
        Kleinste diepte [m].
    to_depth : float or Decimal
        Grootste diepte [m]; de reeks loopt tot en met deze waarde.

    Returns
    -------
    list of Decimal
        Oplopende dieptes [m].
    """
    out: typing.List[Decimal] = []
    # via str, zodat bijvoorbeeld 0.3 exact 0.3 wordt en niet 0.29999...
    depth = Decimal(str(float(from_depth)))
    to_depth = Decimal(str(float(to_depth)))

    while depth <= to_depth:
        out.append(depth)

        if depth < Decimal("1"):
            depth += Decimal("0.05")
        elif depth < Decimal("2"):
            depth += Decimal("0.10")
        else:
            depth += Decimal("0.20")

    return out


class HydroObject(object):
    """Hydrovak met de gegevens en rekenregels voor het bepalen van profielvarianten.

    Legt de norm voor het verhang, het talud en de overdiepte vast per grondsoort en waterbreedte,
    en rekent tussen waterbreedte, bodembreedte en diepte.

    Rekenregels (klassevariabelen):

    - ``gradient_norm_table``: norm voor het verhang, 2,0 cm/km voor veen en 3,0 cm/km voor de rest.
    - ``slopes``: talud (1:x) per waterbreedte. Veen: tot en met 4 m 1:2, tot en met 10 m 1:3,
      daarboven 1:4. Overige grondsoorten: tot en met 6 m 1:1,5, daarboven 1:2.
    - ``over_depth``: overdiepte per waterbreedte. Veen: tot en met 2 m 0,25 m, daarboven 0,35 m.
      Overige grondsoorten: tot en met 6 m 0,15 m, daarboven 0,20 m.

    De diepte van een leggerprofiel is de hydraulische diepte plus de overdiepte. Het hydraulische
    profiel heeft dezelfde waterbreedte en hetzelfde talud, maar is de overdiepte minder diep en
    heeft dus een bredere bodem.

    Parameters
    ----------
    object_id : int
        Id van het hydrovak.
    object_code : str
        Code van het hydrovak.
    ditch_depth : float or None
        Gemeten diepte van de watergang [m].
    zpeil_diff : float or None
        Zomerpeil min streefpeil [m]; None wordt 0.
    ditch_width : float or None
        Gemeten waterbreedte [m]; geldt als maximale waterbreedte van een variant. None wordt 999.
    category : int
        Categorie van de watergang (``categorieoppwaterlichaam``).
    slope_preference : float or None
        Voorkeurstalud (1:x). Als dit is ingevuld gaat het boven de taludtabel.
    grondsoort : str or None
        Grondsoort; wordt omgezet naar kleine letters, None wordt een lege tekst.
    length : float
        Lengte van het hydrovak [m].
    normative_flow : float or None
        Maatgevend debiet voor afvoer [m3/s].
    debiet_inlaat : float or None
        Debiet bij inlaat [m3/s].

    Attributes
    ----------
    check_water_widths : list
        Oplopende grenzen van de waterbreedte [m] waarop talud of overdiepte verandert, met None
        (geen bovengrens) als laatste.
    gradient_norm : float
        Norm voor het verhang bij afvoer [cm/km].
    gradient_norm_inlaat : float
        Norm voor het verhang bij inlaat [cm/km]; gelijk aan ``gradient_norm``.
    """

    gradient_norm_table = {"veen": 2.0, "default": 3.0}

    """
     Compute the slope and width according to:
     Veenhydraulic_ditch_width
         - Waterbreedte tot 4 m, talud 1:2
         - Waterbreedte 4-10 m, talud 1:3
         - Waterbreedte >10 m, talud 1:4
     Klei/ Zand
         - Waterbreedte tot 6 m, talud 1:1,5
         - Waterbreedte >6 m talud 1:2
     """

    slopes = {
        "veen": [
            {"max_width_m": Decimal(4.0), "slope_1_on": Decimal(2.0)},
            {"max_width_m": Decimal(10.0), "slope_1_on": Decimal(3.0)},
            {"max_width_m": None, "slope_1_on": Decimal(4.0)},
        ],
        "default": [
            {"max_width_m": Decimal(6.0), "slope_1_on": Decimal(1.5)},
            {"max_width_m": None, "slope_1_on": Decimal(2.0)},
        ],
    }
    over_depth = {
        "veen": [
            {"max_width_m": Decimal(2.0), "over_depth": Decimal(0.25)},
            {"max_width_m": None, "over_depth": Decimal(0.35)},
        ],
        "default": [
            {"max_width_m": Decimal(6.0), "over_depth": Decimal(0.15)},
            {"max_width_m": None, "over_depth": Decimal(0.20)},
        ],
    }

    def __init__(
        self,
        object_id,
        object_code,
        ditch_depth,
        zpeil_diff,
        ditch_width,
        category,
        slope_preference,
        grondsoort,
        length,
        normative_flow,
        debiet_inlaat,
    ):

        self.object_id = object_id
        self.object_code = object_code
        self.ditch_depth = Decimal(ditch_depth) if ditch_depth is not None else None
        self.zpeil_diff = Decimal(zpeil_diff) if zpeil_diff is not None else Decimal(0)
        self.ditch_width = Decimal(ditch_width) if ditch_width is not None else Decimal(999)
        self.category = category
        self.slope_preference = slope_preference
        self.grondsoort = grondsoort.lower() if grondsoort is not None else ""
        self.length = length
        self.normative_flow = normative_flow
        self.debiet_inlaat = debiet_inlaat
        self.check_water_widths = sorted(
            set([s["max_width_m"] for s in self.slope_table] + [s["max_width_m"] for s in self.over_depth_table]),
            key=sorter_none_last,
        )

        self.gradient_norm_inlaat = None
        self.gradient_norm = None
        self.set_grondsoort(self.grondsoort)

    def set_grondsoort(self, grondsoort):
        """Zet de grondsoort en de bijbehorende normen voor het verhang.

        Parameters
        ----------
        grondsoort : str
            Grondsoort in kleine letters. Een grondsoort die niet in ``gradient_norm_table`` staat
            krijgt de norm van ``default``.

        Notes
        -----
        ``check_water_widths`` wordt hier niet opnieuw bepaald; die blijft horen bij de grondsoort
        waarmee het object is aangemaakt.
        """
        self.grondsoort = grondsoort
        if self.grondsoort in self.gradient_norm_table:
            self.gradient_norm = self.gradient_norm_table[self.grondsoort]
        else:
            self.gradient_norm = self.gradient_norm_table["default"]

        self.gradient_norm_inlaat = self.gradient_norm

    @property
    def slope_table(self):
        """Taludtabel (list of dict) van de grondsoort, of die van ``default`` als de grondsoort ontbreekt."""
        return self.slopes[self.grondsoort] if self.grondsoort in self.slopes else self.slopes["default"]

    def get_slope(self, water_width):
        """Geef het talud bij een waterbreedte.

        Parameters
        ----------
        water_width : Decimal or None
            Waterbreedte [m]. None wordt gelezen als 10000 m (de breedste klasse).

        Returns
        -------
        Decimal
            Talud (1:x). Het voorkeurstalud van het hydrovak als dat is ingevuld; anders het talud van
            de eerste regel uit de taludtabel waarvan de maximale breedte groter dan of gelijk aan de
            waterbreedte is.
        """
        table = self.slope_table
        if self.slope_preference is not None:
            return Decimal(self.slope_preference)

        if water_width is None:
            water_width = Decimal(10000)
        for row in table:
            if row.get("max_width_m") is None or row.get("max_width_m") >= water_width:
                return row.get("slope_1_on")

    @property
    def over_depth_table(self):
        """Overdieptetabel (list of dict) van de grondsoort, of die van ``default`` als de grondsoort ontbreekt."""
        return self.over_depth[self.grondsoort] if self.grondsoort in self.over_depth else self.over_depth["default"]

    def get_over_depth(self, water_width):
        """Geef de overdiepte bij een waterbreedte.

        Parameters
        ----------
        water_width : Decimal
            Waterbreedte [m].

        Returns
        -------
        Decimal
            Overdiepte [m] van de eerste regel uit de overdieptetabel waarvan de maximale breedte
            groter dan of gelijk aan de waterbreedte is.
        """
        table = self.over_depth_table
        for row in table:
            if row.get("max_width_m") is None or row.get("max_width_m") >= water_width:
                return row.get("over_depth")

    @staticmethod
    def bottom_width_from_water_width(water_width, slope, depth):
        """Bereken de bodembreedte uit de waterbreedte.

        Parameters
        ----------
        water_width : Decimal
            Waterbreedte [m].
        slope : Decimal
            Talud (1:x).
        depth : Decimal
            Diepte [m].

        Returns
        -------
        Decimal
            Bodembreedte [m]: ``water_width - 2 * slope * depth``. Kan negatief uitvallen.

        Notes
        -----
        Deze methode staat twee keer in de klasse, met dezelfde inhoud; de tweede definitie
        (verderop) is de definitie die geldt.
        """
        return Decimal(water_width - Decimal(2) * slope * depth)

    @staticmethod
    def water_width_from_bottom_width(bottom_width, slope, depth):
        """Bereken de waterbreedte uit de bodembreedte.

        Parameters
        ----------
        bottom_width : Decimal
            Bodembreedte [m].
        slope : Decimal
            Talud (1:x).
        depth : Decimal
            Diepte [m].

        Returns
        -------
        Decimal
            Waterbreedte [m]: ``bottom_width + 2 * slope * depth``.
        """
        return Decimal(bottom_width + Decimal(2) * slope * depth)

    @staticmethod
    def bottom_width_from_water_width(water_width, slope, depth):
        """Bereken de bodembreedte uit de waterbreedte.

        Parameters
        ----------
        water_width : Decimal
            Waterbreedte [m].
        slope : Decimal
            Talud (1:x).
        depth : Decimal
            Diepte [m].

        Returns
        -------
        Decimal
            Bodembreedte [m]: ``water_width - 2 * slope * depth``. Kan negatief uitvallen.
        """
        return Decimal(water_width - Decimal(2) * slope * depth)

    def get_profile_size_from_bottom_width_and_hydraulic_depth(self, hydraulic_depth, bottom_width):
        """Bepaal het leggerprofiel bij een bodembreedte en een hydraulische diepte.

        Talud en overdiepte hangen af van de waterbreedte, die zelf nog onbekend is. Daarom worden de
        breedteklassen (``check_water_widths``) van smal naar breed doorlopen: per klasse volgt de
        waterbreedte uit ``bodembreedte + 2 * talud * (hydraulische diepte + overdiepte)``. De eerste
        klasse waar die waterbreedte binnen past, wordt gebruikt.

        Parameters
        ----------
        hydraulic_depth : Decimal
            Hydraulische diepte [m], zonder overdiepte.
        bottom_width : Decimal
            Bodembreedte van het leggerprofiel [m], op de diepte inclusief overdiepte.

        Returns
        -------
        dict
            Met de sleutels ``water_width`` [m], ``slope`` (talud 1:x), ``over_depth`` [m],
            ``bottom_width`` [m] en ``hydraulic_bottom_width`` (bodembreedte op de hydraulische
            diepte [m]).
        """
        slope = None
        over_depth = None
        water_width = None

        for width in self.check_water_widths:
            slope = self.get_slope(width or Decimal(999))
            over_depth = self.get_over_depth(width or Decimal(999))
            water_width = self.water_width_from_bottom_width(bottom_width, slope, (hydraulic_depth + over_depth))
            if width is None or water_width <= width:
                # selected 'regime' is valid for this bottom_width, so select this
                break

        return {
            "water_width": Decimal(water_width),
            "slope": slope,
            "over_depth": Decimal(over_depth),
            "bottom_width": Decimal(bottom_width),
            "hydraulic_bottom_width": self.bottom_width_from_water_width(water_width, slope, hydraulic_depth),
        }

    def get_profile_and_gradient_from_water_width_and_legger_depth(
        self,
        legger_depth,
        water_width,
        slope=None,
        extra_maintenance_depth=None,
    ):
        """Bepaal de maten van het profiel bij een waterbreedte en een leggerdiepte.

        Parameters
        ----------
        legger_depth : float or Decimal
            Diepte van het leggerprofiel [m], inclusief overdiepte.
        water_width : float or Decimal
            Waterbreedte [m].
        slope : Decimal, optional
            Talud (1:x). Standaard het talud dat bij de waterbreedte hoort (``get_slope``).
        extra_maintenance_depth : float or Decimal, optional
            Overdiepte [m]. Standaard de overdiepte die bij de waterbreedte hoort (``get_over_depth``).
            Een negatieve waarde wordt 0.

        Returns
        -------
        dict
            Met de sleutels ``slope``, ``over_depth`` [m], ``bottom_width`` (op leggerdiepte [m]),
            ``hydraulic_depth`` (leggerdiepte min overdiepte, minimaal 0 [m]),
            ``hydraulic_bottom_width`` (bodembreedte op de hydraulische diepte [m]) en
            ``hydraulic_depth_inlet`` (hydraulische diepte plus ``zpeil_diff`` [m]).

        Notes
        -----
        Anders dan de naam zegt wordt er geen verhang berekend.
        """
        legger_depth = Decimal(legger_depth)
        water_width = Decimal(water_width)

        if slope is None:
            slope = self.get_slope(water_width)
        if extra_maintenance_depth is None:
            extra_maintenance_depth = self.get_over_depth(water_width)
        extra_maintenance_depth = max(Decimal(0), Decimal(extra_maintenance_depth))
        hydraulic_depth = max(Decimal(0), legger_depth - extra_maintenance_depth)
        bottom_width = self.bottom_width_from_water_width(water_width, slope, legger_depth)
        hydraulic_bottom_width = self.bottom_width_from_water_width(water_width, slope, hydraulic_depth)

        return {
            "slope": slope,
            "over_depth": extra_maintenance_depth,
            "bottom_width": bottom_width,
            "hydraulic_depth": hydraulic_depth,
            "hydraulic_bottom_width": hydraulic_bottom_width,
            "hydraulic_depth_inlet": hydraulic_depth + self.zpeil_diff,
        }

    def get_minimum_profile(self, hydraulic_depth):
        """Bepaal het smalste profiel bij een hydraulische diepte.

        Het smalste profiel heeft de minimale bodembreedte (``DEFAULT_MINIMAL_BOTTOM_WIDTH``, 0,2 m).
        Talud, overdiepte en waterbreedte worden bepaald zoals in
        ``get_profile_size_from_bottom_width_and_hydraulic_depth``.

        Parameters
        ----------
        hydraulic_depth : Decimal
            Hydraulische diepte [m], zonder overdiepte.

        Returns
        -------
        dict
            Met de sleutels ``water_width`` [m], ``slope`` (talud 1:x), ``over_depth`` [m],
            ``bottom_width`` [m] en ``hydraulic_bottom_width`` [m].
        """
        water_width = None
        slope = None
        over_depth = None

        # first try from max_width
        bottom_width = DEFAULT_MINIMAL_BOTTOM_WIDTH

        # turn around and calculate from bottom up
        # first get points in depth on which the parameters change:
        for width in self.check_water_widths:
            slope = self.get_slope(width or Decimal(999))
            over_depth = self.get_over_depth(width or Decimal(999))
            water_width = self.water_width_from_bottom_width(bottom_width, slope, (hydraulic_depth + over_depth))
            if width is None or water_width <= width or width is None:
                # selected 'regime' is valid for this bottom_width, so select this
                break

        return {
            "water_width": Decimal(water_width),
            "slope": Decimal(slope),
            "over_depth": Decimal(over_depth),
            "bottom_width": Decimal(bottom_width),
            "hydraulic_bottom_width": self.bottom_width_from_water_width(water_width, slope, hydraulic_depth),
        }

    def get_minimum_and_maximum(self, hydraulic_depth):
        """Bepaal het smalste en het breedste profiel bij een hydraulische diepte.

        Het breedste profiel heeft de gemeten waterbreedte van de watergang (``ditch_width``), met het
        talud en de overdiepte die bij die breedte horen. Komt de bodembreedte daarmee onder de
        minimale bodembreedte (0,2 m), dan wordt de bodem op 0,2 m gezet en de waterbreedte daaruit
        opnieuw berekend met hetzelfde talud; het breedste profiel is dan breder dan de watergang.
        Is het smalste profiel al even breed als of breder dan de watergang, dan is het breedste
        profiel gelijk aan het smalste.

        Parameters
        ----------
        hydraulic_depth : Decimal
            Hydraulische diepte [m], zonder overdiepte.

        Returns
        -------
        minimum_profile : dict
            Smalste profiel, zie ``get_minimum_profile``.
        maximum_profile : dict
            Breedste profiel, met dezelfde sleutels.
        min_and_max_equal : bool
            True als het breedste profiel gelijk is gesteld aan het smalste.
        """
        # first try from max_width (ditch_width)
        minimum_profile = self.get_minimum_profile(hydraulic_depth)

        if minimum_profile["water_width"] >= self.ditch_width:
            # minimum profile is wider than max_width,
            # so minimum profile is equal to maximum profile
            maximum_profile = minimum_profile
            min_and_max_equal = True
        else:
            water_width = self.ditch_width
            slope = self.get_slope(water_width)
            over_depth = self.get_over_depth(water_width)
            bottom_width = self.bottom_width_from_water_width(water_width, slope, (hydraulic_depth + over_depth))
            if bottom_width < DEFAULT_MINIMAL_BOTTOM_WIDTH:
                # ditch bottom width is smaller than minimum bottom width
                # ditch bottom width is set to minimum bottom width
                # assuming slope stays the same
                bottom_width = DEFAULT_MINIMAL_BOTTOM_WIDTH
                water_width = self.water_width_from_bottom_width(bottom_width, slope, (hydraulic_depth + over_depth))
            maximum_profile = {
                "water_width": Decimal(water_width),
                "slope": Decimal(slope),
                "bottom_width": Decimal(bottom_width),
                "hydraulic_bottom_width": self.bottom_width_from_water_width(water_width, slope, hydraulic_depth),
                "over_depth": Decimal(over_depth),
            }
            min_and_max_equal = False

        return (
            minimum_profile,
            maximum_profile,
            min_and_max_equal,
        )


"""
General Definitions
"""


def create_variants(legger_db_filepath):
    """Bereken de profielvarianten van alle hydrovakken en schrijf ze naar de tabel ``varianten``.

    Voor elk hydrovak zonder ``soort_vak``, voor elke hydraulische diepte en voor elke
    begroeiingsvariant wordt één variant gemaakt: het smalste profiel waarvan het verhang aan de
    norm voldoet, of het breedste profiel dat in de watergang past als de norm niet haalbaar is.

    Parameters
    ----------
    legger_db_filepath : str
        Pad naar de leggerdatabase.

    Notes
    -----
    Bereik van de hydraulische dieptes per hydrovak (stappen volgens ``get_depth_list``):

    - Ondergrens: ``categorie.variant_diepte_min`` van de categorie van het hydrovak, anders 0,3 m.
    - Bovengrens: ``categorie.variant_diepte_max``. Zijn er in de categorie gemeten dieptes
      (tussen 0 en 10 m), dan geldt het kleinste van deze instelling, 1,2 keer de grootste gemeten
      diepte in de categorie en 15 m. Zonder instelling geldt de grootste gemeten diepte in de
      categorie. Is er voor de categorie niets bekend, dan 8 m.
    - Is 1,2 keer de gemeten diepte van het hydrovak zelf groter dan die bovengrens, dan geldt die
      waarde als bovengrens.

    Zoeken van het profiel per diepte en begroeiingsvariant:

    - Begonnen wordt met de minimale bodembreedte (0,2 m). De begroeiingsvarianten worden doorlopen
      van weinig naar veel begroeiing; elke volgende begroeiingsvariant begint met de bodembreedte
      waar de vorige op uitkwam.
    - Het verhang wordt berekend met ``calc_pitlo_griffioen`` op het hydraulische profiel: de
      hydraulische diepte, de bodembreedte op die diepte en de absolute waarde van het debiet.
    - Voldoet het verhang aan de norm (``HydroObject.gradient_norm``: 2,0 cm/km voor veen, anders
      3,0 cm/km) en is er een debiet voor inlaat, dan wordt ook het verhang bij inlaat berekend.
      Daarbij is de diepte de hydraulische diepte plus het verschil tussen zomerpeil en streefpeil.
      Is die diepte kleiner dan 0,05 m, dan krijgt het verhang bij inlaat de waarde 999.
    - Voldoen afvoer en inlaat aan de norm, of is de maximale waterbreedte bereikt, dan wordt de
      variant vastgelegd. Anders wordt de bodem 0,1 m breder gemaakt (afgerond op één decimaal) en
      wordt opnieuw gerekend, tot maximaal 1000 keer. Is er na 1000 keer geen uitkomst, dan komt
      er voor die combinatie geen variant.
    - ``afvoer_leidend`` is 0 als het verhang bij inlaat groter is dan dat bij afvoer, anders 1.
    - ``opmerkingen`` meldt of afvoer of inlaat niet aan de norm voldoet.

    De diepte van de variant is de hydraulische diepte plus de overdiepte. De hydraulische
    waterbreedte en het hydraulische talud zijn gelijk aan die van het leggerprofiel. Het id van
    een variant is ``<hydro_id>_<hydraulische diepte met twee decimalen>-<id begroeiingsvariant>``.

    Hydrovakken zonder debiet (None of 0) worden overgeslagen; dat wordt gelogd.

    Bestaande varianten met hetzelfde id worden bijgewerkt, nieuwe worden toegevoegd. Varianten die
    niet meer worden berekend, blijven staan. De waarden worden met twee decimalen weggeschreven.

    Als er geen enkele variant is berekend, bevat het INSERT-statement geen waarden; dat geval
    wordt niet apart afgehandeld.

    De variabelen ``last_slope`` en ``is_first_variant`` worden gezet maar nergens gebruikt.
    """
    conn = load_spatialite(legger_db_filepath)

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    # Step 1: Read the database
    cursor.execute("""
        Select ho.id, ho.code, km.diepte, (ho.zomerpeil - ho.streefpeil) as zpeil_diff, km.breedte, 
        ho.categorieoppwaterlichaam, km.taludvoorkeur, km.grondsoort, 
        ST_LENGTH(ST_TRANSFORM(ho.geometry, 28992)) as length, ho.debiet, ho.debiet_inlaat 
        from hydroobject ho 
        left outer join kenmerken km on ho.id = km.hydro_id 
        where km.soort_vak is NULL
        """)

    hydro_objects = []

    for row in cursor.fetchall():
        hydro_objects.append(HydroObject(*row))

    log.debug("Finished step 1: SpatiaLite Database read successfully %i objects\n", len(hydro_objects))

    # Part 2a: get begroeiingsvariants
    cursor.execute(
        "Select  id, naam, friction_manning, friction_begroeiing, begroeiingsdeel "
        "from begroeiingsvariant ORDER BY begroeiingsdeel"
    )
    begroeiingsvariants = cursor.fetchall()

    # Part 2b: get settings for depth rages from database

    cursor.execute("Select * from categorie")
    all_categories = cursor.fetchall()

    min_depth_settings = {
        cat["categorie"]: cat["variant_diepte_min"] for cat in all_categories if cat["variant_diepte_min"] is not None
    }

    max_depth_settings = {
        cat["categorie"]: cat["variant_diepte_max"] for cat in all_categories if cat["variant_diepte_max"] is not None
    }

    # additional: set max on 1.2 times th maximal depth within the specific category
    cursor.execute(
        "SELECT categorieoppwaterlichaam, max(diepte) as max_diepte FROM hydroobjects_kenmerken "
        "WHERE diepte > 0 AND diepte < 10 GROUP BY categorieoppwaterlichaam ORDER BY categorieoppwaterlichaam "
    )
    categories_max_depth = cursor.fetchall()

    last_category = 15
    for cat in categories_max_depth:
        try:
            cat_max_depth = Decimal(cat["max_diepte"]) * Decimal(1.2)
        except TypeError:
            log.warning(
                "category max depth caclulation fault. Max depth is {} of type {}".format(
                    cat["max_diepte"], type(cat["max_diepte"])
                )
            )
            cat_max_depth = Decimal(999)

        if cat["categorieoppwaterlichaam"] in max_depth_settings:
            max_depth_settings[cat["categorieoppwaterlichaam"]] = min(
                cat_max_depth, last_category, max_depth_settings[cat["categorieoppwaterlichaam"]]
            )
        else:
            max_depth_settings[cat["categorieoppwaterlichaam"]] = min(cat["max_diepte"], cat_max_depth)

    # Part 3: calculate variants
    variants_table = []

    for hydro_object in hydro_objects:
        # get range of depths to calculate
        from_depth = min_depth_settings.get(hydro_object.category, DEFAULT_MINIMAL_WATER_DEPTH)
        to_depth = max_depth_settings.get(hydro_object.category, 8)
        to_depth = (
            hydro_object.ditch_depth * Decimal(1.2)
            if hydro_object.ditch_depth and hydro_object.ditch_depth * Decimal(1.2) > to_depth
            else to_depth
        )

        # calculate variants
        try:
            if hydro_object.normative_flow is None or hydro_object.normative_flow == 0:
                raise ValueError("hydro object value 'normative_flow' must be a value (not None or 0).")

            # get depth list for all variants to calculate
            # reverse the list so the width of the deeper variant can be used as
            # starting point for the next variant (results in less iterations)
            hydraulic_depth_list = get_depth_list(from_depth, to_depth)
            # hydraulic_depth_list.reverse()

            # step 1: calc on max waterwidth
            # if bottom width not ok --> get profile and calc
            # if gradient not ok -> this is the profile
            # else start from hydraulic bottom width and find best fit
            # if water width > m

            # loop over depths
            for hydraulic_depth in hydraulic_depth_list:
                minimum_profile, maximum_profile, min_and_max_equal = hydro_object.get_minimum_and_maximum(
                    hydraulic_depth
                )

                bottom_width = minimum_profile.get("bottom_width")

                for bv in begroeiingsvariants:
                    # initial values for finding profile which fits
                    i = 0
                    # the next begroeiingsvariant will start with the bottom width of the previous to save iterations
                    # a variant with higher friction must be wider than the previous bottom width
                    bottom_width = bottom_width
                    last_slope = None

                    # calculate width for selected depth, limit iteration to prevent endless loop
                    while i < 1000:
                        i += 1

                        # Bereken slope en waterbreedte
                        profile_size = hydro_object.get_profile_size_from_bottom_width_and_hydraulic_depth(
                            hydraulic_depth, bottom_width
                        )

                        if maximum_profile.get("water_width") <= profile_size.get("water_width"):
                            bottom_width = maximum_profile.get("bottom_width")
                            profile_size = maximum_profile

                        if last_slope != profile_size.get("slope"):
                            # todo: slope has changed, so change profile_width setting
                            last_slope = profile_size.get("slope")

                        # Begin berekenen verhang
                        gradient_pitlo_griffioen = calc_pitlo_griffioen(
                            abs(hydro_object.normative_flow),
                            profile_size.get("hydraulic_bottom_width"),
                            hydraulic_depth,
                            profile_size.get("slope"),
                            bv["friction_manning"],
                            bv["friction_begroeiing"],
                            bv["begroeiingsdeel"],
                        )

                        gradient_pitlo_griffioen_inlaat = None
                        if (
                            gradient_pitlo_griffioen <= hydro_object.gradient_norm
                            and hydro_object.debiet_inlaat is not None
                            and hydro_object.debiet_inlaat != 0.0
                        ):
                            # check inlaat
                            if hydraulic_depth + hydro_object.zpeil_diff >= Decimal(0.05):
                                gradient_pitlo_griffioen_inlaat = calc_pitlo_griffioen(
                                    abs(hydro_object.debiet_inlaat),
                                    profile_size.get("hydraulic_bottom_width"),
                                    hydraulic_depth + hydro_object.zpeil_diff,
                                    profile_size.get("slope"),
                                    bv["friction_manning"],
                                    bv["friction_begroeiing"],
                                    bv["begroeiingsdeel"],
                                )
                            else:
                                gradient_pitlo_griffioen_inlaat = 999

                        # stop when gradient is ok or maximum width is reached (except for the first variant with
                        # the lowest friction)
                        if (
                            gradient_pitlo_griffioen <= hydro_object.gradient_norm
                            and (
                                gradient_pitlo_griffioen_inlaat is None
                                or gradient_pitlo_griffioen_inlaat <= hydro_object.gradient_norm_inlaat
                            )
                        ) or (profile_size["water_width"] >= maximum_profile.get("water_width")):
                            # calc some final values

                            if hydro_object.debiet_inlaat is None:
                                gradient_pitlo_griffioen_inlaat = None
                            elif hydro_object.debiet_inlaat == 0.0:
                                gradient_pitlo_griffioen_inlaat = 0.0
                            else:
                                # check inlaat
                                if hydraulic_depth + hydro_object.zpeil_diff >= Decimal(0.05):
                                    gradient_pitlo_griffioen_inlaat = calc_pitlo_griffioen(
                                        abs(hydro_object.debiet_inlaat),
                                        profile_size.get("hydraulic_bottom_width"),
                                        hydraulic_depth + hydro_object.zpeil_diff,
                                        profile_size.get("slope"),
                                        bv["friction_manning"],
                                        bv["friction_begroeiing"],
                                        bv["begroeiingsdeel"],
                                    )
                                else:
                                    gradient_pitlo_griffioen_inlaat = 999
                            if (
                                gradient_pitlo_griffioen_inlaat
                                and gradient_pitlo_griffioen_inlaat > gradient_pitlo_griffioen
                            ):
                                afvoer_leidend = 0
                            else:
                                afvoer_leidend = 1

                            object_waterdepth_id = "{0}_{1:.2f}-{2:.0f}".format(
                                hydro_object.object_id, hydraulic_depth, bv["id"]
                            )

                            try:
                                if gradient_pitlo_griffioen > hydro_object.gradient_norm:
                                    opmerkingen = "voldoet niet aan de norm."
                                elif (
                                    gradient_pitlo_griffioen_inlaat is not None
                                    and gradient_pitlo_griffioen_inlaat > hydro_object.gradient_norm
                                ):
                                    opmerkingen = "inlaat voldoet niet aan de norm."
                                else:
                                    opmerkingen = ""
                            except Exception as e:
                                log.error(
                                    "error bij check gradient %s - %s hydraulic_depth: %s",
                                    hydro_object.object_id,
                                    hydraulic_depth,
                                    e,
                                )
                                opmerkingen = str(e)

                            variants_table.append(
                                [
                                    object_waterdepth_id,
                                    hydro_object.object_id,  # hydro_id
                                    bv["id"],  # begroeiingsvariant_id,
                                    profile_size.get("over_depth") + hydraulic_depth,  # diepte,
                                    profile_size.get("water_width"),  # waterbreedte,
                                    bottom_width,  # bodembreedte,
                                    profile_size.get("slope"),  # talud,
                                    hydraulic_depth,  # hydraulische_diepte,
                                    profile_size.get("water_width"),  # hydraulische_waterbreedte,
                                    profile_size.get("hydraulic_bottom_width"),  # hydraulische_bodembreedte,
                                    profile_size.get("slope"),  # hydraulische_talud,
                                    gradient_pitlo_griffioen,  # verhang,
                                    gradient_pitlo_griffioen_inlaat,  # verhang_inlaat,
                                    afvoer_leidend,  # afvoer_leidend,
                                    opmerkingen,  # opmerkingen
                                ]
                            )
                            # break out while loop
                            break
                        else:
                            # increase bottom width
                            bottom_width += Decimal(0.1)
                            bottom_width = round(bottom_width, 1)

                    is_first_variant = False

        except ValueError as e:
            log.info("can not calculate variant for profile %s", hydro_object.object_id)
            log.critical(e)
            continue

    log.info("All potential profiles are created\n")

    def parse_string(value):
        """Zet een waarde om naar een tekstwaarde voor in het SQL-statement.

        Parameters
        ----------
        value : object or None
            Waarde om weg te schrijven.

        Returns
        -------
        str
            De waarde tussen enkele aanhalingstekens, of ``NULL`` voor None.
        """
        if value is None:
            return "NULL"
        else:
            return "'{}'".format(value)

    def parse_float(value, decimals=2):
        """Zet een getal om naar tekst voor in het SQL-statement.

        Parameters
        ----------
        value : float, Decimal or None
            Getal om weg te schrijven.
        decimals : int, optional
            Aantal decimalen.

        Returns
        -------
        str
            Het getal met het gevraagde aantal decimalen, of ``NULL`` voor None.
        """
        if value is None:
            return "NULL"
        else:
            return "{0:.{1}f}".format(value, decimals)

    def parse_row(row_data):
        """Zet een berekende variant om naar een rij voor de VALUES van het INSERT-statement.

        Parameters
        ----------
        row_data : list
            Waarden van de variant, in de volgorde van de kolommen van ``tmp_varianten``.

        Returns
        -------
        str
            De rij als tekst, tussen haakjes en gescheiden door komma's.
        """
        return "( {} )".format(
            ", ".join(
                [
                    parse_string(row_data[0]),  # id,
                    parse_string(row_data[1]),  # hydro_id
                    parse_string(row_data[2]),  # begroeiingsvariant_id,
                    parse_float(row_data[3]),  # diepte,
                    parse_float(row_data[4]),  # waterbreedte,
                    parse_float(row_data[5]),  # bodembreedte,
                    parse_float(row_data[6]),  # talud,
                    parse_float(row_data[7]),  # hydraulische_diepte,
                    parse_float(row_data[8]),  # hydraulische_waterbreedte,
                    parse_float(row_data[9]),  # hydraulische_bodembreedte,
                    parse_float(row_data[10]),  # hydraulische_talud,
                    parse_float(row_data[11]),  # verhang,
                    parse_float(row_data[12]),  # verhang_inlaat,
                    parse_float(row_data[13]),  # afvoer_leidend,
                    parse_string(row_data[14]),  # opmerkingen
                ]
            )
        )

    data = ",".join([parse_row(row) for row in variants_table])

    cursor.executescript(
        """
        BEGIN;
        CREATE TEMP TABLE tmp_varianten(
            id TEXT PRIMARY KEY, 
            hydro_id TEXT, 
            begroeiingsvariant_id TEXT, 
            diepte REAL, 
            waterbreedte REAL, 
            bodembreedte REAL, 
            talud REAL,
            hydraulische_diepte REAL,
            hydraulische_waterbreedte REAL,
            hydraulische_bodembreedte REAL, 
            hydraulische_talud REAL,
            verhang REAL,
            verhang_inlaat  REAL,
            afvoer_leidend INT,
            opmerkingen TEXT
        );
        
        INSERT INTO tmp_varianten(id, hydro_id, begroeiingsvariant_id, diepte, waterbreedte, bodembreedte, talud,
            hydraulische_diepte, hydraulische_waterbreedte, hydraulische_bodembreedte, hydraulische_talud,
            verhang, verhang_inlaat, afvoer_leidend, opmerkingen) VALUES {data};
            
        UPDATE varianten 
        SET
            diepte = tmp_varianten.diepte,
            waterbreedte = tmp_varianten.waterbreedte,
            bodembreedte = tmp_varianten.bodembreedte,
            talud = tmp_varianten.talud,
            hydraulische_diepte = tmp_varianten.hydraulische_diepte,
            hydraulische_waterbreedte = tmp_varianten.hydraulische_waterbreedte,
            hydraulische_bodembreedte = tmp_varianten.hydraulische_bodembreedte,
            hydraulische_talud = tmp_varianten.hydraulische_talud,
            verhang = tmp_varianten.verhang,
            verhang_inlaat = tmp_varianten.verhang_inlaat,
            afvoer_leidend = tmp_varianten.afvoer_leidend,
            opmerkingen = tmp_varianten.opmerkingen
        FROM tmp_varianten
        WHERE varianten.id = tmp_varianten.id;
        
        INSERT INTO varianten (id, hydro_id, begroeiingsvariant_id, diepte, waterbreedte, bodembreedte, talud,
            hydraulische_diepte, hydraulische_waterbreedte, hydraulische_bodembreedte, hydraulische_talud,
            verhang, verhang_inlaat, afvoer_leidend, opmerkingen)
        SELECT
            tmp_varianten.id,
            tmp_varianten.hydro_id,
            tmp_varianten.begroeiingsvariant_id,
            tmp_varianten.diepte,
            tmp_varianten.waterbreedte,
            tmp_varianten.bodembreedte,
            tmp_varianten.talud,
            tmp_varianten.hydraulische_diepte,
            tmp_varianten.hydraulische_waterbreedte,
            tmp_varianten.hydraulische_bodembreedte,
            tmp_varianten.hydraulische_talud,
            tmp_varianten.verhang,
            tmp_varianten.verhang_inlaat,
            tmp_varianten.afvoer_leidend,
            tmp_varianten.opmerkingen
        FROM tmp_varianten
        LEFT OUTER JOIN varianten ON varianten.id = tmp_varianten.id
        WHERE varianten.id IS NULL;
        
        DROP TABLE tmp_varianten;
        
        --COMMIT;        
    """.format(data=data)
    )

    conn.commit()


if __name__ == "__main__":
    import sys

    os.environ["PROJ_LIB"] = "/Applications/QGIS-LTR.app/Contents/Resources/proj"
    os.environ["GDAL_DATA"] = "/Applications/QGIS-LTR.app/Contents/Resources/gdal"
    sys.path.append("/Users/bastiaanroos/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins")

    create_variants("//Users/bastiaanroos/Documents/testdata/leggertool/callantsoog4.sqlite")
