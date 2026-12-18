# Opvallende punten uit de docstringronde

Bij het schrijven van de docstrings (stap 7, 18 december 2026) is elke functie gelezen. Wat
daarbij opviel staat hieronder, per bestand. Niets hiervan is opgelost; waar het voor de
lezer van belang is staat het ook onder `Notes` in de docstring.

De punten zijn uit de code gelezen en niet stuk voor stuk nagerekend, behalve waar
"nagerekend" of "gecontroleerd" staat. Dit is de startlijst voor de inhoudelijke review,
naast [bevindingen.md](bevindingen.md).

## Raakt de uitkomst of de gebruiker

| Bestand, functie | Wat |
|---|---|
| `db/export_to_demo_gpkg.py`, `write_view_to_geopackage` | De kolom `waarschuwing` staat in de view `hydroobj_sel_export_damo`, maar niet in de vaste veldenlijst van de export en komt dus niet in het GeoPackage. De changelog van 2.2.0 zegt dat de kolom in de DAMO-export staat. Gecontroleerd in de code en in `tests/testset/referentie/07_damo_export/`. Opgelost, zie bevinding 35. |
| `core/network.py`, `force_direction` | Startknopen hebben lijnnummer `-1`; `Graph.line(-1)` pakt daardoor de laatste lijn van de graaf, die geforceerd en soms omgedraaid wordt. Nagerekend op een klein netwerk: een goed gerichte zijtak kreeg de omgekeerde richting. Zelfde punt als bevinding 11. |
| `core/network.py`, `re_distribute_flow` | De toets `>= 4` (drempel 1) staat vóór `>= 2` (drempel 2), die hem altijd overschrijft; de drempel wordt nooit 1. |
| `core/network.py`, `force_direction` | In de geforceerde primaire fase staat categorie 1 vast in de code voor de beginwachtrij en de inkomende lijnen; `primary_forced_category` geldt alleen voor uitgaande lijnen. De fase "extra eindpunten" krijgt nooit iets in de wachtrij. |
| `core/calc_gradient.py` | `UPDATE geselecteerd SET tot_verhang='NULL'` zet de tekst `'NULL'`, niet een lege waarde. |
| `core/theoretical_profiles.py`, `calc_pitlo_griffioen` | Bij `B == 0` komt de vaste waarde 99999999 terug, zonder terugval op Manning. De omtrek is `waterbreedte + 2 * (1 - begroeiingsdeel) * diepte`. |
| `core/theoretical_profiles.py`, `create_variants` | Is er geen enkele variant berekend, dan staat er `VALUES ;` in het INSERT-statement (vermoedelijk een SQL-fout; niet getest). Na 1000 iteraties zonder uitkomst komt er stil geen variant. |
| `core/automatic_fill_legger.py` | `abs(debiet)` geeft een `TypeError` bij een hydrovak zonder debiet. De grondsoort wordt hoofdlettergevoelig vergeleken (`veen` valt onder `overig`). Alleen het verhang bij inlaat wordt aan de norm getoetst. De kolom `prioriteit` van de csv wordt niet gebruikt. `run()` voegt de standaardprofielen twee keer toe. |
| `core/automatic_fill_legger.py`, `save_to_database` | Filtert op `option["variant"]` (altijd gevuld) en niet op `variant_id`. |
| `db/read_data_and_make_leggerdatabase.py` | `debiet_3di` (en daarmee `debiet`) wordt gevuld met `debiet_fme * richting_fme`; het 3Di-debiet komt alleen in `debiet_score_matched`. Een mislukte `ogr2ogr` stopt de import niet; het pad naar `ogr2ogr.exe` gaat uit van Windows. |
| `db/sqlalchemy_add_columns.py` | Een kale `except:` slikt elke fout bij het toevoegen van een kolom. Na een `CompileError` gaat de vergelijking door met de gegevens van een eerdere kolom. |
| `db/legger.py` | `extend_existing = True` staat als los klasse-attribuut en de `UniqueConstraint` in `GeselecteerdeProfielen` als losse uitdrukking; beide hebben waarschijnlijk geen effect. |
| `gui/views/legger_network_tree.py`, `loop_tree` | `profile_variant[0]` wordt gelezen zonder bestaanscontrole; een opgeslagen keuze naar een verwijderde variant geeft een `IndexError`. De begroeiingsvariant wordt vergeleken met `.like(int)`. De lijst `traject_nodes` van de aanroeper wordt leeggemaakt. |
| `gui/views/legger_network_variants.py` | `over_width` komt alleen in de rij als `over_depth` bekend is. Hover op een variant zonder eindpunt geeft altijd "Traject nodig". Bij het filter "standaard" wordt de gekozen variant niet toegevoegd. |
| `gui/views/legger_network_handlers.py`, `save_remarks` | Leest het id uit `hydrovak["id"]`, terwijl de rest van het venster `"hydro_id"` gebruikt. |
| `gui/views/legger_network_undo.py`, `_apply_history` | Lukt het wisselen van boom na bevestiging niet, dan wordt de stap toch doorgevoerd. |
| `gui/views/polder_selection.py` | `QFileDialog.getOpenFileName` en `getSaveFileName` geven een tuple; `if database` is altijd waar, dus bij annuleren gaat de code door met een leeg pad. `explain_leggerdatabase` voegt bij elke klik een widget toe in plaats van een venster te tonen. |
| `gui/views/calculating_profiles.py` | `export_to_gdb` meldt altijd "Export gelukt.", ook na annuleren. `save_spatialite` ("Opslaan en sluiten") slaat niets op. De resultaattekst van `doe_profinprof` wordt direct overschreven. |
| `gui/views/kijk_legger_popup.py` | De reden wordt gezet voordat de keuzelijst is gevuld en wordt vermoedelijk niet getoond. Twee knoppen met objectnaam `Close`; `bottom_row` staat twee keer in de layout. |
| `gui/views/input_widget.py` | Wordt het hydrovak niet gevonden, dan stopt `__init__` vroeg en bestaan de velden niet die `close` loskoppelt. |
| `gui/views/network_graph_widgets.py` | `add_variant_lines` maakt voor alle rijen een nieuwe lijn zonder de eerdere weg te halen. `hover_selected_plot` wordt na weghalen niet op `None` gezet. |
| `gui/qt_models/tree.py` | `setParent` roept `self.appendChild(self)` aan (de knoop komt in zijn eigen kinderlijst). `beginInsertRows` en `beginRemoveRows` krijgen één rij te veel. `set_column_value` geeft alleen de uitkomst van het laatste kind terug. |
| `gui/qt_models/base.py` | `if Qt.SizeHintRole:` test de constante en niet `role`. `table_view.model is None` vergelijkt een methode. |
| `gui/qt_models/legger_tree.py` | In `find_endpoint_traject_without_legger_profile` wordt `end_point` in de lus overschreven. De grenscontrole `column_nr <= len(...)` geeft bij gelijkheid een `IndexError` (ook in `area_tree.py`). |
| `gui/formats.py`, `make_type` | `if round is not None` test de ingebouwde `round` en niet `round_digits`; getallen worden altijd afgerond. |
| `gui/tools/set_begroeiingsvariant.py`, `attach_variant` | Gebruikt de API van QGIS 2 (`legendInterface`, `pendingFields`, `QgsMessageBar.INFO`); dit pad kan in QGIS 3 niet werken. Hetzelfde geldt voor `mapRenderer()` in `gui/network_utils.py`. |
| `core/profile_match_a.py` | Met `filter_profiel_id` krijgt de query een tweede `WHERE`. `controlefig` gebruikt `PolygonPatch` zonder import (bevinding 7). `traject.find("1") > 0` mist een traject dat op de eerste stap begint. |
| `db/spatialite.py`, `db/legger_database.py` | Twee functies `load_spatialite`; die in `db/spatialite.py` faalt stil als spatialite niet wordt gevonden, de andere geeft een `RuntimeError`. |

## Dode code en ongebruikte onderdelen

| Bestand | Wat |
|---|---|
| `core/network.py` | `Node.flow_modified`, `Line.weight`, `Line.weight_rev`, `merge_dicts`, `Graph.correct_direction_on_*` en de constanten `*_PROPERTER_NR` worden nergens gebruikt; resten van debuggen (`if line.nr == 957: a = 1`, `if True and ...`, `print(node.id)`); parameter `attempt` ongebruikt. |
| `core/theoretical_profiles.py` | `calc_bos_bijkerk` en `calc_manning` worden nergens aangeroepen; `bottom_width_from_water_width` staat twee keer in `HydroObject`; `is_first_variant`, `last_slope` en de imports `Varianten`, `get_or_create` ongebruikt. |
| `core/automatic_fill_legger.py` | `get_profile_options` is dode en kapotte code; `get_network` is leeg; de controle op `soort_vak in (3, 4)` doet niets. |
| `core/profile_match_a.py` | `controlefig`, `mk_pro_x_hy_kompas`, `peilperprofiel`, `verrijkgemprof` en `altertable` worden niet aangeroepen; parameter `debug` ongebruikt. |
| `core/calc_gradient.py`, `core/redirect_flows_to_main_branches.py` | parameter `category` ongebruikt; een verbinding die wordt geopend en niet gebruikt. |
| `db/legger_database.py` | `get_metadata` staat twee keer (de eerste is dode code, bevinding 22); `_combined_base`, `_base` en `db` in `create_db` ongebruikt. |
| `db/read_data_and_make_leggerdatabase.py` | `nonfloat`, `nonint` en `nonwkt` worden nergens gebruikt. |
| `db/export_to_demo_gpkg.py` | `session = load_spatialite(...)` wordt geopend en niet gebruikt of gesloten. |
| `gui/views/legger_network_ui.py` | `on_variantdockwidget_close` en `on_graph_dockwidget_close` worden nergens aangeroepen. |
| `gui/views/legger_network_controls.py` | `STRATEGY_THIS`, `STRATEGY_DONWSTREAM_ALL` en `STRATEGY_DONWSTREAM_LESS` worden nergens gebruikt. |
| `gui/views/legger_network_widget.py` | `measured_model`, `map_visualisation` en `active_begroeiings_variant_strategy` worden gezet en nergens gelezen. |
| `gui/views/calculating_profiles.py` | `explain_step_old_3di` (verwijst naar een niet-bestaand attribuut) en `explain_step3` zijn dode code; `timestep`, `surge_selection`, `timestamps`, de `path_*`-attributen en `last_*_text` ongebruikt. |
| `gui/views/network_table_widgets.py` | `VariantenTable.destroy(event)` overschrijft `QWidget.destroy` met een andere signatuur en wordt nergens aangeroepen; een voorwaarde die nooit waar kan zijn; `on_select` ongebruikt. |
| `gui/qt_models/profile.py` | `select_default_color` kan niet werken (`item_field.item`, `colors.values()[0]`) en wordt nergens aangeroepen. |
| `gui/qt_models/legger_tree.py` | parameter `include_point` van `up()` ongebruikt; de tak voor het veld `add` is onbereikbaar; `close_other` doet niets. |
| `gui/network_utils.py`, `gui/map_layers.py` | `hover_map`, `show_selectable_points` en `hide_selectable_points` zijn leeg; de uri voor `legger_source` en het veld `range` worden niet gebruikt. |

## Namen en beschrijvingen die iets anders zeggen dan de code

- `db/export_to_demo_gpkg.py`: de bestandsnaam zegt "demo" waar DAMO bedoeld is; `export_to_gdb` schrijft een GeoPackage.
- `core/theoretical_profiles.py`: `get_profile_and_gradient_from_water_width_and_legger_depth` berekent geen verhang; `last_category = 15` is een bovengrens van 15 m voor de diepte.
- `gui/views/legger_network_variants.py`: `update_available_profiles` slaat een handmatige variant op en kiest die.
- `gui/views/legger_network_tree.py`, `loop_tree`: het commentaar zegt "downstream" waar `younger()` bovenstrooms is; de standaardwaarde `begroeiings_strategy="pre_selected"` is geen van de afgehandelde strategieën.
- `gui/network_tree.py`: `get_arc_by_hydro_id` vergelijkt met het veld `code`, niet met een hydro-id.
- `gui/views/network_table_widgets.py`: bij `allCollapsed == True` wordt ingeklapt; de naam beschrijft de volgende actie.
- `db/legger_views.py`: de parameter `session` van `create_legger_views` is een `sqlite3.Connection`.
- `docs/bron_per_kolom.md` (opgenomen in `docs/berekeningen/database.md`): het deel over `debiet_3di` uit `Debieten_3Di_HR` klopte niet meer met de import.
