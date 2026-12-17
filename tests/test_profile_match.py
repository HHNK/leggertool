import sqlite3
import unittest

from legger.sql_models.legger_database import load_spatialite
from legger.tests.volledig import volledig_bestand, werkkopie
from legger.utils.profile_match_a import doe_profinprof, maaktabellen

BRONBESTAND = "test_spatialite_output_with_theoretical_profiles.sqlite"


class TestProfileMatch(unittest.TestCase):
    @volledig_bestand(BRONBESTAND)
    def test_all_together(self):
        # de test schrijft naar de database: werk op een kopie
        self.legger_db = werkkopie(self, BRONBESTAND)

        con_legger = load_spatialite(self.legger_db)

        maaktabellen(con_legger.cursor())
        con_legger.commit()
        doe_profinprof(con_legger.cursor(), con_legger.cursor())
        con_legger.commit()
