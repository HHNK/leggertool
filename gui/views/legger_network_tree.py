"""Doorlopen en bijwerken van de boom met hydrovakken in het hoofdvenster."""

import datetime
import logging

from qgis.PyQt.QtCore import (
    Qt,
)
from sqlalchemy import and_, or_

from legger.core.selected_profile import set_selected_variant
from legger.db.legger import (
    HydroObject,
    Varianten,
)
from legger.gui.formats import try_round

from .legger_network_controls import (
    precision,
)

log = logging.getLogger("legger.legger.gui.views.legger_network_widget")


class LeggerWidgetTree:
    """Deel van ``LeggerWidget``: doorlopen en bijwerken van de boom met hydrovakken in het hoofdvenster."""

    def _find_tree_node(self, hydro_id):
        """Zoek het hydrovak in de huidige leggerboom.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.

        Returns
        -------
        LeggerTreeItem or None
            Het item in de boom, of None als het hydrovak niet in de huidige
            boom staat.
        """
        if self.legger_model.rootItem.childCount() == 0:
            return None

        root_node = self.legger_model.rootItem.child(0)
        if root_node.hydrovak.get("hydro_id") == hydro_id:
            return root_node

        index = self.legger_model.find_younger(
            self.legger_model.createIndex(root_node.row(), 0, root_node),
            "hydro_id",
            hydro_id,
        )
        if index is None:
            return None
        return self.legger_model.data(index, role=Qt.UserRole)

    def _update_tree_node(self, node, variant, depth=None):
        """Vul of leeg de kolommen van de gekozen variant in de leggerboom.

        Parameters
        ----------
        node : LeggerTreeItem
            Item van het hydrovak in de boom.
        variant : Varianten or None
            Gekozen variant, of None om de kolommen te legen.
        depth : float, optional
            Te tonen diepte. Standaard de diepte van de variant.
        """
        if variant is None:
            values = {
                "selected_width": None,
                "selected_variant_id": None,
                "selected_begroeiingsvariant_id": None,
                "verhang": None,
                "verhang_inlaat": None,
                "score": None,
                "over_depth": None,
                "over_width": None,
            }
            depth = None
        else:
            if depth is None:
                depth = variant.diepte
            width = variant.waterbreedte

            over_depth = node.hydrovak.get("depth") - depth if node.hydrovak.get("depth") is not None else None
            over_width = node.hydrovak.get("width") - width if node.hydrovak.get("width") is not None else None

            figuren = variant.figuren
            score = "{0:.2f}".format(figuren[0].t_fit) if len(figuren) > 0 else None

            values = {
                "selected_width": width,
                "selected_variant_id": variant.id,
                "selected_begroeiingsvariant_id": variant.begroeiingsvariant_id,
                "verhang": try_round(variant.verhang, 1, "-"),
                "verhang_inlaat": try_round(variant.verhang_inlaat, 1, "-"),
                "score": score,
                "over_depth": "{}".format(try_round(over_depth, 2, "-")),
                "over_width": "{}".format(try_round(over_width, 2, "-")),
            }

        for key, value in values.items():
            self.legger_model.setDataItemKey(node, key, value)
        # selected depth as last, because this triggers redraw of colors of full line
        self.legger_model.setDataItemKey(node, "selected_depth", depth)

    def _refresh_tree_node(self, hydro_id, variant_id):
        """Werk de leggerboom bij naar de gekozen variant van een hydrovak.

        Parameters
        ----------
        hydro_id : int
            Id van het hydrovak.
        variant_id : str or None
            Id van de gekozen variant, of None als de keuze is gewist.

        Returns
        -------
        bool
            True als het hydrovak in de huidige boom staat en is bijgewerkt.
        """
        node = self._find_tree_node(hydro_id)
        if node is None:
            return False

        variant = None
        if variant_id is not None:
            variant = self.session.query(Varianten).filter(Varianten.id == variant_id).first()
        self._update_tree_node(node, variant)
        return True

    def loop_tree(
        self,
        node,
        depth=None,
        initial=False,
        hover=False,
        begroeiingsvariant=None,
        variant_id=None,
        child_strategy="selected_branch_till_value",
        begroeiings_strategy="pre_selected",
        traject_nodes=None,
    ):
        """
        recursive loop over younger items where depth can be applied according to
        available profiles

        initial (bool): initiele loop om aantal berekende velden te bepalen
        child_strategy (str):
                options:
                   - 'selected_branch_till_value',
                   - 'selected_branch_till_end',
                   - 'selected_hydrovak',
                   - 'upstream_till_value',
                   - 'upstream_till_end'
        begroeiings_strategy (str):
                options:
                    - 'only_this_hydrovak'
                    - 'all_upstream'
                    - 'minimum' --> not implemented yet
                    - 'maximum' --> not implemented yet
        :return:
        """
        profile_variant_count = None

        output_hydrovakken = [node]
        if initial:
            variant_id = node.hydrovak.get("selected_variant_id")
            depth = node.hydrovak.get("selected_depth")
        elif (
            variant_id is None
            and child_strategy in ["selected_branch_till_value", "upstream_till_value"]
            and node.hydrovak.get("selected_variant_id")
        ):
            # stop here, already value there
            return

        did_select_depth = False
        if initial and variant_id is None:
            pass
        elif node.hydrovak["variant_min_depth"] is None or node.hydrovak.get("soort_vak") in [3, 4]:
            # no variants available, so skip this one and continue downstream
            # pseudovak or structure, continue downstream
            pass
        else:
            # get selected variant. if variant_id is None, try based on depth and begroeiingsvariant
            if variant_id is not None:
                profile_variant = self.session.query(Varianten).filter(Varianten.id == variant_id)
                if begroeiingsvariant is None or begroeiingsvariant == "all" and profile_variant.count():
                    begroeiingsvariant = profile_variant[0].begroeiingsvariant_id
            else:
                # use given begroeiingsvariant if stategy is all_upstream otherwise use begroeiingsgraad
                # set on hydrovak or the default begroeiingsgraad
                # (correct begroeiingsvariant of first hydrovak is selected by setting variant_id)
                #  "type(begroeiingsvariant) != str" is to filter out setting 'all'
                if (
                    begroeiings_strategy == "all_upstream"
                    and begroeiingsvariant is not None
                    and type(begroeiingsvariant) != str
                ):
                    if type(begroeiingsvariant) == int:
                        begroeiingsvariant_int = begroeiingsvariant
                    else:
                        begroeiingsvariant_int = begroeiingsvariant.id

                    profile_variant = self.session.query(Varianten).filter(
                        Varianten.hydro_id == node.hydrovak.get("hydro_id"),
                        Varianten.begroeiingsvariant_id.like(begroeiingsvariant_int),
                        Varianten.diepte < depth + precision,
                        Varianten.diepte > depth - precision,
                    )
                else:
                    profile_variant = self.session.query(Varianten).filter(
                        Varianten.hydro_id == node.hydrovak.get("hydro_id"),
                        or_(
                            Varianten.hydro.has(HydroObject.begroeiingsvariant_id == Varianten.begroeiingsvariant_id),
                            and_(
                                Varianten.hydro.has(HydroObject.begroeiingsvariant_id == None),
                                Varianten.begroeiingsvariant.has(is_default=True),
                            ),
                        ),
                        Varianten.diepte < depth + precision,
                        Varianten.diepte > depth - precision,
                    )

            profile_variants = profile_variant.all()
            profile_variant_count = len(profile_variants) if profile_variants else 0

            if profile_variant_count > 0:
                if hover:
                    # self.legger_model.setDataItemKey(node, 'sel d', depth)
                    self.legger_model.setDataItemKey(node, "selected_depth_tmp", depth)
                    did_select_depth = True
                else:
                    profilev = profile_variants[0]
                    self._update_tree_node(node, profilev, depth=depth)

                    if not initial:
                        hydro_id = node.hydrovak.get("hydro_id")
                        selected_on = datetime.datetime.now()
                        old = set_selected_variant(self.session, hydro_id, profilev.id, selected_on)
                        self.change_cache.append(
                            {
                                "hydro_id": hydro_id,
                                "old": old,
                                "new": {
                                    "variant_id": profilev.id,
                                    "selected_on": selected_on,
                                },
                            }
                        )
            elif not initial:
                # no variant which fits criteria. stop iteration here
                return

        if begroeiings_strategy == "only_this_hydrovak":
            begroeiingsvariant = None
        elif begroeiings_strategy == "all_upstream":
            # keep variant as it is
            pass
        # elif begroeiings_strategy == 'minimum':
        #     pass
        # elif begroeiings_strategy == 'maximum':
        #     pass

        if child_strategy == "selected_hydrovak":
            loop_childs = []
        elif child_strategy in ["upstream_till_value", "upstream_till_end"] or initial:
            loop_childs = node.younger()
        else:  # 'selected_branch_till_value', 'selected_branch_till_end'
            if traject_nodes is None or len(traject_nodes) == 0:
                loop_childs = []
            else:
                child = traject_nodes.pop(0)
                loop_childs = [child]

        for young in loop_childs:
            hydrovakken = self.loop_tree(
                young,
                depth=depth,
                initial=initial,
                hover=hover,
                begroeiingsvariant=begroeiingsvariant,
                child_strategy=child_strategy,
                begroeiings_strategy=begroeiings_strategy,
                traject_nodes=traject_nodes,
            )
            if hydrovakken is not None:
                output_hydrovakken += hydrovakken

        return output_hydrovakken
