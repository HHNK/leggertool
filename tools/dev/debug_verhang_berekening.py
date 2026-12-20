"""Los script om de verhangberekening van één database na te rekenen.

Het script leest de gekozen profielen uit de view ``hydroobjects_selected_legger`` van het bestand
in ``path`` en rekent per hydrovak het verhang bij afvoer na met ``calc_pitlo_griffioen`` uit de
plugin. De uitkomst wordt niet afgedrukt of bewaard; het script is bedoeld om in een debugger of
per stap te doorlopen.
"""

import sqlite3
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]

path = r"C:\Users\wvanesse\Desktop\schermer_error_varianten.gpkg"


def main():
    """Reken het verhang bij afvoer na voor de gekozen profielen in het bestand ``path``.

    Notes
    -----
    Het berekende verhang wordt per hydrovak in de lokale variabele ``verhang`` gezet en nergens
    afgedrukt, vergeleken of opgeslagen. De ruwheden en het begroeiingsdeel gaan als numpy-array
    (één waarde) de berekening in.
    """
    sys.path.insert(0, str(ROOT.parent))
    from legger.core.theoretical_profiles import calc_pitlo_griffioen

    with sqlite3.connect(path) as conn:
        hydro_objects_kenmerken = pd.read_sql("SELECT * FROM hydroobjects_selected_legger;", conn)
        begroeiingsvariants = pd.read_sql(
            """Select  id, naam, friction_manning, friction_begroeiing, begroeiingsdeel from begroeiingsvariant ORDER BY begroeiingsdeel""",
            conn,
        )

    for _, variant in hydro_objects_kenmerken.iterrows():
        debiet = abs(variant["debiet"])
        hydraulische_talud = variant["geselecteerd_talud"]
        hydraulische_bodembreedte = variant["geselecteerde_hydraulische_bodembreedte"]
        hydraulische_diepte = variant["geselecteerde_hydraulische_diepte"]
        begroeiingsvariant_id = variant["geselecteerde_begroeiingsvariant"]

        friction_manning = begroeiingsvariants[begroeiingsvariants["id"] == begroeiingsvariant_id][
            "friction_manning"
        ].to_numpy()
        friction_begroeiing = begroeiingsvariants[begroeiingsvariants["id"] == begroeiingsvariant_id][
            "friction_begroeiing"
        ].to_numpy()
        begroeiingsdeel = begroeiingsvariants[begroeiingsvariants["id"] == begroeiingsvariant_id][
            "begroeiingsdeel"
        ].to_numpy()

        verhang = calc_pitlo_griffioen(
            flow=debiet,
            ditch_bottom_width=hydraulische_bodembreedte,
            water_depth=hydraulische_diepte,
            slope=hydraulische_talud,
            friction_manning=friction_manning,
            friction_begroeiing=friction_begroeiing,
            begroeiingsdeel=begroeiingsdeel,
        )


if __name__ == "__main__":
    main()
