"""QGIS-plugin legger: zet het zoekpad naar ``external/`` en start de plugin."""

import logging
import sys
from pathlib import Path

OUR_DIR = Path(__file__).parent

EXTERNAL_DEPENDENCY_DIR = OUR_DIR / "external"


log = logging.getLogger(__name__)
log.setLevel(logging.DEBUG)


def _update_path(directories):
    """Voeg mappen toe aan het zoekpad van Python (``sys.path``).

    Een map die bestaat en nog niet in het zoekpad staat, komt achteraan. Een map die niet bestaat
    wordt overgeslagen, met een waarschuwing in het log.

    Parameters
    ----------
    directories : iterable of str or pathlib.Path
        De mappen.
    """
    for dir_path in directories:
        dir_path = Path(dir_path)
        if dir_path.exists():
            if str(dir_path) not in sys.path:
                sys.path.append(str(dir_path))
                log.info(f"{dir_path} added to sys.path")
        else:
            log.warning(f"{dir_path} does not exist and is not added to sys.path")


try:
    import pyqtgraph
except ImportError:
    log.info("no installation of pyqtgraph found, use one in external folder")
    _update_path([EXTERNAL_DEPENDENCY_DIR])

try:
    import sqlalchemy
except ImportError:
    log.info("no installation of sqlalchemy found, use one in external folder")
    _update_path([EXTERNAL_DEPENDENCY_DIR])

try:
    import geoalchemy2
except ImportError:
    log.info("no installation of geoalchemy2 found, use one in external folder")
    _update_path([EXTERNAL_DEPENDENCY_DIR])


# noinspection PyPep8Naming
def classFactory(iface):  # pylint: disable=invalid-name
    """Maak de plugin aan; QGIS roept deze functie aan bij het laden.

    Zet eerst de logging van de plugin op.

    Parameters
    ----------
    iface : QgsInterface
        Interface van QGIS, waarmee de plugin de applicatie kan aansturen.

    Returns
    -------
    Legger
        Het hoofdobject van de plugin.
    """
    from legger.gui.qlogging import setup_logging

    from legger.qgistools_plugin import Legger

    setup_logging()
    return Legger(iface)
