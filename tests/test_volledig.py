"""Rekenketen op volledige leggerdatabases uit ``tests/data_lokaal/`` (buiten git).

Draait met ``pixi run test-volledig``. De test slaagt als de keten zonder fout doorloopt en
schrijft per database de rekentijd per stap en een controlesom per tabel weg; zie
``tests/volledig.py``.
"""

import shutil

import pytest

from legger.tests.volledig import schrijf_uitkomst, voer_keten_uit_met_tijden, volledige_bestanden


@pytest.mark.volledig
@pytest.mark.parametrize("database", volledige_bestanden(), ids=lambda path: path.stem)
def test_keten_op_volledige_database(database, tmp_path, qgis_app):
    werkkopie = str(shutil.copy(database, tmp_path / database.name))

    stappen = voer_keten_uit_met_tijden(werkkopie)
    bestand = schrijf_uitkomst(database, stappen)

    for stap in stappen:
        print(f"{database.stem} {stap['stap']}: {stap['seconden']} s {stap.get('fout', '')}")
    print(f"uitkomst: {bestand}")
    assert [stap["fout"] for stap in stappen if "fout" in stap] == []
