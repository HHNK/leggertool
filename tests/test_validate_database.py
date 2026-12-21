import sqlite3
import unittest
from unittest import mock

from legger.core import validate_database as vd


class TestDeriveLevels(unittest.TestCase):
    def test_single_missing_takes_level_of_neighbours(self):
        levels = {1: -1.45, 2: None, 3: -1.45}
        derived, undetermined = vd.derive_levels(levels, {2: [1, 3]})

        self.assertEqual(derived, {2: -1.45})
        self.assertEqual(undetermined, set())

    def test_group_of_missing_is_filled_as_a_whole(self):
        # 1(-1.45) - 2 - 3 - 4, alleen 2 grenst aan een bekend peil
        levels = {1: -1.45, 2: None, 3: None, 4: None}
        neighbours = {2: [1, 3], 3: [2, 4], 4: [3]}

        derived, undetermined = vd.derive_levels(levels, neighbours)

        self.assertEqual(derived, {2: -1.45, 3: -1.45, 4: -1.45})
        self.assertEqual(undetermined, set())

    def test_group_on_level_border_stays_empty(self):
        # 1(-1.45) - 2 - 3 - 4(-1.60): peilgrens ergens in de groep
        levels = {1: -1.45, 2: None, 3: None, 4: -1.60}
        neighbours = {2: [1, 3], 3: [2, 4]}

        derived, undetermined = vd.derive_levels(levels, neighbours)

        self.assertEqual(derived, {})
        self.assertEqual(undetermined, {2, 3})

    def test_group_without_known_neighbours_stays_empty(self):
        levels = {1: None, 2: None}

        derived, undetermined = vd.derive_levels(levels, {1: [2], 2: [1]})

        self.assertEqual(derived, {})
        self.assertEqual(undetermined, {1, 2})

    def test_separate_groups_get_their_own_level(self):
        levels = {1: -1.45, 2: None, 3: -2.70, 4: None}

        derived, undetermined = vd.derive_levels(levels, {2: [1], 4: [3]})

        self.assertEqual(derived, {2: -1.45, 4: -2.70})

    def test_nothing_missing(self):
        self.assertEqual(vd.derive_levels({1: -1.0, 2: -1.0}, {}), ({}, set()))


class TestFillAndValidate(unittest.TestCase):
    def setUp(self):
        # zonder spatialite: de buren worden in de tests zelf opgegeven
        self.con = sqlite3.connect(":memory:")
        self.con.executescript("""
            CREATE TABLE hydroobject (id INTEGER PRIMARY KEY, code TEXT,
                streefpeil FLOAT, zomerpeil FLOAT, debiet FLOAT);
            CREATE TABLE kenmerken (id INTEGER PRIMARY KEY, hydro_id INTEGER,
                soort_vak INTEGER, breedte FLOAT);
            CREATE TABLE varianten (id TEXT PRIMARY KEY, hydro_id INTEGER);
            INSERT INTO hydroobject VALUES (1, 'A-1', -1.45, -1.45, 0.1);
            INSERT INTO hydroobject VALUES (2, 'A-2', NULL, NULL, 0.1);
            INSERT INTO hydroobject VALUES (3, 'A-3', -1.60, -1.50, 0.1);
            INSERT INTO hydroobject VALUES (4, 'A-4', NULL, -1.50, 0.1);
            INSERT INTO kenmerken VALUES (1, 1, NULL, 2.0), (2, 2, NULL, 2.0),
                                         (3, 3, NULL, 2.0), (4, 4, NULL, 2.0);
            INSERT INTO varianten VALUES ('v1', 1), ('v2', 2), ('v3', 3), ('v4', 4);
        """)
        # 2 grenst alleen aan 1; 4 grenst aan 1 en 3 (peilgrens)
        self.neighbours = {2: [1], 4: [1, 3]}
        patcher = mock.patch.object(
            vd,
            "get_neighbours",
            side_effect=lambda con, ids: {i: self.neighbours[i] for i in ids},
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.con.close)

    def row(self, hydro_id):
        """Haal peilen en waarschuwing van een hydrovak op.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.

        Returns
        -------
        tuple
            Streefpeil, zomerpeil en waarschuwing.
        """
        return self.con.execute(
            "SELECT streefpeil, zomerpeil, waarschuwing FROM hydroobject WHERE id = ?",
            (hydro_id,),
        ).fetchone()

    def test_fill_writes_level_and_warning(self):
        vd.fill_missing_levels(self.con)

        self.assertEqual(
            self.row(2),
            (
                -1.45,
                -1.45,
                "streefpeil en zomerpeil aangenomen op basis van aanliggende hydrovakken",
            ),
        )

    def test_level_border_is_not_filled(self):
        result = vd.fill_missing_levels(self.con)

        self.assertEqual(self.row(4), (None, -1.50, None))
        self.assertEqual(result["streefpeil"]["undetermined"], {4})

    def test_existing_values_are_untouched(self):
        vd.fill_missing_levels(self.con)

        self.assertEqual(self.row(1), (-1.45, -1.45, None))
        self.assertEqual(self.row(3), (-1.60, -1.50, None))

    def test_fill_twice_gives_same_result(self):
        vd.fill_missing_levels(self.con)
        first = [self.row(i) for i in (1, 2, 3, 4)]

        vd.fill_missing_levels(self.con)

        self.assertEqual([self.row(i) for i in (1, 2, 3, 4)], first)

    def test_bestaande_waarschuwing_blijft_staan_als_melding_er_al_in_staat(self):
        # punt 72: het peil is na een eerdere afleiding weer leeg en wordt opnieuw afgeleid
        melding = "streefpeil en zomerpeil aangenomen op basis van aanliggende hydrovakken"
        self.con.execute("ALTER TABLE hydroobject ADD COLUMN waarschuwing VARCHAR")
        self.con.execute("UPDATE hydroobject SET waarschuwing = ? WHERE id = 2", ("handmatig nagekeken; " + melding,))

        vd.fill_missing_levels(self.con)

        self.assertEqual(self.row(2), (-1.45, -1.45, "handmatig nagekeken; " + melding))

    def test_nieuwe_melding_komt_achter_bestaande_waarschuwing(self):
        self.con.execute("ALTER TABLE hydroobject ADD COLUMN waarschuwing VARCHAR")
        self.con.execute("UPDATE hydroobject SET waarschuwing = 'handmatig nagekeken' WHERE id = 2")

        vd.fill_missing_levels(self.con)

        self.assertEqual(
            self.row(2)[2],
            "handmatig nagekeken; streefpeil en zomerpeil aangenomen op basis van aanliggende hydrovakken",
        )

    def test_zomerpeil_lager_dan_streefpeil_geeft_waarschuwing(self):
        # punt 69: hydrovak 3 krijgt een zomerpeil onder het streefpeil; 1 (gelijk) en 2 (afgeleid) niet
        self.con.execute("UPDATE hydroobject SET zomerpeil = -1.90 WHERE id = 3")

        findings = vd.validate_database(self.con)
        by_title = {f["title"]: f for f in findings}

        lager = by_title[vd.TITLE_SUMMER_BELOW_TARGET]
        self.assertEqual((lager["level"], lager["codes"]), (vd.WARNING, ["A-3"]))
        self.assertIn("inlaat", lager["hint"])

    def test_validate_reports_assumed_and_missing(self):
        findings = vd.validate_database(self.con)
        by_title = {f["title"]: f for f in findings}

        missing = by_title["Hydrovakken zonder streefpeil, niet af te leiden uit aanliggende hydrovakken"]
        assumed = by_title["Hydrovakken met een aangenomen peil (zie kolom 'waarschuwing')"]
        self.assertEqual((missing["level"], missing["codes"]), (vd.ERROR, ["A-4"]))
        self.assertEqual((assumed["level"], assumed["codes"]), (vd.WARNING, ["A-2"]))
        self.assertEqual(len(findings), 2)

    def test_validate_without_fill_changes_nothing(self):
        findings = vd.validate_database(self.con, fill=False)

        self.assertEqual(self.row(2), (None, None, None))
        self.assertEqual(findings[0]["codes"], ["A-2", "A-4"])

    def test_report_and_summary(self):
        findings = vd.validate_database(self.con)

        self.assertIn("A-4", vd.format_report(findings))
        self.assertIn("aangenomen peil", vd.summarize(findings))
        self.assertEqual(vd.summarize([]), "geen bijzonderheden gevonden")


if __name__ == "__main__":
    unittest.main()
