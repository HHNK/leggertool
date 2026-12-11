import datetime
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from legger.sql_models.legger import GeselecteerdeProfielen
from legger.utils.selected_profile import set_selected_variant


class TestSetSelectedVariant(unittest.TestCase):
    def setUp(self):
        # alleen de tabel 'geselecteerd'; de andere tabellen hebben spatialite nodig
        engine = create_engine("sqlite://")
        GeselecteerdeProfielen.__table__.create(engine)
        self.session = sessionmaker(bind=engine)()
        self.t1 = datetime.datetime(2026, 1, 1, 12, 0, 0)
        self.t2 = datetime.datetime(2026, 2, 2, 12, 0, 0)

    def tearDown(self):
        self.session.close()

    def get_row(self, hydro_id):
        """Haal de rij van een hydrovak op uit ``geselecteerd``.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.

        Returns
        -------
        GeselecteerdeProfielen or None
            De rij, of None als het hydrovak geen keuze heeft.
        """
        return (
            self.session.query(GeselecteerdeProfielen)
            .filter(GeselecteerdeProfielen.hydro_id == hydro_id)
            .first()
        )

    def test_creates_row_when_missing(self):
        old = set_selected_variant(self.session, 1, "a", self.t1)
        self.session.commit()

        self.assertEqual(old, {"variant_id": None, "selected_on": None})
        row = self.get_row(1)
        self.assertEqual(row.variant_id, "a")
        self.assertEqual(row.selected_on, self.t1)

    def test_updates_existing_row(self):
        set_selected_variant(self.session, 1, "a", self.t1)
        self.session.commit()

        old = set_selected_variant(self.session, 1, "b", self.t2)
        self.session.commit()

        self.assertEqual(old, {"variant_id": "a", "selected_on": self.t1})
        self.assertEqual(self.session.query(GeselecteerdeProfielen).count(), 1)
        row = self.get_row(1)
        self.assertEqual(row.variant_id, "b")
        self.assertEqual(row.selected_on, self.t2)

    def test_none_deletes_row(self):
        set_selected_variant(self.session, 1, "a", self.t1)
        self.session.commit()

        old = set_selected_variant(self.session, 1, None, None)
        self.session.commit()

        self.assertEqual(old, {"variant_id": "a", "selected_on": self.t1})
        self.assertIsNone(self.get_row(1))

    def test_none_without_row_is_harmless(self):
        old = set_selected_variant(self.session, 1, None, None)
        self.session.commit()

        self.assertEqual(old, {"variant_id": None, "selected_on": None})
        self.assertIsNone(self.get_row(1))

    def test_restore_after_delete(self):
        """wissen gevolgd door undo: de rij moet terugkomen in de database"""
        set_selected_variant(self.session, 1, "a", self.t1)
        self.session.commit()
        old = set_selected_variant(self.session, 1, None, None)
        self.session.commit()

        set_selected_variant(self.session, 1, old["variant_id"], old["selected_on"])
        self.session.commit()

        row = self.get_row(1)
        self.assertEqual(row.variant_id, "a")
        self.assertEqual(row.selected_on, self.t1)

    def test_other_hydrovak_is_untouched(self):
        set_selected_variant(self.session, 1, "a", self.t1)
        set_selected_variant(self.session, 2, "b", self.t1)
        self.session.commit()

        set_selected_variant(self.session, 1, None, None)
        self.session.commit()

        self.assertEqual(self.get_row(2).variant_id, "b")


if __name__ == "__main__":
    unittest.main()
