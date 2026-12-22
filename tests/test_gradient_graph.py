"""Tests voor verhang en herverdeling van debiet op kleine theoretische netwerken.

De netwerken en de verwachte uitkomsten voor het verhang komen uit de oude test
``tests/test_gradient.py``, die voor een niet meer bestaande netwerkklasse was geschreven en is
verwijderd (git-geschiedenis).
"""

import unittest

from legger.core.calc_gradient import calc_gradient_for_network
from legger.tests.netwerk_opbouw import bouw_netwerk

EENVOUDIG_NETWERK = [
    {
        "id": 1,
        "streefpeil": 1,
        "debiet": 1.5,
        "verhang": 2,
        "direction": 1,
        "categorieoppwaterlichaam": 1,
        "geometry": [(0, 1000), (0, 0)],
    },
    {
        "id": 2,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 2000), (0, 1000)],
    },
    {
        "id": 3,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": None,
        "geometry": [(1000, 1000), (0, 1000)],
    },
    {
        "id": 4,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 1,
        "geometry": [(0, 3000), (0, 2000)],
    },
    {
        "id": 5,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 3,
        "geometry": [(0, 4000), (0, 3000)],
    },
]

NETWERK_MET_LUS = [
    {
        "id": 1,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 1000), (0, 0)],
    },
    {
        "id": 2,
        "streefpeil": 1,
        "debiet": 0.8,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 2000), (0, 1000)],
    },
    {
        "id": 3,
        "streefpeil": 1,
        "debiet": 1.2,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 3000), (0, 2000)],
    },
    {
        "id": 4,
        "streefpeil": 1,
        "debiet": 1.0,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 4000), (0, 3000)],
    },
    {
        "id": 5,
        "streefpeil": 1,
        "debiet": 0.4,
        "verhang": 1,
        "direction": 2,
        "categorieoppwaterlichaam": 1,
        "geometry": [(1000, 1000), (0, 1000)],
    },
    {
        "id": 6,
        "streefpeil": 1,
        "debiet": 1.2,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 1,
        "geometry": [(1000, 1000), (1000, 0)],
    },
    {
        "id": 7,
        "streefpeil": 1,
        "debiet": 1.4,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 1,
        "geometry": [(1000, 0), (0, 0)],
    },
    {
        "id": 8,
        "streefpeil": 1,
        "debiet": 0.6,
        "verhang": 1,
        "direction": 1,
        "categorieoppwaterlichaam": 2,
        "geometry": [(0, 2000), (1000, 1000)],
    },
    {
        "id": 9,
        "streefpeil": 1,
        "debiet": 2.6,
        "verhang": 1,
        "direction": 2,
        "categorieoppwaterlichaam": 1,
        "geometry": [(0, -1000), (0, 0)],
    },
]


def tot_verhang_per_lijn(rows):
    """Bereken het totale verhang per lijn voor een netwerkbeschrijving.

    Parameters
    ----------
    rows : list of dict
        Lijnbeschrijvingen, zie ``bouw_netwerk``.

    Returns
    -------
    dict
        Totaal verhang per lijn-id.
    """
    network = bouw_netwerk(rows)
    calc_gradient_for_network(network)
    return {line.id: line.tot_verhang for line in network.graph.lines}


class TestGradientCalculationGraph(unittest.TestCase):
    def test_simple_network(self):
        """
        network:
              o
              |
              3
              |
              v
        o <-1- o <-2- o <-4- o <-5- o
        """
        tot_verhang = tot_verhang_per_lijn(EENVOUDIG_NETWERK)

        self.assertEqual(tot_verhang[1], 0.02)
        self.assertEqual(tot_verhang[3], 0.03)
        self.assertEqual(tot_verhang[5], 0.05)

    def test_change_streefpeil(self):
        """
        network:
              o
              |
              3
              |
              v
        o <-1- o <-2- o ||<-4- o <-5- o
        """
        rows = [row.copy() for row in EENVOUDIG_NETWERK]
        rows[3]["streefpeil"] = 2
        rows[4]["streefpeil"] = 2

        tot_verhang = tot_verhang_per_lijn(rows)

        self.assertEqual(tot_verhang[1], 0.02)
        self.assertEqual(tot_verhang[3], 0.03)
        self.assertEqual(tot_verhang[4], 0.01)
        self.assertEqual(tot_verhang[5], 0.02)

    def test_rerouting_of_flow(self):
        r"""Netwerk met lus.

        ::

                    o <-1(6)- o <-----
                    |         ^       2(8)
                    1(7)      1(5)     \
                    v         |         \
          o <-1(9)- o <-2(1)- o <-2(2)- o <-2(3)- o <-2(4)- o
        """
        tot_verhang = tot_verhang_per_lijn(NETWERK_MET_LUS)

        self.assertEqual(tot_verhang[2], 0.03)
        self.assertEqual(tot_verhang[3], 0.04)
        self.assertAlmostEqual(tot_verhang[8], 0.04414, 5)


class TestHerverdelingHuidigGedrag(unittest.TestCase):
    """Legt het huidige gedrag van de herverdeling van debiet vast.

    De uitkomsten wijken af van de oude test ``test_rerouting_of_flow`` in
    ``tests/test_network.py`` (verwijderd, zie de git-geschiedenis) en hangen af van de volgorde van de lijnen; zie
    docs/plannen/bevindingen.md, punt 11. Deze test bewaakt alleen dat de refactor het
    gedrag niet verandert en zegt niets over de juistheid van de uitkomst.
    """

    def herverdeel(self, rows):
        network = bouw_netwerk(rows)
        network.force_direction()
        success, left_overs = network.re_distribute_flow()
        self.assertTrue(success)
        self.assertListEqual([], left_overs)
        return {line.id: line for line in network.graph.lines}

    def test_herverdeling_lijn_9_achteraan(self):
        lines = self.herverdeel(NETWERK_MET_LUS)

        expected = {1: 1e-07, 2: 0.8, 3: 1.2, 4: 1.0, 5: 1.4, 6: 2.2, 7: 2.4, 8: 0.6, 9: 1e-07}
        for oid, debiet in expected.items():
            self.assertAlmostEqual(lines[oid].debiet_modified, debiet, 9, msg=f"lijn {oid}")
        self.assertListEqual([9], [oid for oid, line in lines.items() if line.reversed])
        self.assertListEqual([9], [oid for oid, line in lines.items() if line.forced_direction])

    def test_herverdeling_lijn_9_vooraan(self):
        lines = self.herverdeel([NETWERK_MET_LUS[8]] + NETWERK_MET_LUS[:8])

        expected = {1: 1e-07, 2: 1e-07, 3: 1.2, 4: 1.0, 5: 0.6, 6: 0.8, 7: 1.0, 8: 1e-07, 9: 1.2000001}
        for oid, debiet in expected.items():
            self.assertAlmostEqual(lines[oid].debiet_modified, debiet, 9, msg=f"lijn {oid}")
        self.assertListEqual([8], [oid for oid, line in lines.items() if line.reversed])
        self.assertListEqual([8], [oid for oid, line in lines.items() if line.forced_direction])
