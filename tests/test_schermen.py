"""Legt de inhoud van de vensters vast op de kleine testset.

Elk venster wordt zonder scherm getoond en als tekst vergeleken met de referentie in
``tests/testset/referentie/schermen/``; zie ``tests/schermen.py``.
"""

from types import SimpleNamespace

from qgis.PyQt.QtWidgets import QApplication

from legger.core.validate_database import run_validation
from legger.gui.views.calculating_profiles import ProfileCalculationWidget
from legger.gui.views.kijk_legger_popup import KijkProfielPopup
from legger.gui.views.polder_selection import PolderSelectionWidget
from legger.gui.views.validation_dialog import ValidationDialog
from legger.tests.schermen import toon, vergelijk_scherm

# hydrovak met berekende varianten en een gekozen profiel, in het peilvak van -1,20
HYDROVAK = 169326
# hydrovak met een met de hand aangemaakt profiel
HYDROVAK_HANDMATIG = 339573


def test_databasekeuze(ketendatabase, iface):
    root_tool = SimpleNamespace(polder_datasource=ketendatabase)
    widget = PolderSelectionWidget(None, iface, parent_class=None, root_tool=root_tool)
    toon(widget)

    vergelijk_scherm(widget, "databasekeuze", {ketendatabase: "<database>"})
    widget.close()


def test_rekenvenster(ketendatabase, iface):
    widget = ProfileCalculationWidget(None, iface, ketendatabase, ts_datasource=None, parent_class=None)
    toon(widget)

    vergelijk_scherm(widget, "rekenvenster", {ketendatabase: "<database>"})
    widget.close()


def test_datacontrole(ketendatabase):
    widget = ValidationDialog(run_validation(ketendatabase))
    toon(widget)

    vergelijk_scherm(widget, "datacontrole")
    widget.close()


def test_hoofdvenster_start(hoofdvenster):
    vergelijk_scherm(hoofdvenster, "hoofdvenster_start")


def test_hoofdvenster_hydrovak_gekozen(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.tree_table_tab.setCurrentIndex(1)

    vergelijk_scherm(hoofdvenster, "hoofdvenster_hydrovak_gekozen")


def test_hoofdvenster_tweede_peilvak(hoofdvenster):
    area = hoofdvenster.area_model.rootItem.child(0).child(0)
    hoofdvenster.area_model.setDataItemKey(area, "selected", True)

    vergelijk_scherm(hoofdvenster, "hoofdvenster_tweede_peilvak")


def test_profiel_toevoegen(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.show_manual_input_window()
    QApplication.processEvents()

    vergelijk_scherm(hoofdvenster._new_window, "profiel_toevoegen")


def test_profiel_bewerken(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK_HANDMATIG)
    hoofdvenster.show_edit_manual_input_window()
    QApplication.processEvents()

    vergelijk_scherm(hoofdvenster._new_window, "profiel_bewerken")


def test_kijkprofiel(hoofdvenster, iface):
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.open_kijkprofiel_dialog()
    QApplication.processEvents()

    assert isinstance(hoofdvenster._kijkprofiel_popup, KijkProfielPopup)
    vergelijk_scherm(hoofdvenster._kijkprofiel_popup, "kijkprofiel")
