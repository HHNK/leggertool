"""Tests bij de herstellen van ticket #40 (netwerk en debietverdeling).

Rapport: ``docs/plannen/onderzoek-impact/40-netwerk-en-debietverdeling.md``.
"""

from legger.core import redirect_flows_to_main_branches as redirect
from legger.core.network import Definitions
from legger.tests.netwerk_opbouw import bouw_netwerk


class _Lijn:
    """Lijn met alleen een id, voor de nepknopen hieronder."""

    def __init__(self, oid):
        """Maak de lijn.

        Parameters
        ----------
        oid : int
            Id van het hydrovak.
        """
        self.id = oid


class _Knoop:
    """Knoop met vaste in- en uitgaande lijnen, zoals ``re_distribute_flow`` die teruggeeft."""

    def __init__(self, incoming, outgoing):
        """Maak de knoop.

        Parameters
        ----------
        incoming, outgoing : list of int
            Ids van de inkomende en uitgaande lijnen.
        """
        self._incoming = [_Lijn(oid) for oid in incoming]
        self._outgoing = [_Lijn(oid) for oid in outgoing]

    def incoming(self):
        """Geef de inkomende lijnen.

        Returns
        -------
        list of _Lijn
        """
        return self._incoming

    def outgoing(self):
        """Geef de uitgaande lijnen.

        Returns
        -------
        list of _Lijn
        """
        return self._outgoing


def _nep_network(uitkomst, aanroepen):
    """Maak een vervanger van ``Network`` met een vaste uitkomst van ``re_distribute_flow``.

    Parameters
    ----------
    uitkomst : tuple of (bool, list)
        Wat ``re_distribute_flow`` teruggeeft.
    aanroepen : list
        Hierin komen de namen van de aangeroepen methoden.

    Returns
    -------
    type
        Klasse met dezelfde methoden als ``Network`` die ``redirect_flows`` gebruikt.
    """

    class NepNetwork:
        """Vervanger van ``Network`` zonder database."""

        def __init__(self, path):
            """Onthoud niets; het pad wordt niet gebruikt."""

        def build_graph_tables(self):
            """Noteer de aanroep."""
            aanroepen.append("build_graph_tables")

        def force_direction(self, **kwargs):
            """Noteer de aanroep."""
            aanroepen.append("force_direction")

        def re_distribute_flow(self, attempt=0):
            """Noteer de aanroep en geef de vaste uitkomst.

            Returns
            -------
            tuple of (bool, list)
            """
            aanroepen.append("re_distribute_flow")
            return uitkomst

        def save_network_values(self):
            """Noteer de aanroep."""
            aanroepen.append("save_network_values")

    return NepNetwork


# punt 66: waarschuwing met "stroomrichting aanpasbaar"


def test_66_waarschuwing_als_herverdeling_met_geforceerde_richting_vastloopt(monkeypatch):
    aanroepen = []
    monkeypatch.setattr(redirect, "Network", _nep_network((False, [_Knoop([11], [12, 13])]), aanroepen))

    waarschuwing = redirect.redirect_flows("nep.sqlite", change_flow_direction=True)

    assert waarschuwing is not None
    assert "Herverdeling is niet geheel gelukt" in waarschuwing
    assert "debiet=null" in waarschuwing
    for oid in ("11", "12", "13"):
        assert oid in waarschuwing
    assert "met 'stroomrichting aanpasbaar'" not in waarschuwing
    assert aanroepen[-1] == "save_network_values"


def test_66_geen_waarschuwing_zonder_beginknopen(monkeypatch):
    """``(False, [])`` betekent "geen beginknopen": er blijft niets zonder debiet."""
    aanroepen = []
    monkeypatch.setattr(redirect, "Network", _nep_network((False, []), aanroepen))

    assert redirect.redirect_flows("nep.sqlite", change_flow_direction=True) is None


def test_66_geen_waarschuwing_als_herverdeling_lukt(monkeypatch):
    aanroepen = []
    monkeypatch.setattr(redirect, "Network", _nep_network((True, []), aanroepen))

    assert redirect.redirect_flows("nep.sqlite", change_flow_direction=True) is None
    assert aanroepen == ["build_graph_tables", "force_direction", "re_distribute_flow", "save_network_values"]


def test_66_andere_tak_houdt_dezelfde_tekst(monkeypatch):
    aanroepen = []
    monkeypatch.setattr(redirect, "Network", _nep_network((False, [_Knoop([21], [22])]), aanroepen))

    waarschuwing = redirect.redirect_flows("nep.sqlite", change_flow_direction=False)

    assert waarschuwing.startswith("Herverdeling is niet geheel gelukt")
    assert "met 'stroomrichting aanpasbaar' een oplossing geven" in waarschuwing
    assert "Delen zonder oplossing omvatten in ieder geval de volgende hydroobjecten: " in waarschuwing
    assert set(waarschuwing.rsplit(": ", 1)[1].split(", ")) == {"21", "22"}


# punt 75: lijn met 3Di-debiet precies 0 tegen de boom in

S, A, B = (0, 0), (1, 0), (1, 1)


def _lijn(oid, van, naar, debiet, categorie):
    """Beschrijf een lijn voor ``bouw_netwerk``.

    Parameters
    ----------
    oid : int
        Id van de lijn.
    van, naar : tuple of (float, float)
        Begin- en eindpunt van de geometrie.
    debiet : float or None
        3Di-debiet; positief stroomt van ``van`` naar ``naar``.
    categorie : int
        Categorie van de watergang; 1 is primair.

    Returns
    -------
    dict
    """
    return {
        "id": oid,
        "debiet": debiet,
        "direction": 1,
        "categorieoppwaterlichaam": categorie,
        "geometry": (van, naar),
    }


def test_75_lijn_met_debiet_nul_tegen_de_boom_in_wordt_omgedraaid():
    r"""Lijn 2 (A naar B, debiet 0,0) ligt in de boom als route van B via A naar startknoop S.

    ::

        S <-1(5,0)- A
         ^          |
          \         2(0,0)
           3(1,0)   v
            \------ B

    Lijn 3 is categorie 2, dus B wordt in de primaire fasen alleen via lijn 2 bereikt. Na
    ``force_direction`` hoort lijn 2 omgedraaid te zijn en in de modus ``FORCED`` van B naar A te
    stromen, net als bij een positief debiet.
    """
    network = bouw_netwerk([_lijn(1, A, S, 5.0, 1), _lijn(2, A, B, 0.0, 1), _lijn(3, B, S, 1.0, 2)])

    tree = network.force_direction()

    lines = {line.id: line for line in network.graph.lines}
    knopen = {node.point: node for node in network.graph.nodes}
    assert tree[knopen[B].nr][0] == lines[2].nr
    assert lines[2].forced_direction
    assert lines[2].reversed
    assert lines[2].inflow_node(Definitions.FORCED) is knopen[B]
    assert lines[2].outflow_node(Definitions.FORCED) is knopen[A]
