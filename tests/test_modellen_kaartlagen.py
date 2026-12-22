"""Tests op de Qt-modellen, de hulpfuncties voor waarden en de logging (bevindingen 112-115 en 118)."""

import logging

import pytest
from qgis.core import QgsFeature, QgsFields
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QBrush
from qgis.PyQt.QtWidgets import QTreeView

from legger import settings
from legger.gui import qlogging
from legger.gui.formats import make_type
from legger.gui.qt_models.area_tree import AreaTreeItem, AreaTreeModel, area_class
from legger.gui.qt_models.legger_tree import LeggerTreeItem, LeggerTreeModel
from legger.gui.qt_models.legger_tree_fields import hydrovak_class
from legger.gui.qt_models.profile import ProfileModel


def test_make_type_rondt_alleen_af_als_dat_gevraagd_is():
    """Bevinding 112: zonder ``round_digits`` blijft een kommagetal een kommagetal."""
    assert make_type("1.35", float) == 1.35
    assert make_type(-1.35, float, None) == -1.35
    assert make_type(1.357, float, round_digits=2) == 1.36
    assert make_type(1.357, float, round_digits=0) == 1.0
    assert make_type(2.5, float, factor=2) == 5.0


def test_make_type_geheel_getal_en_lege_waarde_blijven_gelijk():
    """De omzetting naar ``int`` en de standaardwaarde bij een lege waarde zijn ongewijzigd."""
    waarde = make_type("3", int)
    assert waarde == 3
    assert type(waarde) is int
    assert make_type(None, float) is None
    assert make_type("geen getal", float, default_value=-1) == -1


def test_insert_rows_met_lege_lijst_verstuurt_geen_signaal(qgis_app):
    """Bevinding 113: een lege lijst geeft geen ``rowsAboutToBeInserted`` met een ongeldig bereik."""
    model = ProfileModel()
    signalen = []
    model.rowsAboutToBeInserted.connect(lambda parent, first, last: signalen.append(("begin", first, last)))
    model.rowsInserted.connect(lambda parent, first, last: signalen.append(("eind", first, last)))

    model.insertRows([])

    assert signalen == []
    assert model.rowCount() == 0


def test_insert_rows_met_rijen_verstuurt_het_bereik(qgis_app):
    """Met rijen blijft het signaal het bereik van de nieuwe rijen noemen."""
    model = ProfileModel()
    signalen = []
    model.rowsInserted.connect(lambda parent, first, last: signalen.append((first, last)))

    model.insertRows([{"name": "a"}, {"name": "b"}])

    assert signalen == [(0, 1)]
    assert model.rowCount() == 2


def test_peilgebied_zonder_streefpeil_is_te_tonen_als_tekst():
    """Bevinding 114: ``repr`` van een peilgebied zonder streefpeil geeft geen ``TypeError``."""
    assert repr(area_class({"target_level": None})) == "area - None"
    assert repr(area_class({})) == "area - None"
    assert repr(area_class({"target_level": -1.35})) == "area - -1.35"


def test_peilgebiedenmodel_houdt_hover_en_selectie_bij(qgis_app):
    """Bevinding 114: ``selected`` bestaat vanaf het begin en ``hover`` gaat terug naar ``None``."""
    model = AreaTreeModel()
    weergave = QTreeView()
    weergave.setModel(model)
    model.setTreeWidget(weergave)

    assert model.selected is None
    assert model.hover is None

    item = AreaTreeItem(area_class({"target_level": -1.35}), model.rootItem)
    model.setNewTree([item])

    model.setDataItemKey(item, "hover", True)
    assert model.hover is item
    model.setDataItemKey(item, "hover", False)
    assert model.hover is None

    model.setDataItemKey(item, "selected", True)
    assert model.selected is item
    model.setDataItemKey(item, "selected", False)
    assert model.selected is None


@pytest.fixture
def logging_hersteld():
    """Zet de handlers en het niveau van de betrokken loggers na de test terug."""
    namen = ("", "legger", "PyQt5.uic")
    bewaard = {naam: (list(logging.getLogger(naam).handlers), logging.getLogger(naam).level) for naam in namen}
    yield
    for naam, (handlers, niveau) in bewaard.items():
        logger = logging.getLogger(naam)
        for handler in list(logger.handlers):
            if handler not in handlers:
                logger.removeHandler(handler)
                handler.close()
        logger.setLevel(niveau)


def test_setup_logging_twee_keer_geeft_geen_dubbele_handlers(qgis_app, logging_hersteld):
    """Bevinding 115: een tweede aanroep (herladen van de plugin) voegt geen handlers toe."""
    root = logging.getLogger("")
    plugin = logging.getLogger("legger")

    qlogging.setup_logging()
    na_een_keer = (len(root.handlers), len(plugin.handlers))
    qlogging.setup_logging()
    na_twee_keer = (len(root.handlers), len(plugin.handlers))

    assert na_twee_keer == na_een_keer
    assert sum(isinstance(h, qlogging.QgisLogHandler) for h in plugin.handlers) == 1
    # pytest hangt zelf ook handlers aan de root-logger; tel alleen die van de plugin
    eigen = [h for h in root.handlers if getattr(h, qlogging.HANDLER_MARKER, False)]
    assert sum(isinstance(h, logging.FileHandler) for h in eigen) == 1
    assert len(eigen) == 2


def test_pseudovak_krijgt_tekstkleur_via_foreground_role(qgis_app):
    """Bevinding 118: de tekstkleur van een pseudovak komt bij ``Qt.ForegroundRole`` terug.

    In Qt 5 hebben ``TextColorRole`` en ``ForegroundRole`` dezelfde waarde; het gedrag is dus
    gelijk. De laatste controle bewaakt dat de naam die in Qt 6 niet bestaat niet terugkomt.
    """
    model = LeggerTreeModel()
    pseudovak = LeggerTreeItem(hydrovak_class({"soort_vak": 4}, QgsFeature(QgsFields())), model.rootItem)
    gewoon = LeggerTreeItem(hydrovak_class({"soort_vak": 1}, QgsFeature(QgsFields())), model.rootItem)
    model.setNewTree([pseudovak, gewoon])

    kleur = model.data(model.createIndex(0, 0, pseudovak), Qt.ForegroundRole)
    assert isinstance(kleur, QBrush)
    assert kleur.color().getRgb()[:3] == tuple(settings.PSEUDOVAK_COLOR)[:3]
    assert model.data(model.createIndex(1, 0, gewoon), Qt.ForegroundRole) is None
    assert "TextColorRole" not in open(LeggerTreeModel.data.__code__.co_filename, encoding="utf-8").read()


def test_logbestand_heeft_tijdstip_per_regel(qgis_app, logging_hersteld):
    """Punt 117: het formaat van het logbestand begint met het tijdstip."""
    qlogging.setup_logging()
    bestand = [
        h
        for h in logging.getLogger("").handlers
        if getattr(h, qlogging.HANDLER_MARKER, False) and isinstance(h, logging.FileHandler)
    ][0]
    record = logging.LogRecord("legger.x", logging.INFO, __file__, 1, "melding", None, None)

    regel = bestand.format(record)

    assert regel.endswith("legger.x INFO melding")
    assert regel[:4].isdigit() and regel[4] == "-"


def test_opbouw_kaartlagen_logt_duur_per_laag_en_totaal(hoofdvenster, caplog):
    """Punt 117: bij het opbouwen van de vaste kaartlagen staat per laag de duur in het logboek."""
    caplog.set_level(logging.INFO, logger="legger.gui.map_layers")

    hoofdvenster.layer_manager.map_manager.add_layers_to_map()

    regels = [r.getMessage() for r in caplog.records if r.name == "legger.gui.map_layers"]
    per_laag = [r for r in regels if r.startswith("kaartlaag '")]
    assert len(per_laag) == 25
    assert per_laag[0].startswith("kaartlaag 'basisgegevens/debiet': ")
    assert regels[-1].startswith("kaartlagen: 25 lagen in ")
