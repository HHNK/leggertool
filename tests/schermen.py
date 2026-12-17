"""Vergelijk een venster met de vastgelegde referentie.

Van elk venster staat de inhoud als tekst in ``tests/testset/referentie/schermen/`` (zie
``tests/schermtekst.py``), met daarnaast een schermafbeelding voor visuele controle. De
tekst wordt automatisch vergeleken. De afbeelding wordt alleen geschreven bij
``pixi run referentie-bijwerken`` en alleen als de tekst is veranderd; lettertypen verschillen per systeem, dus afbeeldingen van
een ander systeem zijn niet punt voor punt gelijk.
"""

import datetime
import difflib
import json
import os
from pathlib import Path

import pytest
from qgis.PyQt.QtWidgets import QApplication

from legger.core.version import get_version
from legger.tests.schermtekst import scherm_als_tekst
from legger.tests.testset_opbouw import REFERENTIE

SCHERMEN = REFERENTIE / "schermen"
BIJWERKEN = os.environ.get("LEGGER_REFERENTIE_BIJWERKEN") == "1"


def toon(widget, size=None):
    """Toon een venster (zonder scherm) op een vaste grootte en verwerk de openstaande gebeurtenissen.

    Parameters
    ----------
    widget : QWidget
        Het venster.
    size : tuple of (int, int), optional
        Breedte en hoogte in pixels.
    """
    if size:
        widget.resize(*size)
    widget.show()
    QApplication.processEvents()


def scherm_tekst(widget, vervang=None):
    """Geef de inhoud van een venster als tekst, zonder gegevens die per run verschillen.

    Parameters
    ----------
    widget : QWidget
        Het venster.
    vervang : dict, optional
        Teksten die per run verschillen (zoals het pad van de testdatabase) met hun vervanging.

    Returns
    -------
    str
        De tekst; versienummer en datum van vandaag zijn vervangen door ``<versie>`` en ``<vandaag>``.
    """
    QApplication.processEvents()
    tekst = scherm_als_tekst(widget)
    vervang = dict(vervang or {})
    # in de tekst staan waarden als JSON; een Windows-pad heeft daar dubbele backslashes
    vervang.update({json.dumps(str(old))[1:-1]: new for old, new in vervang.items()})
    vervang[get_version()] = "<versie>"
    vervang[datetime.date.today().strftime("%d-%m-%Y")] = "<vandaag>"
    for old, new in sorted(vervang.items(), key=lambda item: -len(str(item[0]))):
        tekst = tekst.replace(str(old), new)
    return tekst


def vergelijk_scherm(widget, name, vervang=None):
    """Vergelijk de inhoud van een venster met de referentie ``schermen/<name>.txt``.

    Parameters
    ----------
    widget : QWidget
        Het venster.
    name : str
        Naam van het scherm; ook de bestandsnaam van de referentie.
    vervang : dict, optional
        Teksten die per run verschillen met hun vervanging.
    """
    actual = scherm_tekst(widget, vervang)
    target = SCHERMEN / f"{name}.txt"

    # voor een vergelijking op het oog: LEGGER_SCHERMAFBEELDINGEN=<map> bewaart van elk scherm een afbeelding
    if os.environ.get("LEGGER_SCHERMAFBEELDINGEN"):
        folder = Path(os.environ["LEGGER_SCHERMAFBEELDINGEN"])
        folder.mkdir(parents=True, exist_ok=True)
        widget.grab().save(str(folder / f"{name}.png"))

    if BIJWERKEN:
        SCHERMEN.mkdir(parents=True, exist_ok=True)
        image = SCHERMEN / f"{name}.png"
        # de afbeelding alleen vernieuwen als de inhoud is veranderd, anders wijzigt elke run de bestanden
        if not image.exists() or not target.exists() or target.read_text(encoding="utf-8") != actual:
            widget.grab().save(str(image))
        target.write_text(actual, encoding="utf-8", newline="\n")
        return

    assert target.exists(), f"referentie schermen/{name}.txt ontbreekt; draai pixi run referentie-bijwerken"
    expected = target.read_text(encoding="utf-8")
    if actual != expected:
        diff = list(
            difflib.unified_diff(expected.splitlines(), actual.splitlines(), "referentie", "scherm", lineterm="", n=0)
        )
        pytest.fail(
            f"scherm {name} wijkt af van de referentie ({len(diff)} regels):\n" + "\n".join(diff[:40]), pytrace=False
        )
