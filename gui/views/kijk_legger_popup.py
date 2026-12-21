"""Venster om het brede kijkprofiel van het geselecteerde hydrovak op te geven."""

import datetime
import logging
from typing import TYPE_CHECKING

from qgis.PyQt import QtWidgets
from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtWidgets import QWidget

from legger.db.legger_database import load_spatialite
from legger.gui.kaart import is_locked_error, rendering_paused
from legger.gui.user_message import messagebar_message
from legger.gui.window_utils import keep_above_qgis

if TYPE_CHECKING:
    from legger.gui.views.legger_network_widget import LeggerWidget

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


class KijkProfielPopup(QWidget):
    """Venster om het brede kijkprofiel van het geselecteerde hydrovak op te geven.

    De gebruiker vult waterbreedte, diepte, talud en een reden in. Opslaan schrijft de waarden naar de
    kolommen ``kijkp_breedte``, ``kijkp_diepte``, ``kijkp_talud`` en ``kijkp_reden`` van het hydrovak in de
    leggerdatabase. De velden worden gevuld met de waarden van het hydrovak; ontbreekt een waarde, dan met
    de laatst ingevulde waarde uit het netwerkvenster.

    Het venster hoort bij het hydrovak dat bij het openen is geselecteerd: opslaan en leegmaken gaan naar
    dat hydrovak, ook als de gebruiker daarna een ander hydrovak selecteert.

    Parameters
    ----------
    parent : QWidget
        Wordt niet gebruikt.
    iface : QgisInterface
        Interface van QGIS; wordt alleen bewaard.
    netwerktool : LeggerWidget
        Het netwerkvenster, met het geselecteerde hydrovak (``selected_hydrovak``), het pad van de
        leggerdatabase (``path_legger_db``) en de laatst ingevulde waarden (``init_width``, ``init_depth``,
        ``init_talud``, ``init_reason``).

    Attributes
    ----------
    closingDialog : pyqtSignal
        Wordt afgegeven als het venster sluit.
    hydrovak_item : LeggerTreeItem
        Het hydrovak waarvoor het venster is geopend.

    Notes
    -----
    ``parent`` wordt niet doorgegeven aan ``QWidget``. Binnen QGIS hangt ``keep_above_qgis`` het venster aan
    het hoofdvenster van QGIS; daarbuiten (in de tests) heeft het geen ouder.

    Een opgeslagen reden die niet in de keuzelijst staat, wordt niet getoond; de lijst staat dan op de
    lege keuze.
    """

    closingDialog = pyqtSignal()

    def __init__(self, parent, iface, netwerktool: "LeggerWidget"):
        super().__init__()
        keep_above_qgis(self)

        self.iface = iface
        self.setup_ui()

        self.netwerktool = netwerktool
        # het hydrovak van dit venster ligt vast bij het openen; de selectie kan daarna wijzigen
        self.hydrovak_item = netwerktool.selected_hydrovak

        init_width = self.hydrovak_item.hydrovak.get("kijkp_breedte")
        init_depth = self.hydrovak_item.hydrovak.get("kijkp_diepte")
        init_talud = self.hydrovak_item.hydrovak.get("kijkp_talud")
        init_reason = self.hydrovak_item.hydrovak.get("kijkp_reden")

        self.input_width.setValue(init_width if init_width is not None else netwerktool.init_width)
        self.input_depth.setValue(init_depth if init_depth is not None else netwerktool.init_depth)
        self.input_talud.setValue(init_talud if init_talud is not None else netwerktool.init_talud)

        self.input_reason.insertItems(
            0,
            [
                "",
                "Waterkwaliteit & ecologie",
                "Baggeren",
                "Oeverstabiliteit",
                "Maaien",
                "Wateraanvoer",
                "Vis(sserij)",
                "Zwemwater",
                "Vaarwegen",
                "Woonboten",
                "Belangen omgeving",
            ],
        )
        # pas na het vullen: in een lege keuzelijst is geen tekst te kiezen
        self.input_reason.setCurrentText(init_reason if init_reason is not None else netwerktool.init_reason)

    def setup_ui(self):
        """Bouw het venster op: de vier invoervelden en de knoppen "Maak leeg", "Sluiten" en "Opslaan"."""
        self.setMinimumWidth(300)

        self.verticalLayout = QtWidgets.QVBoxLayout(self)
        self.verticalLayout.setObjectName("verticalLayout")

        # form
        self.form_row = QtWidgets.QGridLayout(self)

        self.input_width = QtWidgets.QDoubleSpinBox(self)
        self.input_width.setSuffix(" m")
        self.input_width.setSingleStep(0.1)
        self.input_width.setObjectName("Invoer_waterbreedte")
        lbl = QtWidgets.QLabel(self)
        lbl.setText("Waterbreedte")
        self.form_row.addWidget(lbl, 0, 0)
        self.form_row.addWidget(self.input_width, 0, 1)

        self.input_depth = QtWidgets.QDoubleSpinBox(self)
        self.input_depth.setSuffix(" m")
        self.input_depth.setSingleStep(0.1)
        self.input_depth.setObjectName("Invoer_diepte")
        lbl = QtWidgets.QLabel(self)
        lbl.setText("Diepte")
        self.form_row.addWidget(lbl, 1, 0)
        self.form_row.addWidget(self.input_depth, 1, 1)

        self.input_talud = QtWidgets.QDoubleSpinBox(self)
        self.input_talud.setSuffix(" b:h")
        self.input_talud.setSingleStep(0.1)
        self.input_talud.setObjectName("Invoer_talud")
        lbl = QtWidgets.QLabel(self)
        lbl.setText("Talud")
        self.form_row.addWidget(lbl, 2, 0)
        self.form_row.addWidget(self.input_talud, 2, 1)

        self.input_reason = QtWidgets.QComboBox(self)
        self.input_reason.setObjectName("Invoer_reden")
        lbl = QtWidgets.QLabel(self)
        lbl.setText("Reden")
        self.form_row.addWidget(lbl, 3, 0)
        self.form_row.addWidget(self.input_reason, 3, 1)

        self.verticalLayout.addLayout(self.form_row)
        # bottom
        self.bottom_row = QtWidgets.QHBoxLayout()
        self.bottom_row.setObjectName("Bottom row")

        self.clear_button = QtWidgets.QPushButton(self)
        self.clear_button.setObjectName("Clear")
        self.clear_button.clicked.connect(self.clear)
        self.bottom_row.addWidget(self.clear_button)

        self.cancel_button = QtWidgets.QPushButton(self)
        self.cancel_button.setObjectName("Close")
        self.cancel_button.clicked.connect(self.close)
        self.bottom_row.addWidget(self.cancel_button)

        self.verticalLayout.addLayout(self.bottom_row)

        self.save_button = QtWidgets.QPushButton(self)
        self.save_button.setObjectName("Save")
        self.save_button.clicked.connect(self.save)
        self.bottom_row.addWidget(self.save_button)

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
        Dialog.setWindowTitle(_translate("Dialog", "Definieer breed kijkprofiel", None))
        self.cancel_button.setText(_translate("Dialog", "Sluiten", None))
        self.save_button.setText(_translate("Dialog", "Opslaan", None))
        self.clear_button.setText(_translate("Dialog", "Maak leeg", None))

    def save_to_db(self, width, depth, talud, reason):
        """Schrijf het kijkprofiel van het hydrovak van dit venster naar de leggerdatabase.

        Werkt ook de gegevens van het hydrovak in het boommodel bij, zodat de rij opnieuw wordt getekend.
        Heeft het hydrovak geen ``id``, dan gebeurt er niets.

        Parameters
        ----------
        width : float or None
            Waterbreedte van het kijkprofiel in meters.
        depth : float or None
            Diepte van het kijkprofiel in meters.
        talud : float or None
            Talud van het kijkprofiel (breedte per hoogte).
        reason : str or None
            Reden voor het kijkprofiel.

        Returns
        -------
        bool
            False als de database vergrendeld bleef en er niets is opgeslagen; anders True.

        Notes
        -----
        De kaart leest dezelfde database: het tekenen van de kaart wordt gestopt voor het schrijven en de
        kaart wordt daarna ververst. Is de database toch vergrendeld, dan wordt het schrijven één keer
        herhaald; lukt het dan nog niet, dan volgt een melding en blijven database en boom ongewijzigd.

        Om het hertekenen in gang te zetten wordt ``kijkp_breedte`` via het model eerst op het huidige tijdstip
        gezet; direct daarna krijgen de gegevens van het hydrovak de echte waarden. Is de boom sinds het openen
        van het venster opnieuw opgebouwd (ander gebied of ander filter), dan wordt alleen de database
        bijgewerkt; de nieuwe boom toont de waarden pas nadat hij opnieuw is opgebouwd. De databaseverbinding wordt
        niet uitdrukkelijk gesloten; ze verdwijnt met de lokale variabele aan het eind van de methode.
        """
        # one hydrovak, as requested on 7-6-2022
        idv = self.hydrovak_item.hydrovak.get("id")

        if idv:
            session = load_spatialite(self.netwerktool.path_legger_db)

            def write():
                """Schrijf het kijkprofiel naar de database en commit."""
                session.execute(
                    """
                    UPDATE
                        hydroobject
                    SET
                     kijkp_breedte = ?,
                     kijkp_diepte = ?,
                     kijkp_talud = ?,
                     kijkp_reden = ?
                     WHERE
                      id = ?
                """,
                    [width, depth, talud, reason, idv],
                )
                session.commit()

            # save to database
            try:
                with rendering_paused(self.iface):
                    try:
                        write()
                    except Exception as e:
                        if not is_locked_error(e):
                            raise
                        log.warning("database is locked bij opslaan kijkprofiel, tweede poging")
                        session.rollback()
                        write()
            except Exception as e:
                if not is_locked_error(e):
                    raise
                log.warning("kijkprofiel niet opgeslagen: %s", e)
                session.rollback()
                messagebar_message(
                    "Fout",
                    "Het kijkprofiel is niet opgeslagen: de leggerdatabase is in gebruik. Probeer het opnieuw.",
                    level=2,
                    duration=15,
                )
                return False
            # update table
            # set new value to trigger repaint
            item = self.hydrovak_item
            if item.parent_item is None or item in item.parent_item.childs:
                self.netwerktool.legger_model.setDataItemKey(
                    item, "kijkp_breedte", datetime.datetime.now().isoformat()
                )
            # anders is de boom sinds het openen opnieuw opgebouwd en valt er niets te hertekenen

            self.hydrovak_item.hydrovak.update(
                {
                    "kijkp_breedte": width,
                    "kijkp_diepte": depth,
                    "kijkp_talud": talud,
                    "kijkp_reden": reason,
                }
            )
        return True

    def save(self):
        """Sla de ingevulde waarden op bij het hydrovak en sluit het venster.

        Lukt het opslaan niet, dan blijft het venster open.
        """
        if self.save_to_db(
            self.input_width.value(),
            self.input_depth.value(),
            self.input_talud.value(),
            self.input_reason.currentText(),
        ):
            self.close()

    def close(self):
        """Bewaar de ingevulde waarden in het netwerkvenster als beginwaarden voor de volgende keer en sluit.

        Notes
        -----
        Overschrijft ``QWidget.close``, maar geeft de returnwaarde daarvan niet door.
        """
        self.netwerktool.init_width = self.input_width.value()
        self.netwerktool.init_depth = self.input_depth.value()
        self.netwerktool.init_talud = self.input_talud.value()
        self.netwerktool.init_reason = self.input_reason.currentText()
        super().close()

    def clear(self):
        """Maak het kijkprofiel van het hydrovak leeg in de database en sluit het venster.

        Lukt het opslaan niet, dan blijft het venster open.

        Notes
        -----
        Sluit via ``QWidget.close`` en niet via de eigen ``close``.
        """
        if self.save_to_db(None, None, None, None):
            super().close()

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
        Roept binnen de afhandeling zelf nogmaals ``self.close()`` aan, waardoor de ingevulde waarden ook bij
        sluiten met het kruisje worden bewaard.
        """
        self.closingDialog.emit()
        self.close()
        event.accept()
