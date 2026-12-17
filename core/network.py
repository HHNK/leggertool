# -*- coding: utf-8 -*-
import logging
from typing import List

from legger.db.spatialite import load_spatialite

DISTANCE_PROPERTER_NR = 0
FEAT_ID_PROPERTER_NR = 1

min_flow = 0.0000001

logger = logging.getLogger(__name__)


def merge_dicts(x, y):
    """merge two dictionaries into a new dictionary (for python 2.x).
    For python 3.x use {**x, **y}"""
    z = x.copy()
    z.update(y)
    return z


class Definitions(object):
    DEBIET_3DI = "3di"
    DEBIET_CORRECTED = "corrected"
    FORCED = "forced"
    DEBIET_DB = "db"


class Line(Definitions):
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
        return f"{self.startnode_id} - {self.endnode_id}"

    def start_node(self):
        return self.graph.node(self.startnode_nr)

    def end_node(self):
        return self.graph.node(self.endnode_nr)

    def debiet(self, modus=Definitions.DEBIET_3DI):
        if modus == Definitions.DEBIET_CORRECTED:
            return self.debiet_modified
        elif modus == Definitions.DEBIET_DB:
            return self.debiet_db
        else:
            return self.debiet_3di

    def set_debiet_modified(self, debiet, surplus=None):

        self.surplus = surplus
        if debiet is None:
            self.debiet_modified = debiet
        elif self.debiet_3di is not None and self.debiet_3di < 0 and not self.forced_direction:
            self.debiet_modified = -abs(debiet)
        else:
            self.debiet_modified = abs(debiet)

    def inflow_node(self, modus=Definitions.DEBIET_3DI):
        if (
            self.debiet(modus) is None
            or self.debiet(modus) >= 0
            or (modus == Definitions.FORCED and self.forced_direction)
        ):
            return self.graph.node(self.startnode_nr)
        else:
            return self.graph.node(self.endnode_nr)

    def outflow_node(self, modus=Definitions.DEBIET_3DI):
        if (
            self.debiet(modus) is None
            or self.debiet(modus) >= 0
            or (modus == Definitions.FORCED and self.forced_direction)
        ):
            return self.graph.node(self.endnode_nr)
        else:
            return self.graph.node(self.startnode_nr)

    def weight(self):
        if self.debiet_3di is None:
            return self.length
        elif self.debiet_3di > 0:
            return self.length / 5
        else:  # self.debiet_3di < 0:
            return self.length * 5

    def weight_rev(self):
        if self.debiet_3di is None:
            return self.length
        elif self.debiet_3di > 0:
            return self.length * 5
        else:  # self.debiet_3di < 0:
            return self.length / 5

    def reverse(self):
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
    def __init__(self, oid, point, **extra):
        self.graph = None
        self.nr = None
        self.id = oid

        self.min_category = 999

        self.point = point

        self.incoming_nrs = []
        self.outgoing_nrs = []

    def __str__(self):
        return f"{self.id}"

    def incoming(self):
        return [self.graph.line(nr) for nr in self.incoming_nrs]

    def outgoing(self):
        return [self.graph.line(nr) for nr in self.outgoing_nrs]

    def waterbalance(self, modus=Definitions.DEBIET_3DI):
        flow = self.flow(modus)

        return flow.get("outflow_debiet") - flow.get("inflow_debiet")

    def inflow(self, modus=Definitions.DEBIET_3DI, include_nones=False):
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
        return self.flow("debiet_modified")


class Graph(Definitions):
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
        return self.nodes[nr]

    def line(self, nr) -> Line:
        return self.lines[nr]

    def correct_direction_on_debiet_3di(self):
        for line in self.lines:
            if line.debiet_3di is not None and line.debiet_3di < 0:
                line.reverse()

    def correct_direction_on_debiet_modified(self):
        for line in self.lines:
            if line.debiet_modified is not None and line.debiet_modified < 0:
                line.reverse()

    def get_startnodes(self, modus=Definitions.DEBIET_3DI, ignore_manual=False) -> List[Node]:
        if not ignore_manual and len(self.manual_startnodes) > 0:
            return self.manual_startnodes
        start_nodes = []
        for node in self.nodes:
            if len(node.outflow(modus)) == 0:
                start_nodes.append(node)
        return start_nodes

    def get_endnodes(self, modus=Definitions.DEBIET_3DI) -> List[Node]:
        end_nodes = []
        for node in self.nodes:
            if len(node.inflow(modus)) == 0:
                end_nodes.append(node)
        return end_nodes

    def get_endnodes_of_unknown(self, modus=Definitions.DEBIET_3DI) -> List[Node]:
        end_nodes = []
        for node in self.nodes:
            if any([l.debiet_modified is None for l in node.outflow(modus)]):
                if len(node.inflow(modus)) == 0 or all([l.debiet_modified is not None for l in node.inflow(modus)]):
                    end_nodes.append(node)
        return end_nodes


class Network(object):
    """Network class for providing network functions and direrequired for Legger tool"""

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
        """
        spatialite_path (str): path to spatialite
        line_layer (QgsVectorLayer): input vector layer, with as geometry straight lines without in between vertexes
        full_line_layer (QgsVectorLayer): input vector layer, with original geometry (with in between vertexes)
        director (QgsLineVectorLayerDirector):
        distance_properter (Qgs Properter type): properter to get distance. used for shortest path at bidirectional
                islands
        virtual_tree_layer (QgsVectorLayer): layer used to visualize active tree
        endpoint_layer (QgsVectorLayer): layer used ot visualize endpoints of tree
        id_field (str): field used by features to identification field
        """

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
        if not self._cursor:
            con_legger = load_spatialite(self.spatialite_path)
            self._cursor = con_legger.cursor()

        return self._cursor

    def save_network_values(self):
        start_nodes = [n.id for n in self.graph.get_startnodes(modus=Definitions.DEBIET_3DI)]

        def final_debiet(line):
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
