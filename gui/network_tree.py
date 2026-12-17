# -*- coding: utf-8 -*-
"""Boomopbouw van het netwerk voor de schermen.

De rekenkern van het netwerk staat in ``legger.core.network``. Deze module voegt daar de
opbouw van de boom met hydrovakken aan toe; die gebruikt Qt-modellen en QGIS-objecten en
hoort daarom bij de schermen.
"""

import logging

from qgis._core import QgsFeature, QgsGeometry, QgsPointXY

from legger.core.network import Definitions, Line, Network
from legger.gui.formats import make_type
from legger.gui.qt_models.legger_tree import LeggerTreeItem, hydrovak_class

logger = logging.getLogger("legger.core.network")


class TreeNetwork(Network):
    """Netwerk met de opbouw van de boom met hydrovakken voor de schermen."""

    def hydrovak_class_tree_with_data(self):

        line_tree = {}
        tree = self.force_direction(
            mode=Definitions.DEBIET_DB, do_reverse=True, ignore_manual_startnodes=True, start_min_category=4
        )
        # create dicts with lines (arcs), required information and mark vertexes in bi-directional islands
        full_line_features = {feat["id"]: feat for feat in self.full_line_layer.getFeatures()}

        for line in self.graph.lines:
            ids = line.id
            try:
                line_feature = full_line_features[ids]
            except KeyError:
                msg = (
                    "Fout: Er is geen object in de tabel hydroobjects_kenmerken met id {}. "
                    "Mogelijk is in de DAMO export in de tabel hydroobject de id leeg."
                ).format(ids)
                logger.warning(msg)
                # todo: message to user.
                raise Exception(msg)

            inflow_node = line.inflow_node(Definitions.DEBIET_DB)
            outflow_node = line.outflow_node(Definitions.DEBIET_DB)

            line_tree[line.nr] = hydrovak_class(
                data_dict={
                    # basic information
                    "feat_id": line_feature.id(),  # feat_id,
                    "id": ids,
                    "line_nr": line.nr,
                    "in_node": inflow_node.nr,
                    "out_node": outflow_node.nr,
                    "weight": line.length,
                    "category": line.category,
                    "tree_end": line.extra_data.get("tree_end"),
                    "is_start_arc": line.is_start_arc,
                    # info need to be generated later
                    "downstream_line_nr": tree[outflow_node.nr][0],
                    "upstream_line_nrs": None,
                    "min_category_in_path": 4,
                    "modified_flow": None,
                    "cum_weight": 0,
                    "area_start_line_nr": None,
                },
                feature=line_feature,
            )

        return line_tree

    def build_tree(self):
        """
        function that analyses tree and creates tree structure of network.
        Sets self.arc_tree and self.start_arcs

        returns (tuple): tuple with dictionary of arc_tree en list of start arc_nrs
        """
        line_tree = self.hydrovak_class_tree_with_data()
        start_lines = {}
        in_between_lines = {}

        # for each arc, set downstream arc. When multiple, select one with highest flow.
        # also identify start arcs and inbetween arcs (areas are group of arcs with same targetlevel). Inbetween arcs
        # are arcs after a target_level change
        for line_nr, hline in line_tree.items():
            out_node = self.graph.node(hline["out_node"])

            # link line with highest flow
            downstream_line_old = next(
                iter(
                    sorted(
                        out_node.outflow(Definitions.DEBIET_DB),
                        key=lambda l: (
                            (abs(l.debiet_db) if l.debiet_db is not None else 0)
                            + (
                                0
                                if (
                                    l.target_level is None
                                    or hline["target_level"] is None
                                    or hline["target_level"] < l.target_level
                                )
                                else 1000
                            )
                        ),
                        reverse=True,
                    )
                ),
                None,
            )
            # hline['downstream_line_nr'] = downstream_line.nr if downstream_line else None
            downstream_line = (
                self.graph.lines[hline["downstream_line_nr"]] if hline["downstream_line_nr"] is not None else None
            )

            if hline["downstream_line_nr"] is None or not downstream_line_old:
                hline.set("is_start_arc", True)

                start_lines[line_nr] = {
                    "line_nr": line_nr,
                    "point": out_node.point,
                    "children": [],
                    "parent": None,
                    # attributes to be filled later
                    "target_level": None,
                    "distance": None,
                    "cum_weight": None,
                    "min_category_in_path": None,
                }
            elif (
                downstream_line.target_level is not None
                and hline.get("target_level") is not None
                and downstream_line.target_level != hline.get("target_level")
            ):
                hline.set("is_start_arc", True)

                in_between_lines[line_nr] = {
                    "line_nr": line_nr,
                    "point": out_node.point,  # out_vertex.point()
                    "children": [],
                    "parent": None,
                    # attributes to be filled later
                    "target_level": None,
                    "distance": None,
                    "cum_weight": None,
                    "min_category_in_path": None,
                }

        # for all lines, set upstream arcs. Set only the one, who has the current arc as downstream arc (so joining
        # streams are forced into a tree structure with no alternative paths to same point
        for line_nr, hline in line_tree.items():
            if hline.get("tree_end"):
                hline["upstream_line_nrs"] = []
            else:
                hline["upstream_line_nrs"] = [
                    line.nr for line in self.graph.node(hline["in_node"]).inflow(Definitions.DEBIET_DB)
                ]

        # order upstream arcs based on 'cum weight'. An (arbitrary) weight to select the long bigger flows as
        # main branch
        def get_cum_weight_min_category(hline):
            """sub-function for recursive weight calculation"""
            line_cum_weight = hline["weight"]
            line_min_category = 4 if hline["category"] is None else hline["category"]
            for upstream_line_nr in hline["upstream_line_nrs"]:
                cum_weight, min_category = get_cum_weight_min_category(line_tree[upstream_line_nr])
                line_cum_weight += cum_weight
                line_min_category = min(line_min_category, min_category)
            hline["cum_weight"] = max(hline["cum_weight"], line_cum_weight)
            hline["min_category_in_path"] = min(hline["min_category_in_path"], line_min_category)
            return line_cum_weight, line_min_category

        # get cum_weight and sort upstream_arcs
        for start_sline in start_lines.values():
            start_sline["cum_weight"], start_sline["min_category_in_path"] = get_cum_weight_min_category(
                line_tree[start_sline["line_nr"]]
            )
            start_sline["target_level"] = line_tree[start_sline["line_nr"]]["target_level"]
            start_sline["weight"] = start_sline["cum_weight"]
            # todo: set distance correct
            # start_arc['distance'] = start_arc['distance']

        # get cum_weight and sort upstream_arcs
        for start_bline in in_between_lines.values():
            start_bline["cum_weight"], start_bline["min_category_in_path"] = get_cum_weight_min_category(
                line_tree[start_bline["line_nr"]]
            )
            start_bline["target_level"] = line_tree[start_bline["line_nr"]]["target_level"]
            start_bline["weight"] = start_bline["cum_weight"]
            # todo: set distance correct
            # start_arc['distance'] = start_arc['distance']

        for hline in line_tree.values():
            hline["upstream_line_nrs"].sort(key=lambda nr: line_tree[nr]["cum_weight"], reverse=True)

        # link arcs to start and inbetween arcs to get area structure
        def loop(start_line_nr, line_nr):
            hline = line_tree[line_nr]
            hline["area_start_line_nr"] = start_line_nr
            if line_nr in in_between_lines:
                start_line_nr = line_nr
            for upstream_line_nr in hline["upstream_line_nrs"]:
                loop(start_line_nr, upstream_line_nr)

        for start_line_nr in start_lines.keys():
            loop(start_line_nr, start_line_nr)
        # for in_between_arc in start_arcs.keys():
        #     loop(in_between_arc, in_between_arc)

        # make start arc tree structure to link upstream areas to start arcs
        for inbetween_line_nr, in_between_item in in_between_lines.items():
            hline = line_tree[inbetween_line_nr]
            downstream_area_line_nr = line_tree[hline["downstream_line_nr"]]["area_start_line_nr"]
            if downstream_area_line_nr in start_lines:
                start_lines[downstream_area_line_nr]["children"].append(in_between_item)
            elif downstream_area_line_nr in in_between_lines:
                in_between_lines[downstream_area_line_nr]["children"].append(in_between_item)
            else:
                # this should not happen!
                pass

        # sort area start arcs and nested (inbetween) area arcs
        start_lines = sorted(start_lines.values(), key=lambda start_l: start_l["cum_weight"], reverse=True)

        def sort_line_list_on_weight(area_line):
            area_line["children"].sort(key=lambda arc_d: arc_d["cum_weight"], reverse=True)
            for arc_child in area_line["children"]:
                sort_line_list_on_weight(arc_child)

        for start_line in start_lines:
            sort_line_list_on_weight(start_line)

        # store tree and start points
        self.arc_tree = line_tree
        self.start_arcs = start_lines

        return line_tree, start_lines

    def get_tree_data(self, root_node, category=4):
        """get tree data for root_node, with filter on category"""
        # called when startpoint has been selected
        # get layers and make them empty
        if self.start_arc_tree is None:
            return

        if self.arc_tree is None:
            self.build_tree()

        ids = [feat.id() for feat in self._virtual_tree_layer.getFeatures()]
        self._virtual_tree_layer.dataProvider().deleteFeatures(ids)

        ids = [feat.id() for feat in self._endpoint_layer.getFeatures()]
        self._endpoint_layer.dataProvider().deleteFeatures(ids)

        features = []
        points = []

        def add_line(hydrovak):
            feat = QgsFeature()
            feat.setGeometry(hydrovak["feature"].geometry())

            feat.setAttributes(
                [
                    hydrovak["length"],
                    int(hydrovak.get("feat_id")),
                    int(hydrovak.get("hydro_id")),
                    make_type(hydrovak.get("depth"), float),
                    make_type(hydrovak.get("variant_min_depth"), float),
                    make_type(hydrovak.get("variant_max_depth"), float),
                    make_type(hydrovak.get("target_level"), float),
                    make_type(hydrovak.get("category"), int),
                ]
            )
            features.append(feat)
            return feat

        def add_point(feat_id, typ, node_nr):
            """create endpoint and add to addpoint layer"""
            p = self.graph.node(node_nr).point
            feat = QgsFeature()
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(p[0], p[1])))
            feat.setAttributes([int(feat_id), str(feat_id), typ, node_nr])
            points.append(feat)
            return feat

        def get_stat(branch_value, recursive_value, func=min):
            branch_value = make_type(branch_value, float, None)
            if recursive_value is None and branch_value is None:
                new_value = None
            else:
                new_value = func([val for val in [recursive_value, branch_value] if val is not None])
            return new_value

        def loop_upstream_arcs(hydrovak, parent_tree_item, tree_item, target_level, distance):
            hydrovak["end_arc_type"] = ""

            for i, upstream_line_nr in enumerate(hydrovak["upstream_line_nrs"]):
                new_parent_tree_item = None
                upstream_hydrovak = self.arc_tree[upstream_line_nr]

                if upstream_hydrovak["target_level"] is not None and upstream_hydrovak["target_level"] != target_level:
                    # do something with keeping last target_level
                    endpoint_feature = add_point(hydrovak["feat_id"], "target", hydrovak["in_node"])
                    # stop for this branch
                    hydrovak["end_arc_type"] = "target"
                    continue
                elif upstream_hydrovak["min_category_in_path"] > category:
                    continue

                # todo: filter out pseudovakken

                upstream_hydrovak.update(
                    {
                        "new_depth": get_stat(upstream_hydrovak["depth"], hydrovak["new_depth"], min),
                        "new_variant_min_depth": get_stat(
                            upstream_hydrovak["variant_min_depth"], hydrovak["new_variant_min_depth"], max
                        ),
                        "new_variant_max_depth": get_stat(
                            upstream_hydrovak["variant_max_depth"], hydrovak["new_variant_max_depth"], min
                        ),
                        "distance": distance + hydrovak["length"],
                    }
                )

                feature = add_line(upstream_hydrovak)

                if i == 0:
                    new_tree_item = LeggerTreeItem(upstream_hydrovak, parent_tree_item)
                    # if parent_tree_item is None:
                    #     a = 1

                    parent_tree_item.appendChild(new_tree_item)
                    new_parent_tree_item = parent_tree_item
                elif i == 1:
                    new_tree_item = LeggerTreeItem(upstream_hydrovak, tree_item)
                    tree_item.appendChild(new_tree_item)
                    new_parent_tree_item = tree_item
                else:
                    # first insert dummy split
                    split_hydrovak = hydrovak_class(
                        {
                            "hydro_id": "tak {0}".format(i),
                            "tak": True,
                            # 'line_feature': upstream_hydrovak['feature'],  # todo: correct??
                            "distance": round(distance),
                        },
                        feature=feature,
                    )
                    split_item = LeggerTreeItem(split_hydrovak, parent_tree_item)
                    tree_item.insertChild(i - 2, split_item)
                    new_tree_item = LeggerTreeItem(upstream_hydrovak, split_item)
                    split_item.appendChild(new_tree_item)
                    new_parent_tree_item = split_item

                if len(upstream_hydrovak["upstream_line_nrs"]) == 0:
                    endpoint_feature = add_point(upstream_hydrovak["feat_id"], "end", upstream_hydrovak["in_node"])
                    upstream_hydrovak["end_arc_type"] = "end"

                loop_upstream_arcs(
                    upstream_hydrovak,
                    new_parent_tree_item,
                    new_tree_item,
                    (
                        upstream_hydrovak["target_level"]
                        if upstream_hydrovak["target_level"] is not None
                        else target_level
                    ),
                    distance + hydrovak["length"],
                )

        hydrovak = self.arc_tree[self.start_arc_tree]

        hydrovak.update(
            {
                "new_depth": hydrovak["depth"],
                "new_variant_min_depth": hydrovak["variant_min_depth"],
                "new_variant_max_depth": hydrovak["variant_max_depth"],
                "distance": 0,
            }
        )

        feature = add_line(hydrovak)

        new_tree_item = LeggerTreeItem(hydrovak, root_node)
        root_node.appendChild(new_tree_item)

        loop_upstream_arcs(hydrovak, root_node, new_tree_item, hydrovak["target_level"], 0)

        self._virtual_tree_layer.dataProvider().addFeatures(features)
        self._virtual_tree_layer.commitChanges()
        self._virtual_tree_layer.updateExtents()
        self._virtual_tree_layer.triggerRepaint()

        self._endpoint_layer.dataProvider().addFeatures(points)
        self._endpoint_layer.commitChanges()
        self._endpoint_layer.updateExtents()
        self._endpoint_layer.triggerRepaint()

        return True

    def get_start_arc_tree(self):
        """
        get tree with startarcs.
        return: start_arc_tree, example of structure
            {
                'children': [
                   ...startpoints,
                   {
                    'children': []
                ]
            }
        """
        if self.arc_tree is None:
            self.build_tree()

        # todo: target level change arcs ...
        start_arc_tree = {"children": self.start_arcs}

        return start_arc_tree

    def set_tree_start_arc(self, id_start_arc):
        """
        set point (initial or next point) for expending path

        qgs_start_point (int): start point of tree for (extension) of path
        return: None
        """

        if id_start_arc == -1:
            return

        self.start_arc_tree = id_start_arc

    def get_arc_by_id(self, id_arc):
        for arc in self.arc_tree.values():
            if arc["id"] == id_arc:
                return arc

    def get_arc_by_hydro_id(self, hydro_id_arc):
        for arc in self.arc_tree.values():
            if arc["code"] == hydro_id_arc:
                return arc

    def get_start_arc_of_arc(self, arc: Line):
        # recursive downstream till hline['downstream_line_nr'] is None
        while arc is not None:
            if arc["downstream_line_nr"] is None or arc["downstream_line_nr"] == -1:
                return arc
            if arc["is_start_arc"]:
                return arc
            if arc["line_nr"] == arc["downstream_line_nr"]:
                return arc
            arc = self.arc_tree[arc["downstream_line_nr"]]
