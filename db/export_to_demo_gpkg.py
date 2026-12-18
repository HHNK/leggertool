"""Export van de gekozen leggerprofielen (view voor DAMO) naar een GeoPackage."""

import os

from PyQt5.QtCore import QMetaType, QSettings
from PyQt5.QtWidgets import QFileDialog
from qgis._core import Qgis, QgsDataSourceUri, QgsFeature, QgsField, QgsFields, QgsProject, QgsVectorLayer, QgsWkbTypes
from qgis.core import QgsMessageLog, QgsVectorFileWriter

if __name__ == "__main__":
    import sys

    sys.path.append(os.path.join(os.path.dirname(__file__), os.pardir, os.pardir))
    os.environ["PROJ_LIB"] = "/Applications/QGIS-LTR2.app/Contents/Resources/proj"
    os.environ["GDAL_DATA"] = "/Applications/QGIS-LTR2.app/Contents/Resources/gdal"


from legger.gui.user_message import messagebar_message

VIEW_NAME = "hydroobj_sel_export_damo"


def export_sqlite_view_to_geopackage(sqlite_path, parent=None):
    """Laat de gebruiker een GeoPackage kiezen en schrijf de DAMO-view daarheen.

    De map van het gekozen bestand wordt onthouden voor de volgende keer. Kiest de gebruiker niets,
    dan gebeurt er verder niets.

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
    # 1. Controleer of de SQLite database bestaat

    # make sure (last version) of view exists

    settings = QSettings("leggertool", "filepaths")
    try:
        init_path = settings.value("last_used_damo_export_path", type=str)
    except Exception:
        init_path = os.path.expanduser("~")  # get path to respectively "user" folder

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

    return write_view_to_geopackage(sqlite_path, output_path)


def write_view_to_geopackage(sqlite_path, output_path, view_name=VIEW_NAME):
    """Schrijf een view uit de leggerdatabase naar een GeoPackage.

    De view wordt als laag geladen, naar een laag in het geheugen met vaste veldtypen gekopieerd en
    daarna weggeschreven. Het resultaat of de fout wordt gemeld in het log en in de berichtenbalk.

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
    bool
        True als het GeoPackage is geschreven, False als de view niet te laden was of het schrijven
        mislukte.

    Notes
    -----
    De lijst met velden staat vast in de code; een kolom die aan de view wordt toegevoegd komt pas
    in het GeoPackage als hij ook hier in de lijst staat.
    """
    if os.path.exists(output_path):
        os.remove(output_path)

    # 4. Stel de URI samen om de view in QGIS te laden als een vectorlaag
    uri = QgsDataSourceUri()
    uri.setDatabase(sqlite_path.replace("\\", "/"))
    # view so use select
    uri.setDataSource("", "(SELECT * FROM {})".format(view_name), "GEOMETRY")

    # uri = f"file:'{sqlite_path}'?query=(SELECT * FROM {view_name})"
    # uri += "&field=geometry&crs=EPSG:28992" # Pas CRS indien nodig aan

    # 5. Maak een tijdelijke vectorlaag aan vanuit de URI
    print(f"URI: {uri.uri()}")
    vlayer = QgsVectorLayer(uri.uri(), view_name, "spatialite")

    if not vlayer.isValid():
        print(f"Fout bij het laden van de view '{view_name}'. Controleer de view.")
        QgsMessageLog.logMessage(
            f"Fout bij het laden van de view '{view_name}'. Controleer de view.", "Export SQLite View", Qgis.Critical
        )
        messagebar_message(
            "Export SQLite View", f"Fout bij het laden van de view '{view_name}'. Controleer de view.", 2, 20
        )
        return False

    # 6. Stel de opties in voor het wegschrijven naar GeoPackage
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GPKG"
    options.crs = vlayer.crs()  # Behoud het CRS van de virtuele laag
    options.writeBBox = False

    # 6d stel in welk type de velden worden
    double_fieds = [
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
    # 1. Define your desired fields and types
    fields = QgsFields()
    fields.append(QgsField("CODE", QMetaType.Type.QString, len=50))
    fields.append(QgsField("CATEGORIE", QMetaType.Type.Int, len=3))
    fields.append(QgsField("grondsoort", QMetaType.Type.QString))
    fields.append(QgsField("soort_vak", QMetaType.Type.Int, len=3))
    for field in double_fieds:
        fields.append(QgsField(field[0], QMetaType.Type.Double, prec=field[1]))
    fields.append(QgsField("WS_MAX_BEGROEIING", QMetaType.Type.Int, len=5))
    fields.append(QgsField("opmerkingen", QMetaType.Type.QString))
    fields.append(QgsField("waarschuwing", QMetaType.Type.QString))

    # 2. Create a memory layer with these fields
    mem_layer = QgsVectorLayer(
        f"{QgsWkbTypes.displayString(vlayer.wkbType())}?crs={vlayer.crs().authid()}", "temp", "memory"
    )
    mem_layer.dataProvider().addAttributes(fields)
    mem_layer.updateFields()

    # 3. Copy features from the original layer, mapping attributes as needed
    for feat in vlayer.getFeatures():
        new_feat = QgsFeature(fields)
        # Map attributes here, e.g.:
        new_feat.setAttribute("CODE", feat["CODE"])
        new_feat.setAttribute("CATEGORIE", feat["CATEGORIE"])
        new_feat.setAttribute("grondsoort", feat["grondsoort"])
        new_feat.setAttribute("soort_vak", feat["soort_vak"])
        for field in double_fieds:
            new_feat.setAttribute(field[0], feat[field[0]])
        new_feat.setAttribute("WS_MAX_BEGROEIING", feat["WS_MAX_BEGROEIING"])
        new_feat.setAttribute("opmerkingen", feat["opmerkingen"])
        new_feat.setAttribute("waarschuwing", feat["waarschuwing"])
        new_feat.setGeometry(feat.geometry())
        mem_layer.dataProvider().addFeature(new_feat)

    mem_layer.updateExtents()

    # 7. Voer de export uit
    write_result, error_message, new_file, new_layer = QgsVectorFileWriter.writeAsVectorFormatV3(
        mem_layer, output_path, QgsProject.instance().transformContext(), options
    )

    print(f"output writeAsVectorFormatV3: {write_result} {error_message}")
    if write_result == QgsVectorFileWriter.NoError:
        QgsMessageLog.logMessage(
            f"View '{view_name}' succesvol geëxporteerd naar: {output_path}", "Export SQLite View", Qgis.Info
        )
        messagebar_message(
            "Export SQLite View", f"View '{view_name}' succesvol geëxporteerd naar: {output_path}", 3, 10
        )
    else:
        QgsMessageLog.logMessage(
            f"Fout bij het exporteren van de view '{view_name}': {error_message}", "Export SQLite View", Qgis.Critical
        )
        messagebar_message(
            "Export SQLite View", f"Fout bij het exporteren van de view '{view_name}': {error_message}", 2, 20
        )
    return write_result == QgsVectorFileWriter.NoError


if __name__ == "__main__":
    import sys

    from qgis.PyQt.QtWidgets import QApplication

    app = QApplication(sys.argv)

    sqlite_path = r"/Users/bastiaanroos/Documents/testdata/leggertool/Westerkogge Standaard profiel vs gegenereerd/Westerkogge_check_verhang_verschil.sqlite"

    # Define a simple callback
    def my_callback(item, variant):
        """Print een regel met het hydrovak en de variant.

        Parameters
        ----------
        item : object
            Object met een ``hydrovak`` waarin ``hydro_id`` staat.
        variant : object
            Object met een ``id``.

        Notes
        -----
        Wordt nergens aangeroepen.
        """
        print(f"Callback executed for item {item.hydrovak['hydro_id']} with variant {variant.id}")

    # Controleer of de SQLite database bestaat
    if not os.path.exists(sqlite_path):
        QgsMessageLog.logMessage(f"SQLite database niet gevonden: {sqlite_path}", "Export SQLite View", Qgis.Critical)
    else:
        # Start het exportproces
        export_sqlite_view_to_geopackage(sqlite_path)

    sys.exit(app.exec_())
