# Modellen in LeggerWidget

Deze pagina beschrijft de modellen en kaartlagen van het hoofdvenster `LeggerWidget`: het
venster waarin per hydrovak een profielvariant voor de legger wordt gekozen.

## Verdeling van het hoofdvenster over de bestanden

`LeggerWidget` staat in `gui/views/legger_network_widget.py`. De klasse erft van `QDockWidget`
en van vijf delen (mixins). De delen vormen samen een klasse en gebruiken elkaars attributen
via `self`.

| Bestand                                | Inhoud                         | Wat erin staat                                                                                     |
|----------------------------------------|--------------------------------|----------------------------------------------------------------------------------------------------|
| `gui/views/legger_network_widget.py`   | `LeggerWidget`                 | Opstarten, selectie van hydrovakken, koppeling met de kaart, categoriefilter, afsluiten             |
| `gui/views/legger_network_ui.py`       | `LeggerWidgetUi`               | Opbouw van de widgets (`setup_ui`) en het los- en vastzetten van de deelvensters (`toggle_dockable`) |
| `gui/views/legger_network_undo.py`     | `LeggerWidgetUndo`             | Ongedaan maken, opnieuw uitvoeren (`_apply_history`) en wissen (`clear_active_variant`)             |
| `gui/views/legger_network_tree.py`     | `LeggerWidgetTree`             | Doorlopen en bijwerken van de leggerboom (`loop_tree`, `_update_tree_node`)                         |
| `gui/views/legger_network_variants.py` | `LeggerWidgetVariants`         | Tabel met varianten vullen (`update_available_variants`) en een keuze verwerken                     |
| `gui/views/legger_network_handlers.py` | `LeggerWidgetHandlers`         | Wijzigingen in de bomen verwerken (`data_changed_legger_tree`, `data_changed_area_model`) en opmerkingen opslaan (`save_remarks`) |
| `gui/views/legger_network_controls.py` | constanten en hulpwidgets      | Teksten van het begroeiingsfilter, `ExtendedCombo` (zoekveld) en `clickTool` (klik op de kaart)     |

## Welke modellen er zijn

Er zijn drie soorten: boommodellen, een tabelmodel en kaartlagen. Alle modellen worden
aangemaakt in `LeggerWidget.__init__`.

### Boommodellen

- `area_model` (`AreaTreeModel` in `gui/qt_models/area_tree.py`): de gebiedenboom met
  startpunten. Elk item (`AreaTreeItem`) is een gebied met een eigen streefpeil. Getoond in
  `StartpointTreeWidget`, tabblad "startpunten".
- `legger_model` (`LeggerTreeModel` in `gui/qt_models/legger_tree.py`): de leggerboom met de
  hydrovakken van het gekozen gebied, vanaf de startlijn stroomopwaarts. Elk item
  (`LeggerTreeItem`) is een hydrovak. Getoond in `LeggerTreeWidget`, tabblad "hydrovakken".

Beide modellen erven van `BaseTreeModel` in `gui/qt_models/tree.py`. De kolommen staan per
model in `HORIZONTAL_HEADERS` bovenaan de module.

### Tabelmodel

- `variant_model` (`ProfileModel` in `gui/qt_models/profile.py`): de profielvarianten van het
  geselecteerde hydrovak. Getoond in `VariantenTable` en gebruikt door de grafieken.

Daarnaast is er `hydrovak_model`, een `QStandardItemModel` met de codes van alle hydrovakken.
Het vult het zoekveld (`ExtendedCombo`).

### Kaartlagen

De lagen komen van `LeggerMapManager` in `gui/legger_map_manager.py` en staan in de laaggroep
van het hoofdvenster. Op de eerste na zijn het lagen in het geheugen. Bij het sluiten van het
venster worden ze uit het project gehaald (`LeggerWidget.closeEvent`).

| Attribuut                   | Naam in QGIS             | Soort   | Velden                                                                                               | Gevuld door                                                        |
|-----------------------------|--------------------------|---------|------------------------------------------------------------------------------------------------------|--------------------------------------------------------------------|
| `line_layer`                | hydroobjects_kenmerken   | lijn    | de kolommen van `hydroobjects_kenmerken` in de leggerdatabase                                         | de database                                                        |
| `vl_tree_layer`             | Verbonden hydrovakken    | lijn    | `weight`, `line_id`, `hydro_id`, `min_depth`, `var_min_depth`, `var_max_depth`, `target_level`, `category` | `TreeNetwork.get_tree_data`                                        |
| `vl_endpoint_layer`         | Eindpunten               | punt    | `id`, `hydro_id`, `typ`, `vertex_id`                                                                  | `TreeNetwork.get_tree_data`                                        |
| `vl_track_layer`            | Geselecteerde traject    | lijn    | `line_id`                                                                                            | `LeggerWidget.data_changed_legger_tree` (kolommen `sp` en `ep`)    |
| `vl_hover_layer`            | Muisaanwijzer            | lijn    | `line_id`                                                                                            | `LeggerWidget.data_changed_legger_tree` (kolom `hover`)            |
| `vl_selected_layer`         | Geselecteerd hydroobject | lijn    | `line_id`                                                                                            | `LeggerWidget.data_changed_legger_tree` (kolom `selected`)         |
| `vl_startpoint_hover_layer` | Startpunt                | punt    | `line_id`                                                                                            | `LeggerWidget.data_changed_area_model` (kolom `hover`)             |

Inhoud van de velden van `vl_tree_layer` (functie `add_line` in `get_tree_data`):

| Veld            | Waarde uit het hydrovak |
|-----------------|-------------------------|
| `weight`        | `length`                |
| `line_id`       | `feat_id`               |
| `hydro_id`      | `hydro_id`              |
| `min_depth`     | `depth`                 |
| `var_min_depth` | `variant_min_depth`     |
| `var_max_depth` | `variant_max_depth`     |
| `target_level`  | `target_level`          |
| `category`      | `category`              |

Inhoud van de velden van `vl_endpoint_layer` (functie `add_point` in `get_tree_data`):

| Veld        | Waarde                                                                  |
|-------------|-------------------------------------------------------------------------|
| `id`        | `feat_id` van het hydrovak waar het eindpunt bij hoort                  |
| `hydro_id`  | dezelfde `feat_id`, als tekst                                           |
| `typ`       | `target` (bovenstrooms verandert het streefpeil) of `end` (einde tak)   |
| `vertex_id` | nummer van de knoop in het netwerk waar het punt ligt                   |

In de drie lagen met alleen `line_id` komt het `id` van het hydrovak uit `line_layer`. In
`vl_startpoint_hover_layer` wordt `vertex_id` van het gebied gezet; die sleutel zit niet in de
gegevens van een gebied, dus het veld blijft leeg.

Tijdens het aanwijzen van een variant krijgt `vl_tree_layer` een filter op `hydro_id`
(`LeggerWidgetVariants.data_changed_variant`), zodat de kaart alleen de hydrovakken toont die
de variant zouden krijgen.

## Waar de gegevens vandaan komen

De gegevens komen uit het netwerk: `TreeNetwork` in `gui/network_tree.py`, een subklasse van
`Network` uit `core/network.py`. `LeggerWidget.__init__` maakt het netwerk met `line_layer`,
`vl_tree_layer` en `vl_endpoint_layer`.

1. `TreeNetwork.hydrovak_class_tree_with_data` maakt voor elke lijn van de graaf een
   `hydrovak_class` (`gui/qt_models/legger_tree.py`). Dat object bevat het kaartobject uit
   `line_layer` (opgezocht op het veld `id`) en een eigen dictionary met de gegevens van het
   netwerk.
2. `TreeNetwork.build_tree` bepaalt de startlijnen en de tussenlijnen (waar het streefpeil
   verandert), de bovenstroomse lijnen per hydrovak, het cumulatieve gewicht en de laagste
   categorie in het pad. De uitkomst staat in `arc_tree` (alle hydrovakken) en `start_arcs`
   (de startlijnen met hun tussenlijnen als `children`).
3. `TreeNetwork.get_start_arc_tree` levert de startlijnen. `LeggerWidget.__init__` zet ze als
   `AreaTreeItem` in `area_model` en selecteert het eerste gebied.
4. Bij het kiezen van een gebied (`LeggerWidget.data_changed_area_model`) en bij een ander
   categoriefilter (`LeggerWidget.category_change`) bouwt `TreeNetwork.get_tree_data` de
   leggerboom op. Die functie vult ook `vl_tree_layer` en `vl_endpoint_layer`.
5. Daarna zet `LeggerWidgetTree.loop_tree` met `initial=True` de opgeslagen profielkeuzes in
   de boom.
6. Bij het selecteren van een hydrovak leest `LeggerWidgetVariants.update_available_variants`
   de varianten uit de database (tabel `Varianten`, via `self.session`) en vult daarmee
   `variant_model`.

### Opbouw van de leggerboom

De boom is afgevlakt: de hoofdtak blijft op hetzelfde niveau. In `get_tree_data` komt de
eerste bovenstroomse lijn (de langste tak) naast het hydrovak te staan, de tweede eronder als
kind. Elke volgende komt onder een tussenregel met `hydro_id` "tak <nr>" en `tak` True.

`LeggerTreeItem` heeft daarom eigen functies om door de boom te lopen:

- `younger()`: de bovenstroomse items (de volgende rij en het eerste kind);
- `older()`: het benedenstroomse item (de vorige rij, of de ouder bij de eerste rij);
- `up(end)`: de lijst van items benedenstrooms, tot en met `end`.

`LeggerTreeModel` houdt snelkoppelingen bij naar het geselecteerde item (`selected`), het item
onder de muis (`hover`) en het start- en eindpunt van het traject (`sp`, `ep`). Dat gebeurt in
`LeggerTreeModel.data_change_post_process`.

## Signalen tussen modellen en handlers

Een wijziging in een model verstuurt `dataChanged`. Voor de boommodellen gaat dat via
`BaseTreeModel.setData`, `setDataItemKey` en `set_column_value`; voor `variant_model` via de
waarde van het veld zelf (`RowFieldValue` in `gui/qt_models/base_fields.py`).

`LeggerWidget.__init__` koppelt de signalen aan de handlers; `closeEvent` koppelt ze weer los.

| Model          | Handler                                        | Kolommen die iets doen        | Wat de handler doet                                                                                          |
|----------------|------------------------------------------------|-------------------------------|--------------------------------------------------------------------------------------------------------------|
| `area_model`   | `LeggerWidget.data_changed_area_model`         | `selected`, `hover`           | Gebied kiezen: leggerboom opnieuw opbouwen en kaart zoomen. Hover: startpunt op de kaart tonen               |
| `legger_model` | `LeggerWidget.data_changed_legger_tree`        | `hover`, `selected`, `sp`, `ep` | Kaartlagen voor hover, selectie en traject bijwerken; bij selectie de varianten laden en knoppen aan of uit |
| `variant_model`| `LeggerWidgetVariants.data_changed_variant`    | `active`, `hover`             | Aanvinken: keuze doortrekken met `loop_tree`, opslaan en op de undo-stapel zetten. Hover: voorbeeld tonen    |

De grafieken luisteren zelf ook naar de modellen (`gui/views/network_graph_widgets.py`):

- `LeggerPlotWidget` (dwarsprofiel): `data_changed_legger` op `legger_model` en
  `data_changed_variant` op `variant_model`;
- `LeggerSideViewPlotWidget` (lengteprofiel): `data_changed_legger` op `legger_model`.

Na een profielkeuze laat het hoofdvenster het lengteprofiel bovendien direct opnieuw tekenen
met `sideview_widget.draw_selected_lines`.

## Velden van een item in de leggerboom

Een item in de leggerboom is een `LeggerTreeItem` met een `hydrovak_class` (bereikbaar als
`item.hydrovak`). Een veld wordt gelezen met `hydrovak.get(naam)`:

- staat de naam in `field_mapping` en heeft het kaartobject die kolom, dan komt de waarde uit
  het kaartobject van `line_layer` (tabel `hydroobjects_kenmerken`);
- anders komt de waarde uit de eigen dictionary van het hydrovak;
- `feature` geeft het kaartobject zelf en `icon` een pictogram op basis van `end_arc_type`.

In de tabel hieronder betekent "kolom" dat het veld in `HORIZONTAL_HEADERS` staat, "verborgen"
dat daar `show` op False staat. "Lengteprofiel" en "dwarsprofiel" zijn de twee grafieken.

### Velden uit het kaartobject

| Veld                             | Kolom in `hydroobjects_kenmerken`   | Kolom in de boom   | Ook gebruikt in                         | Omschrijving                                           |
|----------------------------------|-------------------------------------|--------------------|-----------------------------------------|--------------------------------------------------------|
| `code`                           | `code`                              | kolom              | zoekveld                                | Code van het hydrovak                                  |
| `hydro_id`                       | `id`                                | verborgen          | lengteprofiel, dwarsprofiel, kaartlagen | Id van het hydrovak                                    |
| `category`                       | `categorieoppwaterlichaam`          | kolom              | netwerk, `vl_tree_layer`                | Categorie van het waterlichaam                         |
| `soort_vak`                      | `soort_vak`                         | kolom              | `loop_tree`, grafieken, opmaak van de rij | Soort vak; 3 en 4 krijgen geen profiel                 |
| `length`                         | `lengte`                            | kolom              | lengteprofiel, afstand in de boom       | Lengte                                                 |
| `flow`                           | `debiet`                            | kolom              |                                         | Debiet bij afvoer                                      |
| `flow_inlet`                     | `debiet_inlaat`                     | kolom              |                                         | Debiet bij inlaat                                      |
| `flow_3di`                       | `debiet_3di`                        | geen               |                                         | Debiet uit 3Di                                         |
| `flow_corrected`                 | `debiet_aangepast`                  | geen               |                                         | Aangepast debiet                                       |
| `target_level`                   | `streefpeil`                        | verborgen          | netwerk, lengteprofiel, dwarsprofiel    | Streefpeil                                             |
| `depth`                          | `diepte`                            | verborgen          | lengteprofiel, dwarsprofiel, overdiepte | Gemeten diepte                                         |
| `width`                          | `breedte`                           | kolom              | dwarsprofiel, overbreedte               | Waterbreedte uit BGT of profiel                        |
| `duiker_count`                   | `duiker_count`                      | geen               |                                         | Aantal duikers                                         |
| `variant_min_depth`              | `min_diepte`                        | verborgen          | `loop_tree`, lengteprofiel              | Kleinste diepte van de varianten                       |
| `variant_max_depth`              | `max_diepte`                        | verborgen          | lengteprofiel                           | Grootste diepte van de varianten                       |
| `selected_depth`                 | `geselecteerd_diepte`               | kolom              | lengteprofiel, kleur van de rij         | Diepte van de gekozen variant                          |
| `selected_width`                 | `geselecteerd_breedte`              | kolom              |                                         | Waterbreedte van de gekozen variant                    |
| `verhang`                        | `geselecteerd_verhang`              | kolom              | kleur van de rij                        | Verhang bij afvoer van de gekozen variant (cm/km)      |
| `verhang_inlaat`                 | `geselecteerd_verhang_inlaat`       | kolom              | kleur van de rij                        | Verhang bij inlaat van de gekozen variant (cm/km)      |
| `selected_variant_id`            | `geselecteerde_variant`             | verborgen          | `loop_tree`, dwarsprofiel, tabel met varianten | Id van de gekozen variant                       |
| `begroeiingsvariant_id`          | `begroeiingsvariant_id`             | kolom              |                                         | Vooraf gezette begroeiingsvariant                      |
| `selected_begroeiingsvariant_id` | `geselecteerde_begroeiingsvariant`  | kolom              |                                         | Begroeiingsvariant van de gekozen variant              |
| `opmerkingen`                    | `opmerkingen`                       | kolom (aanwijstekst) | opmerkingenveld                       | Opmerkingen bij het hydrovak                           |
| `kijkp_breedte`                  | `kijkp_breedte`                     | kolom (aanwijstekst) | venster kijkprofiel                   | Waterbreedte van het kijkprofiel                       |
| `kijkp_diepte`                   | `kijkp_diepte`                      | geen               | aanwijstekst kijkprofiel                | Diepte van het kijkprofiel                             |
| `kijkp_talud`                    | `kijkp_talud`                       | geen               | aanwijstekst kijkprofiel                | Talud van het kijkprofiel                              |
| `kijkp_reden`                    | `kijkp_reden`                       | geen               | aanwijstekst kijkprofiel                | Reden van het kijkprofiel                              |

De velden van de gekozen variant worden bij het opbouwen gelezen uit het kaartobject. Bij een
keuze, bij ongedaan maken en bij wissen zet `LeggerWidgetTree._update_tree_node` ze opnieuw,
samen met `score`, `over_depth` en `over_width`.

### Velden uit de eigen dictionary

| Veld                    | Gezet in                                  | Kolom in de boom | Ook gebruikt in                        | Omschrijving                                                     |
|-------------------------|-------------------------------------------|------------------|----------------------------------------|------------------------------------------------------------------|
| `feat_id`               | `hydrovak_class_tree_with_data`           | geen             | `vl_tree_layer`, `vl_endpoint_layer`   | Feature-id van het kaartobject                                   |
| `id`                    | `hydrovak_class_tree_with_data`           | geen             | `save_remarks`, venster kijkprofiel    | Id van de lijn in de graaf                                       |
| `line_nr`               | `hydrovak_class_tree_with_data`           | geen             | netwerk, gebiedenboom                  | Volgnummer van de lijn; sleutel in `arc_tree`                    |
| `in_node`, `out_node`   | `hydrovak_class_tree_with_data`           | geen             | netwerk, eindpunten                    | Instroom- en uitstroomknoop volgens het debiet                   |
| `weight`                | `hydrovak_class_tree_with_data`           | geen             | `build_tree`                           | Lengte van de lijn                                               |
| `tree_end`              | `hydrovak_class_tree_with_data`           | geen             | `build_tree`                           | Lijn is het einde van een tak                                    |
| `is_start_arc`          | `build_tree`                              | geen             | `get_start_arc_of_arc`                 | Lijn is een startlijn of tussenlijn                              |
| `downstream_line_nr`    | `hydrovak_class_tree_with_data`           | geen             | `build_tree`, `get_start_arc_of_arc`   | Benedenstroomse lijn; -1 bij uitmonding op een startknoop         |
| `upstream_line_nrs`     | `build_tree`                              | geen             | `get_tree_data`                        | Bovenstroomse lijnen, aflopend op cumulatief gewicht             |
| `cum_weight`            | `build_tree`                              | geen             | volgorde van takken en gebieden        | Lengte van het hydrovak plus alles bovenstrooms                  |
| `min_category_in_path`  | `build_tree`                              | geen             | categoriefilter in `get_tree_data`     | Laagste categorie van het hydrovak en alles bovenstrooms         |
| `area_start_line_nr`    | `build_tree`                              | geen             | `build_tree`                           | Start- of tussenlijn van het gebied waar het hydrovak in ligt    |
| `modified_flow`         | `hydrovak_class_tree_with_data`           | geen             |                                        | Beginwaarde None; wordt verder niet gezet                        |
| `distance`              | `get_tree_data`                           | verborgen        | lengteprofiel                          | Afstand van de startlijn tot het begin van het hydrovak          |
| `new_depth`             | `get_tree_data`                           | geen             |                                        | Kleinste gemeten diepte tot en met dit hydrovak                  |
| `new_variant_min_depth` | `get_tree_data`                           | geen             |                                        | Grootste `variant_min_depth` tot en met dit hydrovak             |
| `new_variant_max_depth` | `get_tree_data`                           | geen             |                                        | Kleinste `variant_max_depth` tot en met dit hydrovak             |
| `end_arc_type`          | `get_tree_data`                           | pictogram        |                                        | Leeg, `target` (blauw rondje) of `end` (wit rondje)              |
| `tak`                   | `get_tree_data`                           | geen             | handlers, lengteprofiel                | True bij een tussenregel voor een extra zijtak                   |
| `sp`                    | gebruiker, `data_change_post_process`     | kolom            | traject, `vl_track_layer`              | Startpunt van het traject; een item tegelijk                     |
| `ep`                    | gebruiker, `set_next_endpoint`            | kolom            | traject, `vl_track_layer`              | Eindpunt van het traject; een item tegelijk                      |
| `selected`              | gebruiker, `select_hydrovak`              | verborgen        | dwarsprofiel, `vl_selected_layer`      | Geselecteerd hydrovak; een item tegelijk                         |
| `hover`                 | gebruiker                                 | verborgen        | grafieken, `vl_hover_layer`            | Hydrovak onder de muis                                           |
| `selected_depth_tmp`    | `loop_tree` met `hover=True`              | kolom            | lengteprofiel                          | Voorbeelddiepte tijdens het aanwijzen van een variant            |
| `over_depth`            | `_update_tree_node`                       | kolom            |                                        | Gemeten diepte min diepte van de gekozen variant                 |
| `over_width`            | `_update_tree_node`                       | kolom            |                                        | Gemeten breedte min waterbreedte van de gekozen variant          |
| `score`                 | `_update_tree_node`                       | kolom            | kleur van de rij                       | `t_fit` van het eerste figuur van de gekozen variant             |

Een tussenregel voor een zijtak heeft alleen `hydro_id` ("tak <nr>"), `tak` en `distance`, en
het kaartobject van de eerste lijn van die tak.

## Velden van een item in de gebiedenboom

Een item in de gebiedenboom is een `AreaTreeItem` met een `area_class` (bereikbaar als
`item.area`). De gegevens komen uit de startlijnen en tussenlijnen van `build_tree`.

| Veld                   | Kolom in de boom         | Omschrijving                                                          |
|------------------------|--------------------------|-----------------------------------------------------------------------|
| `target_level`         | kolom "streefpeil"       | Streefpeil van de start- of tussenlijn                                |
| `weight`               | kolom "prioriteit"       | Gelijk aan `cum_weight`                                               |
| `distance`             | verborgen                | Blijft None                                                           |
| `selected`             | verborgen                | Gekozen gebied; een item tegelijk                                     |
| `hover`                | verborgen                | Gebied onder de muis                                                  |
| `line_nr`              | geen                     | Volgnummer van de start- of tussenlijn; gaat naar `set_tree_start_arc` |
| `point`                | geen                     | Punt van de uitstroomknoop; getoond bij hover                         |
| `children`             | geen                     | Tussenlijnen van de gebieden bovenstrooms                             |
| `cum_weight`           | geen                     | Lengte van de lijn plus alles bovenstrooms; bepaalt de volgorde       |
| `min_category_in_path` | geen                     | Laagste categorie in het gebied en bovenstrooms                       |
| `parent`               | geen                     | Blijft None                                                           |

## Velden van een rij in de tabel met varianten

De velden staan in `ProfileModel.Fields`; de rijen worden gevuld in
`LeggerWidgetVariants.update_available_variants`.

| Veld                       | Kolom in de tabel | Omschrijving                                                                 |
|----------------------------|-------------------|------------------------------------------------------------------------------|
| `active`                   | aanvinkvak        | Deze variant is gekozen; kleur uit `color`                                   |
| `name`                     | verborgen         | Id van de variant                                                            |
| `depth`                    | "On-dpt"          | Onderhoudsdiepte                                                             |
| `hydrau_depth`             | "L-dpt"           | Hydraulische diepte; de diepte als die ontbreekt                             |
| `hydrau_bottom_width`      | "L-bdmbr"         | Hydraulische bodembreedte                                                    |
| `talud`                    | "talud"           | Talud                                                                        |
| `width`                    | "w-brd"           | Waterbreedte                                                                 |
| `begroeiingsvariant`       | "begr"            | Naam van de begroeiingsvariant, of de standaardprofielcode                   |
| `score`                    | "sc"              | `t_fit` van het eerste figuur                                                |
| `over_depth`               | "od"              | Gemeten diepte min diepte van de variant                                     |
| `over_width`               | "ob"              | Gemeten breedte min waterbreedte van de variant                              |
| `verhang`                  | "verh"            | Verhang bij afvoer                                                           |
| `verhang_inlaat`           | "inl.vh."         | Verhang bij inlaat                                                           |
| `color`                    | verborgen         | Kleur op basis van het grootste verhang; dekkend bij de gekozen variant      |
| `begroeiingsvariant_color` | verborgen         | Kleur van de cel met de begroeiingsvariant                                   |
| `over_width_color`         | verborgen         | Kleur van de cel met de overbreedte                                          |
| `is_standaard`             | verborgen         | Variant heeft een standaardprofielcode                                       |
| `hover`                    | verborgen         | Variant onder de muis                                                        |
| `points`                   | verborgen         | De vier punten van het dwarsprofiel                                          |

`update_available_variants` geeft ook `color_inlaat` mee; `ProfileModel.Fields` heeft dat veld
niet. De velden `score_color`, `over_depth_color`, `verhang_color`, `verhang_inlaat_color` en
`prof_series` staan wel in het model, maar worden daar niet gevuld.
