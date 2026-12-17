"""Gedeelde fixtures voor de tests op de kleine testset."""

import shutil

import pytest

from legger.tests.testset_opbouw import bouw_testdatabase, voer_keten_uit
from legger.tests.utilities import get_qgis_app


@pytest.fixture(scope="session")
def qgis_app():
    """Start de QGIS-applicatie één keer voor de hele testrun."""
    app = get_qgis_app()[0]
    assert app is not None, "de QGIS-applicatie kon niet worden gestart"
    return app


@pytest.fixture(scope="session")
def lege_testdatabase(tmp_path_factory):
    """Pad van de opgebouwde testdatabase vóór de rekenketen; alleen lezen, kopieer om te wijzigen."""
    return bouw_testdatabase(tmp_path_factory.mktemp("testset") / "testset.sqlite")


@pytest.fixture(scope="session")
def keten(tmp_path_factory, lege_testdatabase, qgis_app):
    """Voer de rekenketen één keer uit op een kopie van de testdatabase.

    Returns
    -------
    tuple of (str, dict)
        Pad van de database na de keten (alleen lezen) en de uitkomsten per referentiebestand.
    """
    path = str(shutil.copy(lege_testdatabase, tmp_path_factory.mktemp("keten") / "testset.sqlite"))
    return path, voer_keten_uit(path)


@pytest.fixture
def testdatabase(tmp_path, lege_testdatabase):
    """Pad van een eigen kopie van de testdatabase vóór de rekenketen, vrij te wijzigen."""
    return str(shutil.copy(lege_testdatabase, tmp_path / "testset.sqlite"))
