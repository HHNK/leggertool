"""Ongedaan maken, opnieuw doen en wissen van profielkeuzes in het hoofdvenster.

Een stap op de undo-stapel bestaat uit de wijzigingen per hydrovak (oude en
nieuwe keuze) en de boom (gebied en categoriefilter) waarin de stap is gezet.
"""

import logging

from qgis.PyQt.QtCore import (
    Qt,
)
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QMessageBox,
)

from legger.core.selected_profile import set_selected_variant
from legger.db.legger import (
    Varianten,
)
from legger.gui.user_message import messagebar_message

log = logging.getLogger("legger.legger.gui.views.legger_network_widget")


class LeggerWidgetUndo:
    """Deel van ``LeggerWidget``: ongedaan maken, opnieuw doen en wissen van profielkeuzes in het hoofdvenster.

    De klasse is een mixin en werkt alleen als deel van ``LeggerWidget``. Ze
    gebruikt van die klasse onder meer ``self.undo_stack``, ``self.session``,
    ``self.legger_model``, ``self.area_model`` en de knoppen ``undo_button``,
    ``redo_button`` en ``clear_variant_button``.
    """

    def _undo_context(self):
        """Geef de boom waarin een wijziging wordt gedaan.

        Returns
        -------
        dict
            Startpunt van het gebied (``area_line_nr``) en het categoriefilter
            (``category``) van de huidige leggerboom.
        """
        return {
            "area_line_nr": self.current_area_line_nr,
            "category": self.category_filter,
        }

    def update_undo_buttons(self):
        """Zet de undo- en redo-knop aan of uit op basis van de undo-stapel."""
        undo_count = self.undo_stack.undo_count
        redo_count = self.undo_stack.redo_count

        self.undo_button.setEnabled(undo_count > 0)
        self.undo_button.setText(f"undo ({undo_count})" if undo_count else "undo")

        self.redo_button.setEnabled(redo_count > 0)
        self.redo_button.setText(f"redo ({redo_count})" if redo_count else "redo")

    def _find_area_item(self, line_nr):
        """Zoek een gebied (startpunt) in de gebiedenboom.

        Parameters
        ----------
        line_nr : int
            ``line_nr`` van de startlijn van het gebied.

        Returns
        -------
        AreaTreeItem or None
            Het item van het gebied, of None als het niet gevonden is.
        """

        def search(node):
            """Zoek het gebied in de items onder ``node``, in de diepte.

            Parameters
            ----------
            node : AreaTreeItem
                Item waaronder gezocht wordt.

            Returns
            -------
            AreaTreeItem or None
                Het gevonden item, of None.
            """
            for child in node.childs:
                if child.area is not None and child.area.get("line_nr") == line_nr:
                    return child
                found = search(child)
                if found is not None:
                    return found
            return None

        return search(self.area_model.rootItem)

    def _switch_to_context(self, context):
        """Toon de leggerboom (gebied en categorie) waarin een undo-stap is gezet.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.

        Returns
        -------
        bool
            True als de gevraagde boom nu getoond wordt.

        Notes
        -----
        Een ander gebied wordt gekozen door het item in de gebiedenboom aan te
        vinken; dat bouwt de leggerboom opnieuw op. Een ander categoriefilter
        wordt gezet via de keuzelijst, nadat de selectie, de hover en het
        start- en eindpunt van de oude boom zijn gewist. Wordt het gebied of de
        categorie niet gevonden, dan verandert er voor dat deel niets en is de
        uitkomst False.
        """
        if context.get("area_line_nr") != self.current_area_line_nr:
            item = self._find_area_item(context.get("area_line_nr"))
            if item is not None:
                self.area_model.setDataItemKey(item, "selected", Qt.Checked)
                index = self.area_model.createIndex(item.row(), 0, item)
                self.open_parents_recursive_area(index)
                self.startpoint_tree_widget.scrollTo(index, QAbstractItemView.EnsureVisible)

        if context.get("category") != self.category_filter:
            combo_index = self.category_combo.findText(str(context.get("category")))
            if combo_index >= 0:
                # category_change keeps the selection of the old tree, so deselect
                # first (as is done when switching to another area)
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.legger_model.set_column_value("hover", False)
                self.legger_model.set_column_value("selected", False)
                self.legger_model.set_column_value("ep", False)
                self.legger_model.set_column_value("sp", False)
                # triggers category_change, which rebuilds the legger tree
                self.category_combo.setCurrentIndex(combo_index)

        return context == self._undo_context()

    def _switch_question(self, context, count, undo):
        """Maak de vraag of naar de boom van een undo-stap geschakeld moet worden.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.
        count : int
            Aantal hydrovakken dat de stap wijzigt.
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.

        Returns
        -------
        str
            Tekst van de vraag.
        """
        other_area = context.get("area_line_nr") != self.current_area_line_nr
        other_category = context.get("category") != self.category_filter
        if other_area and other_category:
            where = "in een ander gebied, met categoriefilter {0}".format(context.get("category"))
            target = "dat gebied"
        elif other_area:
            where = "in een ander gebied"
            target = "dat gebied"
        else:
            where = "met categoriefilter {0} (nu staat het filter op {1})".format(
                context.get("category"), self.category_filter
            )
            target = "dat filter"

        return "Deze stap wijzigt {count} {where}.\n\nNaar {target} gaan en de stap {action}?".format(
            count="1 hydrovak" if count == 1 else "{0} hydrovakken".format(count),
            where=where,
            target=target,
            action="ongedaan maken" if undo else "opnieuw uitvoeren",
        )

    def _confirm_switch(self, context, count, undo):
        """Vraag of naar de boom van een undo-stap geschakeld mag worden.

        Parameters
        ----------
        context : dict
            Context van de undo-stap, zie ``_undo_context``.
        count : int
            Aantal hydrovakken dat de stap wijzigt.
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.

        Returns
        -------
        bool
            True als de gebruiker wil schakelen.
        """
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Question)
        box.setWindowTitle("Ongedaan maken" if undo else "Opnieuw uitvoeren")
        box.setText(self._switch_question(context, count, undo))
        go_button = box.addButton("Ga daarheen", QMessageBox.AcceptRole)
        box.addButton("Annuleren", QMessageBox.RejectRole)
        box.setDefaultButton(go_button)
        box.exec_()
        return box.clickedButton() is go_button

    def _apply_history(self, undo):
        """Voer een stap van de undo-stapel door in de database en de boom.

        Eerst gaan alle wijzigingen naar de database. Pas als dat gelukt is
        worden de leggerboom en de undo-stapel bijgewerkt, zodat die bij een
        fout niet uiteen gaan lopen.

        Parameters
        ----------
        undo : bool
            True voor ongedaan maken, False voor opnieuw uitvoeren.

        Notes
        -----
        De stappen, in volgorde:

        1. De eerstvolgende stap wordt van de stapel gelezen zonder de positie
           te verschuiven (``peek_undo`` of ``peek_redo``). Is er geen stap,
           dan gebeurt er niets. Bij ongedaan maken worden de wijzigingen in
           omgekeerde volgorde doorgevoerd met de oude keuze (``"old"``), bij
           opnieuw uitvoeren in de oorspronkelijke volgorde met de nieuwe
           keuze (``"new"``).
        2. Er wordt gecontroleerd of alle varianten uit de stap nog bestaan;
           een herberekening kan ze hebben verwijderd. Ontbreekt er een, dan
           wordt de hele undo-stapel gewist, volgt een melding en wordt er
           niets doorgevoerd.
        3. Is de stap in een andere boom gezet (ander gebied of ander
           categoriefilter), dan wordt de gebruiker gevraagd om daarheen te
           gaan. Bij annuleren gebeurt er niets en blijft de stap staan.
        4. De keuzes worden met ``set_selected_variant`` in de sessie gezet en
           gecommit. Mislukt dat, dan volgt een rollback en een melding en
           blijven de stapel en de boom zoals ze waren.
        5. De positie op de stapel wordt verschoven (``commit_undo`` of
           ``commit_redo``) en de hydrovakken worden in de leggerboom
           bijgewerkt. Hydrovakken die niet in de getoonde boom staan worden
           geteld en aan het eind gemeld.
        6. Na het wisselen van boom wordt het hydrovak van de eerste wijziging
           van de stap geselecteerd. Anders wordt de tabel met varianten
           opnieuw gevuld als het geselecteerde hydrovak bij de gewijzigde
           hydrovakken hoort.
        7. Het lengteprofiel wordt opnieuw getekend en de knoppen worden
           bijgewerkt.

        Als het wisselen van boom na de bevestiging niet lukt (zie
        ``_switch_to_context``), worden de wijzigingen toch doorgevoerd; de
        hydrovakken tellen dan mee als buiten de getoonde boom.
        """
        step = self.undo_stack.peek_undo() if undo else self.undo_stack.peek_redo()
        if step is None:
            return

        action = "Ongedaan maken" if undo else "Opnieuw uitvoeren"
        key = "old" if undo else "new"
        changes = list(reversed(step["changes"])) if undo else list(step["changes"])

        # check if all variants still exist (they can be removed by a recalculation)
        variant_ids = set(c[key]["variant_id"] for c in changes if c[key]["variant_id"] is not None)
        if variant_ids:
            found = self.session.query(Varianten.id).filter(Varianten.id.in_(variant_ids))
            if found.count() != len(variant_ids):
                self.undo_stack.clear()
                self.update_undo_buttons()
                messagebar_message(
                    action,
                    "Een profielvariant uit de undo-geschiedenis bestaat niet meer. De undo-geschiedenis is gewist.",
                    1,
                    15,
                )
                return

        # the step was done in another tree: ask to go there first
        switched = False
        if step["context"] != self._undo_context():
            if not self._confirm_switch(step["context"], len(changes), undo):
                return
            # remarks are saved by the deselect that is part of switching trees
            switched = self._switch_to_context(step["context"])

        # 1: database
        try:
            for change in changes:
                set_selected_variant(
                    self.session,
                    change["hydro_id"],
                    change[key]["variant_id"],
                    change[key]["selected_on"],
                )
            self.session.commit()
        except Exception as e:
            log.exception(e)
            self.session.rollback()
            messagebar_message(
                action,
                "Doorvoeren is mislukt, er is niets gewijzigd. Zie het log voor details.",
                2,
                15,
            )
            return

        # 2: undo stack and legger tree
        if undo:
            self.undo_stack.commit_undo()
        else:
            self.undo_stack.commit_redo()

        not_in_tree = 0
        for change in changes:
            if not self._refresh_tree_node(change["hydro_id"], change[key]["variant_id"]):
                not_in_tree += 1

        # 3: variant table of the selected hydrovak
        changed_ids = [change["hydro_id"] for change in changes]
        if switched:
            # show the hydrovak where the change was started
            self.select_hydrovak(step["changes"][0]["hydro_id"])
        else:
            # compare on id: after a category change the selected item can be
            # an item of the previous tree
            selected = self.selected_hydrovak
            if (
                selected is not None
                and self.legger_model.selected is not None
                and selected.hydrovak.get("hydro_id") in changed_ids
            ):
                self.update_available_variants()

        self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
        self.update_undo_buttons()

        if not_in_tree:
            messagebar_message(
                action,
                "{0} hydrovak(ken) buiten de getoonde boom zijn gewijzigd.".format(not_in_tree),
                1,
                15,
            )

    def do_undo(self):
        """Maak de laatste profielkeuze ongedaan."""
        self._apply_history(undo=True)

    def do_redo(self):
        """Voer de laatst ongedaan gemaakte profielkeuze opnieuw uit."""
        self._apply_history(undo=False)

    def clear_active_variant(self):
        """Wis het gekozen profiel van het geselecteerde hydrovak.

        De rij wordt verwijderd uit ``geselecteerd`` en de actie komt op de
        undo-stapel, zodat het wissen ongedaan gemaakt kan worden. Daarna
        worden de boom, de tabel met varianten en het lengteprofiel bijgewerkt.
        Is er geen hydrovak geselecteerd, dan gebeurt er niets. Mislukt het
        opslaan, dan volgt een rollback en een melding.
        """
        node = self.legger_model.selected
        if not node:
            return

        hydro_id = node.hydrovak.get("hydro_id")

        try:
            old = set_selected_variant(self.session, hydro_id, None)
            self.session.commit()
        except Exception as e:
            log.exception(e)
            self.session.rollback()
            messagebar_message(
                "Wissen",
                "Wissen is mislukt, er is niets gewijzigd. Zie het log voor details.",
                2,
                15,
            )
            return

        self._update_tree_node(node, None)
        self.undo_stack.push(
            [
                {
                    "hydro_id": hydro_id,
                    "old": old,
                    "new": {"variant_id": None, "selected_on": None},
                }
            ],
            self._undo_context(),
        )

        # refresh the variant table and trigger repaint
        self.update_available_variants()
        self.sideview_widget.draw_selected_lines(self.sideview_widget._get_data())
        self.update_undo_buttons()
