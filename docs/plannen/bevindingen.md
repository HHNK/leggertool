# Bevindingen tijdens de refactor

Punten die tijdens de refactor opvallen. Open punten zijn bewust niet opgelost: ze vormen de
startlijst voor de inhoudelijke review daarna en gaan aan het eind naar een GitHub-ticket.

## Open

| Nr | Waar | Wat | Vermoedelijk gevolg |
|---|---|---|---|
| 7 | hele repo | 4 keer een niet-bestaande naam (ruff `F821`). | Vermoedelijk een fout zodra die regel wordt uitgevoerd. Locaties volgen bij de lint-nulmeting (stap 4). |
| 8 | `tests/test_correct_flow.py`, `test_reflow_castricum` | De lokale testdatabase `legger_castricum.sqlite` (2021) heeft de kolom `kenmerken.soort_vak` niet; de test faalt op `no such column: kn.soort_vak`. | De test draait pas weer met een bijgewerkte database in `tests/data_lokaal/`. |
| 10 | `tests/utilities.py`, `get_qgis_app` | Een `ImportError` wordt ingeslikt en de functie geeft dan vier keer `None` terug. Daardoor viel jarenlang niet op dat de tests zonder QGIS-applicatie draaiden (zie opgelost punt 2). | Een kapotte testopzet blijft onzichtbaar. |
| 11 | `utils/network.py`, `Network.force_direction` | Startknopen krijgen in de boom lijnnummer `-1`. Verderop wordt dat nummer gebruikt als index (`self.graph.line(line_nr)`), en `-1` is in Python de laatste lijn van de lijst. Die laatste lijn wordt daardoor behandeld als de lijn van elke startknoop en kan worden omgekeerd en op "richting geforceerd" gezet. | De uitkomst van het herverdelen hangt af van de volgorde van de lijnen. In het testnetwerk met lus krijgt de uitstroomlijn 0,0000001 in plaats van 2,6 m³/s (verwachting van de oude test). Het huidige gedrag is vastgelegd in `tests/test_gradient_graph.py`, voor twee volgordes. |
| 12 | `tests/test_network.py` | De oude tests op de boomopbouw (`cum_weight`, `min_category_in_path`, `upstream_arcs`) zijn niet overgenomen: de boom heeft in de huidige code een andere opbouw en deze uitkomsten bestaan daar niet in die vorm. | De boomopbouw wordt vastgelegd met de referentie-uitkomsten op de kleine testset. |
| 13 | `sql_models/legger.py:343`, `sql_models/replace_varianten.sql` | De kolom `geselecteerd.hydro_verhang` staat in bestaande databases (Geestmerambacht) en wordt gebruikt in `replace_varianten.sql`, maar staat uitgecommentarieerd in het tabelmodel. Een database die de plugin nu aanmaakt heeft de kolom niet. | Het script `replace_varianten.sql` werkt niet op een nieuw aangemaakte database. De testset slaat de kolom over. |
| 14 | `utils/snap_points.py` | "Punten snappen" kiest per groep punten een doelpunt op basis van een willekeurig UUID. Bij een beginpunt dat 30 cm los ligt wordt de ene keer dat hydrovak aangepast en de andere keer het aansluitende. | De uitkomst is niet herhaalbaar; de stap zit daarom niet in de vastgelegde keten. `tests/test_snap_points.py` test wel dat losse punten op elkaar komen; de test op herhaalbaarheid staat uit tot dit is opgelost. |
| 15 | `sql_models/legger_views.py` | Bij het aanmaken van de views verschijnt `RecoverGeometryColumn() error: table 'hydroobjects_kenmerken' does not exist` (en hetzelfde voor `hydroobjects_selected_legger`): de functie wordt aangeroepen op een view. | Alleen een foutregel op de uitvoer; de views werken. |
| 16 | `utils/automatic_fill_legger.py:262` | `standaard_profielen.csv` wordt geopend en niet gesloten (`ResourceWarning`). | Geen merkbaar gevolg. |
| 19 | `views/network_graph_widgets.py` met pyqtgraph 0.13.7 | Bij het tekenen van de dwarsdoorsnede verschijnt in de pixi-omgeving herhaald `TypeError: unable to convert a QVariant back to a Python object` (uit `pyqtgraph/graphicsItems/GraphicsObject.py`, `itemChange`) en `QPen::setWidthF: Setting a pen width that is out of range`. | De grafiek wordt wel getekend. Nog nagaan of dit in QGIS zelf ook optreedt. |
| 20 | `utils/map_layers.py:174` | De stijlbestanden (`.qml`) worden geopend en niet gesloten (`ResourceWarning`), net als bij punt 16. | Geen merkbaar gevolg. |
| 21 | `views/input_widget.py` | Het venster "Aangepast profiel" bewaart talud en begroeiingsgraad in de instellingen; een volgend hydrovak opent daardoor met de keuzes van het vorige. | Bewust gedrag of niet: nagaan. In de tests worden de instellingen per test leeggemaakt. |

## Opgelost op 17 december 2026

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 1 | `tests/test_correct_flow.py` | Test schreef naar het vaste Windows-pad `d:\tmp\legger\legger_castricum.sqlite`; op de Mac ontstond een bestand met die naam in de pluginmap. | De test gebruikt `tests/data/legger_castricum.sqlite`, werkt op een kopie in een tijdelijke map en wordt overgeslagen als het bestand ontbreekt. |
| 2 | `tests/utilities.py`, `tests/qgis_interface.py` | Na een testrun stond er een `symbology-style.db` in de pluginmap. Oorzaak: de nagebootste QGIS-interface gebruikte nog onderdelen van QGIS 2, waardoor er stil geen QGIS-applicatie werd gestart. | De interface is bijgewerkt naar QGIS 3 en de testapplicatie krijgt een eigen, tijdelijke profielmap. |
| 3 | `sql_models/sqlalchemy_add_columns.py:83` en `:84` | Reguliere expressie met `\d` in een gewone string. | Raw string. |
| 4 | `sql_models/legger.py` | `declarative_base()` uit de oude plek in SQLAlchemy. | Import uit `sqlalchemy.orm`. |
| 5 | `tests/test_network.py`, `tests/test_gradient.py`, `utils/legger_map_manager.py`, `utils/export_to_demo_gpkg.py` | `QgsField(..., QVariant.Double)` is verouderd in QGIS 3.44. | Vervangen door `QMetaType.Type.…`; gecontroleerd dat type, lengte en precisie van de velden gelijk blijven. |
| 6 | `tests/` | 23 tests faalden al vóór de refactor. | De 7 tests op theoretische netwerken draaien weer met ongewijzigde verwachte uitkomsten (alleen de aanroepen zijn bijgewerkt). De 13 tests op de verdwenen netwerkklasse worden overgeslagen; de netwerken en de verwachte uitkomsten voor het verhang zijn overgenomen in `tests/test_gradient_graph.py` en kloppen ongewijzigd. De 3 tests op een databasebestand horen nu bij `pixi run test-volledig` en worden overgeslagen als het bestand in `tests/data_lokaal/` ontbreekt. Zie ook open punt 11 en 12. |
| 9 | `tests/test_profile_match.py`, `tests/test_db_definition.py` | Er bleef een leeg bestand `tests/data/test_spatialite_with_matchprof.sqlite` achter als het bronbestand ontbrak. | De tests worden overgeslagen als het bestand ontbreekt en werken anders op een kopie in een tijdelijke map. |
| 17 | `utils/export_to_demo_gpkg.py` | De export vroeg zelf het bestand op met een dialoog; het schrijven was daardoor niet los te testen. | Gesplitst zonder inhoudelijke wijziging: `export_sqlite_view_to_geopackage` vraagt het bestand en roept `write_view_to_geopackage` aan. De keten schrijft het GeoPackage en vergelijkt velden en inhoud met de referentie. |
| 18 | `tests/utilities.py` | De testapplicatie van QGIS vond in de pixi-omgeving de providers niet (alleen `ogr` en `memory`, geen `spatialite`). | Het prefix-pad van QGIS wordt gezet vóór het starten van de applicatie. |
