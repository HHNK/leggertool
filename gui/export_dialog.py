"""Dialoog en meldingen rond de DAMO-export naar een GeoPackage."""

import os

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtWidgets import QFileDialog

from legger.db.export_to_demo_gpkg import write_view_to_geopackage
from legger.gui.user_message import messagebar_message


def export_sqlite_view_to_geopackage(sqlite_path, parent=None):
    """Laat de gebruiker een GeoPackage kiezen en schrijf de DAMO-view daarheen.

    De map van het gekozen bestand wordt onthouden voor de volgende keer; is er nog geen map
    onthouden, dan begint de dialoog in de thuismap. Kiest de gebruiker niets,
    dan gebeurt er verder niets. Het resultaat of de fout van het schrijven wordt in de
    berichtenbalk gemeld.

    Parameters
    ----------
    sqlite_path : str
        Pad van de leggerdatabase.
    parent : QWidget, optional
        Venster waar de bestandsdialoog bij hoort.

    Returns
    -------
    bool or None
        True als het GeoPackage is geschreven, False als het schrijven mislukte en None als de
        gebruiker geen bestand heeft gekozen.

    Notes
    -----
    De view zelf wordt hier niet aangemaakt of bijgewerkt.
    """
    settings = QSettings("leggertool", "filepaths")
    # zonder bewaarde map begint de dialoog in de thuismap van de gebruiker
    init_path = settings.value("last_used_damo_export_path", os.path.expanduser("~"), type=str)

    output_path, _ = QFileDialog.getSaveFileName(
        parent, "Selecteer of maak het output GeoPackage bestand", init_path, "GeoPackage Files (*.gpkg)"
    )

    if output_path:
        settings.setValue("last_used_damo_export_path", os.path.dirname(output_path))
    else:
        QgsMessageLog.logMessage(
            "Gebruiker heeft het output GeoPackage bestand niet geselecteerd.", "Export SQLite View", Qgis.Info
        )
        return None

    if not output_path.lower().endswith(".gpkg"):
        output_path += ".gpkg"

    gelukt, melding = write_view_to_geopackage(sqlite_path, output_path)
    if gelukt:
        messagebar_message("Export SQLite View", melding, 3, 10)
    else:
        messagebar_message("Export SQLite View", melding, 2, 20)
    return gelukt
