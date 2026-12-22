"""Legt vast welke hydrovakken een profiel krijgen bij het doortrekken van een keuze.

In het leggerscherm bepaalt de keuzelijst naast de boom welke bovenstroomse hydrovakken meegaan
als een profiel wordt aangevinkt, en de keuzelijst bij het begroeiingsfilter met welke
begroeiingsvariant daar een profiel wordt gezocht. De tests leggen het huidige gedrag vast op
de kleine testset (bevindingen, punt 119).

Het profiel wordt gekozen bij hydrovak 1526239. In de boom liggen daar bovenstrooms, in deze
volgorde, 86074, 1700938 (met de zijtakken 86076 en 339524), 86084 en 86085 (met de zijtakken
1549582 en 1549581), en daarna de rest van het peilgebied. Vooraf is de keuze van 86074,
1700938 en 86076 gewist, zodat "tot waarde" iets te vullen heeft. Hydrovakken met
``soort_vak`` 3 hebben geen varianten en worden overgeslagen (zie ook punt 60).
"""

import pytest
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QApplication

from legger.db.spatialite import load_spatialite
from legger.tests.test_scenarios import kies_profiel, query

START = 1526239
EINDPUNT = 1549582
ZONDER_KEUZE = (86074, 1700938, 86076)
GEKOZEN = "1526239_0.50-2"

ALLEEN_DIT = "alleen dit hydrovak"
TRAJECT_TOT_WAARDE = "gekozen traject tot waarde"
TRAJECT_TOT_EIND = "gekozen traject tot eind"
# de tekst in de keuzelijst eindigt op een spatie
BOVENSTROOMS_TOT_WAARDE = "bovenstrooms (met zijtakken) tot waarde "
BOVENSTROOMS_TOT_EIND = "bovenstrooms (met zijtakken) tot eind"

BEGROEIING_ALLE = "alle bovenstroomse hydrovakken"
BEGROEIING_DIT = "alleen dit hydrovak"

# de hydrovakken die naast het gekozen hydrovak een profiel krijgen, per keuze in de lijst
TRAJECT_TOT_EERSTE_KEUZE = [86074, 1700938]
HEEL_TRAJECT = [86074, 1700938, 86084, 86085, 1549582]
BOVENSTROOMS_TOT_EERSTE_KEUZE = [86074, 86076, 1700938]
ALLES_BOVENSTROOMS = [
    86059, 86061, 86074, 86076, 86084, 86085, 86086, 86216, 89334, 90019, 169321, 169326, 169327, 169328,
    169329, 169330, 169331, 339524, 339581, 363134, 363135, 363136, 363137, 798448, 1549581, 1549582, 1678556,
    1700938,
]  # fmt: skip
# hydrovakken zonder variant van 0,50 m met hun eigen begroeiingsvariant: zij krijgen die van 0,45 m
MET_045 = {169326, 169327, 169329, 169331, 363134, 363135, 363136, 363137, 1678556}


def keuzes(path):
    """Geef de gekozen variant van alle hydrovakken.

    Parameters
    ----------
    path : str
        Pad van de database.

    Returns
    -------
    dict
        Id van de gekozen variant per hydrovak.
    """
    return dict(query(path, "SELECT hydro_id, variant_id FROM geselecteerd"))


@pytest.fixture
def venster(ketendatabase, request):
    """Het hoofdvenster op een database waarin drie bovenstroomse hydrovakken geen keuze hebben."""
    con = load_spatialite(ketendatabase)
    con.execute(f"DELETE FROM geselecteerd WHERE hydro_id IN {ZONDER_KEUZE}")
    con.commit()
    con.close()
    return request.getfixturevalue("hoofdvenster")


def trek_door(venster, hydrovakken, begroeiing, met_eindpunt):
    """Kies ``GEKOZEN`` bij hydrovak ``START`` en geef wat er in de database is gewijzigd.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.
    hydrovakken : str
        Tekst in de keuzelijst voor welke hydrovakken meegaan.
    begroeiing : str
        Tekst in de keuzelijst voor de begroeiingsvariant bovenstrooms.
    met_eindpunt : bool
        Of hydrovak ``EINDPUNT`` als eindpunt van het traject is aangevinkt.

    Returns
    -------
    dict
        De nieuwe keuze per hydrovak waarvan de keuze is gewijzigd.
    """
    path = venster.path_legger_db
    venster.select_hydrovak(START)
    if met_eindpunt:
        venster.legger_model.setDataItemKey(venster._find_tree_node(EINDPUNT), "ep", Qt.Checked)
    QApplication.processEvents()
    venster.child_selection_strategy_combo.setCurrentText(hydrovakken)
    venster.begroeiings_strategy_combo.setCurrentText(begroeiing)
    assert venster.child_selection_strategy_combo.currentText() == hydrovakken
    assert venster.begroeiings_strategy_combo.currentText() == begroeiing
    voor = keuzes(path)

    kies_profiel(venster, GEKOZEN)

    na = keuzes(path)
    return {hydro_id: variant for hydro_id, variant in na.items() if variant != voor.get(hydro_id)}


def verwacht(bovenstrooms, begroeiing):
    """Geef de verwachte wijzigingen: het gekozen profiel en bovenstrooms een profiel op diepte.

    Parameters
    ----------
    bovenstrooms : list of int
        De hydrovakken die naast ``START`` een profiel krijgen.
    begroeiing : str
        Tekst in de keuzelijst voor de begroeiingsvariant bovenstrooms.

    Returns
    -------
    dict
        De verwachte keuze per hydrovak. Met "alle bovenstroomse hydrovakken" is dat de variant
        van 0,50 m met de begroeiingsvariant van het gekozen profiel (2, half). Met "alleen dit
        hydrovak" de variant met de begroeiingsvariant van het hydrovak zelf (hier de
        standaard: 3, vol), van 0,50 m of, waar die er niet is, van 0,45 m.
    """
    uitkomst = {START: GEKOZEN}
    for hydro_id in bovenstrooms:
        if begroeiing == BEGROEIING_ALLE:
            uitkomst[hydro_id] = f"{hydro_id}_0.50-2"
        else:
            uitkomst[hydro_id] = f"{hydro_id}_0.45-3" if hydro_id in MET_045 else f"{hydro_id}_0.50-3"
    return uitkomst


@pytest.mark.parametrize(
    "hydrovakken, met_eindpunt, begroeiing, bovenstrooms",
    [
        (ALLEEN_DIT, False, BEGROEIING_ALLE, []),
        (ALLEEN_DIT, True, BEGROEIING_ALLE, []),
        # het traject stopt bij 86084, het eerste hydrovak dat al een keuze heeft
        (TRAJECT_TOT_WAARDE, True, BEGROEIING_ALLE, TRAJECT_TOT_EERSTE_KEUZE),
        (TRAJECT_TOT_EIND, True, BEGROEIING_ALLE, HEEL_TRAJECT),
        (TRAJECT_TOT_EIND, True, BEGROEIING_DIT, HEEL_TRAJECT),
        # zonder eindpunt is er geen traject: alleen het hydrovak zelf, met een melding
        (TRAJECT_TOT_WAARDE, False, BEGROEIING_ALLE, []),
        (TRAJECT_TOT_EIND, False, BEGROEIING_ALLE, []),
        # per tak tot het eerste hydrovak dat al een keuze heeft; het eindpunt speelt geen rol
        (BOVENSTROOMS_TOT_WAARDE, False, BEGROEIING_ALLE, BOVENSTROOMS_TOT_EERSTE_KEUZE),
        (BOVENSTROOMS_TOT_WAARDE, True, BEGROEIING_DIT, BOVENSTROOMS_TOT_EERSTE_KEUZE),
        # alles wat in de boom na het hydrovak komt, ook de andere takken van het peilgebied
        (BOVENSTROOMS_TOT_EIND, False, BEGROEIING_ALLE, ALLES_BOVENSTROOMS),
        (BOVENSTROOMS_TOT_EIND, True, BEGROEIING_DIT, ALLES_BOVENSTROOMS),
    ],
)
def test_doortrekken_per_strategie(venster, hydrovakken, met_eindpunt, begroeiing, bovenstrooms):
    gewijzigd = trek_door(venster, hydrovakken, begroeiing, met_eindpunt)

    assert gewijzigd == verwacht(bovenstrooms, begroeiing)
    # alle wijzigingen samen zijn één stap om ongedaan te maken
    assert venster.undo_stack.undo_count == 1


def test_undo_zet_alle_doorgetrokken_keuzes_terug(venster):
    path = venster.path_legger_db
    voor = keuzes(path)
    gewijzigd = trek_door(venster, TRAJECT_TOT_EIND, BEGROEIING_ALLE, met_eindpunt=True)
    assert len(gewijzigd) == 6

    venster.do_undo()

    # hydrovakken die vooraf geen keuze hadden, hebben er weer geen
    assert keuzes(path) == voor
    assert set(ZONDER_KEUZE).isdisjoint(keuzes(path))

    venster.do_redo()

    assert {hydro_id: keuzes(path)[hydro_id] for hydro_id in gewijzigd} == gewijzigd


def kies_filter(venster, tekst):
    """Kies een optie in het begroeiingsfilter.

    Parameters
    ----------
    venster : LeggerWidget
        Het hoofdvenster.
    tekst : str
        Tekst van de optie.
    """
    venster.begroeiings_combo.setCurrentIndex(venster.begroeiings_combo.findText(tekst))
    QApplication.processEvents()


@pytest.mark.parametrize(
    "filter_tekst, begroeiing, gekozen, bovenstrooms",
    [
        # een begroeiingsvariant in het filter: bovenstrooms dezelfde begroeiingsvariant
        ("kwart", BEGROEIING_ALLE, "1526239_0.50-1", "{0}_0.50-1"),
        # met "alleen dit hydrovak" bovenstrooms de standaard begroeiingsvariant (3, vol)
        ("kwart", BEGROEIING_DIT, "1526239_0.50-1", "{0}_0.50-3"),
        # bovenstrooms wordt gezocht op de totale diepte; die hoort daar bij een andere hydraulische diepte
        ("vol", BEGROEIING_ALLE, "1526239_0.50-3", "{0}_0.55-3"),
        # filter "alle": de begroeiingsvariant van het gekozen profiel gaat mee
        ("alle", BEGROEIING_ALLE, "1526239_0.50-1", "{0}_0.50-1"),
        # een standaardprofiel wordt bovenstrooms niet als standaardprofiel doorgetrokken: daar komt
        # een berekende variant van dezelfde diepte met de standaard begroeiingsvariant
        ("standaard", BEGROEIING_ALLE, "OAF-QJ-44936_stand_A1v", "{0}_0.85-3"),
    ],
)
def test_begroeiingsfilter_met_doortrekken(venster, filter_tekst, begroeiing, gekozen, bovenstrooms):
    path = venster.path_legger_db
    venster.select_hydrovak(START)
    kies_filter(venster, filter_tekst)
    venster.child_selection_strategy_combo.setCurrentText(BOVENSTROOMS_TOT_WAARDE)
    venster.begroeiings_strategy_combo.setCurrentText(begroeiing)
    voor = keuzes(path)

    kies_profiel(venster, gekozen)

    na = keuzes(path)
    gewijzigd = {hydro_id: variant for hydro_id, variant in na.items() if variant != voor.get(hydro_id)}
    assert gewijzigd == {
        START: gekozen,
        **{hydro_id: bovenstrooms.format(hydro_id) for hydro_id in BOVENSTROOMS_TOT_EERSTE_KEUZE},
    }


@pytest.mark.parametrize(
    "filter_tekst, aantal, soorten",
    [
        ("alle", 91, {"1", "2", "3", "standaard"}),
        # alleen de standaardprofielen
        ("standaard", 7, {"standaard"}),
        # alleen het gekozen profiel
        ("opgegeven", 1, {"2"}),
        # de varianten met deze begroeiingsvariant, en het gekozen profiel (begroeiingsvariant 2)
        ("kwart", 29, {"1", "2"}),
        ("half", 29, {"2", "standaard"}),
        ("vol", 35, {"2", "3", "standaard"}),
    ],
)
def test_begroeiingsfilter_bepaalt_de_varianten_in_de_tabel(hoofdvenster, filter_tekst, aantal, soorten):
    hoofdvenster.select_hydrovak(START)

    kies_filter(hoofdvenster, filter_tekst)

    namen = [rij.name.value for rij in hoofdvenster.variant_model.rows]
    assert len(namen) == aantal
    # de begroeiingsvariant staat achter het streepje in de naam van een berekende variant
    assert {"standaard" if "_stand_" in naam else naam.rsplit("-", 1)[1] for naam in namen} == soorten


@pytest.fixture
def kunstwerkvenster(ketendatabase, request):
    """Het hoofdvenster waarin hydrovak ``START`` een kunstwerk- of pseudovak is (punt 60).

    Zoals bij ``venster`` hebben de hydrovakken ``ZONDER_KEUZE`` geen keuze. ``soort_vak`` van
    ``START`` wordt de waarde uit ``request.param``; de varianten en de opgeslagen keuze van
    ``START`` blijven staan.
    """
    con = load_spatialite(ketendatabase)
    con.execute(f"DELETE FROM geselecteerd WHERE hydro_id IN {ZONDER_KEUZE}")
    con.execute("UPDATE kenmerken SET soort_vak = ? WHERE hydro_id = ?", (request.param, START))
    con.commit()
    con.close()
    return request.getfixturevalue("hoofdvenster")


@pytest.mark.parametrize("kunstwerkvenster", [3, 4], indirect=True)
def test_aanvinken_bij_kunstwerkvak_slaat_niets_op_en_trekt_niet_door(kunstwerkvenster, monkeypatch):
    from legger.gui.views import legger_network_variants

    meldingen = []
    monkeypatch.setattr(legger_network_variants, "messagebar_message", lambda *args, **kwargs: meldingen.append(args))
    venster = kunstwerkvenster
    path = venster.path_legger_db
    venster.select_hydrovak(START)
    venster.child_selection_strategy_combo.setCurrentText(BOVENSTROOMS_TOT_EIND)
    voor = keuzes(path)
    assert voor[START] != GEKOZEN

    kies_profiel(venster, GEKOZEN)

    # niets opgeslagen, ook bovenstrooms niets doorgetrokken, en geen stap om ongedaan te maken
    assert keuzes(path) == voor
    assert venster.undo_stack.undo_count == 0
    # het vinkje staat weer bij de opgeslagen keuze, met een melding in de berichtenbalk
    assert [rij.name.value for rij in venster.variant_model.rows if rij.active.value] == [voor[START]]
    assert [melding[0] for melding in meldingen] == ["Profielkeuze"]


@pytest.mark.parametrize("kunstwerkvenster", [3], indirect=True)
def test_aanwijzen_bij_kunstwerkvak_toont_geen_doortrekken(kunstwerkvenster):
    venster = kunstwerkvenster
    venster.select_hydrovak(START)
    venster.legger_model.setDataItemKey(venster._find_tree_node(EINDPUNT), "ep", Qt.Checked)
    venster.child_selection_strategy_combo.setCurrentText(BOVENSTROOMS_TOT_EIND)
    QApplication.processEvents()

    row = next(row for row in venster.variant_model.rows if row.name.value == GEKOZEN)
    row.hover.value = True
    QApplication.processEvents()

    # geen hydrovakken op de kaart en geen voorbeelddiepte in de boom
    assert venster.vl_tree_layer.subsetString() == ""
    assert venster._find_tree_node(86074).hydrovak.get("selected_depth_tmp") is None


def test_volgend_eindpunt_ligt_op_het_laatste_hydrovak_zonder_keuze(venster):
    path = venster.path_legger_db
    venster.select_hydrovak(START)
    venster.legger_model.setDataItemKey(venster._find_tree_node(START), "sp", Qt.Checked)
    QApplication.processEvents()

    venster.set_next_endpoint()
    QApplication.processEvents()

    # 86076 is het meest bovenstroomse hydrovak zonder keuze op het traject; 339524 erachter heeft er al een
    assert venster.legger_model.ep.hydrovak.get("hydro_id") == 86076

    # met "gekozen traject tot eind" blijft de keuze voorbij het eindpunt dan staan
    venster.child_selection_strategy_combo.setCurrentText(TRAJECT_TOT_EIND)
    voor = keuzes(path)
    kies_profiel(venster, GEKOZEN)
    gewijzigd = {hydro_id: variant for hydro_id, variant in keuzes(path).items() if variant != voor.get(hydro_id)}
    assert 339524 not in gewijzigd
    assert set(gewijzigd) == {START, 86074, 1700938, 86076}
