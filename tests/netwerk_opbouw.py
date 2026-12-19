"""Opbouw van kleine theoretische netwerken voor de tests.

De netwerken zijn overgenomen uit de oude tests ``tests/test_network.py`` en
``tests/test_gradient.py`` (beide verwijderd), in dezelfde beschrijving: per lijn een id, debiet, richting,
categorie en een geometrie van twee punten.
"""

import math

from legger.core.network import Graph, Line, Network, Node


def bouw_netwerk(rows):
    """Bouw een netwerk in het geheugen op uit een lijst met lijnbeschrijvingen.

    Parameters
    ----------
    rows : list of dict
        Per lijn de sleutels ``id``, ``debiet``, ``direction`` (1: van het eerste naar het
        tweede punt van de geometrie, 2: andersom), ``categorieoppwaterlichaam`` en
        ``geometry`` (twee punten). Optioneel ``streefpeil`` en ``verhang``.

    Returns
    -------
    legger.utils.network.Network
        Netwerk zonder database; de knopen zijn genummerd vanaf 100 in volgorde van
        voorkomen, de lengte van een lijn is de afstand tussen de twee punten.
    """
    points = {}
    lines = []
    for row in rows:
        start, end = row["geometry"]
        if row["direction"] == 2:
            start, end = end, start
        for point in (start, end):
            points.setdefault(point, 100 + len(points))
        lines.append(
            Line(
                oid=row["id"],
                startnode_id=points[start],
                endnode_id=points[end],
                category=row["categorieoppwaterlichaam"],
                length=math.dist(start, end),
                debiet_3di=row["debiet"],
                debiet=row["debiet"],
                debiet_modified=None,
                target_level=row.get("streefpeil"),
                soort_vak=None,
                duiker_count=None,
                verhang=row.get("verhang"),
            )
        )
    nodes = [Node(oid=oid, point=point) for point, oid in points.items()]
    return Network("", graph=Graph(nodes=nodes, lines=lines))
