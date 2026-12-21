"""Knop in de werkbalk die het scherm opent waarin de legger per hydrovak wordt gekozen."""

import logging

from qgis.PyQt.QtCore import Qt

from legger.core.validate_database import TITLE_NO_TARGET_LEVEL, run_validation
from legger.gui.user_message import messagebar_message
from legger.gui.views.legger_network_widget import LeggerWidget

log = logging.getLogger(__name__)


class LeggerNetworkTool:
    """Onderdeel van de plugin dat het leggerscherm (``LeggerWidget``) als dockvenster opent.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS, waarmee de plugin de applicatie kan aansturen.
    root_tool : object
        Hoofdobject van de plugin; levert het pad naar de leggerdatabase (``polder_datasource``)
        en het onderdeel ``read_database``.

    Attributes
    ----------
    icon_path : str
        Pad van het pictogram voor de werkbalk.
    menu_text : str
        Tekst bij de knop.
    dock_widget : LeggerWidget or None
        Het geopende dockvenster.
    """

    def __init__(self, iface, root_tool):
        self.iface = iface
        self.root_tool = root_tool

        self.icon_path = ":/plugins/legger/media/icon_legger.png"
        self.menu_text = "legger berekenen"

        self.dock_widget = None
        self._dock_db_path = None

        # een open leggerscherm hoort bij één leggerdatabase
        self.root_tool.polderDatasourceChanged.connect(self.on_datasource_changed)

    def on_datasource_changed(self, polder_datasource):
        """Sluit het leggerscherm als er een andere leggerdatabase is gekozen.

        Het scherm heeft het netwerk en de kaartlagen van de database waarmee het is geopend; het kan
        niet verder werken op een andere. Wordt dezelfde database opnieuw gekozen, dan blijft het open.

        Parameters
        ----------
        polder_datasource : str or None
            Pad van de leggerdatabase.
        """
        if self.dock_widget is not None and polder_datasource != self._dock_db_path:
            self.dock_widget.close()
            messagebar_message(
                "Leggerdatabase gewijzigd",
                "Het leggerscherm is gesloten omdat een andere leggerdatabase is gekozen.",
                level=0,
                duration=10,
            )

    def on_unload(self):
        """Koppel het signaal van de leggerdatabase los en sluit het dockvenster als de plugin wordt uitgeladen."""
        self.root_tool.polderDatasourceChanged.disconnect(self.on_datasource_changed)
        if self.dock_widget is not None:
            self.dock_widget.close()

    def on_close_widget(self):
        """Ruim op als het dockvenster wordt gesloten: koppel het signaal los en laat het venster los."""
        self.dock_widget.closingWidget.disconnect(self.on_close_widget)

        self.dock_widget = None

    def run(self):
        """Open het leggerscherm als dockvenster onderaan.

        Is er geen leggerdatabase opgegeven, dan volgt een melding en opent het scherm om een database
        te kiezen. Voordat het scherm de eerste keer opent draait de validatie van de database, die
        ontbrekende peilen aanvult; voor hydrovakken waarvan het streefpeil niet af te leiden is
        volgt een melding ter informatie. Een fout in de validatie wordt gelogd en houdt het openen
        niet tegen.
        """
        db_path = self.root_tool.polder_datasource

        if not db_path:
            messagebar_message("input", "Er is geen leggerdatabase opgegeven", level=2)
            self.root_tool.read_database.run()

            return

        if self.dock_widget is None:
            # vul ontbrekende peilen aan voordat de tool opent. Alleen als een streefpeil
            # niet af te leiden is volgt een melding; die is ter informatie, de invuller
            # kan er zelf niets aan doen.
            try:
                findings = run_validation(db_path)
            except Exception as e:
                log.exception(e)
            else:
                for finding in findings:
                    if finding["title"] == TITLE_NO_TARGET_LEVEL:
                        codes = finding["codes"]
                        messagebar_message(
                            "Let op",
                            "{0} hydrovak(ken) zonder streefpeil: {1}{2}. De profielen worden "
                            "daar getekend ten opzichte van de waterlijn.".format(
                                len(codes), ", ".join(codes[:5]), " ..." if len(codes) > 5 else ""
                            ),
                            level=0,
                        )

            self.dock_widget = LeggerWidget(iface=self.iface, parent=None, path_legger_db=db_path)
            self._dock_db_path = db_path
            # connect cleanup on closing of dockwidget
            self.dock_widget.closingWidget.connect(self.on_close_widget)

            # show the dockwidget
            self.iface.addDockWidget(Qt.BottomDockWidgetArea, self.dock_widget)

        self.dock_widget.show()
