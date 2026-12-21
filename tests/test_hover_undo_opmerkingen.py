"""Hover, undo over een ander gebied en het opslaan van opmerkingen in het leggerscherm.

De tests leggen het huidige gedrag vast (bevindingen, punt 119). Ze gebruiken dezelfde
hydrovakken als ``tests/test_doortrekken.py``: de keuze begint bij 1526239 en het traject loopt
via 86074, 1700938, 86084 en 86085 naar het eindpunt 1549582.
"""

import pytest
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QApplication

from legger.tests.test_doortrekken import (
    BOVENSTROOMS_TOT_WAARDE,
    EINDPUNT,
    START,
    TRAJECT_TOT_EIND,
    keuzes,
)
from legger.tests.test_scenarios import kies_profiel, query

VARIANT = "1526239_0.50-2"
TRAJECT = [86074, 1700938, 86084, 86085, 1549582]
# hydrovakken zonder varianten (soort_vak 3) die tussen de hydrovakken van het traject liggen
TUSSENLIGGEND = [86075, 1700939, 86080]


def gebieden(venster):
    """Geef de gebieden uit de gebiedenboom, in de volgorde van de boom.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.

    Returns
    -------
    list
        De items van de gebiedenboom, ook de gebieden die onder een ander gebied hangen.
    """

    def loop(node):
        for child in node.childs:
            yield child
            yield from loop(child)

    return list(loop(venster.area_model.rootItem))


def ids_in_laag(layer):
    """Geef de eerste eigenschap van de objecten in een kaartlaag.

    Parameters
    ----------
    layer : QgsVectorLayer
        Een van de lagen waarmee het leggerscherm de selectie en de hover toont.

    Returns
    -------
    list
        Per object de waarde van het eerste veld (``line_id``).
    """
    return [feature.attributes()[0] for feature in layer.getFeatures()]


def rij_van(venster, variant_id):
    """Geef de rij van een variant uit de tabel met varianten.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster, met een geselecteerd hydrovak.
    variant_id : str
        Id van de variant.

    Returns
    -------
    object
        De rij.
    """
    return next(rij for rij in venster.variant_model.rows if rij.name.value == variant_id)


def voorbeelddiepte(venster, hydro_ids):
    """Geef de voorbeelddiepte (kolom ``selected_depth_tmp``) van hydrovakken in de boom.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.
    hydro_ids : list of int
        De hydrovakken.

    Returns
    -------
    list
        De voorbeelddiepte per hydrovak, None als er geen is.
    """
    return [venster._find_tree_node(hydro_id).hydrovak.get("selected_depth_tmp") for hydro_id in hydro_ids]


def test_hover_in_de_boom_zet_het_hydrovak_in_de_hoverlaag(hoofdvenster):
    hoofdvenster.select_hydrovak(START)
    assert ids_in_laag(hoofdvenster.vl_hover_layer) == []
    assert ids_in_laag(hoofdvenster.vl_selected_layer) == [START]

    hoofdvenster.legger_model.setDataItemKey(hoofdvenster._find_tree_node(86074), "hover", True)
    assert ids_in_laag(hoofdvenster.vl_hover_layer) == [86074]

    # een volgend hydrovak vervangt het vorige; de selectie blijft staan
    hoofdvenster.legger_model.setDataItemKey(hoofdvenster._find_tree_node(86084), "hover", True)
    assert ids_in_laag(hoofdvenster.vl_hover_layer) == [86084]
    assert ids_in_laag(hoofdvenster.vl_selected_layer) == [START]

    hoofdvenster.legger_model.setDataItemKey(hoofdvenster._find_tree_node(86084), "hover", False)
    assert ids_in_laag(hoofdvenster.vl_hover_layer) == []


def test_hover_op_een_gebied_zet_het_startpunt_in_de_hoverlaag(hoofdvenster):
    laag = hoofdvenster.vl_startpoint_hover_layer
    gebied = gebieden(hoofdvenster)[1]

    hoofdvenster.area_model.setDataItemKey(gebied, "hover", Qt.Checked)

    (punt,) = list(laag.getFeatures())
    assert (punt.geometry().asPoint().x(), punt.geometry().asPoint().y()) == pytest.approx(gebied.area.get("point"))
    # het gebied wordt daarmee niet gekozen
    assert hoofdvenster.current_area_line_nr == gebieden(hoofdvenster)[0].area.get("line_nr")

    hoofdvenster.area_model.setDataItemKey(gebied, "hover", Qt.Unchecked)
    assert list(laag.getFeatures()) == []


def test_hover_op_een_variant_toont_het_traject_zonder_op_te_slaan(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(START)
    hoofdvenster.legger_model.setDataItemKey(hoofdvenster._find_tree_node(EINDPUNT), "ep", Qt.Checked)
    hoofdvenster.child_selection_strategy_combo.setCurrentText(TRAJECT_TOT_EIND)
    voor = keuzes(path)
    rij = rij_van(hoofdvenster, VARIANT)

    rij.hover.value = True
    QApplication.processEvents()

    # niets opgeslagen en niets om ongedaan te maken
    assert keuzes(path) == voor
    assert hoofdvenster.undo_stack.undo_count == 0
    # de diepte van de variant (0,65 m) staat als voorbeeld bij het hydrovak en bij het traject
    assert voorbeelddiepte(hoofdvenster, [START, *TRAJECT]) == [0.65] * 6
    assert voorbeelddiepte(hoofdvenster, [86086, 169321]) == [None, None]
    # de kaartlaag van de boom toont alleen het traject, ook de hydrovakken zonder varianten ertussen
    assert hoofdvenster.vl_tree_layer.subsetString() == "\"hydro_id\" in ('{0}')".format(
        "','".join(
            str(hydro_id) for hydro_id in (1526239, 86075, 86074, 1700939, 1700938, 86080, 86084, 86085, 1549582)
        )
    )
    assert set(TUSSENLIGGEND) < {1526239, 86075, 86074, 1700939, 1700938, 86080, 86084, 86085, 1549582}

    rij.hover.value = False
    QApplication.processEvents()

    assert hoofdvenster.vl_tree_layer.subsetString() == ""
    assert voorbeelddiepte(hoofdvenster, [START, *TRAJECT]) == [None] * 6
    assert keuzes(path) == voor


def test_hover_op_een_variant_zonder_eindpunt_doet_niets(hoofdvenster):
    """Zonder eindpunt is er geen traject: er komt een melding en geen voorbeeld, wat de keuzelijst ook zegt."""
    hoofdvenster.select_hydrovak(START)
    hoofdvenster.child_selection_strategy_combo.setCurrentText(BOVENSTROOMS_TOT_WAARDE)
    assert hoofdvenster.legger_model.ep is None

    rij_van(hoofdvenster, VARIANT).hover.value = True
    QApplication.processEvents()

    assert hoofdvenster.vl_tree_layer.subsetString() == ""
    assert voorbeelddiepte(hoofdvenster, [START, *TRAJECT]) == [None] * 6


def test_undo_van_een_stap_uit_een_ander_gebied(hoofdvenster, monkeypatch):
    path = hoofdvenster.path_legger_db
    eerste, tweede = gebieden(hoofdvenster)[:2]
    voor = keuzes(path)
    hoofdvenster.select_hydrovak(START)
    kies_profiel(hoofdvenster, VARIANT)
    na = keuzes(path)
    assert na != voor

    hoofdvenster.area_model.setDataItemKey(tweede, "selected", Qt.Checked)
    QApplication.processEvents()
    assert hoofdvenster.current_area_line_nr == tweede.area.get("line_nr")
    assert hoofdvenster.selected_hydrovak is None
    assert hoofdvenster._find_tree_node(START) is None
    # de stap blijft staan na het wisselen van gebied
    assert hoofdvenster.undo_button.text() == "undo (1)"

    # de gebruiker krijgt eerst een vraag; bij annuleren gebeurt er niets
    vragen = []
    monkeypatch.setattr(
        hoofdvenster,
        "_confirm_switch",
        lambda context, count, undo: vragen.append(hoofdvenster._switch_question(context, count, undo)) or False,
    )
    hoofdvenster.do_undo()
    assert vragen == [
        "Deze stap wijzigt 1 hydrovak in een ander gebied.\n\nNaar dat gebied gaan en de stap ongedaan maken?"
    ]
    assert keuzes(path) == na
    assert hoofdvenster.current_area_line_nr == tweede.area.get("line_nr")
    assert (hoofdvenster.undo_stack.undo_count, hoofdvenster.undo_stack.redo_count) == (1, 0)

    # bij "ga daarheen" wisselt het venster terug, wordt de stap doorgevoerd en is het hydrovak geselecteerd
    monkeypatch.setattr(hoofdvenster, "_confirm_switch", lambda context, count, undo: True)
    hoofdvenster.do_undo()
    assert keuzes(path) == voor
    assert hoofdvenster.current_area_line_nr == eerste.area.get("line_nr")
    assert hoofdvenster.selected_hydrovak.hydrovak.get("hydro_id") == START
    assert hoofdvenster._find_tree_node(START).hydrovak.get("selected_variant_id") == voor[START]
    assert (hoofdvenster.undo_stack.undo_count, hoofdvenster.undo_stack.redo_count) == (0, 1)

    # opnieuw uitvoeren vanuit hetzelfde gebied vraagt niets
    monkeypatch.setattr(hoofdvenster, "_confirm_switch", lambda *args: pytest.fail("geen vraag verwacht"))
    hoofdvenster.do_redo()
    assert keuzes(path) == na


def opmerking(path, hydro_id):
    """Geef de opgeslagen opmerking van een hydrovak.

    Parameters
    ----------
    path : str
        Pad van de database.
    hydro_id : int
        Het hydrovak.

    Returns
    -------
    str or None
    """
    return query(path, "SELECT opmerkingen FROM hydroobject WHERE id = ?", (hydro_id,))[0][0]


def test_opmerking_opslaan_vervangt_de_bestaande_tekst(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(START)
    assert hoofdvenster.selected_variant_remark.isEnabled()

    hoofdvenster.selected_variant_remark.setPlainText("  eerste opmerking \n")
    hoofdvenster.save_remarks()

    # witruimte aan de randen vervalt; de boom toont de tekst
    assert opmerking(path, START) == "eerste opmerking"
    assert hoofdvenster._find_tree_node(START).hydrovak.get("opmerkingen") == "eerste opmerking"

    # een nieuwe tekst vervangt de oude, er wordt niets samengevoegd; een lege tekst maakt het veld leeg
    hoofdvenster.selected_variant_remark.setPlainText("tweede")
    hoofdvenster.save_remarks()
    assert opmerking(path, START) == "tweede"
    hoofdvenster.selected_variant_remark.setPlainText("")
    hoofdvenster.save_remarks()
    assert opmerking(path, START) == ""


def test_opmerking_wordt_opgeslagen_bij_het_kiezen_van_een_ander_hydrovak_of_gebied(hoofdvenster):
    path = hoofdvenster.path_legger_db
    bestaand = opmerking(path, 86074)
    assert bestaand
    hoofdvenster.select_hydrovak(START)
    hoofdvenster.selected_variant_remark.setPlainText("bij 1526239")

    hoofdvenster.select_hydrovak(86074)

    assert opmerking(path, START) == "bij 1526239"
    # het tekstvak toont nu de opmerking van het nieuwe hydrovak; die is niet overschreven
    assert hoofdvenster.selected_variant_remark.toPlainText() == bestaand
    assert opmerking(path, 86074) == bestaand

    hoofdvenster.selected_variant_remark.setPlainText("bij 86074")
    hoofdvenster.area_model.setDataItemKey(gebieden(hoofdvenster)[1], "selected", Qt.Checked)
    QApplication.processEvents()

    assert opmerking(path, 86074) == "bij 86074"
    assert opmerking(path, START) == "bij 1526239"


def test_opmerking_opslaan_zonder_geselecteerd_hydrovak_doet_niets(hoofdvenster):
    path = hoofdvenster.path_legger_db
    voor = query(path, "SELECT id, opmerkingen FROM hydroobject ORDER BY id")
    assert hoofdvenster.selected_hydrovak is None

    hoofdvenster.selected_variant_remark.setPlainText("zonder hydrovak")
    hoofdvenster.save_remarks()

    assert query(path, "SELECT id, opmerkingen FROM hydroobject ORDER BY id") == voor
