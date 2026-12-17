# -*- coding: utf-8 -*-
"""Tabelmodel met de mogelijke profielvarianten van een hydrovak."""

from collections import OrderedDict
from random import randint

import numpy as np

from .base import CheckboxField, ColorField, ModifiedBaseModel, ValueField

COLOR_LIST = [
    (34, 34, 34),
    (243, 195, 0),
    (135, 86, 146),
    (243, 132, 0),
    (161, 202, 241),
    (190, 0, 50),
    (194, 178, 128),
    (132, 132, 130),
    (0, 136, 86),
    (230, 143, 172),
    (0, 103, 165),
    (249, 147, 121),
    (96, 78, 151),
    (246, 166, 0),
    (179, 68, 108),
    (220, 211, 0),
    (136, 45, 23),
    (141, 182, 0),
    (101, 69, 34),
    (226, 88, 34),
    (43, 61, 38),
]

EMPTY_TIMESERIES = np.array([], dtype=float)


class ValueWithChangeSignal(object):
    """Descriptor die bij het zetten van een waarde een signaal verstuurt.

    Parameters
    ----------
    signal_name : str
        Naam van het signaal op het object waar de descriptor bij hoort.
    signal_setting_name : str
        Naam van de instelling; gaat als eerste argument mee in het signaal.
    init_value : object, optional
        Beginwaarde.

    Notes
    -----
    De waarde wordt op de descriptor zelf bewaard en is daarmee gedeeld door alle objecten van
    de klasse.
    """

    def __init__(self, signal_name, signal_setting_name, init_value=None):
        self.signal_name = signal_name
        self.signal_setting_name = signal_setting_name
        self.value = init_value

    def __get__(self, instance, type):
        """Geef de huidige waarde.

        Parameters
        ----------
        instance : object
            Object waarop de waarde wordt opgevraagd.
        type : type
            Klasse van het object.

        Returns
        -------
        object
            De waarde.
        """
        return self.value

    def __set__(self, instance, value):
        """Zet de waarde en verstuur het signaal met de naam van de instelling en de nieuwe waarde.

        Parameters
        ----------
        instance : object
            Object waarop de waarde wordt gezet; het signaal wordt op dit object opgezocht.
        value : object
            Nieuwe waarde.
        """
        self.value = value
        getattr(instance, self.signal_name).emit(self.signal_setting_name, value)


def select_default_color(item_field):
    """Kies een kleur voor een lijn die nog niet door een andere rij wordt gebruikt.

    Eerst worden de kleuren uit ``COLOR_LIST`` gebruikt; zijn die op, dan volgt een willekeurige
    kleur.

    Parameters
    ----------
    item_field : RowFieldValue
        Veldwaarde waarvoor de kleur wordt gekozen.

    Returns
    -------
    tuple of int
        De drie RGB-banden van de kleur; bij een willekeurige kleur een vierde waarde (180) voor
        de dekking.

    Notes
    -----
    De code leest ``item_field.item.model``, terwijl ``RowFieldValue`` het attribuut ``row``
    heeft, en indexeert ``colors.values()[0]``, wat in Python 3 niet kan. De functie wordt in de
    plugin niet aangeroepen.
    """
    model = item_field.item.model
    colors = OrderedDict([(str(color), color) for color in COLOR_LIST])

    for item in model.rows:
        if str(item.color.value) in colors:
            del colors[str(item.color.value)]

    if len(colors) >= 1:
        return colors.values()[0]

    # predefined colors are all used, return random color
    return (randint(0, 256), randint(0, 256), randint(0, 256), 180)


class ProfileModel(ModifiedBaseModel):
    """Tabelmodel voor de mogelijke profielvarianten van de legger.

    Attributes
    ----------
    row_height : int
        Standaard rijhoogte in pixels voor een tabelweergave die dit model toont.
    """

    class Fields:
        """Velden van een rij: de kenmerken van een profielvariant, met per kenmerk de kleur voor de cel."""

        is_standaard = CheckboxField(show=False, default_value=False, column_width=40)

        active = CheckboxField(show=True, default_value=False, column_width=40, column_name="", color_from="color")
        color = ColorField(show=False, column_width=20, column_name="", default_value=(230, 143, 172, 160))
        name = ValueField(show=False, column_width=130, column_name="name")
        depth = ValueField(
            show=True,
            column_width=45,
            round=2,
            column_name="On-dpt",
            column_tooltip="Onderhoudsdiepte (Leggerplus) [m]",
        )
        hydrau_depth = ValueField(
            show=True, column_width=45, round=2, column_name="L-dpt", column_tooltip="Legger diepte [m]"
        )
        hydrau_bottom_width = ValueField(
            show=True, column_width=45, round=2, column_name="L-bdmbr", column_tooltip="Legger bodem breedte [m]"
        )
        talud = ValueField(show=True, column_width=45, round=2, column_name="talud", column_tooltip="talud")
        width = ValueField(show=True, column_width=35, round=2, column_name="w-brd", column_tooltip="Waterbreedte [m]")
        begroeiingsvariant = ValueField(
            show=True,
            column_width=55,
            column_name="begr",
            column_tooltip="begroeiingsvariant naam",
            color_from="begroeiingsvariant_color",
        )
        begroeiingsvariant_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        score = ValueField(show=True, column_width=35, round=2, column_name="sc", column_tooltip="score")
        score_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        over_depth = ValueField(show=True, column_width=45, round=2, column_name="od", column_tooltip="overdiepte [m]")
        over_depth_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        over_width = ValueField(
            show=True,
            column_width=45,
            round=2,
            column_name="ob",
            color_from="over_width_color",
            column_tooltip="overbreedte [m]",
        )
        over_width_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        verhang = ValueField(
            show=True,
            column_width=45,
            round=2,
            column_name="verh",
            column_tooltip="verhang [cm/km]",
            color_from="verhang_color",
        )
        verhang_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        verhang_inlaat = ValueField(
            show=True,
            column_width=45,
            round=1,
            column_name="inl.vh.",
            column_tooltip="verhang inlaat [cm/km]",
            color_from="verhang_inlaat_color",
        )
        verhang_inlaat_color = ColorField(show=False, default_value=(0, 0, 0, 0))

        hover = ValueField(show=False, default_value=False)

        prof_series = ValueField(show=False)
        points = ValueField(show=False)
        _plot = None

    # Default row height (in pixels) for this model when shown in a QTableView.
    # A view (e.g., `VariantenTable`) can use this to set the vertical header
    # default section size to match the model's expected row height.
    row_height = 24
