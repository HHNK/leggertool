"""Verwerken van wijzigingen in de bomen en de opmerkingen bij een hydrovak in het hoofdvenster."""

import logging
import sqlite3

from qgis.core import QgsFeature, QgsField, QgsFields, QgsGeometry, QgsPointXY
from qgis.PyQt.QtCore import (
    QMetaType,
    Qt,
)

from legger.db.legger import (
    HydroObject,
)
from legger.gui.qt_models.legger_tree import LeggerTreeItem
from legger.gui.user_message import messagebar_message

log = logging.getLogger(__name__)


class LeggerWidgetHandlers:
    """Deel van ``LeggerWidget``: verwerken van wijzigingen in de bomen en de opmerkingen bij een hydrovak in het hoofdvenster.

    De klasse is een mixin en werkt alleen als deel van ``LeggerWidget``. Ze
    gebruikt van die klasse onder meer ``self.legger_model``,
    ``self.area_model``, ``self.variant_model``, ``self.session``,
    ``self.network``, ``self.selected_hydrovak``, ``self.selected_hydrovak_db``,
    ``self._new_window``, de kaartlagen (``vl_hover_layer``,
    ``vl_selected_layer``, ``vl_track_layer``, ``vl_startpoint_hover_layer``,
    ``vl_tree_layer``) en de methoden ``loop_tree``, ``_find_tree_node`` en
    ``update_available_variants`` uit de andere delen.
    """

    def data_changed_legger_tree(self, index, to_index):
        """Verwerk een wijziging in de leggerboom: hover, selectie, startpunt of eindpunt.

        Is gekoppeld aan ``dataChanged`` van ``self.legger_model``. Wat er
        gebeurt hangt af van de kolom van ``index``; wijzigingen in andere
        kolommen dan ``hover``, ``selected``, ``sp`` en ``ep`` doen niets.

        Parameters
        ----------
        index : QModelIndex
            Index van de gewijzigde cel.
        to_index : QModelIndex
            Laatste index van het gewijzigde bereik. Wordt niet gebruikt.

        Notes
        -----
        Kolom ``hover``: de kaartlaag voor de hover wordt geleegd. Staat de
        hover aan, dan komt de geometrie van het hydrovak in die laag. Heeft
        het object geen veld ``id`` (``KeyError``), dan wordt er niets
        toegevoegd.

        Kolom ``selected``:

        - Uitgevinkt: de opmerking wordt opgeslagen (``save_remarks``). Gaat
          het om het hydrovak dat geselecteerd was (vergeleken op
          ``hydro_id``), dan worden ``selected_hydrovak`` en
          ``selected_hydrovak_db`` leeggemaakt, zodat een latere
          ``save_remarks`` de opmerking niet overschrijft met het lege
          tekstveld. Het venster voor handmatige invoer sluit, het
          opmerkingenveld en de knop voor het kijkprofiel gaan uit en de
          kaartlaag met de selectie wordt geleegd.
        - Aangevinkt op een tak (item met ``tak``): de selectie wordt
          doorgezet naar het tweede item van ``node.younger()``.
        - Aangevinkt op een hydrovak: de geometrie komt in de kaartlaag met de
          selectie, ``on_select_edit_hydrovak`` vult het opmerkingenveld en de
          tabel met varianten, en de knop voor een nieuw profiel gaat aan. De
          knop voor bewerken gaat aan als het hydrovak een gekozen variant
          heeft.
        - Uitgevinkt en er is geen ander hydrovak geselecteerd: de tabel met
          varianten wordt geleegd en de knoppen voor een nieuw profiel,
          bewerken en wissen gaan uit.

        Kolommen ``sp`` en ``ep``:

        - Ontbreekt het startpunt of het eindpunt, dan wordt de kaartlaag van
          het traject geleegd.
        - Staat de wijziging op een tak, dan wordt het startpunt of eindpunt
          doorgezet naar het tweede item van ``node.younger()``.
        - Zijn beide gezet, dan wordt vanaf het eindpunt benedenstrooms tot en
          met het startpunt gelopen. De geometrie van de hydrovakken komt in
          de kaartlaag van het traject; takken worden overgeslagen. De laag
          wordt daarbij niet eerst geleegd.

        De knop "Volgend eindpunt" staat aan zolang er een startpunt is.
        """
        # activate draw
        node = self.legger_model.data(index, role=Qt.UserRole)

        if self.legger_model.columns[index.column()].get("field") == "hover":
            ids = [feat.id() for feat in self.vl_hover_layer.getFeatures()]
            self.vl_hover_layer.dataProvider().deleteFeatures(ids)

            if node.hydrovak.get("hover"):
                features = []

                feat = QgsFeature()
                feat.setGeometry(node.hydrovak.get("feature").geometry())

                try:
                    feat.setAttributes([node.hydrovak.get("feature")["id"]])

                    features.append(feat)
                    self.vl_hover_layer.dataProvider().addFeatures(features)
                except KeyError:
                    pass

            self.vl_hover_layer.commitChanges()
            self.vl_hover_layer.updateExtents()
            self.vl_hover_layer.triggerRepaint()

        elif self.legger_model.columns[index.column()].get("field") == "selected":
            if self.legger_model.data(index, role=Qt.CheckStateRole) == Qt.Unchecked:
                self.save_remarks()
                # no hydrovak selected anymore: prevent that a later save_remarks
                # (on close) overwrites the remark with the emptied text field
                # compare on id: after a category change the selected item can be
                # an item of the previous tree
                if self.selected_hydrovak is not None and node.hydrovak.get(
                    "hydro_id"
                ) == self.selected_hydrovak.hydrovak.get("hydro_id"):
                    self.selected_hydrovak = None
                    self.selected_hydrovak_db = None

                if self._new_window is not None:
                    self._new_window.close()
                self.selected_variant_remark.setPlainText("")
                self.selected_variant_remark.setDisabled(True)
                self.kijk_variant_knop.setDisabled(True)

                ids = [feat.id() for feat in self.vl_selected_layer.getFeatures()]
                self.vl_selected_layer.dataProvider().deleteFeatures(ids)

            if node.hydrovak.get("selected"):
                if node.hydrovak.get("tak"):
                    self.legger_model.setDataItemKey(node.younger()[1], "selected", Qt.Checked)
                else:
                    features = []

                    feat = QgsFeature()
                    feat.setGeometry(node.hydrovak.get("feature").geometry())

                    feat.setAttributes([node.hydrovak.get("feature")["id"]])

                    features.append(feat)
                    self.vl_selected_layer.dataProvider().addFeatures(features)

            self.vl_selected_layer.commitChanges()
            self.vl_selected_layer.updateExtents()
            self.vl_selected_layer.triggerRepaint()

            if node.hydrovak.get("tak"):
                pass
            elif node.hydrovak.get("selected"):
                self.on_select_edit_hydrovak(node)
                self.show_manual_input_button.setDisabled(False)
                if node.hydrovak.get("selected_variant_id"):
                    self.show_edit_manual_input_button.setDisabled(False)

            elif (
                self.legger_model.selected is None
                or self.legger_model.data(index, role=Qt.UserRole) == self.legger_model.selected
            ):
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.show_manual_input_button.setDisabled(True)
                self.show_edit_manual_input_button.setDisabled(True)
                self.clear_variant_button.setDisabled(True)

        elif self.legger_model.columns[index.column()].get("field") in ["ep", "sp"]:
            # clear current track
            if self.legger_model.sp is None or self.legger_model.ep is None:
                ids = [feat.id() for feat in self.vl_track_layer.getFeatures()]
                self.vl_track_layer.dataProvider().deleteFeatures(ids)
                self.vl_track_layer.commitChanges()
                self.vl_track_layer.triggerRepaint()
            elif node.hydrovak.get("tak"):
                if self.legger_model.columns[index.column()].get("field") == "ep":
                    self.legger_model.setDataItemKey(node.younger()[1], "ep", Qt.Checked)
                if self.legger_model.columns[index.column()].get("field") == "sp":
                    self.legger_model.setDataItemKey(node.younger()[1], "sp", Qt.Checked)
            elif self.legger_model.sp and self.legger_model.ep:
                features = []

                fields = QgsFields()
                fields.append(QgsField("id", QMetaType.Type.Int))

                def loop_rec(node):
                    """Verzamel vanaf ``node`` benedenstrooms de hydrovakken tot en met het startpunt.

                    Parameters
                    ----------
                    node : LeggerTreeItem
                        Item vanaf waar gelopen wordt.
                    """
                    # a "tak" row is not a hydrovak: skip it and go on with the row before it
                    if not node.hydrovak.get("tak"):
                        feat = QgsFeature(fields)
                        feat.setGeometry(node.hydrovak.get("feature").geometry())

                        feat.setAttributes([node.hydrovak.get("feature")["id"]])

                        features.append(feat)

                    if node != self.legger_model.sp:
                        loop_rec(node.older())

                loop_rec(self.legger_model.ep)

                self.vl_track_layer.dataProvider().addFeatures(features)
                self.vl_track_layer.commitChanges()
                self.vl_track_layer.updateExtents()
                self.vl_track_layer.triggerRepaint()

            if self.legger_model.sp is not None:
                self.next_endpoint_button.setDisabled(False)
            else:
                self.next_endpoint_button.setDisabled(True)

    def data_changed_area_model(self, index, to_index):
        """Verwerk een wijziging in de gebiedenboom: keuze van een gebied of hover.

        Is gekoppeld aan ``dataChanged`` van ``self.area_model``.

        Parameters
        ----------
        index : QModelIndex
            Index van de gewijzigde cel.
        to_index : QModelIndex
            Laatste index van het gewijzigde bereik. Wordt niet gebruikt.

        Notes
        -----
        Kolom ``selected``, aangevinkt: de tabel met varianten wordt geleegd,
        en hover, selectie, startpunt en eindpunt in de leggerboom worden
        gewist. Het venster voor handmatige invoer sluit. Daarna wordt het
        gebied het startpunt van het netwerk, wordt de leggerboom opnieuw
        opgebouwd met het huidige categoriefilter, zet ``loop_tree`` met
        ``initial=True`` de opgeslagen profielkeuzes in de boom en zoomt de
        kaart naar het gebied. Bij uitvinken gebeurt er niets.

        Kolom ``hover``: de kaartlaag voor de hover van startpunten wordt
        geleegd. Staat de hover aan, dan komt het punt van het gebied in die
        laag.
        """
        if self.area_model.columns[index.column()].get("field") == "selected":
            # clear display elements

            if self.area_model.data(index, role=Qt.CheckStateRole) == Qt.Checked:
                self.variant_model.removeRows(0, len(self.variant_model.rows))
                self.legger_model.set_column_value("hover", False)
                self.legger_model.set_column_value("selected", False)
                self.legger_model.set_column_value("ep", False)
                self.legger_model.set_column_value("sp", False)

                if self._new_window is not None:
                    self._new_window.close()

                area_item = self.area_model.data(index, role=Qt.UserRole)

                self.current_area_line_nr = area_item.area.get("line_nr")
                self.network.set_tree_start_arc(self.current_area_line_nr)

                self.legger_model.clear()

                root = LeggerTreeItem(None, None)
                self.network.get_tree_data(root, self.category_filter)
                self.legger_model.setNewTree(root.childs)
                self.legger_model.set_column_sizes_on_view(self.legger_tree_widget)
                if len(root.childs) > 0:
                    self.loop_tree(root.childs[0], initial=True)

                canvas = self.iface.mapCanvas()
                extent = self.vl_tree_layer.extent()
                if extent:
                    extent.scale(1.2)
                    canvas.setExtent(extent)
        elif self.area_model.columns[index.column()].get("field") == "hover":
            ids = [feat.id() for feat in self.vl_startpoint_hover_layer.getFeatures()]
            self.vl_startpoint_hover_layer.dataProvider().deleteFeatures(ids)

            if self.area_model.data(index, role=Qt.CheckStateRole) == Qt.Checked:
                features = []

                node = self.area_model.data(index, role=Qt.UserRole)
                feat = QgsFeature()

                feat.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*node.area.get("point"))))
                feat.setAttributes([node.area.get("vertex_id")])
                features.append(feat)

                self.vl_startpoint_hover_layer.dataProvider().addFeatures(features)

            self.vl_startpoint_hover_layer.commitChanges()
            self.vl_startpoint_hover_layer.updateExtents()
            self.vl_startpoint_hover_layer.triggerRepaint()

    def on_select_edit_hydrovak(self, item):
        """Maak een hydrovak het actieve hydrovak voor de profielkeuze.

        Het hydrovak wordt uit de database gelezen en vastgelegd in
        ``selected_hydrovak`` en ``selected_hydrovak_db``. Het opmerkingenveld
        krijgt de opmerking van het hydrovak, de knop voor het kijkprofiel
        gaat aan en de tabel met varianten wordt gevuld. Zonder streefpeil
        volgt een melding. Staat het hydrovak niet in de database, dan gaan
        het opmerkingenveld en de knop voor het kijkprofiel uit en verandert
        er verder niets.

        Parameters
        ----------
        item : LeggerTreeItem
            Item van het geselecteerde hydrovak in de leggerboom.
        """
        hydro_object = self.session.query(HydroObject).filter_by(id=item.hydrovak.get("hydro_id")).first()
        if hydro_object is None:
            self.selected_variant_remark.setPlainText("")
            self.selected_variant_remark.setDisabled(True)
            self.kijk_variant_knop.setDisabled(True)
            return None

        self.selected_hydrovak = item
        self.selected_hydrovak_db = hydro_object

        if hydro_object.streefpeil is None:
            # for information only: the user of this tool cannot solve it here
            messagebar_message(
                "Let op, hydrovak {0}".format(hydro_object.code),
                "geen streefpeil bekend. De profielen worden getekend ten opzichte van de waterlijn.",
                0,
                15,
            )

        self.selected_variant_remark.setDisabled(False)
        self.kijk_variant_knop.setDisabled(False)
        remark = item.hydrovak.get("opmerkingen") or ""
        self.selected_variant_remark.setPlainText(remark)
        self.update_available_variants()

    def _merge_hydroobject_remarks(self, existing_text, new_text):
        """Voeg een opmerking toe aan de bestaande opmerkingen van een hydrovak.

        Parameters
        ----------
        existing_text : str or None
            Bestaande opmerkingen, gescheiden door komma's.
        new_text : str or None
            Toe te voegen opmerking.

        Returns
        -------
        str
            De opmerkingen gescheiden door ``", "``. Een opmerking die er al
            in staat wordt niet nogmaals toegevoegd. Is ``new_text`` leeg, dan
            komt de bestaande tekst terug zonder witruimte aan de randen.
        """
        current = (existing_text or "").strip()
        incoming = (new_text or "").strip()

        if not incoming:
            return current
        if not current:
            return incoming

        parts = [part.strip() for part in current.split(",") if part.strip()]
        if incoming not in parts:
            parts.append(incoming)
        return ", ".join(parts)

    def _commit(self):
        """Schrijf de wijzigingen van de sessie naar de leggerdatabase.

        De enige plek waar het hoofdvenster commit. De kaart leest de lagen
        uit dezelfde database; zolang dat tekenen loopt kan SQLite de commit
        niet afmaken en volgt na vijf seconden wachten ``database is locked``.
        Daarom wordt het tekenen van de kaart eerst gestopt en na de commit
        opnieuw gestart. Lukt de commit toch niet omdat de database
        vergrendeld is, dan wordt hij een keer herhaald; de wijzigingen staan
        op dat moment nog klaar in de verbinding.

        Raises
        ------
        Exception
            Als de commit mislukt, ook na de herhaling. De aanroeper doet de
            rollback en geeft de melding.

        Notes
        -----
        De herhaling gebeurt op de verbinding van ``sqlite3`` en niet op de
        sessie: na een mislukte ``session.commit()`` staat SQLAlchemy alleen
        nog een rollback toe.
        """
        canvas = self.iface.mapCanvas()
        was_drawing = canvas.isDrawing()
        if was_drawing:
            # does not return before the rendering has stopped
            canvas.stopRendering()
        try:
            self.session.flush()
            dbapi_connection = self.session.connection().connection.dbapi_connection
            try:
                dbapi_connection.commit()
            except sqlite3.OperationalError as e:
                if "database is locked" not in str(e):
                    raise
                log.warning("database is locked bij commit, tweede poging")
                dbapi_connection.commit()
            self.session.commit()
        finally:
            if was_drawing:
                canvas.refresh()

    def save_remarks(self):
        """Sla de tekst uit het opmerkingenveld op bij het geselecteerde hydrovak.

        De tekst vervangt de bestaande opmerkingen van het hydrovak in de
        database en wordt direct gecommit. Staat het hydrovak in de getoonde
        boom, dan wordt de kolom met opmerkingen daar bijgewerkt. Is er geen
        hydrovak geselecteerd of staat het niet in de database, dan gebeurt er
        niets.

        Notes
        -----
        Het id van het hydrovak wordt hier gelezen uit de sleutel ``"id"``
        van het item; op andere plekken in het venster is dat ``"hydro_id"``.
        """
        if not self.selected_hydrovak:
            return

        hydro_id = self.selected_hydrovak.hydrovak["id"]
        txt = self.selected_variant_remark.toPlainText().strip()
        hydro_object = self.session.query(HydroObject).filter(HydroObject.id == hydro_id).first()

        if hydro_object is None:
            return

        # The remark field in the widget is the authoritative value for this hydrovak.
        # It should replace the previous text, not append to it. The concatenate logic is
        # kept only for manual profile creation elsewhere in the tool.
        hydro_object.opmerkingen = txt
        self._commit()

        # update tree, if the hydrovak is (still) part of the shown tree
        node = self._find_tree_node(hydro_id)
        if node is not None:
            self.legger_model.setDataItemKey(node, "opmerkingen", txt)
