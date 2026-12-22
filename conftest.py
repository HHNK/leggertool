"""Instellingen voor pytest die gelden voor de hele plugin.

Twee dingen worden hier geregeld voordat de tests worden geladen:

- QGIS uit de pixi-omgeving staat niet vanzelf op het zoekpad van Python; de map met de
  Python-bindings van QGIS wordt toegevoegd.
- De code importeert zichzelf als ``legger.…``. In QGIS heet de pluginmap zo, maar een
  checkout in CI of een git-worktree heeft een andere mapnaam. Pytest importeert dit
  bestand als onderdeel van het pakket met de naam van de map; hier krijgt dat pakket
  ook de naam ``legger``.
"""

import importlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).parent

# plek van de Python-bindings van QGIS binnen een conda-omgeving, per platform
QGIS_PYTHON_DIRS = (
    Path("share") / "qgis" / "python",  # macOS en Linux
    Path("Library") / "python",  # Windows
)


def add_qgis_to_path(prefix=None):
    """Zet de Python-bindings van QGIS op het zoekpad als ze daar nog niet staan.

    Parameters
    ----------
    prefix : str or pathlib.Path, optional
        Hoofdmap van de Python-omgeving; standaard ``sys.prefix``.

    Returns
    -------
    pathlib.Path or None
        De toegevoegde map, of None als er niets is toegevoegd.
    """
    try:
        import qgis  # noqa: F401

        return None
    except ImportError:
        pass

    prefix = Path(prefix or sys.prefix)
    for relative in QGIS_PYTHON_DIRS:
        candidate = prefix / relative
        if (candidate / "qgis").is_dir():
            sys.path.append(str(candidate))
            return candidate
    return None


# vensters worden zonder scherm getekend, zodat de tests ook zonder beeldscherm (CI) draaien; moet
# gezet zijn voordat de eerste test de QGIS-applicatie start
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

add_qgis_to_path()

if ROOT.name != "legger" and "legger" not in sys.modules:
    sys.modules["legger"] = importlib.import_module(ROOT.name)
