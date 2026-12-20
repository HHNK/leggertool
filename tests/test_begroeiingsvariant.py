"""Test op de knop die de geselecteerde hydrovakken een begroeiingsvariant geeft."""

from types import SimpleNamespace

from qgis.core import QgsFeature, QgsVectorLayer

from legger.gui.tools.set_begroeiingsvariant import SetBegroeiingsvariant


def maak_laag(velden):
    laag = QgsVectorLayer(f"LineString?crs=EPSG:28992&{velden}", "aanwijzen", "memory")
    features = [QgsFeature(laag.fields()) for _ in range(3)]
    laag.dataProvider().addFeatures(features)
    return laag


def maak_knop(lagen):
    iface = SimpleNamespace(layerTreeView=lambda: SimpleNamespace(selectedLayers=lambda: lagen))
    root_tool = SimpleNamespace(polderDatasourceChanged=SimpleNamespace(connect=lambda functie: None))
    return SetBegroeiingsvariant(iface, root_tool)


def test_begroeiingsvariant_op_geselecteerde_hydrovakken(qgis_app):
    laag = maak_laag("field=begroeiingsvariant_id:integer")
    ids = sorted(feature.id() for feature in laag.getFeatures())
    laag.selectByIds(ids[:2])

    maak_knop([laag]).attach_variant(variant_id=2)

    waarden = {feature.id(): feature["begroeiingsvariant_id"] for feature in laag.getFeatures()}
    assert [waarden[i] for i in ids[:2]] == [2, 2]
    assert waarden[ids[2]] != 2
    assert not laag.isEditable()


def test_laag_zonder_begroeiingsvariant_blijft_ongewijzigd(qgis_app):
    laag = maak_laag("field=code:string")
    laag.selectAll()

    maak_knop([laag]).attach_variant(variant_id=2)

    assert not laag.isEditable()


def test_laag_in_bewerking_blijft_ongewijzigd(qgis_app):
    laag = maak_laag("field=begroeiingsvariant_id:integer")
    laag.selectAll()
    laag.startEditing()

    maak_knop([laag]).attach_variant(variant_id=2)

    # de bewerking van de gebruiker loopt door en er is niets gewijzigd
    assert laag.isEditable()
    assert not laag.isModified()
    assert [
        feature["begroeiingsvariant_id"] for feature in laag.getFeatures() if feature["begroeiingsvariant_id"] == 2
    ] == []
    laag.rollBack()
