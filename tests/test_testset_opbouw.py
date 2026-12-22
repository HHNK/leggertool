"""Tests voor de hulpfuncties waarmee de rekenketen met de referenties wordt vergeleken."""

from legger.tests.testset_opbouw import verschil_in_regels


def test_gewijzigde_regel_is_vervallen_en_nieuw():
    assert verschil_in_regels(["a", "b", "c"], ["a", "B", "c", "d"]) == (["b"], ["B", "d"])


def test_ongewijzigde_regels_geven_geen_verschil():
    assert verschil_in_regels(["a", "a", "b"], ["a", "b", "a"]) == ([], [])


def test_dubbele_rij_erbij_is_een_verschil():
    # bevindingen, punt 121: met een vergelijking op verzamelingen bleef dit onopgemerkt
    assert verschil_in_regels(["a", "b"], ["a", "a", "b"]) == ([], ["a"])


def test_dubbele_rij_die_enkel_wordt_is_een_verschil():
    assert verschil_in_regels(["a", "a", "b"], ["a", "b"]) == (["a"], [])
