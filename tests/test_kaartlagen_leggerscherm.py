"""Legt vast welke kaartlagen het leggerscherm aanmaakt: groepen, namen, bron en velden.

De namen van de lagen en groepen staan in bestaande QGIS-projecten en de stijlen verwijzen naar
kolommen van de tabellen en views. Een hernoemde laag, tabel of kolom valt hier op
(bevindingen, punt 119).
"""

import re

from qgis.core import QgsLayerTreeGroup, QgsProject, QgsRenderContext
from qgis.PyQt.QtWidgets import QApplication

# de lagen waarmee het leggerscherm werkt: naam, velden en of de stijl een veld gebruikt
LAGEN_AANWIJZEN = [
    ("Startpunt", "memory", ["line_id"]),
    ("Geselecteerd hydroobject", "memory", ["line_id"]),
    ("Muisaanwijzer", "memory", ["line_id"]),
    ("Geselecteerde traject", "memory", ["line_id"]),
    ("Eindpunten", "memory", ["id", "hydro_id", "typ", "vertex_id"]),
    (
        "Verbonden hydrovakken",
        "memory",
        ["weight", "line_id", "hydro_id", "min_depth", "var_min_depth", "var_max_depth", "target_level", "category"],
    ),
    ("hydroobjects_kenmerken", "spatialite", None),
]

# de vaste kaartlagen: pad in de laaggroep "legger/kaartlagen", tabel of view, velden in de stijl
VASTE_KAARTLAGEN = [
    ("basisgegevens/debiet", "hydroobject", {"debiet"}),
    ("basisgegevens/taludvoorkeur", "hydroobjects_kenmerken", {"taludvoorkeur"}),
    ("basisgegevens/grondsoort", "hydroobjects_kenmerken", {"grondsoort"}),
    ("basisgegevens/categorie", "hydroobject", {"categorieoppwaterlichaam"}),
    ("Opstuwing/Totale opstuwing", "hydroobjects_selected_legger", {"categorieoppwaterlichaam", "totaal_verhang"}),
    ("tbv begroeiingsgraad/aanwijzen", "hydroobject", {"begroeiingsvariant_id"}),
    (
        "gekozen legger/voortgang",
        "hydroobjects_selected_legger",
        {"fit_score", "soort_vak", "debiet", "geselecteerd_op"},
    ),
    ("gekozen legger/laatst aangepast", "hydroobjects_selected_legger", {"geselecteerd_op"}),
    ("gekozen legger/verhang", "hydroobjects_selected_legger", {"verhang"}),
    # de onderhoudsdiepte kleurt op de volle diepte van het profiel, de leggerdiepte op de hydraulische (punt 137)
    (
        "gekozen legger/gekozen onderhouds diepte [m]",
        "hydroobjects_selected_legger",
        {"geselecteerde_diepte"},
    ),
    (
        "gekozen legger/gekozen legger diepte [m]",
        "hydroobjects_selected_legger",
        {"geselecteerde_hydraulische_diepte"},
    ),
    ("gekozen legger/overdiepte [m]", "hydroobjects_selected_legger", {"geselecteerde_diepte", "diepte"}),
    ("gekozen legger/gekozen bodembreedte [m]", "hydroobjects_selected_legger", {"geselecteerde_bodembreedte"}),
    ("gekozen legger/gekozen waterbreedte [m]", "hydroobjects_selected_legger", {"geselecteerd_waterbreedte"}),
    (
        "gekozen legger/gekozen overbreedte totaal [m]",
        "hydroobjects_selected_legger",
        {"breedte", "overbreedte_links", "geselecteerd_waterbreedte", "overbreedte_rechts"},
    ),
    (
        "gekozen legger/gekozen begroeiingsvariant",
        "hydroobjects_selected_legger",
        {"geselecteerde_begroeiingsvariant"},
    ),
    ("herverdelingcheck/debiet 3di", "hydroobject", {"debiet_3di"}),
    ("herverdelingcheck/punten balans - herverdeling tov origineel", "graph_nodes", {"wb_diff"}),
    ("herverdelingcheck/punten balans - gekop. 3di resultaten", "graph_nodes", {"org_wb"}),
    ("herverdelingcheck/koppelpunten", "graph_nodes", set()),
    ("herverdelingcheck/gewogen afstand vanaf eindpunt", "hydroobject", {"routing_gewicht"}),
    ("herverdelingcheck/debiet aangepast", "hydroobject", {"debiet_aangepast"}),
    (
        "herverdelingcheck/debiet verhouding",
        "hydroobject",
        {"categorieoppwaterlichaam", "debiet_3di", "debiet_aangepast"},
    ),
    ("achtergrond/watervlakken", "waterdeel", set()),
    # de stijl noemt het veld in hoofdletters; QGIS vindt de kolom `code` ongeacht de schrijfwijze
    ("achtergrond/Peilen", "peilen", {"CODE"}),
]


def lagen_in_groep(group, pad=""):
    """Geef de lagen van een laaggroep met hun pad, in de volgorde van het lagenpaneel.

    Parameters
    ----------
    group : QgsLayerTreeGroup
        De groep.
    pad : str, optional
        Pad van de groep zelf, eindigend op ``/``.

    Yields
    ------
    tuple of (str, QgsLayerTreeLayer)
        Het pad van de laag (groepen gescheiden door ``/``) en het element uit het lagenpaneel.
    """
    for child in group.children():
        if isinstance(child, QgsLayerTreeGroup):
            yield from lagen_in_groep(child, f"{pad}{child.name()}/")
        else:
            yield pad + child.name(), child


def tabel_van(layer):
    """Geef de tabel of view waar een spatialite-laag uit leest.

    Parameters
    ----------
    layer : QgsVectorLayer
        De laag.

    Returns
    -------
    str
        De naam van de tabel, ook als de bron de vorm ``(SELECT * FROM "tabel")`` heeft.
    """
    table = layer.dataProvider().uri().table()
    match = re.fullmatch(r'\(SELECT \* FROM "?(\w+)"?\)', table)
    return match.group(1) if match else table


def velden_in_stijl(layer):
    """Geef de velden die de stijl van een laag gebruikt.

    Parameters
    ----------
    layer : QgsVectorLayer
        De laag.

    Returns
    -------
    set of str
        De veldnamen; uitdrukkingen (zoals ``totaal_verhang*100``) tellen niet mee, de velden
        daarin geeft QGIS los op.
    """
    gebruikt = layer.renderer().usedAttributes(QgsRenderContext())
    return {naam for naam in gebruikt if re.fullmatch(r"\w+", naam)}


def test_groepen_van_het_leggerscherm(hoofdvenster):
    root = QgsProject.instance().layerTreeRoot()

    assert [child.name() for child in root.children()] == ["legger"]
    legger = root.findGroup("legger")
    assert [child.name() for child in legger.children()] == ["aanwijzen", "kaartlagen"]
    assert [child.name() for child in legger.findGroup("kaartlagen").children()] == [
        "basisgegevens",
        "Opstuwing",
        "tbv begroeiingsgraad",
        "gekozen legger",
        "herverdelingcheck",
        "achtergrond",
    ]


def test_lagen_waarmee_het_leggerscherm_werkt(hoofdvenster):
    groep = QgsProject.instance().layerTreeRoot().findGroup("legger").findGroup("aanwijzen")
    gevonden = list(lagen_in_groep(groep))

    assert [naam for naam, _ in gevonden] == [naam for naam, _, _ in LAGEN_AANWIJZEN]
    for (naam, element), (_, provider, velden) in zip(gevonden, LAGEN_AANWIJZEN):
        layer = element.layer()
        assert layer.isValid(), naam
        assert layer.providerType() == provider, naam
        assert element.itemVisibilityChecked(), naam
        if velden is not None:
            assert [veld.name() for veld in layer.fields()] == velden, naam

    # de lijnenlaag leest uit de view en de stijl gebruikt kolommen die daarin staan
    lijnen = gevonden[-1][1].layer()
    assert lijnen is hoofdvenster.line_layer
    assert tabel_van(lijnen) == "hydroobjects_kenmerken"
    assert lijnen.featureCount() == 64
    assert velden_in_stijl(lijnen) == {"soort_vak", "geselecteerd_diepte"}
    assert velden_in_stijl(lijnen) <= {veld.name() for veld in lijnen.fields()}


def test_vaste_kaartlagen(hoofdvenster):
    groep = QgsProject.instance().layerTreeRoot().findGroup("legger").findGroup("kaartlagen")
    gevonden = list(lagen_in_groep(groep))

    assert [naam for naam, _ in gevonden] == [naam for naam, _, _ in VASTE_KAARTLAGEN]
    for (naam, element), (_, tabel, stijlvelden) in zip(gevonden, VASTE_KAARTLAGEN):
        layer = element.layer()
        assert layer.isValid(), naam
        assert layer.providerType() == "spatialite", naam
        assert not element.itemVisibilityChecked(), naam
        assert tabel_van(layer) == tabel, naam
        assert velden_in_stijl(layer) == stijlvelden, naam
        # elk veld waar de stijl op kleurt, bestaat in de tabel of view
        assert [veld for veld in sorted(stijlvelden) if layer.fields().lookupField(veld) < 0] == [], naam


def test_sluiten_haalt_alleen_de_lagen_van_het_scherm_weg(hoofdvenster):
    hoofdvenster.close()
    QApplication.processEvents()

    legger = QgsProject.instance().layerTreeRoot().findGroup("legger")
    assert list(lagen_in_groep(legger.findGroup("aanwijzen"))) == []
    assert [naam for naam, _ in lagen_in_groep(legger.findGroup("kaartlagen"))] == [
        naam for naam, _, _ in VASTE_KAARTLAGEN
    ]
