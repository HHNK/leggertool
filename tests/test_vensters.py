"""Tests dat de losse vensters van de leggertool vóór het hoofdvenster van QGIS blijven."""

import pytest
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, Qt
from qgis.PyQt.QtWidgets import QApplication, QMainWindow, QWidget

from legger.gui import window_utils
from legger.gui.views.calculating_profiles import ProfileCalculationWidget
from legger.gui.views.input_widget import NewWindow
from legger.gui.views.polder_selection import PolderSelectionWidget
from legger.gui.window_utils import keep_above_qgis, release_window


class _Interface:
    """Nagebootste QGIS-interface met alleen een hoofdvenster."""

    def __init__(self, main_window):
        self._main_window = main_window

    def mainWindow(self):
        """Geef het hoofdvenster."""
        return self._main_window


class _RootTool:
    """Hoofdobject van de plugin met alleen het pad van de leggerdatabase."""

    polder_datasource = None


@pytest.fixture
def hoofdvenster_qgis(qgis_app, monkeypatch):
    """Een hoofdvenster dat voor de duur van de test als hoofdvenster van QGIS geldt."""
    main_window = QMainWindow()
    monkeypatch.setattr(window_utils, "iface", _Interface(main_window))
    yield main_window
    main_window.close()
    QApplication.processEvents()


def is_venster_boven(widget, main_window):
    """Geef of de widget een eigen venster is dat aan het hoofdvenster hangt.

    Parameters
    ----------
    widget : QWidget
        Het venster.
    main_window : QMainWindow
        Het hoofdvenster.

    Returns
    -------
    bool
        True als de widget een eigen venster van het type dialoog is met het hoofdvenster als
        ouder, en niet boven andere programma's blijft staan.
    """
    return (
        widget.parent() is main_window
        and widget.isWindow()
        and widget.windowType() == Qt.Dialog
        and not widget.windowFlags() & Qt.WindowStaysOnTopHint
    )


def test_venster_hangt_aan_hoofdvenster(hoofdvenster_qgis):
    widget = QWidget()

    keep_above_qgis(widget)

    assert is_venster_boven(widget, hoofdvenster_qgis)
    # de knoppen voor verkleinen, vergroten en sluiten blijven
    assert widget.windowFlags() & Qt.WindowMinMaxButtonsHint
    assert widget.windowFlags() & Qt.WindowCloseButtonHint


def test_zonder_hoofdvenster_gebeurt_er_niets(qgis_app, monkeypatch):
    monkeypatch.setattr(window_utils, "iface", _Interface(None))
    widget = QWidget()

    keep_above_qgis(widget)

    assert widget.parent() is None


def test_vensters_van_de_leggertool_blijven_boven_qgis(hoofdvenster_qgis, iface, ketendatabase):
    databasekeuze = PolderSelectionWidget(None, iface, parent_class=None, root_tool=_RootTool())
    rekenvenster = ProfileCalculationWidget(None, iface, ketendatabase, ts_datasource=None, parent_class=None)
    invoervenster = NewWindow(-1, ketendatabase)

    for venster in (databasekeuze, rekenvenster, invoervenster):
        assert is_venster_boven(venster, hoofdvenster_qgis), type(venster).__name__
        venster.close()


def test_kijkprofiel_blijft_boven_qgis(hoofdvenster_qgis, hoofdvenster):
    hoofdvenster.select_hydrovak(169326)
    hoofdvenster.open_kijkprofiel_dialog()
    popup = hoofdvenster._kijkprofiel_popup

    assert is_venster_boven(popup, hoofdvenster_qgis)
    popup.close()


def verwerk_opruimen():
    """Laat Qt de vensters opruimen die met ``deleteLater`` zijn aangemeld."""
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()


def test_gesloten_venster_wordt_opgeruimd(hoofdvenster_qgis):
    widget = QWidget()
    keep_above_qgis(widget)
    widget.close()

    release_window(widget)
    verwerk_opruimen()

    assert sip.isdeleted(widget)
    assert hoofdvenster_qgis.findChildren(QWidget) == []


def test_venster_zonder_ouder_blijft_bestaan(qgis_app):
    widget = QWidget()

    release_window(widget)
    release_window(None)
    verwerk_opruimen()

    assert not sip.isdeleted(widget)


def test_tweede_kijkprofiel_vervangt_het_eerste(hoofdvenster_qgis, hoofdvenster):
    hoofdvenster.select_hydrovak(169326)
    hoofdvenster.open_kijkprofiel_dialog()
    eerste = hoofdvenster._kijkprofiel_popup

    hoofdvenster.open_kijkprofiel_dialog()
    tweede = hoofdvenster._kijkprofiel_popup
    verwerk_opruimen()

    assert sip.isdeleted(eerste)
    assert tweede.isVisible()
