"""Legt het gedrag van de hele rekenketen vast op de kleine testset.

De keten wordt één keer uitgevoerd op een nieuw opgebouwde testdatabase. Na de opbouw en na
elke stap wordt vergeleken wat er in de tabellen en views is veranderd met de
referentie-uitkomsten in ``tests/testset/referentie/``.

Een verschil betekent dat het gedrag is veranderd. Is dat de bedoeling, werk de referenties
dan bij met ``pixi run referentie-bijwerken`` en beoordeel het verschil in git; anders is
het een fout.
"""

import difflib
import os

import pytest

from legger.tests.testset_opbouw import REFERENTIE, bouw_testdatabase, lees_invoer, stappen, voer_keten_uit

BIJWERKEN = os.environ.get("LEGGER_REFERENTIE_BIJWERKEN") == "1"


def referentiebestanden():
    """Geef de namen van de bestaande referentiebestanden.

    Returns
    -------
    list of str
        Bestandsnamen relatief aan ``tests/testset/referentie/``, gesorteerd.
    """
    return sorted(path.relative_to(REFERENTIE).as_posix() for path in REFERENTIE.glob("*/*.jsonl"))


@pytest.fixture(scope="module")
def uitkomsten(tmp_path_factory):
    """Bouw de testdatabase op, voer de keten uit en geef de uitkomsten per bestand."""
    path = bouw_testdatabase(tmp_path_factory.mktemp("keten") / "testset.sqlite")
    result = voer_keten_uit(path)

    if BIJWERKEN:
        for name in referentiebestanden():
            if name not in result:
                (REFERENTIE / name).unlink()
        for name, content in result.items():
            target = REFERENTIE / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")
    return result


def test_testset_bestaat_uit_drie_peilvakken():
    levels = sorted({row["streefpeil"] for row in lees_invoer("hydroobject")})

    assert levels == [-1.9, -1.45, -1.2]
    assert len(lees_invoer("hydroobject")) == 64
    assert len(lees_invoer("kenmerken")) == 64


def test_elke_stap_heeft_referenties():
    mappen = {name.split("/")[0] for name in referentiebestanden()}

    assert mappen == {"00_opbouw"} | {stap for stap, _ in stappen()}


def test_zelfde_bestanden_als_referentie(uitkomsten):
    assert sorted(uitkomsten) == referentiebestanden()


@pytest.mark.parametrize("name", referentiebestanden())
def test_uitkomst_gelijk_aan_referentie(uitkomsten, name):
    expected = (REFERENTIE / name).read_text(encoding="utf-8")
    actual = uitkomsten.get(name, "")

    if actual != expected:
        diff = list(
            difflib.unified_diff(
                expected.splitlines(), actual.splitlines(), "referentie", "uitkomst", lineterm="", n=0
            )
        )
        pytest.fail(f"{name} wijkt af van de referentie ({len(diff)} regels):\n" + "\n".join(diff[:40]), pytrace=False)
