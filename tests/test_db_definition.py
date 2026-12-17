import unittest

from legger.sql_models.legger import HydroObject
from legger.sql_models.legger_database import LeggerDatabase
from legger.tests.volledig import DATA_LOKAAL, volledig_bestand


class TestReadTdiResults(unittest.TestCase):
    def setUp(self):
        self.legger_db = str(DATA_LOKAAL / "test_spatialite_with_matchprof.sqlite")

    @volledig_bestand("test_spatialite_with_matchprof.sqlite")
    def test_with_query(self):
        db = LeggerDatabase(self.legger_db)
        session = db.get_session()

        hydro_object = session.query(HydroObject).filter_by(id=1).first()
        hydro_objects = session.query(HydroObject).filter(HydroObject.id.in_([])).all()

        self.assertIsNotNone(hydro_object)
