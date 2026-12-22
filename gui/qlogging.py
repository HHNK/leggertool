"""Instellen van de logging van Python en van QGIS.

In de code van de plugin wordt gewoon ``logger.info()`` en dergelijke gebruikt. Dat komt in
een logbestand dat te bekijken is bij het zoeken naar fouten en dat gebruikers kunnen
opsturen.

De meldingen komen ook in de ``QgsMessageLog`` van QGIS onderaan het scherm (als die
aanstaat); alleen de meldingen van deze plugin.

TODO uit de oorspronkelijke code: de logniveaus vragen waarschijnlijk nog afstelling;
misschien moet de uitgebreidheid instelbaar worden.
"""

import logging
import os

from qgis.core import Qgis, QgsApplication, QgsMessageLog

#: Name of the logfile.
LOGFILE_NAME = "legger-qgis-log.txt"
PYTHON_FORMAT = "%(name)s %(levelname)s %(message)s"
#: Formaat van het logbestand: als ``PYTHON_FORMAT``, met het tijdstip (tot op de milliseconde) ervoor.
LOGFILE_FORMAT = "%(asctime)s " + PYTHON_FORMAT
QGIS_FORMAT = "%(name)s\n%(message)s"  # Note: split over two lines.
#: Attribuut waaraan ``setup_logging`` de handlers herkent die het zelf heeft toegevoegd. Een
#: attribuut en geen lijst in de module, omdat de module bij het herladen opnieuw wordt geladen.
HANDLER_MARKER = "_legger_handler"


logger = logging.getLogger(__name__)


class QgisLogHandler(logging.Handler):
    """Loghandler die logmeldingen van Python in de ``QgsMessageLog`` van QGIS zet."""

    def emit(self, record):
        """Toon een logmelding in het meldingenpaneel van QGIS.

        Het logniveau van Python wordt omgezet naar dat van QGIS: ``ERROR`` en hoger wordt
        ``Qgis.Critical``, ``WARNING`` wordt ``Qgis.Warning`` en de rest ``Qgis.Info``.

        Er komen hier geen pop-ups of meldingen in de meldingenbalk: dat soort keuzes hoort bij de
        code van de schermen, omdat niet elke foutmelding aan de gebruiker getoond hoeft te worden.

        Parameters
        ----------
        record : logging.LogRecord
            De logmelding.
        """
        msg = self.format(record)

        if record.levelno >= logging.ERROR:
            level = Qgis.Critical
        elif record.levelno >= logging.WARNING:
            level = Qgis.Warning
        else:
            level = Qgis.Info

        QgsMessageLog.logMessage(msg, level=level)


def logfile_path():
    """Geef de plek van het logbestand.

    Het logbestand (``LOGFILE_NAME``) staat in de map van het QGIS-profiel.

    Returns
    -------
    str
        Volledig pad naar het logbestand.
    """
    return os.path.join(QgsApplication.qgisSettingsDirPath(), LOGFILE_NAME)


def setup_logging():
    """Stel de logging van Python en van QGIS in.

    Wordt aangeroepen vanuit ``legger.classFactory``, die QGIS aanroept bij het laden van de
    plugin. De handlers van een eerdere aanroep (herkenbaar aan het attribuut
    ``HANDLER_MARKER``) worden eerst weggehaald en gesloten, zodat logregels na het herladen van
    de plugin niet dubbel verschijnen.

    Alle logging van Python gaat naar de console en naar een logbestand; bij elke start begint
    het bestand opnieuw. In het logbestand staat het tijdstip voor elke regel. In het meldingenpaneel van QGIS komen alleen de meldingen van deze
    plugin (vanaf niveau ``INFO``), zodat meldingen van andere plugins niet dubbel verschijnen.
    """
    root_logger = logging.getLogger("")
    our_plugin_logger = logging.getLogger("legger")
    verbose_pyqt_logger = logging.getLogger("PyQt5.uic")

    for existing_logger in (root_logger, our_plugin_logger):
        for handler in list(existing_logger.handlers):
            if getattr(handler, HANDLER_MARKER, False):
                existing_logger.removeHandler(handler)
                handler.close()

    # Python's default log level is WARN, but we also want to see DEBUG
    # messages.
    root_logger.setLevel(logging.DEBUG)
    # But we don't want all the "PyQt5.uic.properties DEBUG setting property text"
    # messages.
    verbose_pyqt_logger.setLevel(logging.INFO)

    python_formatter = logging.Formatter(PYTHON_FORMAT)
    qgis_formatter = logging.Formatter(QGIS_FORMAT)

    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(logging.DEBUG)
    stream_handler.setFormatter(python_formatter)
    root_logger.addHandler(stream_handler)

    qgis_log_handler = QgisLogHandler()
    qgis_log_handler.setLevel(logging.INFO)
    qgis_log_handler.setFormatter(qgis_formatter)
    our_plugin_logger.addHandler(qgis_log_handler)

    file_handler = logging.FileHandler(logfile_path(), mode="w", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(LOGFILE_FORMAT))
    root_logger.addHandler(file_handler)

    for handler in (stream_handler, qgis_log_handler, file_handler):
        setattr(handler, HANDLER_MARKER, True)

    logger.info("Started logfile: %s", logfile_path())
