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
from legger.gui.qt_models.legger_tree import LeggerTreeItem
from legger.gui.qt_models.legger_tree_fields import hydrovak_class

logger = logging.getLogger("legger.core.network")


class TreeNetwork(Network):
    """Netwerk met de opbouw van de boom met hydrovakken voor de schermen.

    Breidt ``Network`` uit met het omzetten van de graaf naar een boom van hydrovakken per
    startlijn, en met het vullen van het boommodel en de kaartlagen voor de gekozen startlijn.
    De parameters zijn die van ``Network``; ``full_line_layer``, ``virtual_tree_layer`` en
    ``endpoint_layer`` zijn hier nodig.
    """

    def hydrovak_class_tree_with_data(self):
        """Maak voor elke lijn van de graaf een hydrovak-object met de gegevens voor de boom.

        Roept eerst ``force_direction`` aan in de modus ``DEBIET_DB`` en zoekt per lijn het
        object uit ``full_line_layer`` op (op het veld ``id``). Elk hydrovak krijgt onder meer de
        in- en uitstroomknoop volgens het debiet uit de database, de lengte als ``weight``, de
        categorie, ``tree_end`` en als ``downstream_line_nr`` de lijn die de boom van
        ``force_direction`` voor de uitstroomknoop geeft. De velden ``upstream_line_nrs``,
        ``cum_weight``, ``min_category_in_path`` en ``area_start_line_nr`` krijgen een beginwaarde
        en worden in ``build_tree`` gevuld.

        Returns
        -------
        dict
            ``{line_nr: hydrovak_class}`` voor alle lijnen van de graaf.

        Raises
        ------
        Exception
            Als een lijn van de graaf geen object met hetzelfde id heeft in ``full_line_layer``.

        Notes
        -----
        ``force_direction`` zet in de modus ``DEBIET_DB`` ``do_reverse`` zelf op ``False``; de
        hier meegegeven ``do_reverse=True`` heeft dus geen effect. Mondt een lijn uit op een
        startknoop, dan is ``downstream_line_nr`` -1. ``is_start_arc`` komt uit
        ``Line.is_start_arc`` en is daar altijd ``False``.
        """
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
        """Analyseer het netwerk en bouw de boomstructuur op.

        Zet ``self.arc_tree`` en ``self.start_arcs``. De stappen:

        1. Haal de hydrovakken op met ``hydrovak_class_tree_with_data``.
        2. Bepaal per hydrovak of het een startlijn is: het heeft geen ``downstream_line_nr`` of
           de uitstroomknoop heeft geen uitstromende lijn. Wijkt het streefpeil af van dat van de
           benedenstroomse lijn (en zijn beide gevuld), dan is het een tussenlijn: het begin van
           een gebied met een ander streefpeil. Beide soorten krijgen ``is_start_arc``.
        3. Zet per hydrovak de bovenstroomse lijnen: de instromende lijnen van de instroomknoop,
           of geen als het hydrovak ``tree_end`` is.
        4. Bereken vanaf elke startlijn en tussenlijn recursief het cumulatieve gewicht (de som
           van de lengtes bovenstrooms) en de laagste categorie in het pad, en sorteer de
           bovenstroomse lijnen aflopend op cumulatief gewicht, zodat de langste tak de hoofdtak
           wordt.
        5. Geef elk hydrovak in ``area_start_line_nr`` de start- of tussenlijn van het gebied waar
           het in ligt, en hang elke tussenlijn als kind onder de start- of tussenlijn van het
           benedenstroomse gebied.
        6. Sorteer de startlijnen en hun kinderen aflopend op cumulatief gewicht.

        Returns
        -------
        line_tree : dict
            ``{line_nr: hydrovak_class}`` voor alle lijnen van de graaf.
        start_lines : list of dict
            De startlijnen, elk met onder meer ``line_nr``, ``point``, ``children``,
            ``target_level``, ``cum_weight`` en ``min_category_in_path``.

        Notes
        -----
        De gesorteerde lijst ``downstream_line_old`` (uitstromende lijnen van de uitstroomknoop,
        gesorteerd op debiet en streefpeil) wordt alleen gebruikt om te zien of er een
        uitstromende lijn is; de benedenstroomse lijn zelf komt uit ``downstream_line_nr``. De
        velden ``parent`` en ``distance`` van de startlijnen blijven ``None``. Een tussenlijn
        waarvan het benedenstroomse gebied geen start- of tussenlijn is, wordt nergens aan
        gehangen.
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
            """Bereken recursief het cumulatieve gewicht en de laagste categorie bovenstrooms.

            Parameters
            ----------
            hline : hydrovak_class
                Het hydrovak waarvoor wordt gerekend; ``cum_weight`` en ``min_category_in_path``
                worden erin bijgewerkt.

            Returns
            -------
            line_cum_weight : float
                Lengte van het hydrovak plus die van alle bovenstroomse hydrovakken.
            line_min_category : int
                Laagste categorie van het hydrovak en alles bovenstrooms; een ontbrekende
                categorie telt als 4.
            """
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
            """Zet recursief stroomopwaarts bij elk hydrovak de startlijn van zijn gebied.

            Parameters
            ----------
            start_line_nr : int
                Volgnummer van de start- of tussenlijn van het huidige gebied.
            line_nr : int
                Volgnummer van het hydrovak dat wordt bijgewerkt. Is dit zelf een tussenlijn, dan
                geldt het voor de hydrovakken erboven als nieuwe startlijn.
            """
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
            """Sorteer de kinderen van een startlijn recursief aflopend op cumulatief gewicht.

            Parameters
            ----------
            area_line : dict
                Start- of tussenlijn met de sleutel ``children``.
            """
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
        """Vul het boommodel en de kaartlagen met de boom vanaf de gekozen startlijn.

        Wordt aangeroepen nadat een startlijn is gekozen (``set_tree_start_arc``). Leegt de laag
        met de boom en de laag met eindpunten, loopt vanaf de startlijn stroomopwaarts en voegt
        per hydrovak een ``LeggerTreeItem`` en een lijn op de kaart toe. Een tak stopt waar het
        streefpeil verandert (eindpunt van het type ``target``) en waar bovenstrooms geen
        hydrovak meer volgt (type ``end``); takken waarin geen categorie tot en met ``category``
        voorkomt, worden overgeslagen. Onderweg worden de kleinste diepte en de grenzen van de
        variantdiepte stroomopwaarts doorgegeven (``new_depth``, ``new_variant_min_depth``,
        ``new_variant_max_depth``) en de afstand tot de startlijn (``distance``).

        Parameters
        ----------
        root_node : LeggerTreeItem
            Wortel van het boommodel waar de boom onder komt te hangen.
        category : int, optional
            Hoogste categorie die nog wordt getoond.

        Returns
        -------
        bool or None
            ``True`` als de boom is opgebouwd; ``None`` als er nog geen startlijn is gekozen.
        """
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
            """Maak een kaartobject voor een hydrovak en zet het klaar voor de laag met de boom.

            Parameters
            ----------
            hydrovak : hydrovak_class
                Het hydrovak; levert de geometrie en de attributen lengte, feature-id, hydro-id,
                diepte, minimale en maximale variantdiepte, streefpeil en categorie.

            Returns
            -------
            QgsFeature
                Het nieuwe object; het staat ook in de lijst ``features``.
            """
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
            """Maak een eindpunt op een knoop en zet het klaar voor de laag met eindpunten.

            Parameters
            ----------
            feat_id : int
                Feature-id van het hydrovak waar het eindpunt bij hoort.
            typ : str
                Soort eindpunt: ``"target"`` (streefpeil verandert) of ``"end"`` (einde van de tak).
            node_nr : int
                Volgnummer van de knoop waar het punt komt.

            Returns
            -------
            QgsFeature
                Het nieuwe punt; het staat ook in de lijst ``points``.
            """
            p = self.graph.node(node_nr).point
            feat = QgsFeature()
            feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(p[0], p[1])))
            feat.setAttributes([int(feat_id), str(feat_id), typ, node_nr])
            points.append(feat)
            return feat

        def get_stat(branch_value, recursive_value, func=min):
            """Neem de waarde van een hydrovak samen met de waarde die van benedenstrooms komt.

            Parameters
            ----------
            branch_value : object
                Waarde van het hydrovak; wordt omgezet naar ``float`` (of ``None``).
            recursive_value : float or None
                Waarde die tot nu toe is doorgegeven.
            func : callable, optional
                Functie die de waarden combineert, standaard ``min``.

            Returns
            -------
            float or None
                ``func`` over de waarden die niet ``None`` zijn; ``None`` als beide ontbreken.
            """
            branch_value = make_type(branch_value, float, None)
            if recursive_value is None and branch_value is None:
                new_value = None
            else:
                new_value = func([val for val in [recursive_value, branch_value] if val is not None])
            return new_value

        def loop_upstream_arcs(hydrovak, parent_tree_item, tree_item, target_level, distance):
            """Voeg recursief de bovenstroomse hydrovakken toe aan het boommodel en de kaart.

            De eerste bovenstroomse lijn (de hoofdtak) komt op hetzelfde niveau als het hydrovak
            zelf, onder ``parent_tree_item``. De tweede komt onder ``tree_item``. Elke volgende
            komt onder een eigen tussenregel ``"tak <i>"``, die op positie ``i - 2`` in
            ``tree_item`` wordt ingevoegd.

            Parameters
            ----------
            hydrovak : hydrovak_class
                Het hydrovak waarvan de bovenstroomse lijnen worden toegevoegd.
            parent_tree_item : LeggerTreeItem
                Ouder van ``tree_item`` in het boommodel.
            tree_item : LeggerTreeItem
                Het item van ``hydrovak`` in het boommodel.
            target_level : float or None
                Streefpeil van het huidige gebied; een bovenstroomse lijn met een ander
                streefpeil beëindigt de tak.
            distance : float
                Afstand van de startlijn tot het begin van ``hydrovak``.
            """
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
        """Geef de boom met startlijnen; bouwt de boom eerst op als dat nog niet is gebeurd.

        Returns
        -------
        dict
            ``{"children": [...]}`` met de startlijnen uit ``build_tree``; elke startlijn heeft
            zelf weer een lijst ``children`` met de tussenlijnen van bovenstroomse gebieden.
        """
        if self.arc_tree is None:
            self.build_tree()

        # todo: target level change arcs ...
        start_arc_tree = {"children": self.start_arcs}

        return start_arc_tree

    def set_tree_start_arc(self, id_start_arc):
        """Leg vast vanaf welke startlijn de boom wordt opgebouwd.

        Parameters
        ----------
        id_start_arc : int
            Volgnummer van de startlijn (sleutel in ``arc_tree``). Bij -1 gebeurt er niets.
        """
        if id_start_arc == -1:
            return

        self.start_arc_tree = id_start_arc

    def get_arc_by_id(self, id_arc):
        """Zoek het hydrovak met het gegeven id in de boom.

        Parameters
        ----------
        id_arc : int
            Id van het hydrovak (veld ``id``).

        Returns
        -------
        hydrovak_class or None
            Het eerste hydrovak in ``arc_tree`` met dit id; ``None`` als het niet voorkomt.
        """
        for arc in self.arc_tree.values():
            if arc["id"] == id_arc:
                return arc

    def get_arc_by_hydro_id(self, hydro_id_arc):
        """Zoek het hydrovak met de gegeven code in de boom.

        Parameters
        ----------
        hydro_id_arc : str
            Waarde die met het veld ``code`` van het hydrovak wordt vergeleken.

        Returns
        -------
        hydrovak_class or None
            Het eerste hydrovak in ``arc_tree`` met deze code; ``None`` als het niet voorkomt.
        """
        for arc in self.arc_tree.values():
            if arc["code"] == hydro_id_arc:
                return arc

    def get_start_arc_of_arc(self, arc: Line):
        """Zoek stroomafwaarts de startlijn van het gebied waar een hydrovak in ligt.

        Volgt ``downstream_line_nr`` tot een hydrovak dat geen benedenstroomse lijn heeft
        (``None`` of -1), dat ``is_start_arc`` is of dat naar zichzelf verwijst.

        Parameters
        ----------
        arc : hydrovak_class
            Het hydrovak uit ``arc_tree`` waar het zoeken begint.

        Returns
        -------
        hydrovak_class or None
            De gevonden start- of tussenlijn; ``None`` als ``arc`` zelf ``None`` is.

        Notes
        -----
        De type-annotatie zegt ``Line``, maar de methode leest sleutels zoals een hydrovak uit
        ``arc_tree`` ze heeft.
        """
        # recursive downstream till hline['downstream_line_nr'] is None
        while arc is not None:
            if arc["downstream_line_nr"] is None or arc["downstream_line_nr"] == -1:
                return arc
            if arc["is_start_arc"]:
                return arc
            if arc["line_nr"] == arc["downstream_line_nr"]:
                return arc
            arc = self.arc_tree[arc["downstream_line_nr"]]
