# Opvallende punten uit de docstringronde

Bij het schrijven van de docstrings (stap 7, 18 december 2026) is elke functie gelezen. Wat
daarbij opviel staat hieronder, per bestand. Wat is opgelost staat met datum in
[bevindingen.md](bevindingen.md) en is hier weggehaald; waar het voor de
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
| `core/theoretical_profiles.py`, `create_variants` | Na 1000 iteraties zonder uitkomst komt er stil geen variant. |
| `core/automatic_fill_legger.py` | `abs(debiet)` geeft een `TypeError` bij een hydrovak zonder debiet. De grondsoort wordt hoofdlettergevoelig vergeleken (`veen` valt onder `overig`). Alleen het verhang bij inlaat wordt aan de norm getoetst. De kolom `prioriteit` van de csv wordt niet gebruikt. |
| `core/automatic_fill_legger.py`, `save_to_database` | Filtert op `option["variant"]` (altijd gevuld) en niet op `variant_id`. |
| `db/read_data_and_make_leggerdatabase.py` | `debiet_3di` (en daarmee `debiet`) wordt gevuld met `debiet_fme * richting_fme`; het 3Di-debiet komt alleen in `debiet_score_matched`. Dat is bewust: de debieten komen via FME. Het pad naar `ogr2ogr.exe` gaat uit van Windows. |
| `db/sqlalchemy_add_columns.py` | Een kale `except:` slikt elke fout bij het toevoegen van een kolom. Na een `CompileError` gaat de vergelijking door met de gegevens van een eerdere kolom. |
| `gui/views/legger_network_tree.py`, `loop_tree` | De begroeiingsvariant wordt vergeleken met `.like(int)`. De lijst `traject_nodes` van de aanroeper wordt leeggemaakt. |
| `gui/views/legger_network_variants.py` | `over_width` komt alleen in de rij als `over_depth` bekend is. Hover op een variant zonder eindpunt geeft altijd "Traject nodig". Bij het filter "standaard" wordt de gekozen variant niet toegevoegd. |
| `gui/views/legger_network_handlers.py`, `save_remarks` | Leest het id uit `hydrovak["id"]`, terwijl de rest van het venster `"hydro_id"` gebruikt. |
| `gui/views/legger_network_undo.py`, `_apply_history` | Lukt het wisselen van boom na bevestiging niet, dan wordt de stap toch doorgevoerd. |
| `gui/views/calculating_profiles.py` | `save_spatialite` ("Opslaan en sluiten") slaat niets op. De resultaattekst van `doe_profinprof` wordt direct overschreven. |
| `gui/views/kijk_legger_popup.py` | De reden wordt gezet voordat de keuzelijst is gevuld en wordt vermoedelijk niet getoond. |
| `gui/qt_models/tree.py` | `setParent` roept `self.appendChild(self)` aan (de knoop komt in zijn eigen kinderlijst). `beginInsertRows` en `beginRemoveRows` krijgen één rij te veel. `set_column_value` geeft alleen de uitkomst van het laatste kind terug. |
| `gui/qt_models/legger_tree.py` | In `find_endpoint_traject_without_legger_profile` wordt `end_point` in de lus overschreven. |
| `gui/formats.py`, `make_type` | `if round is not None` test de ingebouwde `round` en niet `round_digits`; getallen worden altijd afgerond. |
| `gui/tools/set_begroeiingsvariant.py`, `attach_variant` | Gebruikt de API van QGIS 2 (`legendInterface`, `pendingFields`, `QgsMessageBar.INFO`); dit pad kan in QGIS 3 niet werken. Hetzelfde geldt voor `mapRenderer()` in `gui/network_utils.py`. |
| `core/profile_match_a.py` | `traject.find("1") > 0` mist een traject dat op de eerste stap begint. |

## Dode code en ongebruikte onderdelen

Op 18 en 19 december 2026 is verwijderd wat nergens werd aangeroepen of gelezen (bevinding 37
en 53). Wat hieronder
staat is blijven staan: het zijn attributen, parameters of takken binnen code die wel wordt
gebruikt, en per geval is na te gaan of er een bedoeling achter zat.

| Bestand | Wat |
|---|---|
| `core/network.py` | parameter `attempt` van `re_distribute_flow` ongebruikt. |
| `core/profile_match_a.py` | parameter `debug` ongebruikt. |
| `core/calc_gradient.py` | parameter `category` ongebruikt. |
| `gui/views/legger_network_widget.py` | `map_visualisation` wordt gezet en nergens gelezen; het object maakt wel een lijn op de kaart aan en is daarom blijven staan. |
| `gui/views/network_table_widgets.py` | een voorwaarde die nooit waar kan zijn; `on_select` ongebruikt. |
| `gui/qt_models/legger_tree.py` | parameter `include_point` van `up()` ongebruikt; de tak voor het veld `add` is onbereikbaar; `close_other` doet niets. |
| `gui/map_layers.py` | het veld `range` van `LayerDefinition` wordt niet gebruikt. |

## Namen en beschrijvingen die iets anders zeggen dan de code

- `db/export_to_demo_gpkg.py`: de bestandsnaam zegt "demo" waar DAMO bedoeld is.
- `core/theoretical_profiles.py`: `get_profile_and_gradient_from_water_width_and_legger_depth` berekent geen verhang; `last_category = 15` is een bovengrens van 15 m voor de diepte.
- `gui/views/legger_network_variants.py`: `update_available_profiles` slaat een handmatige variant op en kiest die.
- `gui/views/legger_network_tree.py`, `loop_tree`: het commentaar zegt "downstream" waar `younger()` bovenstrooms is; de standaardwaarde `begroeiings_strategy="pre_selected"` is geen van de afgehandelde strategieën.
- `gui/network_tree.py`: `get_arc_by_hydro_id` vergelijkt met het veld `code`, niet met een hydro-id.
- `gui/views/network_table_widgets.py`: bij `allCollapsed == True` wordt ingeklapt; de naam beschrijft de volgende actie.
- `docs/bron_per_kolom.md` (opgenomen in `docs/berekeningen/database.md`): het deel over `debiet_3di` uit `Debieten_3Di_HR` klopte niet meer met de import.
