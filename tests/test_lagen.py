"""Bewaakt de indeling in lagen: ``core`` rekent zonder Qt en zonder QGIS, ``db`` zonder ``gui``.

De controle leest de import-regels uit de broncode, ook die binnen functies, en volgt de
imports binnen het eigen pakket. Er wordt niets geïmporteerd, dus de test hangt niet af van
wat er toevallig al geladen is.
"""

import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
VERBODEN = ("qgis", "PyQt5", "PyQt6", "pyqtgraph", "legger.gui")

# Uitzonderingen op de lagen. De lijst is leeg sinds de melding uit het herverdelen van debieten
# door het scherm wordt getoond (docs/plannen/bevindingen.md, punt 30). Hier komt niets bij.
UITZONDERINGEN = {}

MAX_REGELS_GUI = 1000


def imports(path):
    """Geef de modules die een bestand importeert.

    Parameters
    ----------
    path : pathlib.Path
        Het python-bestand.

    Returns
    -------
    set of str
        Volledige modulenamen, ook van imports binnen functies. Relatieve imports zijn
        omgezet naar ``legger.…``.
    """
    package = ["legger", *path.relative_to(ROOT).parent.parts]
    found = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            found.add(module)
            # `from legger.core import network` importeert ook de module legger.core.network
            found.update(
                f"{module}.{alias.name}" for alias in node.names if bestand_van(f"{module}.{alias.name}") is not None
            )
    return found


def bestand_van(module):
    """Geef het bestand van een module binnen het eigen pakket.

    Parameters
    ----------
    module : str
        Modulenaam, bijvoorbeeld ``legger.core.network``.

    Returns
    -------
    pathlib.Path or None
        Het bestand, of None als de naam geen module van het pakket is.
    """
    if not module.startswith("legger."):
        return None
    path = ROOT.joinpath(*module.split(".")[1:])
    if path.with_suffix(".py").is_file():
        return path.with_suffix(".py")
    if (path / "__init__.py").is_file():
        return path / "__init__.py"
    return None


def is_verboden(module):
    """Ga na of een modulenaam bij Qt, QGIS of de schermen hoort.

    Parameters
    ----------
    module : str
        Modulenaam.

    Returns
    -------
    bool
        True als ``core`` deze module niet mag importeren.
    """
    return any(module == name or module.startswith(name + ".") for name in VERBODEN)


def verboden_imports(path):
    """Geef de verboden imports van een bestand, ook via andere modules van het pakket.

    Parameters
    ----------
    path : pathlib.Path
        Het python-bestand waar de controle begint.

    Returns
    -------
    set of tuple
        Paren van (bestand, module) met het bestand waarin de verboden import staat.
    """
    gevonden, gezien, wachtrij = set(), set(), [path]
    while wachtrij:
        huidig = wachtrij.pop()
        if huidig in gezien:
            continue
        gezien.add(huidig)
        naam = huidig.relative_to(ROOT).as_posix()
        for module in imports(huidig):
            if is_verboden(module):
                gevonden.add((naam, module))
                continue
            volgende = bestand_van(module)
            if volgende is not None:
                wachtrij.append(volgende)
    return gevonden


CORE = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "core").glob("*.py"))
DB = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "db").glob("*.py"))
GUI = sorted(path.relative_to(ROOT).as_posix() for path in (ROOT / "gui").rglob("*.py"))


def test_core_bevat_modules():
    assert "core/network.py" in CORE
    assert "core/theoretical_profiles.py" in CORE


@pytest.mark.parametrize("bestand", CORE)
def test_core_importeert_geen_qt_of_qgis(bestand):
    gevonden = verboden_imports(ROOT / bestand)
    toegestaan = {(naam, module) for naam, modules in UITZONDERINGEN.items() for module in modules}
    # een module die een uitzondering importeert, krijgt die uitzondering mee
    assert gevonden - toegestaan == set()


@pytest.mark.parametrize("bestand", DB)
def test_db_importeert_geen_gui(bestand):
    # db mag QGIS gebruiken (de export schrijft met QGIS), maar geen schermen of meldingen
    gevonden = {module for _, module in verboden_imports(ROOT / bestand)}
    assert {module for module in gevonden if module.startswith("legger.gui")} == set()


def test_uitzonderingen_bestaan_nog():
    for naam, modules in UITZONDERINGEN.items():
        assert modules <= imports(ROOT / naam), f"{naam}: uitzondering is opgelost, haal hem uit de lijst"


@pytest.mark.parametrize("bestand", GUI)
def test_gui_bestand_niet_te_groot(bestand):
    regels = len((ROOT / bestand).read_text(encoding="utf-8").splitlines())
    assert regels <= MAX_REGELS_GUI, f"{bestand} heeft {regels} regels"
