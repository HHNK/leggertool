# -*- coding: utf-8 -*-
"""Tabelmodel met de mogelijke profielvarianten van een hydrovak."""

from .base import CheckboxField, ColorField, ModifiedBaseModel, ValueField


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
