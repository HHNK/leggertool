"""Gedeelde fixtures voor de tests op de kleine testset."""

import os
import shutil

import pytest

from legger.tests.testset_opbouw import bouw_testdatabase, voer_keten_uit
from legger.tests.utilities import get_qgis_app


@pytest.fixture(scope="session")
def qgis_app():
    """Start de QGIS-applicatie één keer voor de hele testrun."""
    # vensters worden getekend zonder scherm, zodat de tests ook zonder beeldscherm (CI) draaien
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    app = get_qgis_app()[0]
    assert app is not None, "de QGIS-applicatie kon niet worden gestart"
    return app


@pytest.fixture(scope="session")
def iface(qgis_app):
    """De nagebootste QGIS-interface van de testapplicatie."""
    return get_qgis_app()[2]


@pytest.fixture
def ketendatabase(tmp_path, keten):
    """Pad van een eigen kopie van de testdatabase ná de rekenketen, vrij te wijzigen."""
    return str(shutil.copy(keten[0], tmp_path / "keten.sqlite"))


@pytest.fixture
def hoofdvenster(ketendatabase, iface):
    """Het hoofdvenster van de leggertool op een eigen kopie van de database ná de rekenketen."""
    from qgis.PyQt.QtWidgets import QApplication

    from legger.views.legger_network_widget import LeggerWidget

    widget = LeggerWidget(parent=None, iface=iface, path_legger_db=ketendatabase)
    widget.resize(1724, 900)
    widget.show()
    QApplication.processEvents()
    yield widget
    widget.close()
    QApplication.processEvents()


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


@pytest.fixture(autouse=True)
def schone_instellingen():
    """Maak de bewaarde keuzes van de vensters leeg, zodat tests elkaar niet beïnvloeden.

    Alleen als de testapplicatie is gestart: die gebruikt eigen instellingen (zie
    ``tests/utilities.py``), dus de instellingen van de ontwikkelaar blijven ongemoeid.
    """
    from qgis.PyQt.QtCore import QSettings

    if QSettings.defaultFormat() == QSettings.IniFormat:
        for name in ("new_profile", "filepaths"):
            QSettings("leggertool", name).clear()
