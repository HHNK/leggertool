"""Beschikbare profielvarianten en de keuze daaruit in het hoofdvenster."""

import logging

from qgis.PyQt.QtCore import (
    Qt,
)
from sqlalchemy import or_

from legger.core.colors import interpolated_color
from legger.db.legger import (
    BegroeiingsVariant,
    HydroObject,
    Varianten,
)
from legger.gui.formats import try_round
from legger.gui.user_message import messagebar_message
from legger.gui.views.input_widget import DEFAULT_REMARK

from .legger_network_controls import (
    PRE_SELECTED,
    SHOW_ALL,
    STANDARD,
)

log = logging.getLogger("legger.legger.gui.views.legger_network_widget")


class LeggerWidgetVariants:
    """Deel van ``LeggerWidget``: beschikbare profielvarianten en de keuze daaruit in het hoofdvenster."""

    def update_available_variants(self):
        item = self.selected_hydrovak
        hydro_object = self.selected_hydrovak_db

        self.variant_model.removeRows(0, len(self.variant_model.rows))

        if hydro_object is None:
            return

        selected_variant_id = item.hydrovak.get("selected_variant_id")

        var = (
            self.session.query(Varianten)
            .join(BegroeiingsVariant)
            .filter(Varianten.hydro == hydro_object)
            .order_by(Varianten.diepte)
        )

        if self.active_begroeiings_variant == SHOW_ALL:
            pass
        elif self.active_begroeiings_variant == PRE_SELECTED:
            var = var.filter(
                or_(
                    Varianten.begroeiingsvariant == hydro_object.begroeiingsvariant,
                    Varianten.id == selected_variant_id,
                )
            )
        elif self.active_begroeiings_variant == STANDARD:
            var = (
                self.session.query(Varianten)
                .join(BegroeiingsVariant)
                .filter(Varianten.hydro == hydro_object)
                .filter(Varianten.standaard_profiel_code != None)
                .order_by(Varianten.diepte)
            )
        elif self.active_begroeiings_variant is not None:
            var = var.filter(
                or_(
                    BegroeiingsVariant.naam == self.active_begroeiings_variant,
                    Varianten.id == selected_variant_id,
                )
            )

        from legger import settings

        verhang = 3.0
        color_map = (
            (1.0, settings.LOW_COLOR),
            (3.0, settings.OK_COLOR),
            (4.0, settings.HIGH_COLOR),
        )
        # without target level the profiles are drawn relative to the waterline
        streefpeil = hydro_object.streefpeil if hydro_object.streefpeil is not None else 0.0
        profs = []
        for profile in var.all():
            active = selected_variant_id == profile.id
            over_width = None
            over_depth = None

            if (
                profile.hydro.kenmerken
                and profile.hydro.kenmerken[0].diepte is not None
                and profile.diepte is not None
            ):
                over_depth = profile.hydro.kenmerken[0].diepte - profile.diepte
            if (
                profile.hydro.kenmerken
                and profile.hydro.kenmerken[0].breedte is not None
                and profile.waterbreedte is not None
            ):
                over_width = profile.hydro.kenmerken[0].breedte - profile.waterbreedte

            prof_verhang = profile.verhang
            if prof_verhang is None or (profile.verhang_inlaat is not None and prof_verhang < profile.verhang_inlaat):
                prof_verhang = profile.verhang_inlaat

            if profile.standaard_profiel_code:
                bv_value = profile.standaard_profiel_code
                bv_color = [150, 150, 150]
            elif profile.id.startswith("m_"):
                bv_value = f"{profile.begroeiingsvariant.naam} (hand)"
                bv_color = [150, 255, 150]
            else:
                bv_value = profile.begroeiingsvariant.naam
                bv_color = [255, 255, 255]

            if over_width is None:
                over_width_color = [100, 100, 100]
            elif over_width < 0:
                over_width_color = [255, 0, 0]
            else:
                over_width_color = [255, 255, 255]

            profs.append(
                {
                    "is_standaard": True if profile.standaard_profiel_code else False,
                    "name": profile.id,
                    "active": active,  # digits differ far after the
                    "depth": profile.diepte,
                    "hydrau_depth": profile.diepte
                    if profile.hydraulische_diepte is None
                    else profile.hydraulische_diepte,
                    "hydrau_bottom_width": profile.hydraulische_bodembreedte,
                    "talud": profile.talud,
                    "width": profile.waterbreedte,
                    "begroeiingsvariant": bv_value,
                    "begroeiingsvariant_color": bv_color,
                    "over_depth": over_depth if over_depth is not None else None,
                    "over_width": over_width if over_depth is not None else None,
                    "over_width_color": over_width_color,
                    "verhang": profile.verhang,
                    "color": interpolated_color(
                        value=prof_verhang,
                        color_map=color_map,
                        alpha=(255 if active else 80),
                    ),
                    "verhang_inlaat": profile.verhang_inlaat,
                    "color_inlaat": interpolated_color(
                        value=profile.verhang_inlaat,
                        color_map=color_map,
                        alpha=(255 if active else 80),
                    ),
                    "score": profile.figuren[0].t_fit if profile.figuren else None,
                    "points": [
                        (-0.5 * profile.waterbreedte, streefpeil),
                        (-0.5 * profile.bodembreedte, streefpeil - profile.diepte),
                        (0.5 * profile.bodembreedte, streefpeil - profile.diepte),
                        (0.5 * profile.waterbreedte, streefpeil),
                    ],
                }
            )
        self.variant_model.insertRows(profs)

        # Update button state: enable if any variant is active
        has_active_variant = any(prof["active"] for prof in profs)
        self.clear_variant_button.setDisabled(not has_active_variant)

    def update_available_profiles(self, item, calc_out):
        """
        used for updating ranges after adding a profile manually
        """
        # first save
        if not calc_out.get("water_depth") or not calc_out.get("water_width"):
            return

        remark = (calc_out.get("opmerking") or "").strip()

        hydro_object = self.session.query(HydroObject).filter(HydroObject.id == item.hydrovak.get("hydro_id")).first()
        if hydro_object is not None:
            hydro_object.opmerkingen = self._merge_hydroobject_remarks(
                hydro_object.opmerkingen,
                remark,
            )

        found = False
        i = 0

        id_value_org = "m_{hydro_id}_{depth}_{begroeiingsvariant_id}".format(
            hydro_id=item.hydrovak.get("hydro_id"),
            depth=try_round(calc_out.get("water_depth"), 2),
            begroeiingsvariant_id=calc_out.get("begroeiingsvariant_id"),
        )
        id_value = id_value_org
        while not found:
            if i > 0:
                id_value = f"{id_value_org}_{i}"

            count = self.session.query(Varianten).filter(Varianten.id == id_value).count()

            if count == 0:
                found = True
            else:
                i += 1

        variant = Varianten(
            id=id_value,
            diepte=calc_out.get("water_depth"),
            waterbreedte=calc_out.get("water_width"),
            bodembreedte=calc_out.get("bottom_width"),
            talud=calc_out.get("talud"),
            hydraulische_diepte=calc_out.get("hydraulic_depth"),
            hydraulische_waterbreedte=calc_out.get("water_width"),
            hydraulische_bodembreedte=calc_out.get("hydraulic_bottom_width"),
            hydraulische_talud=calc_out.get("talud"),
            verhang=calc_out.get("gradient"),
            verhang_inlaat=calc_out.get("gradient_inlet"),
            afvoer_leidend=calc_out.get("gradient_inlet") > calc_out.get("gradient")
            if calc_out.get("gradient_inlet") is not None and calc_out.get("gradient") is not None
            else False,
            opmerkingen=remark or DEFAULT_REMARK,
            begroeiingsvariant_id=calc_out.get("begroeiingsvariant_id"),
            hydro_id=item.hydrovak.get("hydro_id"),
        )

        self.session.add(variant)
        self.session.commit()

        if item is not None:
            self.legger_model.setDataItemKey(
                item, "opmerkingen", hydro_object.opmerkingen if hydro_object is not None else remark
            )

        # update variant table
        self.on_select_edit_hydrovak(item)
        diepte = float(variant.diepte)

        if item.hydrovak.get("variant_max_depth") is None or diepte > item.hydrovak.get("variant_max_depth"):
            self.legger_model.setDataItemKey(item, "variant_max_depth", diepte)

        if item.hydrovak.get("variant_min_depth") is None or diepte < item.hydrovak.get("variant_min_depth"):
            self.legger_model.setDataItemKey(item, "variant_min_depth", diepte)

        # select variant
        # get item with id id_value
        from legger.gui.views.input_widget import first

        variant = first(self.variant_model.rows, lambda x: x.name.value == id_value)
        row_index = self.variant_model.rows.index(variant)
        col_index = None
        for i, col in enumerate(self.variant_model.columns):
            if col.name == "active":
                col_index = i
                break
        index = self.variant_model.index(row_index, col_index)
        self.variant_model.setData(index, True, Qt.CheckStateRole)

    def data_changed_variant(self, index):
        """
        changes during selection and hover of variant table

        index (QIndex): index of changed field
        """
        item = self.variant_model.rows[index.row()]
        if self.variant_model.columns[index.column()].name == "active":
            if item.active.value:
                self.show_edit_manual_input_button.setDisabled(False)
                self.clear_variant_button.setDisabled(False)

                # only one selected at the time
                item.color.value = list(item.color.value)[:3] + [255]
                for row in self.variant_model.rows:
                    if row.active.value and row != item:
                        row.active.value = False

                depth = item.depth.value
                selected_variant_id = item.name.value
                traject = []

                child_strategy = self.get_child_selection_strategy()

                if self.legger_model.ep:
                    traject = self.legger_model.ep.up(self.legger_model.selected)
                    traject.reverse()
                    if len(traject) > 0:
                        traject.pop(0)
                else:
                    if child_strategy in [
                        "selected_branch_till_value",
                        "selected_branch_till_end",
                    ]:
                        messagebar_message(
                            "Traject nodig",
                            "Selecteer eerst een traject (sp en ep) voordat diepte kan worden doorgetrokken.",
                            1,
                            15,
                        )
                        child_strategy = "selected_hydrovak"

                self.change_cache = []
                try:
                    self.loop_tree(
                        self.legger_model.selected,
                        depth=depth,
                        initial=False,
                        variant_id=selected_variant_id,
                        begroeiingsvariant=self.get_begroeiings_variant(),
                        child_strategy=child_strategy,
                        begroeiings_strategy=self.get_begroeiings_strategy(),
                        traject_nodes=traject,
                    )
                    self.session.commit()
                except Exception as e:
                    log.exception(e)
                    self.session.rollback()
                    # set tree back to the values in the database
                    for change in reversed(self.change_cache):
                        self._refresh_tree_node(change["hydro_id"], change["old"]["variant_id"])
                    messagebar_message(
                        "Profielkeuze",
                        "Opslaan van de profielkeuze is mislukt, de keuze is teruggedraaid. Zie het log voor details.",
                        2,
                        15,
                    )
                else:
                    # add changes to undo stack
                    self.undo_stack.push(self.change_cache, self._undo_context())
                finally:
                    self.change_cache = []
                # todo: update here the cumulative slope calculation

                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
                self.update_undo_buttons()
            else:
                # self.show_edit_manual_input_button.setDisabled(True)
                item.color.value = list(item.color.value)[:3] + [20]
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())

        elif self.variant_model.columns[index.column()].name == "hover":
            if item.hover.value:
                # only one selected at the time
                item.color.value = list(item.color.value)[:3] + [255]
                for row in self.variant_model.rows:
                    if row.hover.value and row != item:
                        row.hover.value = False

                depth = item.depth.value
                selected_variant_id = item.name.value
                traject = []
                self.legger_model.set_column_value("selected_depth_tmp", None)

                if self.legger_model.ep:
                    traject = self.legger_model.ep.up(self.legger_model.selected)
                    traject.reverse()
                    if len(traject) > 0:
                        traject.pop(0)

                else:
                    messagebar_message(
                        "Traject nodig",
                        "Selecteer eerst een traject (sp en ep) voordat diepte kan worden doorgetrokken.",
                        1,
                        15,
                    )
                    return

                hydrovakken = self.loop_tree(
                    self.legger_model.selected,
                    depth=depth,
                    initial=False,
                    hover=True,
                    variant_id=selected_variant_id,
                    begroeiingsvariant=self.get_begroeiings_variant(),
                    child_strategy=self.get_child_selection_strategy(),
                    begroeiings_strategy=self.get_begroeiings_strategy(),
                    traject_nodes=traject,
                )

                # set map visualisation of selected hydrovakken
                self.network._virtual_tree_layer.setSubsetString(
                    "\"hydro_id\" in ('{ids}')".format(
                        ids="','".join([str(hydrovak.hydrovak["hydro_id"]) for hydrovak in hydrovakken])
                    )
                )
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
            else:
                self.legger_model.set_column_value("selected_depth_tmp", None)
                # reset map visualisation
                self.network._virtual_tree_layer.setSubsetString("")
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())

    def onSelectBegroeiingsVariant(self):
        self.active_begroeiings_variant = self.begroeiings_combo.currentText()
        self.update_available_variants()

    def get_begroeiings_variant(self):
        return self.begroeiings_varianten[self.begroeiings_combo.currentText()]

    def get_begroeiings_strategy(self):
        return self.begroeiings_variant_strategies[self.begroeiings_strategy_combo.currentText()]

    def get_child_selection_strategy(self):
        return self.child_selection_strategies[self.child_selection_strategy_combo.currentText()]
