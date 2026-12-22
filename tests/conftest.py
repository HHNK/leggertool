"""Gedeelde fixtures voor de tests op de kleine testset."""

import logging
import shutil

import pytest

from legger.tests.testset_opbouw import bouw_testdatabase, voer_keten_uit
from legger.tests.utilities import get_qgis_app


def pytest_configure(config):
    """Meld de eigen markering aan, zodat pytest er geen waarschuwing over geeft."""
    config.addinivalue_line(
        "markers",
        "gelogde_fout_verwacht: de test lokt bewust een gelogde fout uit; de fixture hoofdvenster faalt daar dan niet op",
    )


@pytest.fixture(scope="session")
def qgis_app():
    """Start de QGIS-applicatie één keer voor de hele testrun."""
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


def ruim_kaartlagen_op():
    """Haal alle kaartlagen en laaggroepen uit het QGIS-project van de testapplicatie.

    De testapplicatie heeft één project en één kaart voor alle tests. Lagen van een eerdere
    test wijzen naar de database van die test en blijven anders op de kaart staan.

    Tekent de kaart nog, dan wordt dat eerst gestopt; ``stopRendering`` keert pas terug als het
    tekenen klaar is. Een stijl met een aggregaat (zoals ``maximum()`` in "laatst aangepast")
    gebruikt tijdens het tekenen de laag zelf; die laag weghalen terwijl de kaart in een eigen
    thread tekent, gaf af en toe een crash (segfault op de Mac, access violation op Windows).
    """
    from qgis.core import QgsProject
    from qgis.PyQt.QtWidgets import QApplication

    canvas = get_qgis_app()[1]
    if canvas.isDrawing():
        canvas.stopRendering()
    project = QgsProject.instance()
    project.removeAllMapLayers()
    project.layerTreeRoot().removeAllChildren()
    QApplication.processEvents()


class _LaatLosBijTweedePoging(logging.Handler):
    """Logboekhandler die een open cursor sluit zodra de plugin een tweede poging meldt."""

    def __init__(self, cursor):
        super().__init__(level=logging.WARNING)
        self.cursor = cursor
        self.gezien = []

    def emit(self, record):
        """Sluit de cursor bij een melding met "tweede poging" en onthoud die melding."""
        if "tweede poging" in record.getMessage():
            self.gezien.append(record.getMessage())
            self.cursor.close()


@pytest.fixture
def vergrendeld_tot_tweede_poging():
    """Houd een leggerdatabase vast met een andere lezer tot de plugin een tweede poging meldt.

    De lezer houdt een leesslot op ``varianten``; schrijven mislukt daardoor met ``database is
    locked``. Het slot gaat pas weg als de plugin "tweede poging" logt, dus de eerste poging
    mislukt altijd en de tweede kan slagen, hoe lang het opslaan ook duurt. Eerder liet een timer
    het slot na 0,45 s los; begon het opslaan later (op een drukke machine), dan lukte al de eerste
    poging en faalde de test terwijl de plugin goed werkte.

    Yields
    ------
    callable
        ``vergrendel(path)`` zet het slot op de database en geeft de lijst terug waarin de
        meldingen over een tweede poging komen.
    """
    import sqlite3

    lezers = []
    handlers = []
    logger = logging.getLogger("legger")

    def vergrendel(path):
        lezer = sqlite3.connect(path)
        cursor = lezer.execute("SELECT * FROM varianten")
        cursor.fetchone()
        handler = _LaatLosBijTweedePoging(cursor)
        logger.addHandler(handler)
        lezers.append(lezer)
        handlers.append(handler)
        return handler.gezien

    yield vergrendel
    for handler in handlers:
        logger.removeHandler(handler)
    for lezer in lezers:
        lezer.close()


@pytest.fixture
def zonder_tekenen(iface):
    """Laat de kaart niet tekenen tijdens de test en ruim de kaartlagen vooraf en achteraf op.

    Voor tests die zelf een hoofdvenster openen en sluiten. Zonder deze fixture tekent de kaart
    de lagen van het venster in een eigen thread; het opruimen van die lagen bij de volgende test
    viel daarmee samen en gaf op Windows een access violation.

    Parameters
    ----------
    iface : QgisInterface
        De nagebootste interface.

    Yields
    ------
    QgsMapCanvas
        De kaart van de testapplicatie.
    """
    ruim_kaartlagen_op()
    canvas = iface.mapCanvas()
    tekende = canvas.renderFlag()
    canvas.setRenderFlag(False)
    yield canvas
    ruim_kaartlagen_op()
    canvas.setRenderFlag(tekende)


@pytest.fixture
def hoofdvenster(ketendatabase, iface, caplog, request):
    """Het hoofdvenster van de leggertool op een eigen kopie van de database ná de rekenketen.

    Vooraf en achteraf worden de kaartlagen uit het project gehaald, zodat een test niet met de
    lagen van een eerdere test werkt. De kaart tekent tijdens de test niet: het tekenen leest
    dezelfde database, en een commit van het venster die daarmee samenviel wachtte vijf seconden
    en mislukte dan met "database is locked" (ongeveer 1 op de 10 keer; zonder tekenen 0 op de
    125). Dat was de wisselende fout in ``test_undo_redo_en_wissen``. Na afloop faalt de test als de plugin tijdens de test een
    fout heeft gelogd (niveau ERROR of hoger): het venster vangt fouten bij het opslaan af en
    logt ze alleen, waardoor ze anders pas later als een onverklaard verschil zichtbaar worden
    (bevindingen, punt 125). Een test die bewust een fout uitlokt, krijgt de markering
    ``gelogde_fout_verwacht``.
    """
    from qgis.PyQt.QtWidgets import QApplication

    from legger.gui.views.legger_network_widget import LeggerWidget

    ruim_kaartlagen_op()
    canvas = iface.mapCanvas()
    tekende = canvas.renderFlag()
    canvas.setRenderFlag(False)
    widget = LeggerWidget(parent=None, iface=iface, path_legger_db=ketendatabase)
    widget.resize(1724, 900)
    widget.show()
    QApplication.processEvents()
    yield widget
    widget.close()
    QApplication.processEvents()
    ruim_kaartlagen_op()
    canvas.setRenderFlag(tekende)

    if request.node.get_closest_marker("gelogde_fout_verwacht") is None:
        records = caplog.get_records("setup") + caplog.get_records("call") + caplog.get_records("teardown")
        fouten = [
            f"{record.name}: {record.getMessage()}"
            for record in records
            if record.levelno >= logging.ERROR and record.name.split(".")[0] == "legger"
        ]
        assert not fouten, "de plugin heeft tijdens de test fouten gelogd:\n" + "\n".join(fouten)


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
