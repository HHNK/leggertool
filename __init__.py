"""QGIS-plugin legger: zet het zoekpad naar ``external/`` en start de plugin."""

import importlib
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


def log_package_origins(packages=("pyqtgraph", "sqlalchemy", "geoalchemy2")):
    """Log per pakket dat de plugin meebrengt de versie en waar het vandaan komt.

    Een pakket in de Python van QGIS gaat vóór ``external/``. In het logbestand is zo te zien met
    welke versies de plugin draait. Alleen ter informatie (niveau info); er volgt geen waarschuwing.

    Parameters
    ----------
    packages : tuple of str, optional
        Namen van de pakketten.

    Returns
    -------
    list of tuple
        Per pakket de naam, de versie, de herkomst (``"external"``, ``"elders"`` of
        ``"niet gevonden"``) en het pad van het pakket (None als het niet is gevonden).
    """
    origins = []
    for name in packages:
        try:
            module = importlib.import_module(name)
        except ImportError:
            log.info("pakket %s: niet gevonden", name)
            origins.append((name, None, "niet gevonden", None))
            continue
        version = getattr(module, "__version__", "onbekend")
        path = getattr(module, "__file__", None)
        from_external = path is not None and EXTERNAL_DEPENDENCY_DIR.resolve() in Path(path).resolve().parents
        origin = "external" if from_external else "elders"
        log.info("pakket %s %s komt uit %s: %s", name, version, origin, path)
        origins.append((name, version, origin, path))
    return origins


# noinspection PyPep8Naming
def classFactory(iface):  # pylint: disable=invalid-name
    """Maak de plugin aan; QGIS roept deze functie aan bij het laden.

    Zet eerst de logging van de plugin op en logt daarna de versie en herkomst van de pakketten
    die de plugin meebrengt.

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
    log_package_origins()
    return Legger(iface)
