"""Rekenvenster met de stappen van de berekening voor een leggerdatabase.

Elke stap heeft een knop die de bijbehorende rekenfunctie uit ``legger.core`` start en een knop met
uitleg. Onderaan staat een tekstvak met de terugkoppeling van de laatst uitgevoerde stap.
"""

import datetime
import functools
import logging
import traceback

from qgis.PyQt import QtWidgets
from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtWidgets import QWidget

from legger.core.automatic_fill_legger import automatic_fill_legger
from legger.core.calc_gradient import calc_gradient
from legger.core.profile_match_a import doe_profinprof, maaktabellen
from legger.core.redirect_flows_to_main_branches import redirect_flows
from legger.core.snap_points import snap_points
from legger.core.theoretical_profiles import create_variants
from legger.core.validate_database import ERROR, WARNING, run_validation
from legger.db.legger_database import load_spatialite
from legger.gui.kaart import rendering_paused
from legger.gui.user_message import messagebar_message
from legger.gui.views.validation_dialog import ValidationDialog
from legger.gui.window_utils import keep_above_qgis, release_window

log = logging.getLogger(__name__)


def map_paused(method):
    """Laat een rekenstap van het rekenvenster lopen terwijl de kaart niet tekent.

    De rekenstappen openen eigen verbindingen met de leggerdatabase, terwijl de kaart lagen uit dezelfde
    database kan tekenen. Het tekenen wordt vóór de stap gestopt; na de stap wordt de kaart ververst,
    omdat de stap gegevens kan hebben gewijzigd die op de kaart staan.

    Parameters
    ----------
    method : callable
        Methode van ``ProfileCalculationWidget`` zonder argumenten.

    Returns
    -------
    callable
        De methode, ingepakt.
    """

    @functools.wraps(method)
    def wrapper(self):
        with rendering_paused(self.iface, always_refresh=True):
            return method(self)

    return wrapper


class ProfileCalculationWidget(QWidget):
    """Venster met de stappen om de leggerdatabase van een polder door te rekenen.

    De stappen zijn: hydro-objecten snappen, debieten herverdelen, profielvarianten berekenen,
    standaardprofielen toevoegen, de data controleren, standaardprofielen invullen waar mogelijk, de fit
    van de varianten bepalen, de totale opstuwing berekenen en de legger exporteren.

    Parameters
    ----------
    parent : QWidget
        Bovenliggend venster.
    iface : QgisInterface
        Interface van QGIS.
    polder_datasource : str or None
        Pad van de leggerdatabase (spatialite) van de polder. Zonder pad staan de knoppen van de stappen
        uit, tot ``set_polder_datasource`` een pad krijgt.
    parent_class : object
        De tool die dit venster heeft gemaakt.

    Attributes
    ----------
    closingDialog : pyqtSignal
        Wordt afgegeven als het venster sluit.
    feedbacktext : QTextEdit
        Tekstvak met de terugkoppeling van de laatst uitgevoerde stap.
    validation_dialog : ValidationDialog or None
        Het rapportvenster van de laatste datacontrole.
    """

    closingDialog = pyqtSignal()

    def __init__(self, parent, iface, polder_datasource, parent_class):
        super(ProfileCalculationWidget, self).__init__(parent)
        keep_above_qgis(self)

        self.parent_class = parent_class
        self.iface = iface
        self.polder_datasource = polder_datasource
        self.validation_dialog = None
        self.setup_ui()
        self._update_step_buttons()

    def setup_ui(self):
        """Bouw het venster op: per stap een groep met een knop en een uitlegknop, daaronder de terugkoppeling.

        Notes
        -----
        ``form_row`` wordt aangemaakt met het venster als ouder terwijl het venster al een layout heeft, en
        blijft leeg. Ook ``bottom_row`` blijft leeg.
        """
        self.verticalLayout = QtWidgets.QVBoxLayout(self)
        self.verticalLayout.setObjectName("verticalLayout")

        self.information_row = QtWidgets.QHBoxLayout()
        self.information_row.setObjectName("Information row")
        self.bottom_row = QtWidgets.QHBoxLayout()
        self.bottom_row.setObjectName("Bottom row")
        self.feedback_row = QtWidgets.QHBoxLayout()
        self.feedback_row.setObjectName("Feedback row")
        self.exit_row = QtWidgets.QHBoxLayout()
        self.exit_row.setObjectName("Exit row")

        # Selected file name and location in INFORMATION ROW groupbox
        self.polder_filename = QtWidgets.QLineEdit(self)
        self.polder_filename.setText(self.polder_datasource)
        self.polder_filename.setObjectName("polder legger filename")

        # Assembling INFORMATION ROW groubox
        self.box_info = QtWidgets.QVBoxLayout()
        self.box_info.addWidget(self.polder_filename)  # intro text toevoegen aan box.

        self.groupBox_info = QtWidgets.QGroupBox(self)
        self.groupBox_info.setTitle("Bestanden gekozen:")
        self.groupBox_info.setLayout(self.box_info)  # box toevoegen aan groupbox
        self.information_row.addWidget(self.groupBox_info)

        # Assembling step 1 - snap_points
        self.snap_points_button = QtWidgets.QPushButton(self)
        self.snap_points_button.setObjectName("Snap points")
        self.snap_points_button.clicked.connect(self.execute_snap_points)
        self.snap_points_help_button = QtWidgets.QPushButton(self)
        self.snap_points_help_button.setObjectName("uitleg_stap1")
        self.snap_points_help_button.setText("Uitleg")
        self.snap_points_help_button.clicked.connect(
            lambda: self.show_step_help(
                "Stap 1: snap hydroobjecten",
                "Snapt de uiteinden van de hydroobjecten op elkaar zodat de punten goed aansluiten voor de netwerkanalyse.",
            )
        )
        self.groupBox_snap_points = QtWidgets.QGroupBox(self)
        self.groupBox_snap_points.setTitle("Stap 1: snap hydroobjecten")
        self.box_snap_points = QtWidgets.QHBoxLayout()
        self.box_snap_points.addWidget(self.snap_points_button)
        self.box_snap_points.addWidget(self.snap_points_help_button)
        self.groupBox_snap_points.setLayout(self.box_snap_points)  # box toevoegen aan groupbox

        # Assembling step 2 - redirect_flows
        self.change_flow_direction_checkbox = QtWidgets.QCheckBox("stroomrichting aanpasbaar", self)
        self.change_flow_direction_checkbox.setChecked(True)

        self.step_redirect_flow_button = QtWidgets.QPushButton(self)
        self.step_redirect_flow_button.setObjectName("redirect_flow")
        self.step_redirect_flow_button.clicked.connect(self.execute_redirect_flows)
        self.step_redirect_flow_help_button = QtWidgets.QPushButton(self)
        self.step_redirect_flow_help_button.setObjectName("uitleg_stap2")
        self.step_redirect_flow_help_button.setText("Uitleg")
        self.step_redirect_flow_help_button.clicked.connect(
            lambda: self.show_step_help(
                "Stap 2: kies eindpunten en daarna herverdeel 3di debiet",
                "Kies eerst zelf de juiste eindpunten in de kolom 'eindpunt_geselecteerd' van de laag 'debiet'! Eindpunten zijn alle plaatsen waar de afvoer het modelgebied verlaat, zoals gemalen of randvoorwaarden.\n"
                "De leggertool doet een suggestie in 'eindpunt_potentieel'. Als er geen eindpunt wordt geselecteerd wordt de kolom potentieel gebruikt. \n"
                "Het herverdelen dwingt stroming die via niet-primaire watergangen loopt via het primaire watersysteem. Het doel hiervan is om omloop te voorkomen en daarmee te zorgen dat de hele afvoer door de primaire profielen past. \n"
                "In complexe situaties kan de afvoer van niet-primaire wateren een andere primaire route nemen. Bijvoorbeeld bij parallelle routes of meerdere eindpunten. De afvoer op primaire routes kan niet lager worden. In sommige gevallen geeft het herverdelen zonder 'stroomrichting aanpasbaar' een beter resultaat. Hiermee kan geëxperimenteerd worden. \n"
                "Controleer de resultaten van het herverdelen met de lagen in de layer group 'herverdelingscheck'. Met de puntenbalansen kunnen ook model of koppelfouten opgespoord worden, pas deze in de input aan en herverdeel opnieuw. ",
            )
        )

        self.groupBox_step_redirect_flows = QtWidgets.QGroupBox(self)
        self.groupBox_step_redirect_flows.setTitle("Stap 2: kies eindpunten en daarna herverdeel 3di debiet")
        self.box_step_redirect_flows = QtWidgets.QVBoxLayout()
        self.box_step_redirect_flows.addWidget(self.change_flow_direction_checkbox)
        self.box_step_redirect_flows.addWidget(self.step_redirect_flow_button)
        self.box_step_redirect_flows.addWidget(self.step_redirect_flow_help_button)
        self.groupBox_step_redirect_flows.setLayout(self.box_step_redirect_flows)  # box toevoegen aan groupbox

        # surge selection:
        self.form_row = QtWidgets.QGridLayout(self)

        # Assembling step 3 row
        self.step3_button = QtWidgets.QPushButton(self)
        self.step3_button.setObjectName("stap3")
        self.step3_button.clicked.connect(self.execute_step3_calculate_variants)
        self.step3_explanation_button = QtWidgets.QPushButton(self)
        self.step3_explanation_button.setObjectName("uitleg_stap3")
        self.step3_explanation_button.setText("Uitleg")
        self.step3_explanation_button.clicked.connect(
            lambda: self.show_step_help(
                "Stap 3: bereken profielvarianten",
                "Bereken alle mogelijke profielvarianten op basis van de gekozen randvoorwaarden. Hier ontstaat de lijst met mogelijke leggerprofielen per object.\n"
                "Let op: als een bestaande 'leggerdatabase' is ingelezen, dan kan het "
                "zo zijn dat door deze actie uit te voeren bestaande varianten worden "
                "overschreven met nieuwe (omdat randvoorwaarde verhang nu anders is).",
            )
        )

        self.groupBox_step3 = QtWidgets.QGroupBox(self)
        self.groupBox_step3.setTitle("Stap 3: bereken profielvarianten")
        self.box_step3 = QtWidgets.QVBoxLayout()
        self.box_step3.addLayout(self.form_row)
        self.box_step3.addWidget(self.step3_button)
        self.box_step3.addWidget(self.step3_explanation_button)
        self.groupBox_step3.setLayout(self.box_step3)  # box toevoegen aan groupbox

        # Assembling step 4 row
        self.step4_button = QtWidgets.QPushButton(self)
        self.step4_button.setObjectName("stap4")
        self.step4_button.setText("Standaard profielen toevoegen")
        self.step4_button.clicked.connect(self.execute_add_standard_profiles)
        self.step4_explanation_button = QtWidgets.QPushButton(self)
        self.step4_explanation_button.setObjectName("uitleg_stap4")
        self.step4_explanation_button.setText("Uitleg")
        self.step4_explanation_button.clicked.connect(
            lambda: self.show_step_help(
                "Stap 4: standaard profielen toevoegen",
                "Voegt standaardprofielen toe uit de vaste profielset. Deze worden nog niet automatisch ingevuld.",
            )
        )

        self.groupBox_step4 = QtWidgets.QGroupBox(self)
        self.groupBox_step4.setTitle("Stap 4: standaard profielen toevoegen")
        self.box_step4 = QtWidgets.QVBoxLayout()
        self.box_step4.addWidget(self.step4_button)
        self.box_step4.addWidget(self.step4_explanation_button)
        self.groupBox_step4.setLayout(self.box_step4)

        # Assembling validation step
        self.validate_data_button = QtWidgets.QPushButton(self)
        self.validate_data_button.setObjectName("controleer data")
        self.validate_data_button.setText("Controleer data en vul ontbrekende peilen aan")
        self.validate_data_button.clicked.connect(self.execute_validate_data)
        self.validate_data_explanation_button = QtWidgets.QPushButton(self)
        self.validate_data_explanation_button.setObjectName("uitleg_controleer_data")
        self.validate_data_explanation_button.setText("Uitleg")
        self.validate_data_explanation_button.clicked.connect(
            lambda: self.show_step_help(
                "Controle: staat alle data goed klaar?",
                "Controleert of de gegevens compleet zijn voor het invullen van de legger. "
                "Ontbrekende streef- en zomerpeilen worden overgenomen van aanliggende hydrovakken als die "
                "allemaal hetzelfde peil hebben; in de kolom 'waarschuwing' van de hydroobjecten staat dan dat "
                "het peil is aangenomen. Ligt een hydrovak zonder peil op een peilgrens, dan blijft het leeg en "
                "wordt het als fout gemeld.\n"
                "Verder worden hydrovakken zonder debiet, kenmerken, waterbreedte of profielvarianten gemeld. "
                "De controle kan zo vaak als nodig opnieuw worden uitgevoerd.",
            )
        )

        self.groupBox_validate_data = QtWidgets.QGroupBox(self)
        self.groupBox_validate_data.setTitle("Controle: staat alle data goed klaar?")
        self.box_validate_data = QtWidgets.QVBoxLayout()
        self.box_validate_data.addWidget(self.validate_data_button)
        self.box_validate_data.addWidget(self.validate_data_explanation_button)
        self.groupBox_validate_data.setLayout(self.box_validate_data)

        # Assembling optional fill step
        self.step_optional_fill_button = QtWidgets.QPushButton(self)
        self.step_optional_fill_button.setObjectName("optioneel invullen")
        self.step_optional_fill_button.setText("OPTIONEEL: Standaardprofielen invullen waar mogelijk")
        self.step_optional_fill_button.clicked.connect(self.execute_fill_standard_profiles)
        self.step_optional_fill_explanation_button = QtWidgets.QPushButton(self)
        self.step_optional_fill_explanation_button.setObjectName("uitleg_optioneel_invullen")
        self.step_optional_fill_explanation_button.setText("Uitleg")
        self.step_optional_fill_explanation_button.clicked.connect(
            lambda: self.show_step_help(
                "OPTIONEEL: Standaardprofielen invullen waar mogelijk",
                "Vult standaardprofielen in waar deze passen en aan de verhangnorm voldoen. Vraag bij de invuller na of zij/hij deze vooraf ingevuld wil hebben.",
            )
        )

        self.groupBox_step_optional_fill = QtWidgets.QGroupBox(self)
        self.groupBox_step_optional_fill.setTitle("OPTIONEEL: Standaardprofielen invullen waar mogelijk")
        self.box_step_optional_fill = QtWidgets.QVBoxLayout()
        self.box_step_optional_fill.addWidget(self.step_optional_fill_button)
        self.box_step_optional_fill.addWidget(self.step_optional_fill_explanation_button)
        self.groupBox_step_optional_fill.setLayout(self.box_step_optional_fill)

        # Assembling step 5 row
        self.step5_button = QtWidgets.QPushButton(self)
        self.step5_button.setObjectName("Stap 5")
        self.step5_button.clicked.connect(self.execute_step5)
        self.step5_explanation_button = QtWidgets.QPushButton(self)
        self.step5_explanation_button.setObjectName("uitleg_stap5")
        self.step5_explanation_button.setText("Uitleg")
        self.step5_explanation_button.clicked.connect(
            lambda: self.show_step_help(
                "Stap 5: bepaal score per variant",
                "Bepaalt de fit van elke profielvariant weergegeven als score aan de hand van gemeten profielen. Let op, pas bij deze stap worden de profielvarianten toegevoegd.",
            )
        )

        self.groupBox_step5 = QtWidgets.QGroupBox(self)
        self.groupBox_step5.setTitle("Stap 5: bepaal score per variant")
        self.box_step5 = QtWidgets.QHBoxLayout()
        self.box_step5.addWidget(self.step5_button)
        self.box_step5.addWidget(self.step5_explanation_button)
        self.groupBox_step5.setLayout(self.box_step5)  # box toevoegen aan groupbox

        # Assembling run all
        self.run_post_process_button = QtWidgets.QPushButton(self)
        self.run_post_process_button.clicked.connect(self.post_process)
        self.post_process_help_button = QtWidgets.QPushButton(self)
        self.post_process_help_button.setText("Uitleg")
        self.post_process_help_button.clicked.connect(
            lambda: self.show_step_help(
                "Totale opstuwing per peilgebied",
                "Berekent de totale opstuwing per peilgebied door alle verhang bij elkaar op te tellen. Voegt voor elke duiker of brug in het traject 1 cm opstuwing toe. Bekijk het resultaat onder 'Opstuwing' in de laag 'Totale opstuwing'. De knop kan opnieuw worden gebruikt om na aanpassingen de totale opstuwing opnieuw te berekenen.",
            )
        )
        self.groupBox_post_process = QtWidgets.QGroupBox(self)
        self.groupBox_post_process.setTitle("Totale opstuwing per peilgebied")
        self.box_run_post_process = QtWidgets.QHBoxLayout()
        self.box_run_post_process.addWidget(self.run_post_process_button)
        self.box_run_post_process.addWidget(self.post_process_help_button)
        self.groupBox_post_process.setLayout(self.box_run_post_process)  # box toevoegen aan groupbox

        # export button
        self.run_export_button = QtWidgets.QPushButton(self)
        self.run_export_button.clicked.connect(self.export_to_gpkg)
        self.export_help_button = QtWidgets.QPushButton(self)
        self.export_help_button.setText("Uitleg")
        self.export_help_button.clicked.connect(
            lambda: self.show_step_help(
                "Export legger",
                "Exporteert de hydroobjecten met afvoer, verhang en gekozen profielen voor verdere verwerking of uitwisseling. Deze worden gebruikt voor verwerking in DAMO.",
            )
        )
        self.groupBox_export = QtWidgets.QGroupBox(self)
        self.groupBox_export.setTitle("Export legger")
        self.box_run_export = QtWidgets.QHBoxLayout()
        self.box_run_export.addWidget(self.run_export_button)
        self.box_run_export.addWidget(self.export_help_button)
        self.groupBox_export.setLayout(self.box_run_export)

        # Assembling feedback row
        self.feedbacktext = QtWidgets.QTextEdit(self)
        self.feedbackmessage = "Nog geen berekening uitgevoerd"
        self.feedbacktext.setText(self.feedbackmessage)
        self.feedbacktext.setObjectName("feedback")

        self.feedback_row.addWidget(self.feedbacktext)

        # Assembling exit row
        self.cancel_button = QtWidgets.QPushButton(self)
        self.cancel_button.setObjectName("Cancel")
        self.cancel_button.clicked.connect(self.close)
        self.exit_row.addWidget(self.cancel_button)

        self.save_button = QtWidgets.QPushButton(self)
        self.save_button.setObjectName("Close")
        self.save_button.clicked.connect(self.save_spatialite)
        self.exit_row.addWidget(self.save_button)

        # Lay-out in elkaar zetten.
        self.verticalLayout.addLayout(self.information_row)
        self.verticalLayout.addWidget(self.groupBox_snap_points)
        self.verticalLayout.addWidget(self.groupBox_step_redirect_flows)
        self.verticalLayout.addWidget(self.groupBox_step3)
        self.verticalLayout.addWidget(self.groupBox_step4)
        self.verticalLayout.addWidget(self.groupBox_validate_data)
        self.verticalLayout.addWidget(self.groupBox_step_optional_fill)
        self.verticalLayout.addWidget(self.groupBox_step5)
        self.verticalLayout.addLayout(self.bottom_row)
        self.verticalLayout.addWidget(self.groupBox_post_process)
        self.verticalLayout.addWidget(self.groupBox_export)
        self.verticalLayout.addLayout(self.feedback_row)
        self.verticalLayout.addLayout(self.exit_row)

        self.retranslateUi(self)

    def retranslateUi(self, Dialog):
        """Zet de venstertitel en de teksten op de knoppen.

        Parameters
        ----------
        Dialog : QWidget
            Venster waarvan de titel wordt gezet; in de praktijk dit venster zelf.

        Returns
        -------
        None
        """
        Dialog.setWindowTitle("Bereken de profielvarianten van de polder")
        self.save_button.setText("Opslaan en sluiten")
        self.step_redirect_flow_button.setText("Kies eerst eindpunten, dan herverdeel debieten")
        self.step3_explanation_button.setText("Uitleg")
        self.step3_button.setText("Bereken alle mogelijke leggerprofielen")
        self.step4_button.setText("Standaard profielen toevoegen")
        self.step5_button.setText("Bereken de fit van de berekende profielen")
        self.snap_points_button.setText("Snap hydroobjecten")
        self.snap_points_help_button.setText("Uitleg")
        self.step_redirect_flow_help_button.setText("Uitleg")
        self.step4_explanation_button.setText("Uitleg")
        self.step_optional_fill_explanation_button.setText("Uitleg")
        self.step5_explanation_button.setText("Uitleg")
        self.post_process_help_button.setText("Uitleg")
        self.export_help_button.setText("Uitleg")

        self.step_optional_fill_button.setText("OPTIONEEL: Standaardprofielen invullen waar mogelijk")
        self.run_post_process_button.setText("Opstuwing op basis van gekozen legger")
        self.run_export_button.setText("Export voor DAMO")

        self.cancel_button.setText("Sluiten")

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

    def set_polder_datasource(self, polder_datasource):
        """Laat het venster verder werken op een andere leggerdatabase.

        Het pad in het venster wordt bijgewerkt; de knoppen van de stappen staan alleen aan als er een
        pad is. Een rapport van de datacontrole van de vorige database wordt gesloten.

        Parameters
        ----------
        polder_datasource : str or None
            Pad van de leggerdatabase.
        """
        if polder_datasource != self.polder_datasource:
            self._close_validation_dialog()
        self.polder_datasource = polder_datasource
        self.polder_filename.setText(polder_datasource)
        self._update_step_buttons()

    def _close_validation_dialog(self):
        """Sluit het rapportvenster van de datacontrole en ruim het op, als het er is."""
        if self.validation_dialog is not None:
            self.validation_dialog.close()
            release_window(self.validation_dialog)
            self.validation_dialog = None

    def _update_step_buttons(self):
        """Zet de knoppen die een leggerdatabase nodig hebben aan of uit.

        De knoppen voor uitleg en sluiten blijven altijd aan.
        """
        enabled = bool(self.polder_datasource)
        for button in (
            self.snap_points_button,
            self.step_redirect_flow_button,
            self.step3_button,
            self.step4_button,
            self.validate_data_button,
            self.step_optional_fill_button,
            self.step5_button,
            self.run_post_process_button,
            self.run_export_button,
        ):
            button.setEnabled(enabled)

    def save_spatialite(self):
        """Sluit het venster; gekoppeld aan de knop "Opslaan en sluiten".

        Notes
        -----
        Er wordt hier niets opgeslagen; de stappen schrijven zelf naar de database.
        """
        self.close()

    @map_paused
    def execute_redirect_flows(self):
        """Herverdeel de debieten naar het primaire watersysteem (stap 2).

        Het vinkje "stroomrichting aanpasbaar" bepaalt of de stroomrichting daarbij mag worden omgekeerd. Is
        de herverdeling niet helemaal gelukt, dan komt de waarschuwing van de rekenstap in de meldingenbalk.
        Een fout wordt gelogd en als melding in het tekstvak met terugkoppeling gezet.
        """
        change_flow_direction = self.change_flow_direction_checkbox.isChecked()
        try:
            waarschuwing = redirect_flows(self.polder_datasource, change_flow_direction=change_flow_direction)
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij herverdelen van de debieten: {0}".format(e))
            return
        if waarschuwing:
            messagebar_message("Fout", waarschuwing, level=1, duration=-1)
        self.feedbacktext.setText("Debieten zijn aangepast.")

    def show_step_help(self, title, explanation):
        """Toon de uitleg van een stap in een berichtvenster.

        Parameters
        ----------
        title : str
            Titel van het berichtvenster, ook vet als kop boven de uitleg.
        explanation : str
            Uitleg van de stap.

        Returns
        -------
        None
        """
        msg = QtWidgets.QMessageBox(self)
        msg.setIcon(QtWidgets.QMessageBox.Information)
        msg.setWindowTitle(title)
        msg.setText(f"<b>{title}</b>")
        msg.setInformativeText(explanation)
        msg.exec_()

    @map_paused
    def execute_step3_calculate_variants(self):
        """Bereken de profielvarianten van alle hydrovakken (stap 3).

        Begin en einde van de berekening komen met tijdstip in het tekstvak met terugkoppeling. Is voor
        een of meer combinaties van hydrovak, diepte en begroeiing geen profiel gevonden, dan komt het
        aantal als waarschuwing in de meldingenbalk. Gaat de
        berekening fout, dan wordt de fout gelogd en komt de melding met traceback in het tekstvak.
        """
        self.feedbackmessage = ""

        try:
            self.feedbackmessage = (
                self.feedbackmessage + f"\n{datetime.datetime.now().isoformat()[:19]} - Start profielen berekening."
            )
            zonder_variant = create_variants(self.polder_datasource)
            if zonder_variant:
                messagebar_message(
                    "Waarschuwing",
                    f"Voor {len(zonder_variant)} combinaties van hydrovak, diepte en begroeiing is binnen "
                    "1000 stappen geen profiel gevonden; zie het log.",
                    level=1,
                    duration=-1,
                )
            self.feedbackmessage = (
                self.feedbackmessage + f"\n{datetime.datetime.now().isoformat()[:19]} - Profielen zijn berekend."
            )
        except Exception as e:
            log.exception(e)
            self.feedbackmessage = self.feedbackmessage + (
                f"\n{datetime.datetime.now().isoformat()[:19]} - "
                f"Fout, profielen konden niet worden berekend. melding: \n"
                f"{e}\n"
                f"{traceback.format_exc()}"
            )
        finally:
            self.feedbacktext.setText(self.feedbackmessage)

    @map_paused
    def execute_add_standard_profiles(self):
        """Voeg de standaardprofielen toe als varianten, zonder ze in te vullen (stap 4).

        Een fout wordt gelogd en als korte melding in het tekstvak met terugkoppeling gezet.
        """
        try:
            automatic_fill_legger(self.polder_datasource, add_only=True)
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij toevoegen standaard profielen")
        else:
            self.feedbacktext.setText("standaard profielen toegevoegd")

    @map_paused
    def execute_validate_data(self):
        """Voer de controle van de data uit en vul ontbrekende peilen aan.

        Ontbrekende streef- en zomerpeilen worden afgeleid uit aanliggende hydrovakken en gemarkeerd in de
        kolom ``waarschuwing``. De bevindingen worden in een apart venster getoond; in het tekstvak met
        terugkoppeling komt of er fouten of waarschuwingen zijn gevonden. Een rapportvenster van een eerdere
        controle wordt gesloten en vervangen.
        """
        try:
            findings = run_validation(self.polder_datasource)
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij controleren van de data: {0}".format(e))
            return

        levels = [finding["level"] for finding in findings]
        if ERROR in levels:
            self.feedbacktext.setText("Controle klaar: er zijn fouten gevonden, zie het rapport.")
        elif WARNING in levels:
            self.feedbacktext.setText("Controle klaar: er zijn waarschuwingen, zie het rapport.")
        else:
            self.feedbacktext.setText("Controle klaar: de data staat goed klaar.")

        # één rapportvenster: het vorige rapport is verouderd
        self._close_validation_dialog()
        self.validation_dialog = ValidationDialog(findings, self)
        self.validation_dialog.show()

    @map_paused
    def execute_fill_standard_profiles(self):
        """Vul standaardprofielen in als gekozen profiel waar dat mogelijk is (optionele stap).

        Een fout wordt gelogd en als korte melding in het tekstvak met terugkoppeling gezet.
        """
        try:
            automatic_fill_legger(self.polder_datasource, fill_where_possible=True)
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij invullen standaard profielen waar mogelijk")
        else:
            self.feedbacktext.setText("standaard profielen zijn ingevuld waar mogelijk")

    @map_paused
    def execute_step5(self):
        """Bepaal per profielvariant de fit met de gemeten profielen (stap 5).

        Maakt eerst de benodigde tabellen aan en berekent daarna de fit. Een fout wordt gelogd en als
        melding in het tekstvak met terugkoppeling gezet.

        Notes
        -----
        De resultaattekst van de berekening wordt in het tekstvak gezet en direct daarna overschreven door
        een vaste melding. De databaseverbinding wordt niet uitdrukkelijk gesloten; ze verdwijnt met de lokale
        variabele aan het eind van de methode.
        """
        try:
            con_legger = load_spatialite(self.polder_datasource)

            maaktabellen(con_legger.cursor())
            con_legger.commit()
            resultaat = doe_profinprof(con_legger.cursor(), con_legger.cursor())
            con_legger.commit()
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij berekenen van de fit: {0}".format(e))
            return
        self.feedbacktext.setText(resultaat)
        self.feedbacktext.setText("De fitpercentages zijn berekend.")

    @map_paused
    def execute_snap_points(self):
        """Snap de uiteinden van de hydro-objecten op elkaar (stap 1).

        Een fout wordt gelogd en als melding in het tekstvak met terugkoppeling gezet. Liggen er na het
        snappen nog punten vlak bij een ander punt zonder ermee samen te vallen, dan staat in het tekstvak
        hoeveel, met de tip om nog een keer te snappen.

        Notes
        -----
        Op de verbinding die hier wordt geopend, wordt in deze methode geen ``commit`` gedaan en ze wordt
        niet uitdrukkelijk gesloten; ze verdwijnt met de lokale variabele aan het eind van de methode.
        """
        try:
            con_legger = load_spatialite(self.polder_datasource)

            niet_gesnapt = snap_points(con_legger.cursor())
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij snappen van de hydro-objecten: {0}".format(e))
            return

        if niet_gesnapt:
            self.feedbacktext.setText(
                "De punten zijn gesnapt. Er liggen nog {0} begin- of eindpunten binnen 0,5 m van een ander punt "
                "zonder ermee samen te vallen. Voer 'Snap hydroobjecten' nog een keer uit.".format(niet_gesnapt)
            )
        else:
            self.feedbacktext.setText("De punten zijn gesnapt.")

    @map_paused
    def post_process(self):
        """Bereken de totale opstuwing per peilgebied op basis van de gekozen legger.

        Een fout wordt gelogd en als melding in het tekstvak met terugkoppeling gezet.
        """
        try:
            calc_gradient(self.polder_datasource)
        except Exception as e:
            log.exception(e)
            self.feedbacktext.setText("fout bij berekenen van de opstuwing: {0}".format(e))
            return
        self.feedbacktext.setText("Totaal verhang berekend.")

    def export_to_gpkg(self):
        """Schrijf de legger naar een GeoPackage dat de gebruiker in een dialoog kiest."""
        from legger.gui.export_dialog import export_sqlite_view_to_geopackage

        gelukt = export_sqlite_view_to_geopackage(self.polder_datasource, self)
        if gelukt is None:
            self.feedbacktext.setText("Geen bestand gekozen, er is niets geëxporteerd.")
        elif gelukt:
            self.feedbacktext.setText("Export gelukt.")
        else:
            self.feedbacktext.setText("Export mislukt; zie de melding in de berichtenbalk.")
