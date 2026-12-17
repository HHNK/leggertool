"""Doorlopen en bijwerken van de boom met hydrovakken in het hoofdvenster.

Bevat ``loop_tree``, dat een gekozen profielvariant vanaf een hydrovak
bovenstrooms doortrekt, en de hulpmethoden die de kolommen van de gekozen
variant in de leggerboom vullen.
"""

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
    """Deel van ``LeggerWidget``: doorlopen en bijwerken van de boom met hydrovakken in het hoofdvenster.

    De klasse is een mixin en werkt alleen als deel van ``LeggerWidget``. Ze
    gebruikt van die klasse onder meer ``self.legger_model`` (de leggerboom),
    ``self.session`` (sessie op de leggerdatabase) en ``self.change_cache``
    (lijst waarin ``loop_tree`` de gedane wijzigingen bijhoudt).
    """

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

        Notes
        -----
        Naast breedte, diepte, variant en begroeiingsvariant worden het
        verhang, de score (``t_fit`` van het eerste figuur van de variant) en
        de overdiepte en overbreedte (gemeten maat min maat van de variant)
        gezet. ``selected_depth`` wordt als laatste gezet, omdat die wijziging
        de kleuren van de hele regel opnieuw laat tekenen.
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
        """Trek een profielvariant door over een hydrovak en de bovenstroomse hydrovakken.

        Verwerkt eerst ``node`` zelf en roept zichzelf daarna aan voor de
        bovenstroomse items die bij ``child_strategy`` horen. Bij het eerste
        hydrovak wordt de variant via ``variant_id`` gekozen; de recursieve
        aanroepen geven geen ``variant_id`` door, zodat bovenstrooms een variant
        op diepte wordt gezocht.

        Parameters
        ----------
        node : LeggerTreeItem
            Item in de leggerboom waar deze stap op werkt.
        depth : float, optional
            Diepte die doorgetrokken wordt. Bij ``initial=True`` wordt de waarde
            vervangen door ``selected_depth`` van het item.
        initial : bool, optional
            True voor de eerste doorloop na het opbouwen van de boom. De al
            opgeslagen keuze van elk hydrovak wordt dan in de boom getoond en er
            wordt niets opgeslagen.
        hover : bool, optional
            True om alleen een voorbeeld te tonen: de diepte komt in de kolom
            ``selected_depth_tmp`` en er wordt niets opgeslagen.
        begroeiingsvariant : BegroeiingsVariant or int or str, optional
            Keuze uit het begroeiingsfilter: een begroeiingsvariant, het id
            daarvan, of een van de teksten ``"all"``, ``"standard"`` en
            ``"pre_selected"``.
        variant_id : str, optional
            Id van de variant voor dit hydrovak. Zonder id wordt een variant op
            diepte gezocht. Bij ``initial=True`` wordt de waarde vervangen door
            ``selected_variant_id`` van het item.
        child_strategy : str, optional
            Welke bovenstroomse hydrovakken meegaan:

            - ``"selected_hydrovak"``: alleen dit hydrovak;
            - ``"selected_branch_till_value"``: de items uit ``traject_nodes``,
              tot een hydrovak dat al een gekozen variant heeft;
            - ``"selected_branch_till_end"``: alle items uit ``traject_nodes``,
              ook als ze al een gekozen variant hebben;
            - ``"upstream_till_value"``: alle bovenstroomse hydrovakken met
              zijtakken (``node.younger()``), per tak tot een hydrovak dat al
              een gekozen variant heeft;
            - ``"upstream_till_end"``: alle bovenstroomse hydrovakken met
              zijtakken, ook als ze al een gekozen variant hebben.
        begroeiings_strategy : str, optional
            Welke begroeiingsvariant bovenstrooms gezocht wordt:

            - ``"all_upstream"``: dezelfde begroeiingsvariant als meegegeven of
              als die van de gekozen variant;
            - ``"only_this_hydrovak"``: bovenstrooms de begroeiingsvariant van
              het hydrovak zelf.

            Elke andere waarde, ook de standaardwaarde ``"pre_selected"``, werkt
            voor het zoeken als ``"only_this_hydrovak"``, maar geeft
            ``begroeiingsvariant`` wel ongewijzigd door.
        traject_nodes : list of LeggerTreeItem, optional
            De items van het gekozen traject, in stroomopwaartse volgorde en
            zonder het startitem. Wordt alleen gebruikt bij de strategieen
            ``selected_branch_...``. Bij elke stap wordt het eerste item uit de
            lijst gehaald; de lijst van de aanroeper wordt dus leeggemaakt.

        Returns
        -------
        list of LeggerTreeItem or None
            ``node`` en alle bovenstroomse items waar de doorloop langs is
            gekomen, ook de items die zijn overgeslagen. None als de doorloop
            bij ``node`` is gestopt; ``node`` en wat daar bovenstrooms van ligt
            zijn dan niet gewijzigd.

        Notes
        -----
        Per hydrovak gebeurt het volgende, in deze volgorde.

        1. Stoppen op een bestaande keuze. Is het geen eerste doorloop, is er
           geen ``variant_id`` en is de strategie ``..._till_value``, dan stopt
           de doorloop zodra het hydrovak al een gekozen variant heeft. Dit
           geldt niet voor het hydrovak waar de keuze begint, want dat krijgt
           een ``variant_id``.
        2. Overslaan. Het hydrovak krijgt geen profiel, maar de doorloop gaat
           wel verder, als het hydrovak geen varianten heeft
           (``variant_min_depth`` is None), als ``soort_vak`` 3 of 4 is, of als
           het bij de eerste doorloop geen gekozen variant heeft.
        3. Variant zoeken. Met ``variant_id`` is dat de variant met dat id.
           Is ``begroeiingsvariant`` dan None of ``"all"``, dan wordt de
           begroeiingsvariant van die variant overgenomen voor de hydrovakken
           bovenstrooms. Zonder ``variant_id`` wordt binnen het hydrovak een
           variant gezocht met dezelfde diepte (marge ``precision``) en:

           - bij ``"all_upstream"`` met een begroeiingsvariant die geen tekst
             is: met die begroeiingsvariant;
           - anders: met de begroeiingsvariant van het hydrovak, of met de
             standaard begroeiingsvariant als het hydrovak er geen heeft.

           Het filter ``"standard"`` of ``"pre_selected"`` is een tekst en komt
           dus altijd in het tweede geval uit.
        4. Toepassen. Is er een variant gevonden, dan wordt de eerste gebruikt.
           Bij ``hover`` wordt alleen ``selected_depth_tmp`` gezet. Anders
           worden de kolommen van de boom gevuld en, behalve bij de eerste
           doorloop, wordt de keuze in de sessie gezet met
           ``set_selected_variant`` en toegevoegd aan ``self.change_cache``
           (met de oude en de nieuwe keuze, voor ongedaan maken). De sessie
           wordt hier niet gecommit; dat doet de aanroeper.
        5. Geen variant gevonden. De doorloop stopt bij dit hydrovak en gaat
           in deze tak niet verder bovenstrooms. Alleen bij de eerste doorloop
           gaat de doorloop wel verder.

        Bij de eerste doorloop worden altijd alle bovenstroomse items
        doorlopen, wat ``child_strategy`` ook is.

        Opvallend in de code:

        - Bij een ``variant_id`` zonder ``begroeiingsvariant`` (None) wordt het
          eerste resultaat gelezen zonder te controleren of de variant bestaat.
          De controle ``profile_variant.count()`` geldt door de volgorde van
          ``or`` en ``and`` alleen voor de waarde ``"all"``.
        - De begroeiingsvariant wordt vergeleken met ``like`` in plaats van
          met ``==``.
        - Het commentaar in de code spreekt van "downstream", maar
          ``node.younger()`` geeft de bovenstroomse items.
        - De variabele ``did_select_depth`` wordt gezet maar niet gebruikt.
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
