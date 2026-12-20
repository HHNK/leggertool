"""Export van de gekozen leggerprofielen (view voor DAMO) naar een GeoPackage."""

import os

from qgis.core import (
    Qgis,
    QgsDataSourceUri,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsMessageLog,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QMetaType

VIEW_NAME = "hydroobj_sel_export_damo"


def write_view_to_geopackage(sqlite_path, output_path, view_name=VIEW_NAME):
    """Schrijf een view uit de leggerdatabase naar een GeoPackage.

    De view wordt als laag geladen, naar een laag in het geheugen met vaste veldtypen gekopieerd en
    daarna weggeschreven. Het resultaat of de fout komt in het log; de melding aan de gebruiker
    is aan de aanroeper.

    Parameters
    ----------
    sqlite_path : str
        Pad van de leggerdatabase.
    output_path : str
        Pad van het GeoPackage; een bestaand bestand wordt overschreven.
    view_name : str, optional
        Naam van de view; standaard de view voor de DAMO-export.

    Returns
    -------
    gelukt : bool
        True als het GeoPackage is geschreven, False als de view niet te laden was of het schrijven
        mislukte.
    melding : str
        Tekst voor de gebruiker over het resultaat of de fout.

    Notes
    -----
    De lijst met velden staat vast in de code; een kolom die aan de view wordt toegevoegd komt pas
    in het GeoPackage als hij ook hier in de lijst staat.
    """
    if os.path.exists(output_path):
        os.remove(output_path)

    # laad de view als vectorlaag; een view heeft geen tabelnaam, vandaar de select
    uri = QgsDataSourceUri()
    uri.setDatabase(sqlite_path.replace("\\", "/"))
    uri.setDataSource("", "(SELECT * FROM {})".format(view_name), "GEOMETRY")

    vlayer = QgsVectorLayer(uri.uri(), view_name, "spatialite")

    if not vlayer.isValid():
        QgsMessageLog.logMessage(
            f"Fout bij het laden van de view '{view_name}'. Controleer de view.", "Export SQLite View", Qgis.Critical
        )
        return False, f"Fout bij het laden van de view '{view_name}'. Controleer de view."

    # opties voor het wegschrijven naar GeoPackage
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    options.crs = vlayer.crs()  # Behoud het CRS van de virtuele laag
    options.writeBBox = False

    # velden met een decimaal getal, met hun precisie
    double_fields = [
        ["streefpeil", 6],
        ["zomerpeil", 6],
        ["waterbreedte_BGT", 8],
        ["WS_AANVOERDEBIET", 8],
        ["WS_AFVOERDEBIET", 8],
        ["WS_BODEMBREEDTE", 6],
        ["geselecteerde_hydraulische_diepte", 6],
        ["geselecteerde_hydraulische_waterbreedte", 6],
        ["geselecteerde_overbreedte", 6],
        ["WS_TALUD_LINKS", 6],
        ["WS_TALUD_RECHTS", 6],
        ["inlaatverhang", 6],
        ["afvoerverhang", 6],
        ["WS_BODEMHOOGTE", 6],
        ["WS_DIEPTE_DROGE_BEDDING", 6],
        ["geselecteerde_bodembreedte_onderhoud", 6],
        ["geselecteerde_diepte_onderhoud", 6],
    ]
    # de velden van het GeoPackage, met vaste typen
    fields = QgsFields()
    fields.append(QgsField("CODE", QMetaType.Type.QString, len=50))
    fields.append(QgsField("CATEGORIE", QMetaType.Type.Int, len=3))
    fields.append(QgsField("grondsoort", QMetaType.Type.QString))
    fields.append(QgsField("soort_vak", QMetaType.Type.Int, len=3))
    for field in double_fields:
        fields.append(QgsField(field[0], QMetaType.Type.Double, prec=field[1]))
    fields.append(QgsField("WS_MAX_BEGROEIING", QMetaType.Type.Int, len=5))
    fields.append(QgsField("opmerkingen", QMetaType.Type.QString))
    fields.append(QgsField("waarschuwing", QMetaType.Type.QString))

    # laag in het geheugen met deze velden
    mem_layer = QgsVectorLayer(
        f"{QgsWkbTypes.displayString(vlayer.wkbType())}?crs={vlayer.crs().authid()}", "temp", "memory"
    )
    mem_layer.dataProvider().addAttributes(fields)
    mem_layer.updateFields()

    # kopieer de objecten uit de view naar de laag in het geheugen
    for feat in vlayer.getFeatures():
        new_feat = QgsFeature(fields)
        new_feat.setAttribute("CODE", feat["CODE"])
        new_feat.setAttribute("CATEGORIE", feat["CATEGORIE"])
        new_feat.setAttribute("grondsoort", feat["grondsoort"])
        new_feat.setAttribute("soort_vak", feat["soort_vak"])
        for field in double_fields:
            new_feat.setAttribute(field[0], feat[field[0]])
        new_feat.setAttribute("WS_MAX_BEGROEIING", feat["WS_MAX_BEGROEIING"])
        new_feat.setAttribute("opmerkingen", feat["opmerkingen"])
        new_feat.setAttribute("waarschuwing", feat["waarschuwing"])
        new_feat.setGeometry(feat.geometry())
        mem_layer.dataProvider().addFeature(new_feat)

    mem_layer.updateExtents()

    # schrijf het GeoPackage
    write_result, error_message, new_file, new_layer = QgsVectorFileWriter.writeAsVectorFormatV3(
        mem_layer, output_path, QgsProject.instance().transformContext(), options
    )

    if write_result == QgsVectorFileWriter.NoError:
        melding = f"View '{view_name}' succesvol geëxporteerd naar: {output_path}"
        QgsMessageLog.logMessage(melding, "Export SQLite View", Qgis.Info)
        return True, melding
    melding = f"Fout bij het exporteren van de view '{view_name}': {error_message}"
    QgsMessageLog.logMessage(melding, "Export SQLite View", Qgis.Critical)
    return False, melding
