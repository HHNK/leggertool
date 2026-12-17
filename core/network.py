# -*- coding: utf-8 -*-
"""Rekenkern van het netwerk van hydrovakken.

Bevat de graaf van hydrovakken (``Line``) en knopen (``Node``) in ``Graph`` en de klasse
``Network``, die de graaf uit de leggerdatabase opbouwt, de stroomrichting bepaalt
(``force_direction``), de debieten herverdeelt naar de hoofdwatergangen
(``re_distribute_flow``) en de uitkomst terugschrijft naar de database.
"""

import logging
from typing import List

from legger.db.spatialite import load_spatialite

DISTANCE_PROPERTER_NR = 0
FEAT_ID_PROPERTER_NR = 1

min_flow = 0.0000001

logger = logging.getLogger(__name__)


def merge_dicts(x, y):
    """Voeg twee dictionaries samen tot een nieuwe dictionary.

    Stamt uit de tijd van Python 2; in Python 3 kan dit met ``{**x, **y}``.

    Parameters
    ----------
    x : dict
        Eerste dictionary; wordt gekopieerd en niet gewijzigd.
    y : dict
        Tweede dictionary; bij gelijke sleutels gaat de waarde uit ``y`` voor.

    Returns
    -------
    dict
        Nieuwe dictionary met de inhoud van ``x`` en ``y``.
    """
    z = x.copy()
    z.update(y)
    return z


class Definitions(object):
    """Namen van de modi waarin debiet en stroomrichting worden gelezen.

    De klassen ``Line``, ``Node`` en ``Graph`` erven hiervan, zodat de modi ook via een
    object bereikbaar zijn (bijvoorbeeld ``line.DEBIET_DB``).

    Attributes
    ----------
    DEBIET_3DI : str
        Het debiet uit 3Di (``Line.debiet_3di``).
    DEBIET_CORRECTED : str
        Het herverdeelde debiet (``Line.debiet_modified``).
    FORCED : str
        Het debiet uit 3Di, waarbij een lijn met ``forced_direction`` altijd in de
        vastgelegde richting (van beginknoop naar eindknoop) stroomt, ook bij een negatief debiet.
    DEBIET_DB : str
        Het debiet uit de database (``Line.debiet_db``, kolom ``hydroobject.debiet``).
    """

    DEBIET_3DI = "3di"
    DEBIET_CORRECTED = "corrected"
    FORCED = "forced"
    DEBIET_DB = "db"


class Line(Definitions):
    """Lijn in de graaf: één hydrovak tussen een beginknoop en een eindknoop.

    De vastgelegde richting loopt van beginknoop naar eindknoop. Een positief debiet (of geen
    debiet) stroomt in die richting, een negatief debiet er tegenin.

    Parameters
    ----------
    oid : int
        Id van het hydrovak (``hydroobject.id``).
    startnode_id : int
        Id van de beginknoop.
    endnode_id : int
        Id van de eindknoop.
    category : int or None
        Categorie van de watergang (``categorieoppwaterlichaam``); 1 is primair.
    length : float
        Lengte van het hydrovak in meters; 0 voor een pseudovak.
    debiet_3di : float or None
        Debiet uit 3Di; negatief als het tegen de vastgelegde richting in stroomt.
    debiet : float or None
        Debiet uit de database; wordt bewaard als ``debiet_db``.
    debiet_modified : float or None
        Herverdeeld debiet; ``None`` zolang het niet is bepaald.
    target_level : float or None
        Streefpeil van het hydrovak.
    soort_vak : int or None
        Soort vak uit de tabel ``kenmerken`` (3 is kunstwerkvak, 4 is pseudovak).
    duiker_count : int or None
        Aantal duikers in het hydrovak.
    verhang : float or None
        Verhang van de geselecteerde profielvariant.
    has_startnode : bool, optional
        Of het hydrovak handmatig als eindpunt is geselecteerd (``eindpunt_geselecteerd``).
        ``Graph`` neemt de uitstroomknoop van zo'n lijn op als handmatige startknoop.
    **extra
        Overige gegevens; komen in ``extra_data`` terecht.

    Attributes
    ----------
    graph : Graph or None
        De graaf waar de lijn bij hoort; gezet door ``Graph``.
    nr : int or None
        Volgnummer (index) van de lijn in ``Graph.lines``; gezet door ``Graph``.
    startnode_nr, endnode_nr : int or None
        Volgnummers van de begin- en eindknoop in ``Graph.nodes``; gezet door ``Graph``.
    surplus : float or None
        Tekort aan debiet dat bij het herverdelen is doorgeschoven naar deze lijn.
    tot_verhang : float or None
        Opgeteld verhang vanaf het eindpunt; gevuld door ``core.calc_gradient``.
    reversed : bool
        Of de lijn ten opzichte van de database is omgedraaid met ``reverse``.
    forced_direction : bool
        Of de stroomrichting door ``Network.force_direction`` is opgelegd.
    ignore : bool
        Of ``Network.force_direction`` de lijn overslaat.
    is_start_arc : bool
        Wordt hier nergens gezet (staat altijd op ``False``); volgens het commentaar kan dit weg.
    extra_data : dict
        Extra gegevens, waaronder ``weight`` en ``tree_end`` uit ``Network.force_direction``.

    Notes
    -----
    ``Network.graph`` geeft bij het aanmaken ``nr=...`` mee. Dat is geen eigen parameter en komt
    dus in ``extra_data`` terecht; het attribuut ``nr`` wordt pas door ``Graph`` gezet.
    """

    def __init__(
        self,
        oid,
        startnode_id,
        endnode_id,
        category,
        length,
        debiet_3di,
        debiet,
        debiet_modified,
        target_level,
        soort_vak,
        duiker_count,
        verhang,
        has_startnode=False,
        **extra,
    ):
        self.graph = None
        self.nr = None
        self.id = oid
        self.startnode_id = startnode_id
        self.endnode_id = endnode_id
        self.startnode_nr = None
        self.endnode_nr = None
        self.has_startnode = has_startnode

        self.category = category
        self.length = length
        self.target_level = target_level
        self.soort_vak = soort_vak
        self.debiet_3di = debiet_3di
        self.debiet_db = debiet
        self.debiet_modified = debiet_modified
        self.surplus = None
        self.verhang = verhang
        self.duiker_count = duiker_count

        self.tot_verhang = None

        self.reversed = False
        self.forced_direction = False

        # ignore to only redirect flow for part
        self.ignore = False

        # kan weg
        self.is_start_arc = False

        self.extra_data = {**extra}

    def __str__(self):
        """Geef de lijn weer als ``"<id beginknoop> - <id eindknoop>"``."""
        return f"{self.startnode_id} - {self.endnode_id}"

    def start_node(self):
        """Geef de beginknoop van de lijn.

        Returns
        -------
        Node
            De knoop met volgnummer ``startnode_nr``.
        """
        return self.graph.node(self.startnode_nr)

    def end_node(self):
        """Geef de eindknoop van de lijn.

        Returns
        -------
        Node
            De knoop met volgnummer ``endnode_nr``.
        """
        return self.graph.node(self.endnode_nr)

    def debiet(self, modus=Definitions.DEBIET_3DI):
        """Geef het debiet van de lijn in de gevraagde modus.

        Parameters
        ----------
        modus : str, optional
            ``DEBIET_CORRECTED`` geeft ``debiet_modified``, ``DEBIET_DB`` geeft ``debiet_db``;
            elke andere waarde (ook ``FORCED``) geeft ``debiet_3di``.

        Returns
        -------
        float or None
            Het debiet; negatief als het tegen de vastgelegde richting in stroomt.
        """
        if modus == Definitions.DEBIET_CORRECTED:
            return self.debiet_modified
        elif modus == Definitions.DEBIET_DB:
            return self.debiet_db
        else:
            return self.debiet_3di

    def set_debiet_modified(self, debiet, surplus=None):
        """Zet het herverdeelde debiet en het doorgeschoven tekort van de lijn.

        Het teken volgt de richting van het 3Di-debiet: is ``debiet_3di`` negatief en is de
        richting niet opgelegd (``forced_direction``), dan wordt het debiet negatief opgeslagen,
        anders positief.

        Parameters
        ----------
        debiet : float or None
            Het nieuwe debiet; alleen de absolute waarde wordt gebruikt. ``None`` wist het debiet.
        surplus : float or None, optional
            Tekort aan debiet dat op deze lijn wordt geboekt; overschrijft altijd ``self.surplus``.
        """
        self.surplus = surplus
        if debiet is None:
            self.debiet_modified = debiet
        elif self.debiet_3di is not None and self.debiet_3di < 0 and not self.forced_direction:
            self.debiet_modified = -abs(debiet)
        else:
            self.debiet_modified = abs(debiet)

    def inflow_node(self, modus=Definitions.DEBIET_3DI):
        """Geef de knoop waar het water de lijn instroomt (bovenstroomse kant).

        Parameters
        ----------
        modus : str, optional
            Modus waarin het debiet wordt gelezen, zie ``Definitions``.

        Returns
        -------
        Node
            De beginknoop als het debiet ontbreekt of niet negatief is, of als de modus ``FORCED``
            is en de richting is opgelegd; anders de eindknoop.
        """
        if (
            self.debiet(modus) is None
            or self.debiet(modus) >= 0
            or (modus == Definitions.FORCED and self.forced_direction)
        ):
            return self.graph.node(self.startnode_nr)
        else:
            return self.graph.node(self.endnode_nr)

    def outflow_node(self, modus=Definitions.DEBIET_3DI):
        """Geef de knoop waar het water de lijn uitstroomt (benedenstroomse kant).

        Parameters
        ----------
        modus : str, optional
            Modus waarin het debiet wordt gelezen, zie ``Definitions``.

        Returns
        -------
        Node
            De eindknoop als het debiet ontbreekt of niet negatief is, of als de modus ``FORCED``
            is en de richting is opgelegd; anders de beginknoop.
        """
        if (
            self.debiet(modus) is None
            or self.debiet(modus) >= 0
            or (modus == Definitions.FORCED and self.forced_direction)
        ):
            return self.graph.node(self.endnode_nr)
        else:
            return self.graph.node(self.startnode_nr)

    def weight(self):
        """Geef een routeringsgewicht dat meestromen met het 3Di-debiet goedkoop maakt.

        Returns
        -------
        float
            De lengte als het 3Di-debiet ontbreekt, de lengte gedeeld door 5 bij een positief
            debiet en de lengte maal 5 in de overige gevallen (negatief of nul).

        Notes
        -----
        Wordt binnen de plugin nergens aangeroepen; ``Network.force_direction`` rekent met eigen
        factoren.
        """
        if self.debiet_3di is None:
            return self.length
        elif self.debiet_3di > 0:
            return self.length / 5
        else:  # self.debiet_3di < 0:
            return self.length * 5

    def weight_rev(self):
        """Geef een routeringsgewicht dat tegen het 3Di-debiet in lopen goedkoop maakt.

        Returns
        -------
        float
            De lengte als het 3Di-debiet ontbreekt, de lengte maal 5 bij een positief debiet en
            de lengte gedeeld door 5 in de overige gevallen (negatief of nul).

        Notes
        -----
        Wordt binnen de plugin nergens aangeroepen.
        """
        if self.debiet_3di is None:
            return self.length
        elif self.debiet_3di > 0:
            return self.length * 5
        else:  # self.debiet_3di < 0:
            return self.length / 5

    def reverse(self):
        """Draai de vastgelegde richting van de lijn om.

        Wisselt begin- en eindknoop (id en volgnummer), keert het teken om van ``debiet_3di``,
        ``debiet_modified`` en ``debiet_db`` voor zover gevuld, werkt de lijsten met inkomende en
        uitgaande lijnen van beide knopen bij en klapt de vlag ``reversed`` om. Het water blijft
        dus dezelfde kant op stromen; alleen de definitie van de lijn draait.
        """
        self.reversed = not self.reversed
        if self.debiet_3di is not None:
            self.debiet_3di = -self.debiet_3di
        if self.debiet_modified is not None:
            self.debiet_modified = -self.debiet_modified
        if self.debiet_db is not None:
            self.debiet_db = -self.debiet_db

        start_node = self.start_node()
        end_node = self.end_node()

        # remove links on nodes on both sides
        start_node.outgoing_nrs = [nr for nr in start_node.outgoing_nrs if nr != self.nr]
        end_node.incoming_nrs = [nr for nr in end_node.incoming_nrs if nr != self.nr]

        # switch
        self.startnode_id, self.endnode_id = self.endnode_id, self.startnode_id
        self.startnode_nr, self.endnode_nr = self.endnode_nr, self.startnode_nr
        start_node, end_node = end_node, start_node

        # add links on nodes on both sides
        start_node.outgoing_nrs.append(self.nr)
        end_node.incoming_nrs.append(self.nr)


class Node(Definitions):
    """Knoop in de graaf: een punt waar hydrovakken beginnen of eindigen.

    Parameters
    ----------
    oid : int
        Id van de knoop (``graph_nodes.id``).
    point : tuple of float
        Coördinaten ``(x, y)`` van de knoop.
    **extra
        Wordt geaccepteerd maar niet gebruikt of bewaard.

    Attributes
    ----------
    graph : Graph or None
        De graaf waar de knoop bij hoort; gezet door ``Graph``.
    nr : int or None
        Volgnummer (index) van de knoop in ``Graph.nodes``; gezet door ``Graph``.
    min_category : int
        Laagste categorie van de aangesloten lijnen; 999 zolang er geen lijn met een categorie
        is aangesloten. Gevuld door ``Graph``.
    incoming_nrs : list of int
        Volgnummers van de lijnen die deze knoop als eindknoop hebben.
    outgoing_nrs : list of int
        Volgnummers van de lijnen die deze knoop als beginknoop hebben.

    Notes
    -----
    ``Network.graph`` geeft bij het aanmaken ``nr=...`` mee; dat valt in ``**extra`` en wordt
    genegeerd. Het attribuut ``nr`` wordt pas door ``Graph`` gezet.
    """

    def __init__(self, oid, point, **extra):
        self.graph = None
        self.nr = None
        self.id = oid

        self.min_category = 999

        self.point = point

        self.incoming_nrs = []
        self.outgoing_nrs = []

    def __str__(self):
        """Geef het id van de knoop als tekst."""
        return f"{self.id}"

    def incoming(self):
        """Geef de lijnen die deze knoop als eindknoop hebben, ongeacht de stroomrichting.

        Returns
        -------
        list of Line
            De lijnen uit ``incoming_nrs``.
        """
        return [self.graph.line(nr) for nr in self.incoming_nrs]

    def outgoing(self):
        """Geef de lijnen die deze knoop als beginknoop hebben, ongeacht de stroomrichting.

        Returns
        -------
        list of Line
            De lijnen uit ``outgoing_nrs``.
        """
        return [self.graph.line(nr) for nr in self.outgoing_nrs]

    def waterbalance(self, modus=Definitions.DEBIET_3DI):
        """Bereken de waterbalans van de knoop: uitstromend min instromend debiet.

        Parameters
        ----------
        modus : str, optional
            Modus voor richting en debiet, zie ``flow``.

        Returns
        -------
        float
            ``outflow_debiet - inflow_debiet`` uit ``flow``. Positief betekent dat er op de knoop
            water bijkomt.
        """
        flow = self.flow(modus)

        return flow.get("outflow_debiet") - flow.get("inflow_debiet")

    def inflow(self, modus=Definitions.DEBIET_3DI, include_nones=False):
        """Geef de lijnen waarover water naar deze knoop toe stroomt.

        Een inkomende lijn telt mee als het debiet ontbreekt of niet negatief is, of als de modus
        ``FORCED`` is en de richting van de lijn is opgelegd. Een uitgaande lijn telt mee als het
        debiet negatief is (en bij ``FORCED`` de richting niet is opgelegd).

        Parameters
        ----------
        modus : str, optional
            Modus waarin het debiet wordt gelezen, zie ``Definitions``.
        include_nones : bool, optional
            Neem ook uitgaande lijnen zonder debiet mee. Inkomende lijnen zonder debiet tellen
            altijd mee.

        Returns
        -------
        list of Line
            De instromende lijnen: eerst de inkomende, dan de uitgaande.
        """
        out = []
        forced = modus == Definitions.FORCED
        for line in self.incoming():
            flow = line.debiet(modus)
            if flow is None or flow >= 0.0 or (forced and line.forced_direction):
                # keep defined direction
                out.append(line)
        for line in self.outgoing():
            flow = line.debiet(modus)
            if include_nones and flow is None:
                out.append(line)
            elif flow is not None and flow < 0.0 and (not forced or not line.forced_direction):
                out.append(line)
        return out

    def outflow(self, modus=Definitions.DEBIET_3DI, include_nones=False):
        """Geef de lijnen waarover water van deze knoop af stroomt.

        Een uitgaande lijn telt mee als het debiet ontbreekt of niet negatief is, of als de modus
        ``FORCED`` is en de richting van de lijn is opgelegd. Een inkomende lijn telt mee als het
        debiet negatief is (en bij ``FORCED`` de richting niet is opgelegd).

        Parameters
        ----------
        modus : str, optional
            Modus waarin het debiet wordt gelezen, zie ``Definitions``.
        include_nones : bool, optional
            Neem ook inkomende lijnen zonder debiet mee. Uitgaande lijnen zonder debiet tellen
            altijd mee.

        Returns
        -------
        list of Line
            De uitstromende lijnen: eerst de uitgaande, dan de inkomende.
        """
        out = []
        forced = modus == Definitions.FORCED
        for line in self.outgoing():
            flow = line.debiet(modus)
            if flow is None or flow >= 0.0 or (forced and line.forced_direction):
                # keep defined direction
                out.append(line)
        for line in self.incoming():
            flow = line.debiet(modus)
            if include_nones and flow is None:
                out.append(line)
            if flow is not None and flow < 0.0 and (not forced or not line.forced_direction):
                out.append(line)
        return out

    def flow(self, modus=Definitions.DEBIET_3DI):
        """Tel de in- en uitstromende lijnen van de knoop en hun debiet.

        Parameters
        ----------
        modus : str, optional
            Modus die bepaalt welke lijnen in- en uitstromend zijn (zie ``inflow`` en ``outflow``).
            Bij ``DEBIET_CORRECTED`` wordt ``debiet_modified`` opgeteld, bij elke andere modus
            ``debiet_3di``.

        Returns
        -------
        dict
            Met de sleutels ``inflow_nr`` en ``outflow_nr`` (aantal lijnen) en ``inflow_debiet``
            en ``outflow_debiet`` (som van de absolute debieten; een ontbrekend debiet telt als 0).

        Notes
        -----
        Ook bij ``DEBIET_DB`` wordt ``debiet_3di`` opgeteld, terwijl de richting dan wel uit
        ``debiet_db`` komt.
        """
        inflow = self.inflow(modus)
        outflow = self.outflow(modus)

        if modus == Definitions.DEBIET_CORRECTED:
            field = "debiet_modified"
        else:
            field = "debiet_3di"

        return {
            "inflow_nr": len(inflow),
            "outflow_nr": len(outflow),
            "inflow_debiet": sum([(abs(getattr(l, field)) if getattr(l, field) is not None else 0) for l in inflow]),
            "outflow_debiet": sum([(abs(getattr(l, field)) if getattr(l, field) is not None else 0) for l in outflow]),
        }

    def flow_modified(self):
        """Geef ``flow`` met als modus de tekst ``"debiet_modified"``.

        Returns
        -------
        dict
            Zie ``flow``.

        Notes
        -----
        ``"debiet_modified"`` is geen modus uit ``Definitions`` (``DEBIET_CORRECTED`` is
        ``"corrected"``). ``flow`` valt daardoor terug op ``debiet_3di``, zodat de uitkomst gelijk
        is aan ``flow()`` in de modus ``DEBIET_3DI`` en niet het herverdeelde debiet bevat. Wordt
        binnen de plugin nergens aangeroepen.
        """
        return self.flow("debiet_modified")


class Graph(Definitions):
    """Gerichte graaf van knopen en lijnen (hydrovakken).

    Bij het aanmaken krijgt elke knoop en elke lijn een volgnummer (de index in de lijst) en een
    verwijzing naar de graaf. Elke lijn wordt op id aan zijn begin- en eindknoop gekoppeld, de
    knopen krijgen hun lijsten met uitgaande en inkomende lijnen en ``min_category`` wordt
    bijgewerkt met de categorie van de lijn. Van elke lijn met ``has_startnode`` komt de
    uitstroomknoop (op basis van het 3Di-debiet) in ``manual_startnodes``.

    Parameters
    ----------
    nodes : list of Node
        De knopen van de graaf.
    lines : list of Line
        De lijnen van de graaf; ``startnode_id`` en ``endnode_id`` moeten in ``nodes`` voorkomen.

    Attributes
    ----------
    nodes : list of Node
        De knopen; de index is het volgnummer ``Node.nr``.
    lines : list of Line
        De lijnen; de index is het volgnummer ``Line.nr``.
    manual_startnodes : list of Node
        Handmatig gekozen startknopen (eindpunten van het netwerk), zonder dubbelen.

    Raises
    ------
    KeyError
        Als een lijn naar een knoop-id verwijst dat niet in ``nodes`` voorkomt.
    """

    def __init__(self, nodes: List[Node], lines: List[Line]):
        self.nodes = nodes
        self.lines = lines

        self.manual_startnodes = []

        # set nr and update links
        for nr, node in enumerate(self.nodes):
            node.nr = nr
            node.graph = self
        for nr, line in enumerate(self.lines):
            line.nr = nr
            line.graph = self

        nodes_dict = {node.id: node for node in nodes}

        for line in lines:
            start_node = nodes_dict[line.startnode_id]
            start_node: Node
            line.startnode_nr = start_node.nr
            start_node.outgoing_nrs.append(line.nr)

            end_node = nodes_dict[line.endnode_id]
            end_node: Node
            line.endnode_nr = end_node.nr
            end_node.incoming_nrs.append(line.nr)

            start_node.min_category = (
                min(start_node.min_category, line.category) if line.category is not None else start_node.min_category
            )
            end_node.min_category = (
                min(end_node.min_category, line.category) if line.category is not None else end_node.min_category
            )

            if line.has_startnode:
                self.manual_startnodes.append(line.outflow_node())
        self.manual_startnodes = list(set(self.manual_startnodes))

    def node(self, nr) -> Node:
        """Geef de knoop met het gegeven volgnummer.

        Parameters
        ----------
        nr : int
            Index in ``nodes``.

        Returns
        -------
        Node
            De knoop op die index.
        """
        return self.nodes[nr]

    def line(self, nr) -> Line:
        """Geef de lijn met het gegeven volgnummer.

        Parameters
        ----------
        nr : int
            Index in ``lines``. Een negatieve index telt vanaf het einde van de lijst.

        Returns
        -------
        Line
            De lijn op die index.
        """
        return self.lines[nr]

    def correct_direction_on_debiet_3di(self):
        """Draai elke lijn met een negatief 3Di-debiet om, zodat alle 3Di-debieten niet negatief zijn."""
        for line in self.lines:
            if line.debiet_3di is not None and line.debiet_3di < 0:
                line.reverse()

    def correct_direction_on_debiet_modified(self):
        """Draai elke lijn met een negatief herverdeeld debiet om."""
        for line in self.lines:
            if line.debiet_modified is not None and line.debiet_modified < 0:
                line.reverse()

    def get_startnodes(self, modus=Definitions.DEBIET_3DI, ignore_manual=False) -> List[Node]:
        """Geef de startknopen: de benedenstroomse eindpunten van het netwerk.

        Zijn er handmatige startknopen en mogen die gebruikt worden, dan worden alleen die
        teruggegeven. Anders zijn het alle knopen zonder uitstromende lijn.

        Parameters
        ----------
        modus : str, optional
            Modus waarin de stroomrichting wordt gelezen, zie ``Definitions``.
        ignore_manual : bool, optional
            Sla de handmatige startknopen over en bepaal de startknopen altijd uit de stroomrichting.

        Returns
        -------
        list of Node
            De startknopen.
        """
        if not ignore_manual and len(self.manual_startnodes) > 0:
            return self.manual_startnodes
        start_nodes = []
        for node in self.nodes:
            if len(node.outflow(modus)) == 0:
                start_nodes.append(node)
        return start_nodes

    def get_endnodes(self, modus=Definitions.DEBIET_3DI) -> List[Node]:
        """Geef de eindknopen: de bovenstroomse uiteinden, knopen zonder instromende lijn.

        Parameters
        ----------
        modus : str, optional
            Modus waarin de stroomrichting wordt gelezen, zie ``Definitions``.

        Returns
        -------
        list of Node
            De knopen waarvoor ``Node.inflow`` leeg is.
        """
        end_nodes = []
        for node in self.nodes:
            if len(node.inflow(modus)) == 0:
                end_nodes.append(node)
        return end_nodes

    def get_endnodes_of_unknown(self, modus=Definitions.DEBIET_3DI) -> List[Node]:
        """Geef de bovenstroomse randknopen van het deel waarvan het herverdeelde debiet nog ontbreekt.

        Een knoop hoort erbij als minstens één uitstromende lijn nog geen ``debiet_modified``
        heeft, en de knoop geen instromende lijnen heeft of van alle instromende lijnen het
        ``debiet_modified`` al bekend is.

        Parameters
        ----------
        modus : str, optional
            Modus waarin de stroomrichting wordt gelezen, zie ``Definitions``.

        Returns
        -------
        list of Node
            De knopen van waaruit ``Network.re_distribute_flow`` kan beginnen.
        """
        end_nodes = []
        for node in self.nodes:
            if any([l.debiet_modified is None for l in node.outflow(modus)]):
                if len(node.inflow(modus)) == 0 or all([l.debiet_modified is not None for l in node.inflow(modus)]):
                    end_nodes.append(node)
        return end_nodes


class Network(object):
    """Netwerk van hydrovakken met de netwerkfuncties die de leggertool nodig heeft.

    Bouwt uit de leggerdatabase een gerichte graaf (``Graph``) van hydrovakken en knopen, bepaalt
    de stroomrichting (``force_direction``), herverdeelt de debieten naar de hoofdwatergangen
    (``re_distribute_flow``) en schrijft de uitkomst terug (``save_network_values``).

    Parameters
    ----------
    spatialite_path : str
        Pad naar de leggerdatabase (SpatiaLite).
    graph : Graph, optional
        Kant-en-klare graaf. Zonder deze parameter wordt de graaf bij het eerste gebruik van
        ``graph`` uit de database gelezen.
    full_line_layer : QgsVectorLayer, optional
        Laag met de hydrovakken met hun oorspronkelijke geometrie (met tussenpunten).
    virtual_tree_layer : QgsVectorLayer, optional
        Laag waarin de actieve boom wordt getoond.
    endpoint_layer : QgsVectorLayer, optional
        Laag waarin de eindpunten van de boom worden getoond.
    id_field : str, optional
        Naam van het veld waarmee objecten worden geïdentificeerd.

    Attributes
    ----------
    start_arcs : list of dict or None
        Startlijnen van de boom; gevuld door ``TreeNetwork.build_tree``.
    start_arc_tree : int or None
        Volgnummer van de gekozen startlijn; gezet door ``TreeNetwork.set_tree_start_arc``.
    arc_tree : dict or None
        Boomgegevens per lijn, in de vorm ``{line_nr: hydrovak}``; gevuld door
        ``TreeNetwork.build_tree``.

    Notes
    -----
    De drie lagen en ``id_field`` worden in deze klasse alleen bewaard; ``id_field`` wordt verder
    nergens gelezen en de lagen worden gebruikt door ``legger.gui.network_tree.TreeNetwork``. De
    oude docstring noemde ook ``line_layer``, ``director`` en ``distance_properter``; die
    parameters bestaan niet meer.
    """

    # todo:
    #     - move virtual_layer and endpoint_layer outside this class

    def __init__(
        self,
        spatialite_path,
        graph=None,
        full_line_layer=None,
        virtual_tree_layer=None,
        endpoint_layer=None,
        id_field="id",
    ):

        self.spatialite_path = spatialite_path

        self._cursor = None

        self._graph = graph

        # init class attributes
        self.start_arcs = None  # list of dicts with arc_nr, point (x, y), list childs, parent
        self.start_arc_tree = None
        self.arc_tree = None  # dictionary with tree data in format {[arc_nr]: {**arc_data}}

        self.full_line_layer = full_line_layer
        self._virtual_tree_layer = virtual_tree_layer
        self._endpoint_layer = endpoint_layer
        self.id_field = id_field

    @property
    def db_cursor(self):
        """Cursor op de leggerdatabase; de verbinding wordt bij het eerste gebruik geopend.

        Returns
        -------
        sqlite3.Cursor
            Cursor op de verbinding die ``load_spatialite`` voor ``spatialite_path`` teruggeeft.
            Dezelfde cursor wordt bij elk volgend gebruik hergebruikt.
        """
        if not self._cursor:
            con_legger = load_spatialite(self.spatialite_path)
            self._cursor = con_legger.cursor()

        return self._cursor

    def save_network_values(self):
        """Schrijf de uitkomst van het netwerk terug naar de leggerdatabase.

        Per hydrovak wordt in ``hydroobject`` gezet:

        - ``eindpunt_potentieel``: of de uitstroomknoop van de lijn (op basis van het 3Di-debiet)
          een startknoop van de graaf is;
        - ``geforceerd_omgedraaid``: de vlag ``forced_direction``;
        - ``routing_gewicht``: het gewicht uit ``force_direction`` (``extra_data["weight"]``);
        - ``debiet_aangepast``: ``debiet_modified``, met omgekeerd teken als de lijn is omgedraaid,
          zodat het weer bij de richting van de geometrie in de database past;
        - ``debiet``: ``debiet_opgelegd`` als dat gevuld is, anders de uitkomst van de lokale
          functie ``final_debiet``.

        Per knoop komt in ``graph_nodes`` de waterbalans op basis van het 3Di-debiet (``org_wb``),
        die op basis van het herverdeelde debiet (``new_wb``) en het verschil (``wb_diff``).
        Daarna worden de laagstatistieken van ``hydroobject`` bijgewerkt en volgt een commit.
        """
        start_nodes = [n.id for n in self.graph.get_startnodes(modus=Definitions.DEBIET_3DI)]

        def final_debiet(line):
            """Bepaal het debiet dat voor een lijn in ``hydroobject.debiet`` komt.

            Parameters
            ----------
            line : Line
                De lijn waarvoor het debiet wordt bepaald.

            Returns
            -------
            float or None
                ``None`` als ``debiet_modified`` ontbreekt. Anders voor categorie 1 de grootste
                van de absolute waarden van ``debiet_3di`` en ``debiet_modified``, en voor de
                overige categorieën de absolute waarde van ``debiet_modified``. Het teken is
                positief als ``debiet_modified`` niet negatief is bij een niet-omgedraaide lijn
                of negatief bij een omgedraaide lijn; anders negatief.
            """
            is_positive = (
                line.debiet_modified is None
                or (line.reversed and line.debiet_modified < 0)
                or (not line.reversed and line.debiet_modified >= 0)
            )

            if is_positive:
                if line.category == 1:
                    return (
                        max(abs(line.debiet_3di or 0), abs(line.debiet_modified or 0))
                        if line.debiet_modified is not None
                        else None
                    )
                else:
                    return abs(line.debiet_modified) if line.debiet_modified is not None else None
            else:
                if line.category == 1:
                    return (
                        -max(abs(line.debiet_3di or 0), abs(line.debiet_modified or 0))
                        if line.debiet_modified is not None
                        else None
                    )
                else:
                    return -abs(line.debiet_modified) if line.debiet_modified is not None else None

        self.db_cursor.executemany(
            """
            UPDATE hydroobject SET
                eindpunt_potentieel=?,
                geforceerd_omgedraaid=?,
                routing_gewicht=?,
                debiet_aangepast=?,
                debiet=COALESCE(debiet_opgelegd, ?)
            WHERE 
                id=?      
        """,
            [
                (
                    l.outflow_node().id in start_nodes,
                    l.forced_direction,
                    l.extra_data.get("weight"),
                    -l.debiet_modified if l.debiet_modified is not None and l.reversed else l.debiet_modified,
                    final_debiet(l),
                    l.id,
                )
                for l in self.graph.lines
            ],
        )

        self.db_cursor.executemany(
            """
            UPDATE graph_nodes SET
                org_wb=?,
                new_wb=?
            WHERE 
                id=?      
        """,
            [
                (
                    n.waterbalance(modus=Definitions.DEBIET_3DI),
                    n.waterbalance(modus=Definitions.DEBIET_CORRECTED),
                    n.id,
                )
                for n in self.graph.nodes
            ],
        )

        self.db_cursor.execute("""
                    UPDATE graph_nodes 
                    SET
                        wb_diff= (org_wb - new_wb)      
                """)

        self.db_cursor.execute("""SELECT UpdateLayerStatistics(\'hydroobject\');""")
        self.db_cursor.connection.commit()

    def build_graph_tables(self):
        """Maak in de leggerdatabase de tabellen ``graph_nodes`` en ``graph_lines`` opnieuw aan.

        Van elk hydrovak in ``hydroobject`` worden het begin- en eindpunt van de geometrie
        genomen. Punten met exact dezelfde geometrie worden samengevoegd tot één knoop in
        ``graph_nodes`` (met de kolommen ``org_wb``, ``new_wb`` en ``wb_diff`` op 0.0, en
        geregistreerd als puntgeometrie in EPSG:28992). ``graph_lines`` krijgt per hydrovak het
        id van de begin- en eindknoop en hun coördinaten. Bestaande tabellen worden eerst
        verwijderd; de tijdelijke tabel ``tmp_line_nodes`` wordt opgeruimd en de database wordt
        afgesloten met ``VACUUM``.
        """
        self.db_cursor.executescript("""
        -- maak alle begin en eindpunten
            DROP TABLE IF EXISTS tmp_line_nodes;

            CREATE TABLE tmp_line_nodes AS
            SELECT ROW_NUMBER() OVER (ORDER BY hydro_id, type DESC) as id, line_nodes.*
            FROM
            (SELECT id || 's' as ids, id as hydro_id, 'start' as type,  ST_Startpoint(GEOMETRY) AS geometry
                FROM hydroobject
                UNION ALL
                SELECT id || 'e' as ids, id as hydro_id, 'eind' as type,  ST_Endpoint(GEOMETRY) AS geometry
                FROM hydroobject) AS line_nodes;

            -- registreer de geometry (alleen bij debuggen)
            --SELECT RecoverGeometryColumn( 'tmp_line_nodes' , 'geometry' , 28992 , 'POINT' );

            -- combineer begin en eindpunten tot unieke punten voor elke locatie 
            DROP TABLE IF EXISTS graph_nodes;

            CREATE TABLE graph_nodes AS
            SELECT 
            ROW_NUMBER() OVER (ORDER BY id) as id, 
            geometry, 
            0.0 as org_wb, 
            0.0 as new_wb, 
            0.0 as wb_diff,
            group_concat(id) as tmp_line_node_id, group_concat(ids) as tmp_line_node_ids
            FROM
            tmp_line_nodes
            GROUP BY geometry
            ORDER BY id;

            -- registreer de geometry
            SELECT RecoverGeometryColumn( 'graph_nodes' , 'geometry' , 28992 , 'POINT' );

            -- de graph lines als verlengde van de hydrovakken
            DROP TABLE IF EXISTS graph_lines;

            CREATE TABLE graph_lines AS
            SELECT 
                ho.id as hydro_id, 
                gns.id as startnode_id, 
                gns.tmp_line_node_ids, 
                gne.id as endnode_id, 
                gne.tmp_line_node_ids,
                ST_X(gns.geometry) as startx,
                ST_Y(gns.geometry) as starty,
                ST_X(gne.geometry) as endx,
                ST_Y(gne.geometry) as endy
            FROM
            hydroobject ho
            INNER JOIN tmp_line_nodes tlns ON tlns.hydro_id =  ho.id AND tlns.type = 'start'
            INNER JOIN graph_nodes gns ON tlns.geometry = gns.geometry
            INNER JOIN tmp_line_nodes tlne ON tlne.hydro_id =  ho.id AND tlne.type = 'eind'
            INNER JOIN graph_nodes gne ON tlne.geometry = gne.geometry;

            -- ruim tijdelijke tabellen op
            DROP TABLE IF EXISTS tmp_line_nodes;
        """)
        self.db_cursor.execute("vacuum")

        return

    @property
    def graph(self):
        """De graaf van het netwerk; wordt bij het eerste gebruik uit de database gelezen.

        De knopen komen uit ``graph_nodes``. De lijnen komen uit ``graph_lines``, aangevuld met
        categorie, debiet uit 3Di, debiet, streefpeil, aantal duikers en ``eindpunt_geselecteerd``
        uit ``hydroobject``, het soort vak uit ``kenmerken`` en het verhang van de geselecteerde
        profielvariant (``geselecteerd`` en ``varianten``). Een pseudovak (``soort_vak`` 4)
        krijgt lengte 0; ``debiet_modified`` begint voor elke lijn op ``None``.

        Returns
        -------
        Graph
            De graaf; na de eerste keer steeds hetzelfde object.

        Notes
        -----
        De tabellen ``graph_nodes`` en ``graph_lines`` moeten bestaan (zie
        ``build_graph_tables``). Hydrovakken zonder rij in ``kenmerken`` vallen door de
        ``INNER JOIN`` buiten de graaf.
        """
        if self._graph is None:
            self.db_cursor.execute("""
                SELECT id, ST_X(geometry), ST_Y(geometry) FROM graph_nodes
            """)

            nodes = [Node(nr=nr, oid=r[0], point=(r[1], r[2])) for nr, r in enumerate(self.db_cursor.fetchall())]

            # pseudovak length is 0
            self.db_cursor.execute("""
                SELECT gl.hydro_id as hydro_id, gl.startnode_id, gl.endnode_id, ho.categorieoppwaterlichaam, 
                CASE WHEN kn.soort_vak = 4 THEN 0 ELSE ST_LENGTH(ho.geometry) END, ho.debiet_3di, ho.debiet, ho.streefpeil, kn.soort_vak, 
                ho.duiker_count, v.verhang, ho.eindpunt_geselecteerd
                FROM 
                    graph_lines gl
                INNER JOIN hydroobject ho ON ho.id = gl.hydro_id
                INNER JOIN kenmerken kn ON ho.id = kn.hydro_id
                LEFT OUTER JOIN geselecteerd s ON ho.id = s.hydro_id
                LEFT OUTER JOIN varianten v ON s.variant_id = v.id
            """)
            lines = [
                Line(
                    nr=nr,
                    oid=r[0],
                    startnode_id=r[1],
                    endnode_id=r[2],
                    category=r[3],
                    length=r[4],
                    debiet_3di=r[5],
                    debiet=r[6],
                    debiet_modified=None,
                    target_level=r[7],
                    soort_vak=r[8],
                    duiker_count=r[9],
                    verhang=r[10],
                    has_startnode=r[11],
                )
                for nr, r in enumerate(self.db_cursor.fetchall())
            ]

            self._graph = Graph(lines=lines, nodes=nodes)
        return self._graph

    def force_direction(
        self,
        mode=Definitions.DEBIET_3DI,
        do_reverse=True,
        ignore_manual_startnodes=False,
        start_min_category=1,
        only_without_flow=False,
        primary_forced_category=1,
    ):
        """Bepaal per knoop de route naar een startknoop en leg zo nodig de stroomrichting op.

        Vanuit de startknopen (de benedenstroomse eindpunten) wordt in fasen een boom opgebouwd:
        elke knoop krijgt de lijn waarover hij richting een startknoop afwatert en het opgetelde
        gewicht van die route. Lijnen die volgens het debiet de andere kant op stromen dan de
        boom aangeeft, krijgen ``forced_direction`` en worden zo nodig omgedraaid.

        De boom is een lijst met per knoop ``[line_nr, gewicht, bevroren, min_category]``. Elke
        fase werkt een wachtrij van ``[knoop, gewicht]`` af: de laatst toegevoegde knoop gaat er
        als eerste uit, en een buurknoop wordt bijgewerkt en opnieuw in de wachtrij gezet als het
        nieuwe gewicht (gewicht van de knoop plus factor maal lengte van de lijn) lager is dan
        het bekende gewicht. Lijnen met ``ignore`` worden in alle stappen overgeslagen.

        1. Voorbereiding. In de modus ``DEBIET_DB`` worden de parameters overschreven:
           ``do_reverse=False``, ``ignore_manual_startnodes=True``, ``start_min_category=4`` en
           ``primary_forced_category=4``. De startknopen zijn de knopen uit
           ``Graph.get_startnodes`` met ``min_category <= start_min_category``. Zij krijgen
           ``line_nr`` -1 en gewicht 0 en worden bevroren. Met ``only_without_flow`` krijgt elke
           lijn die al een ``debiet_modified`` heeft de vlag ``ignore``.
        2. Primair, met de stroom mee. Vanuit de startknopen stroomopwaarts over de instromende
           lijnen (``Node.inflow`` met ``include_nones=True``) met een categorie tot en met
           ``primary_forced_category``, naar de instroomknoop van de lijn. Factor 1, of 2 als het
           debiet ontbreekt. In deze fase wordt niet op bevroren gelet. Daarna worden alle
           bereikte knopen bevroren.
        3. Primair, geforceerd. Vanuit alle bereikte knopen met ``min_category`` 1 naar nog niet
           bevroren knopen, los van de stroomrichting: over uitgaande lijnen met een categorie
           tot en met ``primary_forced_category`` naar de eindknoop (factor 1 bij een debiet van
           nul of hoger, 3 bij een negatief debiet) en over inkomende lijnen met categorie 1 naar
           de beginknoop (factor 1 bij een debiet van nul of lager, 3 bij een positief debiet);
           factor 2 als het debiet ontbreekt. Daarna worden alle bereikte knopen bevroren.
        4. Overige categorieën, met de stroom mee. Vanuit alle bereikte knopen stroomopwaarts
           over de instromende lijnen van elke categorie naar nog niet bevroren knopen. Factor 1,
           of 2 als het debiet ontbreekt, vermenigvuldigd met 1,5 voor categorie 2 en met 2 voor
           elke andere categorie (ook 1). Daarna worden alle bereikte knopen bevroren.
        5. Overige categorieën, geforceerd. Als fase 3, maar over alle uitgaande en inkomende
           lijnen van elke categorie en met de vermenigvuldiging van fase 4.
        6. Lijnen van de boom. Voor elke knoop met een lijn in de boom krijgt die lijn het gewicht
           van de knoop in ``extra_data["weight"]``. Is de instroomknoop van de lijn niet deze
           knoop (de lijn stroomt dus niet van deze knoop af richting de startknoop), dan krijgt
           de lijn ``forced_direction``; ontbreekt het debiet of is het positief, dan wordt de
           lijn bovendien omgedraaid als ``do_reverse`` aan staat.
        7. Lijnen buiten de boom. Elke lijn die nog geen gewicht heeft, krijgt
           ``extra_data["tree_end"] = True``. Heeft de lijn een debiet, dan wordt het gewicht dat
           van zijn uitstroomknoop. Ontbreekt het debiet, dan krijgt de lijn het hoogste van de
           gewichten van zijn instroom- en uitstroomknoop; is dat het gewicht van de
           uitstroomknoop, dan krijgt de lijn ``forced_direction`` en wordt hij omgedraaid als
           ``do_reverse`` aan staat.
        8. Extra eindpunten. Alle bereikte knopen worden bevroren. Startknopen zonder lijn in de
           boom gaan met gewicht 100000 in de wachtrij, waarna fase 5 nog eens loopt en stap 6 en
           7 worden herhaald.

        Parameters
        ----------
        mode : str, optional
            Modus waarin debiet en stroomrichting worden gelezen, zie ``Definitions``.
        do_reverse : bool, optional
            Draai lijnen waarvan de richting wordt opgelegd ook echt om (``Line.reverse``). Staat
            dit uit, dan wordt alleen ``forced_direction`` gezet.
        ignore_manual_startnodes : bool, optional
            Gebruik de handmatig gekozen startknopen niet.
        start_min_category : int, optional
            Alleen knopen met een ``min_category`` tot en met deze waarde zijn startknoop.
        only_without_flow : bool, optional
            Sla lijnen over die al een ``debiet_modified`` hebben, zodat alleen de richting van de
            rest wordt bepaald.
        primary_forced_category : int, optional
            Hoogste categorie die in fase 2 en 3 als primair wordt behandeld.

        Returns
        -------
        list of list
            De boom: per knoop (op volgnummer) ``[line_nr, gewicht, bevroren, min_category]``.
            ``line_nr`` is het volgnummer van de lijn richting de startknoop, -1 voor een
            startknoop en ``None`` voor een knoop die niet is bereikt (het gewicht is dan
            ``inf``).

        Notes
        -----
        - De startknopen hebben ``line_nr`` -1. Stap 6 slaat alleen ``None`` over en haalt voor
          een startknoop dus ``Graph.line(-1)`` op: de laatste lijn van de graaf. Die lijn krijgt
          daardoor ``forced_direction`` (en wordt bij een positief of ontbrekend debiet
          omgedraaid als ``do_reverse`` aan staat), ook als zijn richting klopte.
        - De wachtrij van stap 8 blijft leeg: startknopen houden ``line_nr`` -1, omdat hun gewicht
          0 nooit wordt verbeterd. Alleen de herhaling van stap 6 en 7 heeft effect.
        - In fase 3 staat categorie 1 vast in de code voor de beginwachtrij en voor de inkomende
          lijnen; ``primary_forced_category`` geldt daar alleen voor de uitgaande lijnen.
        - Een uitgaande lijn zonder debiet die via ``include_nones`` in fase 2 en 4 meekomt,
          levert niets op: de instroomknoop van zo'n lijn is de knoop zelf.
        - De vlag ``ignore`` van ``only_without_flow`` wordt na afloop niet teruggezet.
        - De modus ``DEBIET_DB`` overschrijft vier parameters, ook als de aanroeper ze meegeeft.
        - Een lijn zonder categorie geeft in fase 2 en 3 een ``TypeError`` bij de vergelijking.
        - Er staan resten van debuggen in de code (``if line.nr == 957: a = 1`` en
          ``if True and ...``); die hebben geen effect op de uitkomst. De filter van
          ``primary_start_nodes`` is gelijk aan die van ``all_start_nodes``.
        """
        # line_nr, weight, freeze
        tree = [[None, float("inf"), False, n.min_category] for n in self.graph.nodes]

        if mode == Definitions.DEBIET_DB:
            do_reverse = False
            ignore_manual_startnodes = True
            start_min_category = 4
            primary_forced_category = 4

        # node, tot_weight
        all_start_nodes = [
            [n, 0, n.min_category]
            for n in self.graph.get_startnodes(mode, ignore_manual=ignore_manual_startnodes)
            if n.min_category <= start_min_category
        ]

        primary_start_nodes = [n[:2] for n in all_start_nodes if n[2] <= start_min_category]

        # freeze all start points
        for node, tot_weight, min_cat in all_start_nodes:
            tree[node.nr][0] = -1
            tree[node.nr][1] = tot_weight
            tree[node.nr][2] = True
            tree[node.nr][3] = min_cat

        queue = primary_start_nodes

        if only_without_flow:
            for line in self.graph.lines:
                if line.debiet_modified is not None:
                    line.ignore = True

        # first see what can be reached using the current directions or in case of None values be walking over these
        # primary weight is length and in case of none debiet 2x length
        while len(queue) > 0:
            node, tot_weight = queue.pop()
            for line in node.inflow(mode, include_nones=True):
                if line.nr == 957:
                    a = 1

                if line.ignore:
                    continue

                line: Line
                if line.category <= primary_forced_category:
                    to_node = line.inflow_node(mode)
                    if line.debiet(mode) is None:
                        factor = 2
                    else:
                        factor = 1
                    weight = tot_weight + factor * line.length
                    if weight < tree[to_node.nr][1]:
                        tree[to_node.nr][0] = line.nr
                        tree[to_node.nr][1] = weight
                        queue.append([to_node, weight])

        # freeze all values made based on connection with startnodes
        tree = [[line_nr, weight, line_nr is not None, min_cat] for line_nr, weight, freeze, min_cat in tree]

        # second, force primary not yet reached by routing
        # primary weight is length, in case of none debiet 2x length and in case of negative debiet 3x length
        # now add 'shortest' route algoritm for 'shortest' path to both flow locations
        # include all done nodes in queue
        queue = [
            [self.graph.node(node_nr), weight]
            for node_nr, [line_nr, weight, freeze, min_cat] in enumerate(tree)
            if line_nr is not None and min_cat == 1
        ]
        while len(queue) > 0:
            node, tot_weight = queue.pop()
            for line in node.outgoing():
                line: Line
                if line.ignore:
                    continue

                if line.id == 957:
                    a = 1

                if line.category <= primary_forced_category:
                    to_node = line.end_node()
                    if tree[to_node.nr][2]:
                        # freezed, so skip
                        continue
                    if line.debiet(mode) is None:
                        factor = 2
                    elif line.debiet(mode) >= 0:
                        factor = 1
                    else:
                        factor = 3
                    weight = tot_weight + factor * line.length
                    if weight < tree[to_node.nr][1]:
                        tree[to_node.nr][0] = line.nr
                        tree[to_node.nr][1] = weight
                        queue.append([to_node, weight])

            for line in node.incoming():
                line: Line
                if line.ignore:
                    continue
                if line.category == 1:
                    to_node = line.start_node()
                    if tree[to_node.nr][2]:
                        # freezed, so skip
                        continue
                    if line.debiet(mode) is None:
                        factor = 2
                    elif line.debiet(mode) <= 0:
                        factor = 1
                    else:
                        factor = 3
                    weight = tot_weight + factor * line.length
                    if weight < tree[to_node.nr][1]:
                        tree[to_node.nr][0] = line.nr
                        tree[to_node.nr][1] = weight
                        queue.append([to_node, weight])

        # freeze all values made based on connection with
        tree = [[line_nr, weight, line_nr is not None, min_cat] for line_nr, weight, freeze, min_cat in tree]

        # third, link other categories following the flow_direction.
        # category 2 weight is 1.5 X length, other categories are 2 x length
        # for debiet is none values x 2
        # include all done nodes in queue
        queue = [
            [self.graph.node(node_nr), weight]
            for node_nr, [line_nr, weight, freeze, min_cat] in enumerate(tree)
            if line_nr is not None
        ]

        while len(queue) > 0:
            node, tot_weight = queue.pop()

            for line in node.inflow(mode, include_nones=True):
                if line.ignore:
                    continue
                line: Line

                if line.nr == 957:
                    a = 1

                to_node = line.inflow_node(mode)
                if tree[to_node.nr][2]:
                    # freezed, so skip
                    continue

                if line.debiet(mode) is None:
                    factor = 2
                else:
                    factor = 1
                if line.category == 2:
                    factor *= 1.5
                else:
                    factor *= 2
                weight = tot_weight + factor * line.length
                if weight < tree[to_node.nr][1]:
                    tree[to_node.nr][0] = line.nr
                    tree[to_node.nr][1] = weight
                    queue.append([to_node, weight])

        # freeze all values made based on connection with
        tree = [[line_nr, weight, line_nr is not None, min_cat] for line_nr, weight, freeze, min_cat in tree]

        # last, force water not yet reached by routing
        # category 2 weight is 1.5 X length, other categories are 2 x length
        # for debiet is none values x 2, in case of negative debiet x 3
        # now add 'shortest' route algoritm for 'shortest' path to both flow locations
        # include all done nodes in queue
        queue = [
            [self.graph.node(node_nr), weight]
            for node_nr, [line_nr, weight, freeze, min_cat] in enumerate(tree)
            if line_nr is not None
        ]

        # additional startnodes

        while len(queue) > 0:
            node, tot_weight = queue.pop()

            for line in node.outgoing():
                if line.ignore:
                    continue
                line: Line
                to_node = line.end_node()
                if tree[to_node.nr][2]:
                    # freezed, so skip
                    continue
                if line.debiet(mode) is None:
                    factor = 2
                elif line.debiet(mode) >= 0:
                    factor = 1
                else:
                    factor = 3

                if line.category == 2:
                    factor *= 1.5
                else:
                    factor *= 2

                weight = tot_weight + factor * line.length
                if weight < tree[to_node.nr][1]:
                    tree[to_node.nr][0] = line.nr
                    tree[to_node.nr][1] = weight
                    queue.append([to_node, weight])

            for line in node.incoming():
                line: Line
                if line.ignore:
                    continue

                to_node = line.start_node()
                if tree[to_node.nr][2]:
                    # freezed, so skip
                    continue
                if line.debiet(mode) is None:
                    factor = 2
                elif line.debiet(mode) <= 0:
                    factor = 1
                else:
                    factor = 3

                if line.category == 2:
                    factor *= 1.5
                else:
                    factor *= 2

                weight = tot_weight + factor * line.length
                if weight < tree[to_node.nr][1]:
                    tree[to_node.nr][0] = line.nr
                    tree[to_node.nr][1] = weight
                    queue.append([to_node, weight])

        for node_nr, [line_nr, weight, _, _] in enumerate(tree):
            if line_nr is not None:
                line = self.graph.line(line_nr)

                if line.ignore:
                    continue

                line.extra_data["weight"] = weight
                if line.inflow_node(mode).nr != node_nr:
                    if line.debiet(mode) is None or line.debiet(mode) > 0:
                        if do_reverse:
                            line.reverse()
                    line.forced_direction = True

        for line in self.graph.lines:
            if line.ignore:
                continue

            if line.extra_data.get("weight") is None:
                weight_inflow = tree[line.inflow_node(mode).nr][1]
                weight_outflow = tree[line.outflow_node(mode).nr][1]
                if weight_inflow is not None and weight_outflow is not None:
                    if True and line.debiet(mode) is not None:
                        line.extra_data["weight"] = weight_outflow
                    elif weight_inflow < weight_outflow:
                        line.extra_data["weight"] = weight_outflow
                        if line.debiet(mode) is None or line.debiet(mode) > 0:
                            if do_reverse:
                                line.reverse()
                        line.forced_direction = True
                    else:
                        line.extra_data["weight"] = weight_inflow
                line.extra_data["tree_end"] = True

        # freeze all values made based on connection with
        tree = [[line_nr, weight, line_nr is not None, min_cat] for line_nr, weight, freeze, min_cat in tree]

        queue = []
        # last, add additional endnodes....
        for node, weight, min_cat in all_start_nodes:
            if tree[node.nr][0] is None:
                queue.append([node, 100000])

        while len(queue) > 0:
            node, tot_weight = queue.pop()

            for line in node.outgoing():
                line: Line
                if line.ignore:
                    continue
                to_node = line.end_node()
                if tree[to_node.nr][2]:
                    # freezed, so skip
                    continue
                if line.debiet(mode) is None:
                    factor = 2
                elif line.debiet(mode) >= 0:
                    factor = 1
                else:
                    factor = 3

                if line.category == 2:
                    factor *= 1.5
                else:
                    factor *= 2

                weight = tot_weight + factor * line.length
                if weight < tree[to_node.nr][1]:
                    tree[to_node.nr][0] = line.nr
                    tree[to_node.nr][1] = weight
                    queue.append([to_node, weight])

            for line in node.incoming():
                line: Line
                if line.ignore:
                    continue
                to_node = line.start_node()
                if tree[to_node.nr][2]:
                    # freezed, so skip
                    continue
                if line.debiet(mode) is None:
                    factor = 2
                elif line.debiet(mode) <= 0:
                    factor = 1
                else:
                    factor = 3

                if line.category == 2:
                    factor *= 1.5
                else:
                    factor *= 2

                weight = tot_weight + factor * line.length
                if weight < tree[to_node.nr][1]:
                    tree[to_node.nr][0] = line.nr
                    tree[to_node.nr][1] = weight
                    queue.append([to_node, weight])

        for node_nr, [line_nr, weight, _, _] in enumerate(tree):
            if line_nr is not None:
                line = self.graph.line(line_nr)
                if line.ignore:
                    continue

                line.extra_data["weight"] = weight
                if line.inflow_node(mode).nr != node_nr:
                    if line.debiet(mode) is None or line.debiet(mode) > 0:
                        if do_reverse:
                            line.reverse()
                    line.forced_direction = True

        for line in self.graph.lines:
            if line.ignore:
                continue
            if line.extra_data.get("weight") is None:
                weight_inflow = tree[line.inflow_node(mode).nr][1]
                weight_outflow = tree[line.outflow_node(mode).nr][1]
                if weight_inflow is not None and weight_outflow is not None:
                    if True and line.debiet(mode) is not None:
                        line.extra_data["weight"] = weight_outflow
                    elif weight_inflow < weight_outflow:
                        line.extra_data["weight"] = weight_outflow
                        if line.debiet(mode) is None or line.debiet(mode) > 0:
                            if do_reverse:
                                line.reverse()
                        line.forced_direction = True
                    else:
                        line.extra_data["weight"] = weight_inflow
                line.extra_data["tree_end"] = True

        return tree

    def re_distribute_flow(self, attempt=0):
        """Herverdeel de debieten van boven- naar benedenstrooms naar de hoofdwatergangen.

        Per knoop wordt het water dat binnenkomt verdeeld over de uitstromende lijnen die nog
        geen ``debiet_modified`` hebben, met voorrang voor primaire watergangen (categorie 1).
        In- en uitstroom worden bepaald in de modus ``FORCED``: de richting van het 3Di-debiet,
        behalve voor lijnen met ``forced_direction``.

        1. De wachtrij begint met de knopen uit ``Graph.get_endnodes_of_unknown``: knopen met een
           uitstromende lijn zonder ``debiet_modified`` waarvan alle instromende lijnen bekend
           zijn (of ontbreken). Is die lijst leeg, dan volgt direct ``(False, [])``.
        2. De voorste knoop gaat uit de wachtrij. Heeft de knoop geen uitstromende lijnen, dan is
           hij klaar.
        3. Is van een instromende lijn het ``debiet_modified`` nog onbekend, dan gaat de knoop
           achteraan de wachtrij (zie stap 7).
        4. Anders wordt het te verdelen debiet berekend: de som van het ``debiet_modified`` van de
           instromende lijnen, plus wat er volgens 3Di op de knoop bijkomt (uitstromend min
           instromend 3Di-debiet), min het ``debiet_modified`` van uitstromende lijnen die al
           bekend zijn, min het ``surplus`` van de instromende lijnen. Is dit minder dan
           ``min_flow`` per te vullen lijn, dan wordt het verschil het nieuwe ``surplus`` (het
           tekort dat stroomafwaarts wordt doorgegeven) en het te verdelen debiet 0.
        5. Verdeling over de uitstromende lijnen zonder ``debiet_modified``:

           - precies één primaire lijn: die krijgt alles (minimaal ``min_flow``) en het surplus;
             de overige lijnen krijgen ``min_flow``;
           - geen primaire lijn en precies één andere: die krijgt alles en het surplus;
           - geen primaire lijn en meer andere: verdeling naar rato van het absolute 3Di-debiet
             (minimaal ``min_flow`` per lijn); een lijn zonder 3Di-debiet krijgt ``min_flow``;
           - meer primaire lijnen: dezelfde verdeling naar rato over de primaire lijnen; de
             overige lijnen krijgen ``min_flow``.

           Bij een verdeling naar rato krijgt elke lijn als ``surplus`` het surplus maal de
           verhouding tussen het te verdelen debiet en de som van de 3Di-debieten. Het teken van
           het opgeslagen debiet volgt ``Line.set_debiet_modified``.
        6. De knoop is klaar. De uitstroomknopen van de zojuist gevulde lijnen gaan achteraan de
           wachtrij, voor zover ze nog niet klaar zijn, en de teller van stap 7 gaat naar 0.
        7. Komt de knoop die als laatste in de wachtrij stond weer aan de beurt zonder dat hij
           verwerkt kan worden, dan is er een hele ronde niets opgelost, bijvoorbeeld door een
           kringloop. Dan krijgen de instromende lijnen van de knopen in de wachtrij die
           ``tree_end`` zijn (zie ``force_direction``), nog geen debiet hebben en een categorie
           van minstens een drempel hebben, het debiet ``min_flow``. De drempel is 3 en wordt 2
           vanaf de derde vastgelopen ronde. Bij de zevende, negende en elfde ronde gebeurt
           hetzelfde voor alle lijnen van de graaf (drempel 3, vanaf de negende 2, bij de elfde
           1) en gaan hun uitstroomknopen in de wachtrij. Na dertien vastgelopen rondes zonder
           voortgang volgt een waarschuwing in de log en stopt de herverdeling.

        Parameters
        ----------
        attempt : int, optional
            Nummer van de poging; wordt niet gebruikt.

        Returns
        -------
        success : bool
            ``True`` als de wachtrij is leeggewerkt; ``False`` als er niets te verdelen was of de
            herverdeling is vastgelopen.
        left_overs : list of Node
            Bij vastlopen de knopen die nog in de wachtrij stonden; anders een lege lijst.

        Notes
        -----
        - ``False`` met een lege lijst betekent alleen dat er geen beginknopen waren; dat is ook
          zo als alle debieten al bekend zijn.
        - In stap 7 staat de toets ``>= 4`` (drempel 1) vóór de toets ``>= 2`` (drempel 2), die
          hem altijd overschrijft. De drempel voor de knopen in de wachtrij wordt dus nooit 1.
        - ``set_debiet_modified(min_flow)`` in stap 7 zet het ``surplus`` van de lijn op ``None``.
        - Bij het verwijderen van dubbelen in stap 7 gaat de wachtrij door een ``set``; de
          volgorde ligt daarna niet vast.
        - De tak ``factor is None`` bij de verdeling naar rato wordt alleen bereikt met een lege
          lijst lijnen en doet dan niets.
        - Het id van de vastgelopen knoop wordt met ``print`` naar de uitvoer geschreven.
        - Een lijn zonder categorie geeft in stap 7 een ``TypeError`` bij de vergelijking.
        """
        node_done = [False for i in self.graph.nodes]

        # set initial vertex_queue on points with no upstream vertexes
        node_queue = [node for node in self.graph.get_endnodes_of_unknown(modus=Definitions.FORCED)]
        # remove duplicates

        if node_queue is None or len(node_queue) == 0:
            return False, []

        last_node = node_queue[-1]

        c_last_repeated = 0

        while len(node_queue) > 0:
            node = node_queue.pop(0)
            # if node == last_added_node:
            #     break

            flow = node.flow(modus=Definitions.FORCED)
            flow_3di = node.flow(modus=Definitions.DEBIET_3DI)
            added_flow_on_point = flow_3di["outflow_debiet"] - flow_3di["inflow_debiet"]
            if flow["outflow_nr"] == 0:
                # end, ready
                node_done[node.nr] = True
                if len(node_queue) > 0:
                    last_node = node_queue[-1]
            else:
                all_inflows_not_known = len(
                    [l for l in node.inflow(modus=Definitions.FORCED) if l.debiet_modified is None]
                )

                if all_inflows_not_known == 0:
                    # all inflows are known, so we can process this node
                    modified_flow_in = (
                        sum([abs(l.debiet_modified) for l in node.inflow(modus=Definitions.FORCED)])
                        + added_flow_on_point
                    )
                    modified_surplus_in = sum(
                        [l.surplus for l in node.inflow(modus=Definitions.FORCED) if l.surplus is not None]
                    )
                    # for forced points
                    modified_flow_out = sum(
                        [
                            abs(l.debiet_modified)
                            for l in node.outflow(modus=Definitions.FORCED)
                            if l.debiet_modified is not None
                        ]
                    )

                    modified_flow_in = modified_flow_in - modified_flow_out - modified_surplus_in

                    primary_out = [
                        l
                        for l in node.outflow(modus=Definitions.FORCED)
                        if l.category == 1 and l.debiet_modified is None
                    ]
                    other_out = [
                        l
                        for l in node.outflow(modus=Definitions.FORCED)
                        if l.category != 1 and l.debiet_modified is None
                    ]

                    min_flow_out = (len(primary_out) + len(other_out)) * min_flow
                    if modified_flow_in < min_flow_out:
                        surplus = abs(modified_flow_in - min_flow_out)
                        modified_flow_in = 0
                    else:
                        surplus = 0

                    if len(primary_out) == 1:
                        primary_out[0].set_debiet_modified(max(modified_flow_in, min_flow), surplus)
                        for line in other_out:
                            line.set_debiet_modified(min_flow, 0)
                    elif len(primary_out) == 0:
                        if len(other_out) == 1:
                            other_out[0].set_debiet_modified(max(modified_flow_in, min_flow), surplus)
                        else:
                            # multiple other.....
                            # filter out None values and zet minimum to min_flow (for example when direction is forced)
                            total_outflow = sum(
                                [
                                    max(min_flow, abs(l.debiet_3di if l.debiet_3di is not None else 0))
                                    for l in other_out
                                ]
                            )
                            if total_outflow > 0:
                                factor = modified_flow_in / total_outflow
                            else:
                                factor = None
                            for line in other_out:
                                if factor is None:
                                    line.set_debiet_modified(min_flow, surplus / len(other_out))
                                else:
                                    flow = max(min_flow, abs(line.debiet_3di) if line.debiet_3di else min_flow)
                                    line.set_debiet_modified(
                                        flow * factor if flow != min_flow else min_flow, surplus * factor
                                    )
                    else:
                        # multiple primary.....
                        # filter out None values and zet minimum to min_flow (for example when direction is forced)
                        total_primary_outflow = sum(
                            [max(min_flow, abs(l.debiet_3di if l.debiet_3di is not None else 0)) for l in primary_out]
                        )
                        if total_primary_outflow > 0:
                            factor = modified_flow_in / total_primary_outflow
                        else:
                            factor = None
                        for line in primary_out:
                            if factor is None:
                                line.set_debiet_modified(min_flow, surplus / len(primary_out))
                            else:
                                flow = max(min_flow, abs(line.debiet_3di) if line.debiet_3di else min_flow)
                                line.set_debiet_modified(
                                    flow * factor if flow != min_flow else min_flow, factor * surplus
                                )

                        for line in other_out:
                            line.set_debiet_modified(min_flow, 0)

                    node_done[node.nr] = True
                    for line in primary_out + other_out:
                        add_node = line.outflow_node(modus=Definitions.FORCED)
                        if not node_done[add_node.nr]:
                            node_queue.append(add_node)

                    if len(node_queue) > 0:
                        last_node = node_queue[-1]
                        c_last_repeated = 0
                else:
                    # wait with this node. add it to the end of the stack.
                    node_queue.append(node)

                    # at this moment nothing has processed last loop
                    if node == last_node:
                        print(node.id)
                        category = 3
                        all_category = 3
                        if c_last_repeated >= 4:
                            category = 1
                        if c_last_repeated >= 2:
                            category = 2
                        if c_last_repeated >= 8:
                            all_category = 2
                        if c_last_repeated >= 10:
                            all_category = 1

                        for node in node_queue:
                            # for circulars set tree end parts in current endnode list to minflow
                            for line in node.inflow(modus=Definitions.FORCED):
                                if (
                                    line.extra_data.get("tree_end")
                                    and line.debiet_modified is None
                                    and line.category >= category
                                ):
                                    line.set_debiet_modified(min_flow)
                                    # line.debiet_3di if line.debiet_3di is not None else min_flow, 0)

                        if c_last_repeated in [6, 8, 10]:
                            # for larger circulars set all tree end parts to minflow and add these endpoints to the queue

                            for line in self.graph.lines:
                                if (
                                    line.extra_data.get("tree_end")
                                    and line.debiet_modified is None
                                    and line.category >= all_category
                                ):
                                    line.set_debiet_modified(min_flow)
                                    # line.debiet_3di if line.debiet_3di is not None else min_flow, 0)
                                    add_node = line.outflow_node(modus=Definitions.FORCED)
                                    if not node_done[add_node.nr]:
                                        node_queue.append(add_node)
                            node_queue = list(set(node_queue))
                            if len(node_queue) > 0:
                                last_node = node_queue[-1]

                        c_last_repeated += 1
                        if c_last_repeated > 12:
                            logger.warning(
                                "loop over 'open' nodes, without fixing one. seems we are in an endless loop. Probably "
                                "there is a loop flow."
                            )
                            return False, node_queue

        return True, []
