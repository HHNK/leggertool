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


def heeft_functie(dll, name):
    """Ga na of een geladen DLL een functie met deze naam heeft.

    Parameters
    ----------
    dll : ctypes.WinDLL
        De geladen DLL.
    name : str
        Naam van de functie.

    Returns
    -------
    bool
        True als de functie bestaat.
    """
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetProcAddress.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
    kernel32.GetProcAddress.restype = ctypes.c_void_p
    return bool(kernel32.GetProcAddress(dll._handle, name.encode("ascii")))


def imports(path):
    """Lees uit een 64-bits DLL welke functies die uit andere DLL's nodig heeft.

    Parameters
    ----------
    path : pathlib.Path
        De DLL.

    Returns
    -------
    dict
        Per benodigde DLL de lijst met functienamen (functies op nummer tellen niet mee).
    """
    import struct

    data = path.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    sections_count = struct.unpack_from("<H", data, pe + 6)[0]
    optional_size = struct.unpack_from("<H", data, pe + 20)[0]
    optional = pe + 24
    import_rva = struct.unpack_from("<I", data, optional + 112 + 8)[0]
    sections = []
    for nr in range(sections_count):
        offset = optional + optional_size + 40 * nr
        virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from("<IIII", data, offset + 8)
        sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer))

    def position(rva):
        """Reken een adres in het geheugen (RVA) om naar de plaats in het bestand.

        Parameters
        ----------
        rva : int
            Relatief virtueel adres.

        Returns
        -------
        int
            Positie in ``data``.

        Raises
        ------
        ValueError
            Als het adres in geen enkele sectie ligt.
        """
        for virtual_address, size, raw_pointer in sections:
            if virtual_address <= rva < virtual_address + size:
                return rva - virtual_address + raw_pointer
        raise ValueError(rva)

    def text(rva):
        """Lees de tekst die op een adres begint en met een nulbyte eindigt.

        Parameters
        ----------
        rva : int
            Relatief virtueel adres van het begin van de tekst.

        Returns
        -------
        str
            De tekst, gelezen als ASCII.
        """
        start = position(rva)
        return data[start : data.index(b"\0", start)].decode("ascii", "replace")

    result = {}
    descriptor = position(import_rva)
    while True:
        lookup, _, _, name_rva, thunk = struct.unpack_from("<IIIII", data, descriptor)
        if not name_rva:
            break
        names = []
        entry = position(lookup or thunk)
        while True:
            value = struct.unpack_from("<Q", data, entry)[0]
            if not value:
                break
            if not value >> 63:
                names.append(text((value & 0x7FFFFFFF) + 2))
            entry += 8
        result[text(name_rva)] = names
        descriptor += 20
    return result


def geladen_modules():
    """Geef de DLL's die in dit proces zijn geladen (alleen Windows).

    Returns
    -------
    list of pathlib.Path
        Pad van elke geladen module.
    """
    from ctypes import wintypes

    psapi = ctypes.WinDLL("psapi")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    process = kernel32.GetCurrentProcess()
    modules = (wintypes.HMODULE * 4096)()
    needed = wintypes.DWORD()
    psapi.EnumProcessModules.argtypes = [
        wintypes.HANDLE,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    psapi.GetModuleFileNameExW.argtypes = [wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    psapi.EnumProcessModules(process, modules, ctypes.sizeof(modules), ctypes.byref(needed))
    paths = []
    for module in modules[: needed.value // ctypes.sizeof(wintypes.HMODULE)]:
        name = ctypes.create_unicode_buffer(1024)
        psapi.GetModuleFileNameExW(process, module, name, 1024)
        paths.append(Path(name.value))
    return paths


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
        eigen = {path.name.lower() for path in bin_dir.glob("*.dll")} | {
            path.name.lower() for path in prefix.glob("*.dll")
        }

        # een DLL die al van buiten de omgeving is geladen, wint van de gelijknamige DLL in de omgeving
        for path in geladen_modules():
            if path.name.lower() in eigen and prefix not in path.parents:
                print(f"al geladen van buiten de omgeving: {path}")

        # gelijknamige DLL's buiten de omgeving kunnen een andere versie zijn
        system32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
        print(
            f"ook in {system32}: {sorted(path.name for path in system32.glob('*.dll') if path.name.lower() in eigen)}"
        )

        # zoek de functies die qgis_core.dll nodig heeft maar die in de gevonden DLL ontbreken
        for dll, functies in imports(bin_dir / "qgis_core.dll").items():
            kandidaten = [folder / dll for folder in (bin_dir, prefix) if (folder / dll).exists()]
            try:
                geladen = ctypes.WinDLL(str(kandidaten[0]) if kandidaten else dll)
            except OSError as error:
                print(f"laadt niet: {dll} (fout {error.winerror}), nodig voor qgis_core.dll")
                continue
            ontbreekt = [functie for functie in functies if not heeft_functie(geladen, functie)]
            if ontbreekt:
                print(
                    f"in {dll} ontbreken {len(ontbreekt)} van {len(functies)} functies, bijvoorbeeld {ontbreekt[:5]}"
                )
        print("importtabel van qgis_core.dll gecontroleerd")

        for name in ("qgis_core.dll", "qgis_analysis.dll", "qgis_gui.dll"):
            probeer(f"laad {name}", lambda name=name: ctypes.WinDLL(str(bin_dir / name)))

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
