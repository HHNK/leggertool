"""Hulpmiddelen voor tests op volledige databasebestanden.

De volledige bestanden zijn te groot voor git. Een ontwikkelaar zet ze zelf in
``tests/data_lokaal/``; ontbreekt een bestand, dan wordt de test overgeslagen. Deze tests
draaien met ``pixi run test-volledig`` en horen niet bij de gewone ``pixi run test``.
"""

import shutil
import tempfile
import unittest
from pathlib import Path

import pytest

DATA_LOKAAL = Path(__file__).parent / "data_lokaal"


def volledig_bestand(name):
    """Markeer een test als test op een volledig bestand uit ``tests/data_lokaal/``.

    Parameters
    ----------
    name : str
        Bestandsnaam binnen ``tests/data_lokaal/``.

    Returns
    -------
    callable
        Decorator die de markering ``volledig`` zet en de test overslaat als het bestand
        ontbreekt.
    """

    def decorator(test):
        skip = unittest.skipUnless((DATA_LOKAAL / name).exists(), f"tests/data_lokaal/{name} ontbreekt")
        return pytest.mark.volledig(skip(test))

    return decorator


def werkkopie(testcase, name):
    """Kopieer een volledig bestand naar een tijdelijke map die na de test wordt opgeruimd.

    Parameters
    ----------
    testcase : unittest.TestCase
        De test die de kopie gebruikt.
    name : str
        Bestandsnaam binnen ``tests/data_lokaal/``.

    Returns
    -------
    str
        Pad van de kopie.
    """
    test_dir = tempfile.mkdtemp(prefix="legger_test_")
    testcase.addCleanup(shutil.rmtree, test_dir, ignore_errors=True)
    return shutil.copy(DATA_LOKAAL / name, test_dir)
