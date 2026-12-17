"""Laat zien waarom ``import qgis.core`` in de pixi-omgeving mislukt.

Bedoeld voor Windows, waar een verkeerde of ontbrekende DLL alleen de melding "DLL load
failed" geeft. Het script laadt de bibliotheken van QGIS één voor één en meldt welke niet
laadt, en waar gelijknamige DLL's buiten de omgeving staan.

Gebruik::

    pixi run python tools/dev/diagnose_qgis_import.py
"""

import ctypes
import importlib
import os
import sys
from pathlib import Path


def probeer(label, functie):
    """Voer een stap uit en meld of die lukt.

    Parameters
    ----------
    label : str
        Omschrijving van de stap.
    functie : callable
        De stap.

    Returns
    -------
    bool
        True als de stap zonder fout verliep.
    """
    try:
        functie()
    except BaseException as error:
        print(f"FOUT  {label}: {type(error).__name__}: {error}")
        return False
    print(f"ok    {label}")
    return True


def main():
    """Druk de diagnose af."""
    prefix = Path(sys.prefix)
    print("python", sys.version)
    print("prefix", prefix)
    print("CONDA_DLL_SEARCH_MODIFICATION_ENABLE", os.environ.get("CONDA_DLL_SEARCH_MODIFICATION_ENABLE"))
    for nr, entry in enumerate(os.environ.get("PATH", "").split(os.pathsep)[:25]):
        print(f"PATH[{nr}] {entry}")

    for candidate in (prefix / "Library" / "python", prefix / "share" / "qgis" / "python"):
        if (candidate / "qgis").is_dir():
            sys.path.append(str(candidate))
            print("qgis-bindings", candidate)

    for module in (
        "PyQt5.sip",
        "PyQt5.QtCore",
        "PyQt5.QtGui",
        "PyQt5.QtWidgets",
        "PyQt5.QtXml",
        "PyQt5.QtNetwork",
        "PyQt5.QtSql",
        "PyQt5.QtPrintSupport",
        "PyQt5.Qsci",
        "osgeo.gdal",
        "sqlite3",
    ):
        probeer(f"import {module}", lambda module=module: importlib.import_module(module))

    if os.name == "nt":
        bin_dir = prefix / "Library" / "bin"
        for name in ("qgis_core.dll", "qgis_analysis.dll", "qgis_gui.dll"):
            probeer(f"laad {name}", lambda name=name: ctypes.WinDLL(str(bin_dir / name)))

        # gelijknamige DLL's buiten de omgeving kunnen een andere versie zijn
        eigen = {path.name.lower() for path in bin_dir.glob("*.dll")}
        for folder in (Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32",):
            dubbel = sorted(path.name for path in folder.glob("*.dll") if path.name.lower() in eigen)
            print(f"ook in {folder}: {dubbel}")

    probeer("import qgis._core", lambda: importlib.import_module("qgis._core"))
    probeer("import qgis.core", lambda: importlib.import_module("qgis.core"))

    if os.name == "nt":
        import PyQt5

        print("PyQt5", PyQt5.__file__)
        from PyQt5 import QtCore, sip

        print("Qt", QtCore.QT_VERSION_STR, "PyQt", QtCore.PYQT_VERSION_STR, "sip", sip.SIP_VERSION_STR)
        for path in sorted((prefix / "Library" / "python" / "qgis").glob("_core*")):
            print("bindings", path.name, path.stat().st_size)


if __name__ == "__main__":
    main()
