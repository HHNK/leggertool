import ast
import importlib.util
import unittest
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parent.parent / "tools" / "dev" / "vul_external.py"
spec = importlib.util.spec_from_file_location("vul_external", SCRIPT)
vul_external = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vul_external)


class TestVulExternal(unittest.TestCase):
    def test_plugin_packages_come_from_manifest(self):
        names = vul_external.plugin_package_names()
        self.assertEqual(names, {"sqlalchemy", "geoalchemy2", "typing-extensions", "pyqtgraph"})

    def test_requirements_use_locked_versions(self):
        listing = [
            {"name": "SQLAlchemy", "version": "2.0.59", "kind": "pypi"},
            {"name": "typing_extensions", "version": "4.15.0", "kind": "conda"},
            {"name": "numpy", "version": "2.3.0", "kind": "conda"},
        ]
        requirements = vul_external.requirements_from_listing(listing, {"sqlalchemy", "typing-extensions"})
        self.assertEqual(requirements, ["sqlalchemy==2.0.59", "typing-extensions==4.15.0"])

    def test_missing_package_raises(self):
        with self.assertRaises(ValueError):
            vul_external.requirements_from_listing([], {"sqlalchemy"})


ROOT = SCRIPT.parent.parent.parent
EXTERNAL = ROOT / "external"


def modules_die_de_plugin_probeert():
    """Geef de modules die ``__init__.py`` van de plugin probeert te importeren.

    Returns
    -------
    set of str
        De namen uit de regels ``try: import <naam>`` in de hoofdmap; lukt zo'n import niet, dan
        zet de plugin ``external/`` op het zoekpad.
    """
    tree = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    return {
        alias.name
        for node in tree.body
        if isinstance(node, ast.Try)
        for statement in node.body
        if isinstance(statement, ast.Import)
        for alias in statement.names
    }


def modules_in_external():
    """Geef de modules die volgens ``pixi.toml`` in ``external/`` horen.

    Returns
    -------
    set of str
        De pakketnamen uit ``[feature.plugin.pypi-dependencies]`` als modulenaam (``_`` in plaats
        van ``-``).
    """
    return {name.replace("-", "_") for name in vul_external.plugin_package_names()}


def aanwezig(directory, module):
    """Zeg of een module als map of als los bestand in een map staat.

    Parameters
    ----------
    directory : pathlib.Path
        De map, bijvoorbeeld ``external/``.
    module : str
        Naam van de module.

    Returns
    -------
    bool
    """
    return (directory / module / "__init__.py").is_file() or (directory / f"{module}.py").is_file()


def test_init_verwacht_alleen_pakketten_die_external_vult():
    """Elke module die ``__init__.py`` uit ``external/`` wil halen, staat in ``pixi.toml``."""
    verwacht = modules_die_de_plugin_probeert()

    assert verwacht == {"pyqtgraph", "sqlalchemy", "geoalchemy2"}
    assert verwacht <= modules_in_external()


def test_external_bevat_de_pakketten_van_de_plugin():
    """Een gevulde ``external/`` bevat alle pakketten; een deels gevulde map is een fout.

    ``external/`` staat buiten git. Staat er geen enkel pakket in (zoals in CI), dan wordt de
    test overgeslagen. Dat gebeurt ook als de map ``external/uit`` bestaat: daarin zet de
    ontwikkelaar pakketten die hij bewust uit ``external/`` heeft gehaald.
    """
    if (EXTERNAL / "uit").is_dir():
        pytest.skip(
            "external/uit bestaat: op deze machine zijn pakketten bewust uit external/ gehaald, "
            "dus de inhoud van external/ wordt hier niet getoetst"
        )
    modules = sorted(modules_in_external() | modules_die_de_plugin_probeert())
    if not any(aanwezig(EXTERNAL, module) for module in modules):
        pytest.skip("external/ is leeg; vul de map met `pixi run external`")

    ontbreekt = [module for module in modules if not aanwezig(EXTERNAL, module)]
    assert not ontbreekt, (
        f"external/ is maar deels gevuld, er ontbreekt: {', '.join(ontbreekt)}. "
        "Vul de map opnieuw met `pixi run external`."
    )
