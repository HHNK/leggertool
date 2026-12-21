"""Venster voor de databasekeuze: een leggerdatabase kiezen of nieuw aanmaken uit een DAMO-export."""

import logging
import os

from qgis.PyQt import QtWidgets
from qgis.PyQt.QtCore import QSettings, pyqtSignal
from qgis.PyQt.QtWidgets import QFileDialog, QWidget

from legger.core.version import with_version
from legger.db.legger_database import LeggerDatabase, load_spatialite
from legger.db.legger_views import (
    create_legger_view_export_damo,
    create_legger_views,
    update_handmatige_varianten_oude_versie,
)
from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite, ImportMisluktError
from legger.gui.user_message import messagebar_message
from legger.gui.window_utils import keep_above_qgis

log = logging.getLogger(__name__)


def _translate(context, text, disambig):
    """Vertaal een tekst via ``QApplication.translate``.

    Parameters
    ----------
    context : str
        Context van de vertaling.
    text : str
        Te vertalen tekst.
    disambig : str or None
        Toelichting om gelijke teksten te onderscheiden.

    Returns
    -------
    str
        De vertaalde tekst; zonder geladen vertaling de tekst zelf.
    """
    return QtWidgets.QApplication.translate(context, text, disambig)


class PolderSelectionWidget(QWidget):
    """Venster om de leggerdatabase van een polder te kiezen of aan te maken.

    De gebruiker kan een bestaande leggerdatabase (.sqlite) kiezen, of een FileGeoDatabase (.gdb) met
    DAMO-gegevens kiezen en daaruit een nieuwe leggerdatabase laten aanmaken. De gekozen database wordt in
    ``root_tool.polder_datasource`` gezet.

    Parameters
    ----------
    parent : QWidget
        Bovenliggend venster.
    iface : QgisInterface
        Interface van QGIS.
    parent_class : object
        De tool die dit venster heeft gemaakt.
    root_tool : object
        Hoofdobject van de plugin; ``root_tool.polder_datasource`` bevat het pad van de leggerdatabase en
        wordt door dit venster bijgewerkt.

    Attributes
    ----------
    closingDialog : pyqtSignal
        Wordt afgegeven als het venster sluit.
    var_text_DAMO : QLineEdit
        Pad van de gekozen FileGeoDatabase.
    var_text_leggerdatabase : QLineEdit
        Pad van de gekozen leggerdatabase.
    """

    closingDialog = pyqtSignal()

    def __init__(self, parent, iface, parent_class, root_tool):
        super(PolderSelectionWidget, self).__init__(parent)
        keep_above_qgis(self)

        self.parent_class = parent_class
        self.iface = iface
        self.setup_ui()

        # verwijzing naar het hoofdobject van de plugin, niet een kopie van het pad
        self.root_tool = root_tool

        self.var_text_DAMO.setText("...")
        # het tekstveld toont het pad uit root_tool tot de gebruiker een andere database kiest
        self.var_text_leggerdatabase.setText(self.root_tool.polder_datasource)

    def setup_ui(self):
        """Bouw het venster op: uitleg, het aanmaken van een leggerdatabase, het kiezen ervan en de sluitknop."""
        self.setMinimumWidth(700)

        self.verticalLayout = QtWidgets.QVBoxLayout(self)
        self.verticalLayout.setObjectName("verticalLayout")

        self.explanation_row = QtWidgets.QVBoxLayout()
        self.explanation_row.setObjectName("Uitleg row")
        self.maak_leggerdatabase_row = QtWidgets.QVBoxLayout()
        self.maak_leggerdatabase_row.setObjectName("Maak leggerdatabase row")
        self.kies_leggerdatabase_row = QtWidgets.QVBoxLayout()
        self.kies_leggerdatabase_row.setObjectName("Kies leggerdatabase row")
        self.bottom_row = QtWidgets.QHBoxLayout()
        self.bottom_row.setObjectName("Bottom row")

        # connect signals
        # select input files for the creation of legger database
        self.load_DAMO_dump_button = QtWidgets.QPushButton(self)
        self.load_DAMO_dump_button.setObjectName("Load DAMO")
        self.load_DAMO_dump_button.clicked.connect(self.select_DAMO)
        self.load_DAMO_dump_button.setMinimumWidth(190)

        self.explanation_button = QtWidgets.QPushButton(self)
        self.explanation_button.setObjectName("Explain")
        self.explanation_button.clicked.connect(self.explain_leggerdatabase)

        # make database routine
        self.create_leggerdatabase_button = QtWidgets.QPushButton(self)
        self.create_leggerdatabase_button.setObjectName("Create database")
        self.create_leggerdatabase_button.clicked.connect(self.create_spatialite_database)

        # select legger database
        self.load_leggerdatabase_button = QtWidgets.QPushButton(self)
        self.load_leggerdatabase_button.setObjectName("Load")
        self.load_leggerdatabase_button.clicked.connect(self.select_spatialite)
        self.load_leggerdatabase_button.setMinimumWidth(190)

        # close screen
        self.cancel_button = QtWidgets.QPushButton(self)
        self.cancel_button.setObjectName("Close")
        self.cancel_button.clicked.connect(self.close)
        self.bottom_row.addWidget(self.cancel_button)

        # Feedback what document is chosen
        self.var_text_DAMO = QtWidgets.QLineEdit(self)
        self.var_text_DAMO.setText("leeg")

        self.var_text_leggerdatabase = QtWidgets.QLineEdit(self)
        self.var_text_leggerdatabase.setText("leeg")

        # Assembling
        # explanation button pop-up row
        self.box_explanation = QtWidgets.QVBoxLayout()
        self.box_explanation.addWidget(self.explanation_button)

        # Create buttons with functions to select damo and database creation and add it to rows
        self.box_leggerdatabase_create = QtWidgets.QVBoxLayout()
        self.hbox_DAMO = QtWidgets.QHBoxLayout()
        self.hbox_DAMO.addWidget(self.var_text_DAMO)
        self.hbox_DAMO.addWidget(self.load_DAMO_dump_button)
        self.box_leggerdatabase_create.addLayout(self.hbox_DAMO)

        self.box_leggerdatabase_create.addWidget(self.create_leggerdatabase_button)

        self.box_leggerdatabase_input = QtWidgets.QVBoxLayout()
        self.hbox_LDB = QtWidgets.QHBoxLayout()
        self.hbox_LDB.addWidget(self.var_text_leggerdatabase)
        self.hbox_LDB.addWidget(self.load_leggerdatabase_button)
        self.box_leggerdatabase_input.addLayout(self.hbox_LDB)

        # Create groupbox and add H or VBoxes to it
        self.groupBox_explanation = QtWidgets.QGroupBox(self)
        self.groupBox_explanation.setTitle("Uitleg")
        self.groupBox_explanation.setLayout(self.box_explanation)

        self.groupBox_leggerdatabase_create = QtWidgets.QGroupBox(self)
        self.groupBox_leggerdatabase_create.setTitle("GDB bestanden voor aanmaken leggertool sqlite")
        self.groupBox_leggerdatabase_create.setLayout(self.box_leggerdatabase_create)

        self.groupBox_leggerdatabase_input = QtWidgets.QGroupBox(self)
        self.groupBox_leggerdatabase_input.setTitle("Leggertool sqlite kiezen als deze al bestaat")
        self.groupBox_leggerdatabase_input.setLayout(self.box_leggerdatabase_input)

        # Add groupbox to row
        self.explanation_row.addWidget(self.groupBox_explanation)
        self.maak_leggerdatabase_row.addWidget(self.groupBox_leggerdatabase_create)
        self.kies_leggerdatabase_row.addWidget(self.groupBox_leggerdatabase_input)

        # Add row to ui
        self.verticalLayout.addLayout(self.explanation_row)
        self.verticalLayout.addLayout(self.maak_leggerdatabase_row)
        self.verticalLayout.addLayout(self.kies_leggerdatabase_row)
        self.verticalLayout.addLayout(self.bottom_row)

        self.retranslateUi(self)

    def retranslateUi(self, Dialog):
        """Zet de venstertitel (met versienummer) en de teksten op de knoppen.

        Parameters
        ----------
        Dialog : QWidget
            Venster waarvan de titel wordt gezet; in de praktijk dit venster zelf.

        Returns
        -------
        None
        """
        Dialog.setWindowTitle(
            with_version(_translate("Dialog", "Selecteer en/of maak de leggerdatabase van de polder", None))
        )
        self.explanation_button.setText(_translate("Dialog", "Klik hier voor meer uitleg", None))
        self.load_DAMO_dump_button.setText(_translate("Dialog", "Selecteer FileGeoDatabase (.gdb) van polder", None))
        self.create_leggerdatabase_button.setText(_translate("Dialog", "Aanmaken leggertool sqlite", None))
        self.load_leggerdatabase_button.setText(_translate("Dialog", "Selecteer leggertool sqlite", None))
        self.cancel_button.setText(_translate("Dialog", "Sluiten", None))

    def closeEvent(self, event):
        """Geef ``closingDialog`` af en accepteer het sluiten.

        Parameters
        ----------
        event : QCloseEvent
            Gebeurtenis die het sluiten in gang zet.

        Returns
        -------
        None

        Notes
        -----
        Roept binnen de afhandeling zelf nogmaals ``self.close()`` aan.
        """
        self.closingDialog.emit()
        self.close()
        event.accept()

    def explain_leggerdatabase(self):
        """Toon uitleg over het kiezen en aanmaken van een leggerdatabase.

        Notes
        -----
        Het berichtvenster wordt niet met ``exec_`` geopend, maar als widget aan de groep "Uitleg" toegevoegd.
        Dat gebeurt één keer; een volgende klik toont hetzelfde bericht opnieuw.
        """
        if getattr(self, "msg_upper_row", None) is not None:
            self.msg_upper_row.show()
            return

        self.msg_upper_row = QtWidgets.QMessageBox(self)
        self.msg_upper_row.setIcon(QtWidgets.QMessageBox.Information)
        self.msg_upper_row.setText("<b>Het selecteren van een leggerdatabase</b>")
        self.msg_upper_row.setInformativeText(
            "Voor de toewijzing van leggerprofielen wordt een aparte 'leggerdatabase' "
            "gemaakt. Deze database is een apart .sqlite-bestand waar data uit "
            "DAMO en 3Di modelresultaat zijn gecombineerd "
            "voor de leggerprofielen, zoals breedte en talud per hydro-object.\n"
            "Wanneer een nieuwe leggerdatabase gemaakt moet worden, selecteer dan bij "
            "voorkeur de DAMO die ook voor de opbouw van het 3di model is "
            "gebruikt.\n"
            "Is er al een 'leggerdatabase' aangemaakt, sla deze stap dan over en zorg "
            "dat dit bestand (met als extensie .sqlite) in de tweede stap geselecteerd "
            "wordt. Let wel op: opnieuw uitgevoerde stappen en leggerkeuzes zullen "
            "bestaande data overschrijven."
        )
        self.box_explanation.addWidget(self.msg_upper_row)

    def select_DAMO(self):
        """Laat de gebruiker de FileGeoDatabase (.gdb) met DAMO-gegevens kiezen.

        De gekozen map komt in het tekstveld ``var_text_DAMO``. De bovenliggende map wordt onthouden in de
        instellingen als startpunt voor de volgende keer.
        """
        settings = QSettings("leggertool", "filepaths")
        try:
            init_path = settings.value("last_used_DAMO_path", type=str)
        except Exception:
            init_path = os.path.expanduser("~")  # get path to respectively "user" folder

        DAMO_datasource = QFileDialog.getExistingDirectory(
            self, "Selecteer DAMO FileGeoDatabase (.gdb) van polder", init_path
        )

        if DAMO_datasource:
            self.var_text_DAMO.setText(DAMO_datasource)
            settings.setValue("last_used_DAMO_path", os.path.dirname(DAMO_datasource))

    def select_spatialite(self):
        """Laat de gebruiker een bestaande leggerdatabase kiezen en werk die bij.

        Eerst worden ontbrekende tabellen en kolommen aangemaakt; wijkt de database verder af van de
        modellen (kolom met een ander type, of een kolom die het model niet kent), dan volgt één
        waarschuwing in de berichtenbalk. Daarna komt het gekozen pad in
        ``root_tool.polder_datasource`` en in het tekstveld, zodat onderdelen die op de wissel reageren een
        bijgewerkte database lezen. Tot slot worden de views (opnieuw) gemaakt en handmatige varianten uit
        een oudere versie bijgewerkt. Annuleert de gebruiker de dialoog, dan gebeurt er niets.
        """
        settings = QSettings("leggertool", "filepaths")
        try:
            init_path = settings.value("last_used_legger_spatialite_path", type=str)
        except Exception:
            init_path = os.path.expanduser("~")  # get path to respectively "user" folder

        database, _ = QFileDialog.getOpenFileName(self, "Selecteer leggerdatabase", init_path, "Spatialite (*.sqlite)")

        if database:
            settings.setValue("last_used_legger_spatialite_path", os.path.dirname(database))

            db = LeggerDatabase(database)
            log.warning("starting: create and check fields")
            afwijkingen = db.create_and_check_fields()
            if afwijkingen:
                messagebar_message(
                    "Leggerdatabase",
                    "{0} {1} van het verwachte schema, de database is hierop niet aangepast: {2}{3}. "
                    "Details staan in het logbestand.".format(
                        len(afwijkingen),
                        "afwijking" if len(afwijkingen) == 1 else "afwijkingen",
                        "; ".join(afwijkingen[:3]),
                        " (en meer)" if len(afwijkingen) > 3 else "",
                    ),
                    level=1,
                    duration=0,
                )

            self.root_tool.polder_datasource = database
            self.var_text_leggerdatabase.setText(database)

            con_legger = load_spatialite(self.root_tool.polder_datasource)
            create_legger_views(con_legger)
            create_legger_view_export_damo(con_legger)
            update_handmatige_varianten_oude_versie(con_legger)

    def create_spatialite_database(self):
        """Maak een nieuwe leggerdatabase aan uit de gekozen FileGeoDatabase.

        De gebruiker kiest de bestandslocatie. Bestaat de gekozen DAMO-map, dan komt het pad in het tekstveld
        en de instellingen, worden de DAMO-gegevens geïmporteerd, wordt het pad in
        ``root_tool.polder_datasource`` gezet en worden de views aangemaakt. Het resultaat wordt gemeld in de
        berichtenbalk van QGIS.

        Raises
        ------
        Exception
            Als het pad in ``var_text_DAMO`` niet bestaat.

        Notes
        -----
        Annuleert de gebruiker de dialoog, dan gebeurt er niets.
        """
        settings = QSettings("leggertool", "filepaths")
        try:
            init_path = settings.value("last_used_legger_spatialite_path", type=str)
        except Exception:
            init_path = os.path.expanduser("~")  # get path to respectively "user" folder

        database, _ = QFileDialog.getSaveFileName(
            self, "Selecteer bestandslocatie voor nieuwe leggerdatabase", init_path, "Spatialite (*.sqlite)"
        )

        if not database:
            return

        filepath_DAMO = self.var_text_DAMO.text()

        if not os.path.exists(filepath_DAMO):
            messagebar_message(
                "Aanmaken leggerdatabase mislukt", "Opgegeven DAMO database bestaat niet", level=2, duration=10
            )

            raise Exception("Geselecteerde DAMO database mist")

        tekst_voor = self.var_text_leggerdatabase.text()
        self.var_text_leggerdatabase.setText(database)
        settings.setValue("last_used_legger_spatialite_path", os.path.dirname(database))

        legger_class = CreateLeggerSpatialite(
            filepath_DAMO,
            database,
        )

        try:
            mislukte_tabellen = legger_class.full_import_ogr2ogr()
        except ImportMisluktError as fout:
            # er is geen database aangemaakt: het tekstveld toont weer de vorige
            self.var_text_leggerdatabase.setText(tekst_voor)
            messagebar_message("Aanmaken leggerdatabase mislukt", str(fout), level=2, duration=0)
            return

        # set root_tool as last, because this triggers other actions
        self.root_tool.polder_datasource = database

        # create views
        con_legger = load_spatialite(self.root_tool.polder_datasource)

        create_legger_views(con_legger)
        create_legger_view_export_damo(con_legger)

        if mislukte_tabellen:
            messagebar_message(
                "Aanmaken leggerdatabase",
                "Leggerdatabase aangemaakt, maar deze brontabellen zijn niet ingelezen: {0}".format(
                    ", ".join(mislukte_tabellen)
                ),
                level=1,
                duration=0,
            )
        else:
            messagebar_message("Aanmaken leggerdatabase", "Aanmaken leggerdatabase is gelukt", level=3, duration=10)
