"""Scenario's op de kleine testset: handelingen van een gebruiker met het verwachte gevolg.

Elk scenario werkt op een eigen kopie van de testdatabase. De verwachte waarden beschrijven
het huidige gedrag; waar een heel venster wordt vergeleken staat de referentie in
``tests/testset/referentie/schermen/``.
"""

import numpy as np
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QApplication

from legger.core.validate_database import run_validation
from legger.db.spatialite import load_spatialite
from legger.gui.views.validation_dialog import ValidationDialog
from legger.tests.schermen import toon, vergelijk_scherm
from legger.tests.testset_opbouw import open_database

# hydrovak met berekende varianten en een gekozen profiel, in het peilvak van -1,20
HYDROVAK = 169326
CODE = "OAF-Q-130631"
GEKOZEN = "169326_0.35-2"
ANDER_PROFIEL = "169326_0.15-1"


def query(path, sql, params=()):
    """Voer een query uit op de testdatabase en geef alle rijen.

    Parameters
    ----------
    path : str
        Pad van de database.
    sql : str
        De query.
    params : tuple, optional
        Parameters van de query.

    Returns
    -------
    list of tuple
        De rijen.
    """
    con = load_spatialite(path)
    try:
        return con.execute(sql, params).fetchall()
    finally:
        con.close()


def gekozen_profiel(path, hydro_id=HYDROVAK):
    """Geef het gekozen profiel van een hydrovak uit de database.

    Parameters
    ----------
    path : str
        Pad van de database.
    hydro_id : int, optional
        Het hydrovak.

    Returns
    -------
    str or None
        Id van de gekozen variant, of None als er geen profiel is gekozen.
    """
    rows = query(path, "SELECT variant_id FROM geselecteerd WHERE hydro_id = ?", (hydro_id,))
    return rows[0][0] if rows else None


def kies_profiel(venster, variant_id):
    """Vink een profiel aan in de variantentabel, zoals een klik op het vinkje.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster, met een geselecteerd hydrovak.
    variant_id : str
        Id van de variant.
    """
    row = next(row for row in venster.variant_model.rows if row.name.value == variant_id)
    row.active.value = True
    QApplication.processEvents()


def knoppen(venster):
    """Geef of de knoppen undo, redo en wis aan staan.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.

    Returns
    -------
    tuple of bool
        Undo, redo en wis.
    """
    return venster.undo_button.isEnabled(), venster.redo_button.isEnabled(), venster.clear_variant_button.isEnabled()


def test_undo_redo_en_wissen(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    assert gekozen_profiel(path) == GEKOZEN
    assert knoppen(hoofdvenster) == (False, False, True)

    kies_profiel(hoofdvenster, ANDER_PROFIEL)
    assert gekozen_profiel(path) == ANDER_PROFIEL
    assert knoppen(hoofdvenster) == (True, False, True)
    assert hoofdvenster.undo_button.text() == "undo (1)"

    hoofdvenster.do_undo()
    assert gekozen_profiel(path) == GEKOZEN
    assert knoppen(hoofdvenster)[:2] == (False, True)

    hoofdvenster.do_redo()
    assert gekozen_profiel(path) == ANDER_PROFIEL
    assert knoppen(hoofdvenster)[:2] == (True, False)

    hoofdvenster.clear_active_variant()
    assert gekozen_profiel(path) is None
    vergelijk_scherm(hoofdvenster, "scenario_profiel_gewist")

    hoofdvenster.do_undo()
    assert gekozen_profiel(path) == ANDER_PROFIEL

    hoofdvenster.do_undo()
    assert gekozen_profiel(path) == GEKOZEN
    assert knoppen(hoofdvenster)[:2] == (False, True)


def test_nieuwe_keuze_na_undo_wist_redo(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    kies_profiel(hoofdvenster, ANDER_PROFIEL)
    hoofdvenster.do_undo()
    assert knoppen(hoofdvenster)[:2] == (False, True)

    kies_profiel(hoofdvenster, "169326_0.20-1")

    assert knoppen(hoofdvenster)[:2] == (True, False)
    assert gekozen_profiel(hoofdvenster.path_legger_db) == "169326_0.20-1"


def test_gekozen_profiel_en_leggerdiepte_in_dwarsdoorsnede(hoofdvenster):
    hoofdvenster.select_hydrovak(HYDROVAK)
    QApplication.processEvents()

    lijnen = hoofdvenster.plot_widget.getPlotItem().listDataItems()
    stijl = {id(lijn): lijn.opts["pen"] for lijn in lijnen}

    # de leggerdiepte: gestippeld en bovenop alle profielen
    leggerdiepte = lijnen[0]
    assert stijl[id(leggerdiepte)].style() == Qt.DotLine
    assert leggerdiepte.zValue() == max(lijn.zValue() for lijn in lijnen) == 10
    assert list(leggerdiepte.getData()[1]) == [-0.35, -0.35]

    # het gekozen profiel: als enige dik, en boven de andere profielen
    dik = [lijn for lijn in lijnen[1:] if stijl[id(lijn)].widthF() == 4]
    assert len(dik) == 1
    assert dik[0].zValue() == 5
    assert min(dik[0].getData()[1]) == -0.5


def test_hydrovak_zonder_streefpeil_krijgt_peil_van_buren(testdatabase):
    con = load_spatialite(testdatabase)
    con.execute("UPDATE hydroobject SET streefpeil = NULL, zomerpeil = NULL WHERE id = ?", (HYDROVAK,))
    con.commit()
    con.close()

    findings = run_validation(testdatabase)

    assert query(testdatabase, "SELECT streefpeil, zomerpeil FROM hydroobject WHERE id = ?", (HYDROVAK,)) == [
        (-1.2, -1.2)
    ]
    (waarschuwing,) = query(testdatabase, "SELECT waarschuwing FROM hydroobject WHERE id = ?", (HYDROVAK,))[0]
    assert waarschuwing
    assert any(CODE in finding.get("codes", []) for finding in findings)

    # de waarschuwing komt mee in de DAMO-export
    open_database(testdatabase)
    assert query(testdatabase, "SELECT waarschuwing FROM hydroobj_sel_export_damo WHERE code = ?", (CODE,)) == [
        (waarschuwing,)
    ]

    venster = ValidationDialog(findings)
    toon(venster)
    vergelijk_scherm(venster, "scenario_peil_afgeleid")
    venster.close()


def test_aangepast_profiel_opslaan_met_waarschuwing(hoofdvenster):
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    hoofdvenster.show_manual_input_window()
    invoer = hoofdvenster._new_window

    invoer.input_ditch_width.setValue(3.0)
    invoer.input_waterdepth.setValue(0.5)
    invoer.input_remarks.setText("testprofiel")
    QApplication.processEvents()

    # er is een waarschuwing, maar opslaan mag
    assert invoer.output_warning.text().splitlines() == [
        "Let op: verhang afvoer boven de norm",
        "Let op: verhang inlaat boven de norm",
    ]
    assert invoer.save_button.isEnabled()
    vergelijk_scherm(invoer, "scenario_aangepast_profiel_invoer")

    invoer.save_and_close()
    QApplication.processEvents()

    # het profiel is opgeslagen als handmatige variant en meteen gekozen; de opmerking staat bij het hydrovak
    assert query(path, "SELECT id, opmerkingen FROM varianten WHERE hydro_id = ? AND id LIKE 'm_%'", (HYDROVAK,)) == [
        ("m_169326_0.50_3", "testprofiel")
    ]
    assert gekozen_profiel(path) == "m_169326_0.50_3"
    assert query(path, "SELECT opmerkingen FROM hydroobject WHERE id = ?", (HYDROVAK,)) == [
        ("19-01-2026 [A] d 0.35-2, testprofiel",)
    ]
    assert hoofdvenster._new_window is None
    vergelijk_scherm(hoofdvenster, "scenario_aangepast_profiel_opgeslagen")


def test_leggerdiepte_in_lengteprofiel(hoofdvenster):
    """Het lengteprofiel toont een stippellijn op de leggerdiepte van het gekozen profiel en volgt een nieuwe keuze."""
    path = hoofdvenster.path_legger_db
    hoofdvenster.select_hydrovak(HYDROVAK)
    node = hoofdvenster._find_tree_node(HYDROVAK)
    hoofdvenster.legger_model.setDataItemKey(node, "sp", Qt.Checked)
    QApplication.processEvents()
    zijaanzicht = hoofdvenster.sideview_widget
    lijn = zijaanzicht.legger_depth_plot

    def leggerdiepte_van(variant_id):
        return query(path, "SELECT hydraulische_diepte FROM varianten WHERE id = ?", (variant_id,))[0][0]

    def lijnstuk_hydrovak():
        b = zijaanzicht.line_data[HYDROVAK]["b_distance"]
        x, y = lijn.getData()
        return [round(float(waarde), 6) for afstand, waarde in zip(x, y) if afstand == b][:1]

    assert lijn.opts["pen"].style() == Qt.DotLine
    assert lijn in zijaanzicht.getPlotItem().listDataItems()
    assert HYDROVAK in zijaanzicht.line_data
    assert lijnstuk_hydrovak() == [round(-leggerdiepte_van(GEKOZEN), 6)]

    kies_profiel(hoofdvenster, ANDER_PROFIEL)

    assert lijnstuk_hydrovak() == [round(-leggerdiepte_van(ANDER_PROFIEL), 6)]
    assert leggerdiepte_van(ANDER_PROFIEL) != leggerdiepte_van(GEKOZEN)

    hoofdvenster.clear_active_variant()

    x, y = lijn.getData()
    b = zijaanzicht.line_data[HYDROVAK]["b_distance"]
    assert all(np.isnan(waarde) for afstand, waarde in zip(x, y) if afstand == b)
