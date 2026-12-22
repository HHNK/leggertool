"""Beschikbare profielvarianten en de keuze daaruit in het hoofdvenster.

Vult de tabel met profielvarianten van het geselecteerde hydrovak, slaat een
handmatig ingevoerd profiel op als variant en verwerkt het aanvinken en
aanwijzen van een variant in de tabel.
"""

import logging

from qgis.PyQt.QtCore import (
    Qt,
)
from sqlalchemy import or_

from legger import settings
from legger.core.colors import interpolated_color
from legger.db.legger import (
    BegroeiingsVariant,
    HydroObject,
    Varianten,
)
from legger.gui.formats import try_round
from legger.gui.user_message import messagebar_message
from legger.gui.views.input_widget import DEFAULT_REMARK, first

from .legger_network_controls import (
    PRE_SELECTED,
    SHOW_ALL,
    STANDARD,
)

log = logging.getLogger(__name__)


class LeggerWidgetVariants:
    """Deel van ``LeggerWidget``: beschikbare profielvarianten en de keuze daaruit in het hoofdvenster.

    De klasse is een mixin en werkt alleen als deel van ``LeggerWidget``. Ze
    gebruikt van die klasse onder meer ``self.variant_model`` (de tabel met
    varianten), ``self.legger_model`` (de leggerboom), ``self.session``,
    ``self.selected_hydrovak`` en de keuzelijsten voor het begroeiingsfilter
    en de strategieen.
    """

    def update_available_variants(self):
        """Vul de tabel met profielvarianten van het geselecteerde hydrovak opnieuw.

        De tabel wordt eerst geleegd. Is er geen hydrovak geselecteerd
        (``self.selected_hydrovak_db`` is None), dan blijft de tabel leeg.
        Anders worden de varianten van het hydrovak opgehaald, gesorteerd op
        diepte, en gefilterd op ``self.active_begroeiings_variant``:

        - ``"alle"``: alle varianten;
        - ``"opgegeven"``: de varianten met de begroeiingsvariant van het
          hydrovak, plus de gekozen variant;
        - ``"standaard"``: alleen de varianten met een standaardprofielcode;
        - naam van een begroeiingsvariant: de varianten met die
          begroeiingsvariant, plus de gekozen variant.

        Per variant komt er een rij in ``self.variant_model`` met de maten, de
        overdiepte en overbreedte ten opzichte van de gemeten maten (eerste
        rij van ``kenmerken``), het verhang met kleur en de vier punten van
        het dwarsprofiel. De knop om de keuze te wissen staat alleen aan als
        een van de rijen de gekozen variant is. De knop "Bewerk profiel" staat
        alleen aan als het hydrovak een gekozen variant heeft.

        Notes
        -----
        - De kolom met de begroeiingsvariant toont de standaardprofielcode
          (grijs) als de variant die heeft, anders de naam van de
          begroeiingsvariant; bij een handmatig profiel (id begint met
          ``m_``) staat er ``(hand)`` achter en is de cel groen.
        - De kleur van de rij volgt uit het grootste van ``verhang`` en
          ``verhang_inlaat``, geinterpoleerd tussen de kleuren voor 1,0, 3,0
          en 4,0 (``LOW_COLOR``, ``OK_COLOR``, ``HIGH_COLOR`` uit de
          instellingen). De gekozen variant is dekkend, de andere zijn
          grotendeels doorzichtig.
        - De overbreedte is rood als de variant breder is dan de gemeten
          breedte en grijs als ze niet te bepalen is.
        - Zonder streefpeil worden de punten van het profiel getekend ten
          opzichte van de waterlijn (peil 0,0).

        Opvallend in de code:

        - ``over_width`` komt alleen in de rij als ``over_depth`` bekend is
          (de voorwaarde kijkt naar ``over_depth``, niet naar ``over_width``).
        - Bij het filter ``"standaard"`` wordt de gekozen variant niet
          toegevoegd als die geen standaardprofielcode heeft; bij de andere
          filters wel.
        """
        item = self.selected_hydrovak
        hydro_object = self.selected_hydrovak_db

        self.variant_model.removeRows(0, len(self.variant_model.rows))

        if hydro_object is None:
            return

        selected_variant_id = item.hydrovak.get("selected_variant_id")
        # also after undo, redo and clear: there is only something to edit with a selected variant
        self.show_edit_manual_input_button.setDisabled(not selected_variant_id)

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
            var = var.filter(Varianten.standaard_profiel_code.is_not(None))
        elif self.active_begroeiings_variant is not None:
            var = var.filter(
                or_(
                    BegroeiingsVariant.naam == self.active_begroeiings_variant,
                    Varianten.id == selected_variant_id,
                )
            )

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
                    "is_standaard": bool(profile.standaard_profiel_code),
                    "name": profile.id,
                    "active": active,
                    "depth": profile.diepte,
                    "hydrau_depth": profile.diepte
                    if profile.hydraulische_diepte is None
                    else profile.hydraulische_diepte,
                    "hydrau_bottom_width": profile.hydraulische_bodembreedte,
                    "talud": profile.talud,
                    "width": profile.waterbreedte,
                    "begroeiingsvariant": bv_value,
                    "begroeiingsvariant_color": bv_color,
                    "over_depth": over_depth,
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
        """Sla een handmatig ingevoerd profiel op als variant en kies het.

        Wordt aangeroepen bij het opslaan in het venster voor handmatige
        invoer. De opmerking wordt samengevoegd met de opmerkingen van het
        hydrovak, de variant wordt opgeslagen en gecommit, de tabel met
        varianten wordt opnieuw gevuld, de kleinste en grootste diepte van het
        hydrovak in de boom worden zo nodig verruimd en de nieuwe variant
        wordt in de tabel aangevinkt. Dat aanvinken zet de keuze door via
        ``data_changed_variant``. Verbergt het begroeiingsfilter de nieuwe
        variant, dan wordt het filter eerst op "alle" gezet en volgt een
        melding.

        Parameters
        ----------
        item : LeggerTreeItem
            Item van het hydrovak in de leggerboom.
        calc_out : dict
            Uitkomst van de handmatige invoer, met onder meer ``water_depth``,
            ``water_width``, ``bottom_width``, ``talud``, ``hydraulic_depth``,
            ``hydraulic_bottom_width``, ``gradient``, ``gradient_inlet``,
            ``begroeiingsvariant_id`` en ``opmerking``.

        Notes
        -----
        Zonder ``water_depth`` of ``water_width`` gebeurt er niets.

        Het id van de variant is ``m_<hydro_id>_<diepte>_<begroeiingsvariant_id>``,
        met de diepte afgerond op twee decimalen. Bestaat dat id al, dan komt
        er een volgnummer achter (``_1``, ``_2``, ...). ``afvoer_leidend`` is
        True als het verhang bij inlaat groter is dan het verhang.

        De naam wijkt af van wat de methode doet: er wordt een variant
        opgeslagen en gekozen, niet alleen een bereik bijgewerkt. De controle
        ``if item is not None`` staat na regels die ``item`` al gebruiken.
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
        self._commit()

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
        variant = first(self.variant_model.rows, lambda x: x.name.value == id_value)
        if variant is None:
            # the begroeiingsfilter hides the new variant: show all variants, so it can be selected
            # (triggers onSelectBegroeiingsVariant, which fills the table again)
            self.begroeiings_combo.setCurrentIndex(self.begroeiings_combo.findText(SHOW_ALL))
            messagebar_message(
                "Aangepast profiel",
                "Het nieuwe profiel valt buiten het begroeiingsfilter; het filter is op '{0}' gezet.".format(SHOW_ALL),
                0,
                15,
            )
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
        """Verwerk het aanvinken of aanwijzen van een variant in de tabel.

        Is gekoppeld aan ``dataChanged`` van ``self.variant_model``. Alleen
        wijzigingen in de kolommen ``active`` en ``hover`` doen iets.

        Parameters
        ----------
        index : QModelIndex
            Index van de gewijzigde cel in de tabel met varianten.

        Notes
        -----
        Kolom ``active``, aangevinkt bij een kunstwerkvak of pseudovak
        (``soort_vak`` 3 of 4): er wordt niets opgeslagen en niets
        doorgetrokken. Er volgt een melding en de tabel wordt opnieuw gevuld,
        zodat het vinkje weer bij de opgeslagen keuze staat (of nergens).

        Kolom ``active``, aangevinkt bij een ander hydrovak:

        1. De andere rijen worden uitgevinkt (er is hoogstens een variant
           gekozen) en de knoppen voor bewerken en wissen gaan aan.
        2. Het traject wordt bepaald: is er een eindpunt (``ep``), dan zijn
           dat de items van het geselecteerde hydrovak tot en met het
           eindpunt, zonder het geselecteerde hydrovak zelf. Is er geen
           eindpunt en vraagt de strategie om een traject
           (``selected_branch_...``), dan volgt een melding en wordt alleen
           het geselecteerde hydrovak gewijzigd.
        3. ``loop_tree`` trekt de variant door volgens de gekozen strategieen
           en de sessie wordt gecommit. De wijzigingen komen als een stap op
           de undo-stapel.
        4. Mislukt het opslaan, dan volgt een rollback, worden de al
           bijgewerkte hydrovakken in de boom teruggezet naar hun oude keuze,
           wordt de tabel met varianten opnieuw gevuld en volgt een melding.
           Er komt dan geen stap op de undo-stapel.
        5. Het lengteprofiel wordt opnieuw getekend en de knoppen voor
           ongedaan maken worden bijgewerkt.

        Kolom ``active``, uitgevinkt: de kleur van de rij wordt doorzichtig
        gemaakt en het lengteprofiel opnieuw getekend. De opgeslagen keuze
        verandert daarbij niet.

        Kolom ``hover``, aan: de andere rijen gaan uit de hover en de
        voorbeelddiepte (``selected_depth_tmp``) in de boom wordt gewist.
        Zonder eindpunt volgt een melding en stopt de verwerking, ook bij een
        strategie die geen traject nodig heeft. Met eindpunt loopt
        ``loop_tree`` met ``hover=True`` door de boom: er wordt niets
        opgeslagen, de hydrovakken die de variant zouden krijgen worden op de
        kaart getoond (filter op de laag van de boom) en het lengteprofiel
        wordt opnieuw getekend. Geeft ``loop_tree`` niets terug (de variant
        bestaat niet meer, of het geselecteerde hydrovak is een kunstwerk- of
        pseudovak), dan komt er geen filter op de kaartlaag.

        Kolom ``hover``, uit: de voorbeelddiepte en het filter op de kaartlaag
        worden gewist en het lengteprofiel wordt opnieuw getekend.
        """
        item = self.variant_model.rows[index.row()]
        if self.variant_model.columns[index.column()].name == "active":
            if item.active.value and self.legger_model.selected.hydrovak.get("soort_vak") in (3, 4):
                # kunstwerk- en pseudovakken krijgen geen profiel: vinkje terug naar de opgeslagen keuze
                messagebar_message(
                    "Profielkeuze",
                    "Een kunstwerkvak of pseudovak krijgt geen profiel; er is niets opgeslagen of doorgetrokken.",
                    1,
                    15,
                )
                self.update_available_variants()
            elif item.active.value:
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
                    self._commit()
                except Exception as e:
                    log.exception(e)
                    self.session.rollback()
                    # set tree back to the values in the database
                    for change in reversed(self.change_cache):
                        self._refresh_tree_node(change["hydro_id"], change["old"]["variant_id"])
                    # and the variant table: the checked row is not the saved choice
                    self.update_available_variants()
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

                if hydrovakken is None:
                    # loop_tree stopped at the selected hydrovak (variant does not exist anymore, or structure/pseudovak)
                    self.vl_tree_layer.setSubsetString("")
                else:
                    # set map visualisation of selected hydrovakken
                    self.vl_tree_layer.setSubsetString(
                        "\"hydro_id\" in ('{ids}')".format(
                            ids="','".join([str(hydrovak.hydrovak["hydro_id"]) for hydrovak in hydrovakken])
                        )
                    )
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
            else:
                self.legger_model.set_column_value("selected_depth_tmp", None)
                # reset map visualisation
                self.vl_tree_layer.setSubsetString("")
                # trigger repaint of sideview
                self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())

    def onSelectBegroeiingsVariant(self):
        """Neem de keuze uit het begroeiingsfilter over en vul de tabel met varianten opnieuw."""
        self.active_begroeiings_variant = self.begroeiings_combo.currentText()
        self.update_available_variants()

    def get_begroeiings_variant(self):
        """Geef de waarde die bij de keuze in het begroeiingsfilter hoort.

        Returns
        -------
        BegroeiingsVariant or str
            De gekozen begroeiingsvariant, of ``"all"``, ``"standard"`` of
            ``"pre_selected"`` bij de vaste opties.
        """
        return self.begroeiings_varianten[self.begroeiings_combo.currentText()]

    def get_begroeiings_strategy(self):
        """Geef de gekozen strategie voor de begroeiingsvariant bij het doortrekken.

        Returns
        -------
        str
            ``"all_upstream"`` of ``"only_this_hydrovak"``.
        """
        return self.begroeiings_variant_strategies[self.begroeiings_strategy_combo.currentText()]

    def get_child_selection_strategy(self):
        """Geef de gekozen strategie voor welke hydrovakken bij het doortrekken meegaan.

        Returns
        -------
        str
            Een van de waarden van ``child_strategy`` van ``loop_tree``.
        """
        return self.child_selection_strategies[self.child_selection_strategy_combo.currentText()]
