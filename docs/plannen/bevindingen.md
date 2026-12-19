# Bevindingen tijdens de refactor

Punten die tijdens de refactor opvallen. Open punten zijn bewust niet opgelost: ze vormen de
startlijst voor de inhoudelijke review daarna en gaan aan het eind naar een GitHub-ticket.

## Open

| Nr | Waar | Wat | Vermoedelijk gevolg |
|---|---|---|---|
| 11 | `core/network.py`, `Network.force_direction` | Startknopen krijgen in de boom lijnnummer `-1`. Verderop wordt dat nummer gebruikt als index (`self.graph.line(line_nr)`), en `-1` is in Python de laatste lijn van de lijst. Die laatste lijn wordt daardoor behandeld als de lijn van elke startknoop en kan worden omgekeerd en op "richting geforceerd" gezet. | De uitkomst van het herverdelen hangt af van de volgorde van de lijnen. In het testnetwerk met lus krijgt de uitstroomlijn 0,0000001 in plaats van 2,6 m³/s (verwachting van de oude test). Het huidige gedrag is vastgelegd in `tests/test_gradient_graph.py`, voor twee volgordes. |
| 12 | `tests/test_network.py` (verwijderd op 19 december 2026) | De oude tests op de boomopbouw (`cum_weight`, `min_category_in_path`, `upstream_arcs`) zijn niet overgenomen: de boom heeft in de huidige code een andere opbouw en deze uitkomsten bestaan daar niet in die vorm. De oude verwachtingen staan in de git-geschiedenis. | De boomopbouw wordt vastgelegd met de referentie-uitkomsten op de kleine testset. |
| 19 | pyqtgraph 0.13.7 samen met QGIS | Bij het verwijderen van een lijn uit een grafiek (bijvoorbeeld bij undo, of bij het wisselen van hydrovak) verschijnt `TypeError: unable to convert a QVariant back to a Python object` uit `pyqtgraph/graphicsItems/GraphicsObject.py`, `itemChange`. Oorzaak: zodra `qgis.core` is geladen geeft PyQt een lege waarde door als `QVariant` (de NULL-afhandeling van QGIS), en pyqtgraph kan die niet teruggeven. Te reproduceren met alleen pyqtgraph en `import qgis.core`, zonder code van de plugin; het komt dus niet door de vervanging van `QVariant.…` door `QMetaType.…` (punt 5). Daarnaast: `QPen::setWidthF: Setting a pen width that is out of range`. | Alleen foutregels in het log; de grafiek wordt goed bijgewerkt. Treedt vermoedelijk ook in QGIS zelf op. |
| 21 | `gui/views/input_widget.py` | Het venster "Aangepast profiel" bewaart talud en begroeiingsgraad in de instellingen; een volgend hydrovak opent daardoor met de keuzes van het vorige. | Bewust gedrag of niet: nagaan. In de tests worden de instellingen per test leeggemaakt. |
| 32 | logboek | Modules met `logging.getLogger("legger." + __name__)` of `getLogger(__name__)` krijgen door de verplaatsing een andere loggernaam (bijvoorbeeld `legger.legger.core.theoretical_profiles` in plaats van `legger.legger.utils.theoretical_profiles`). | Alleen de naam in logregels verandert. De delen van het hoofdvenster houden één gezamenlijke loggernaam. |
| 33 | `gui/views/legger_network_widget.py`, `LeggerWidget.__init__` | De vaste opbouw (widgets, signalen, handlers) is doorgevoerd in de volgorde van methoden en in de splitsing in bestanden. Binnen `__init__` zelf staan modellen, kaartlagen en signalen nog door elkaar; de volgorde van die regels is niet aangepast, omdat signalen tijdens de opbouw al afgaan. | Geen. Herschikken kan gedrag wijzigen en hoort bij een bewuste wijziging. |
| 34 | `tests/testset/referentie/schermen/scenario_aangepast_profiel_invoer.png` | De vastgelegde afbeelding toont de grafiek met een ruimer zoombereik dan een nieuwe run geeft, ook op de commit van vóór de herindeling. De tekstuele vastlegging is gelijk. Het zoombereik van pyqtgraph hangt kennelijk af van het moment van tekenen. | Alleen de afbeelding; de tekstvergelijking bewaakt het zoombereik niet. |
| 36 | alle lagen | Bij het schrijven van de docstrings is elke functie gelezen; de punten die daarbij opvielen staan in [bevindingen-docstrings.md](bevindingen-docstrings.md). | Startlijst voor de inhoudelijke review. |

## Opgelost op 19 december 2026

Punten zonder effect op eerdere bepalingen van profielen, na akkoord. Gecontroleerd met
`pixi run test`; nieuwe tests staan in `tests/test_herstelde_fouten.py`, `tests/test_import.py`
en `tests/test_snap_points.py`.

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 7 | `tests/test_gradient.py`, `tests/test_network.py` | Niet-bestaande naam `AttributeProperter` (oude netwerkklasse) in tests die werden overgeslagen. | De twee bestanden met alleen overgeslagen tests zijn verwijderd; netwerken en verwachte uitkomsten voor het verhang staan in `tests/test_gradient_graph.py`. Zie ook open punt 12. |
| 13 | `db/legger.py`, `replace_varianten.sql` | De kolom `geselecteerd.hydro_verhang` staat in bestaande databases, maar stond uitgecommentarieerd in het tabelmodel. Hij is gevuld door handmatige sql-aantekeningen uit 2023. | De aantekeningen staan in `docs/archief/`; de uitgecommentarieerde regel is weg. De plugin leest of schrijft de kolom niet; in bestaande databases blijft hij staan. |
| 14 | `core/snap_points.py` | "Punten snappen" koos het doelpunt op een willekeurig UUID; de uitkomst was niet herhaalbaar. | De sleutel is vast (kleinste hydrovak-id, beginpunt vóór eindpunt). De test op herhaalbaarheid staat aan. |
| 15 | `db/legger_views.py` | Foutregel `RecoverGeometryColumn() error: table ... does not exist`: de functie werd aangeroepen op een view. | De aanroepen zijn weg. Gecontroleerd op Oudorp: `geometry_columns` en `views_geometry_columns` zijn gelijk. |
| 30 | `core/redirect_flows_to_main_branches.py` | De rekenstap importeerde QGIS en `gui` om een waarschuwing te tonen. | `redirect_flows` geeft de waarschuwing terug en het rekenvenster toont hem (zelfde tekst, nu na het opslaan). `tests/test_lagen.py` kent geen uitzonderingen meer. |
| 42 | `db/read_data_and_make_leggerdatabase.py`, `gui/views/polder_selection.py` | Een foutcode van `ogr2ogr` werd alleen gelogd. | De import geeft de mislukte brontabellen terug en het scherm meldt ze als waarschuwing. De import stopt niet. |
| 43 | `core/automatic_fill_legger.py`, `run` | De standaardprofielen werden twee keer toegevoegd. De plugin gebruikt `run` niet. | De dubbele aanroep is weg. |
| 44 | `core/theoretical_profiles.py`, `create_variants` | Zonder berekende variant stond er `VALUES ;` in het INSERT-statement (SQL-fout, bevestigd met een test). | Er wordt dan niets weggeschreven. |
| 45 | `gui/views/input_widget.py` | Werd het hydrovak niet gevonden, dan gaf `close` een fout op velden die niet bestaan. | `close` koppelt alleen los wat er is. |
| 46 | `gui/qt_models/area_tree.py`, `legger_tree_fields.py` | De grenscontrole `column_nr <= len(...)` gaf bij gelijkheid een `IndexError`. | `<`; buiten de kolommen komt `None` terug. |
| 47 | `gui/views/polder_selection.py`, `explain_leggerdatabase` | Elke klik voegde een berichtvenster toe aan de groep "Uitleg". | Het bericht wordt één keer toegevoegd en daarna opnieuw getoond. |
| 48 | `gui/views/kijk_legger_popup.py` | Twee knoppen met objectnaam `Close`; `bottom_row` twee keer in de layout. | "Maak leeg" heet `Clear` (één regel in de schermreferentie `kijkprofiel.txt`); de dubbele regel is weg. |
| 49 | `gui/views/network_graph_widgets.py` | `add_variant_lines` haalde eerdere lijnen niet weg; `hover_selected_plot` bleef naar een weggehaalde lijn wijzen. | Een eerdere lijn wordt eerst weggehaald; de verwijzing wordt `None`. |
| 50 | `gui/qt_models/base.py` | `if Qt.SizeHintRole:` testte de constante; `table_view.model is None` vergeleek een methode. | Toets op `role` en op `table_view.model()`. De schermafbeeldingen met tabellen zijn gelijk gebleven. |
| 51 | `db/spatialite.py`, `db/legger_database.py` | Twee functies `load_spatialite`; één faalde stil. | Eén functie in `db/spatialite.py`, met een `RuntimeError` als de extensie ontbreekt. |
| 52 | `db/legger.py` | `extend_existing` als los klasse-attribuut en een losse `UniqueConstraint`, beide zonder effect. | Verwijderd. |
| 53 | `core`, `db`, `gui` | Ongebruikte attributen en controles zonder effect. | Verwijderd: `Line.weight`, `last_slope`, de controle op `soort_vak` 3 of 4, `_combined_base` en `_base`, `measured_model`, `active_begroeiings_variant_strategy`, de ongebruikte attributen van het rekenvenster, `VariantenTable.destroy` en de uri voor `legger_source`. Wat is blijven staan, staat in [bevindingen-docstrings.md](bevindingen-docstrings.md). |
| 54 | `gui/views/calculating_profiles.py`, `db/legger_views.py` | `export_to_gdb` schrijft een GeoPackage; de parameter `session` is een `sqlite3.Connection`. | Hernoemd naar `export_to_gpkg` en `conn`. |

## Opgelost op 18 december 2026

Opruimen zonder effect op de uitkomst. Gecontroleerd met `pixi run test`, met de rekenketen op
drie volledige databases (Bergermeer, Oudorp, Geestmerambacht: controlesommen na elke stap gelijk)
en met "profiel in profiel" op Bergermeer en Oudorp (tabel `profielfiguren` gelijk).

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 8 | `tests/test_correct_flow.py`, `test_reflow_castricum` | De lokale testdatabase `legger_castricum.sqlite` (2021) heeft de kolom `kenmerken.soort_vak` niet; de test faalt op `no such column: kn.soort_vak`. | Vervallen: de test is verwijderd; `tests/test_volledig.py` draait de keten op de databases in `tests/data_lokaal/`. |
| 10 | `tests/utilities.py`, `get_qgis_app` | Een `ImportError` wordt ingeslikt en de functie geeft dan vier keer `None` terug. Daardoor viel jarenlang niet op dat de tests zonder QGIS-applicatie draaiden (zie opgelost punt 2). | De `ImportError` wordt niet meer ingeslikt. |
| 16 | `core/automatic_fill_legger.py:262` | `standaard_profielen.csv` wordt geopend en niet gesloten (`ResourceWarning`). | Het bestand wordt met `with` geopend. |
| 20 | `gui/map_layers.py:174` | De stijlbestanden (`.qml`) worden geopend en niet gesloten (`ResourceWarning`), net als bij punt 16. | De bestanden worden met `with` geopend. |
| 22 | `db/legger_database.py:135`, `core/theoretical_profiles.py:290` | Methode twee keer gedefinieerd (`F811`): `LeggerDatabase.get_metadata` (de tweede heeft een andere standaardwaarde, `including_existing_tables=True`) en `bottom_width_from_water_width` (twee keer hetzelfde). | De eerste, ongebruikte definities zijn verwijderd. |
| 23 | 7 bestanden, 12 plekken (zie `ruff.toml`, code `E722`) | Kale `except:` vangt ook `KeyboardInterrupt` en programmeerfouten af, onder meer in `gui/views/calculating_profiles.py`, `gui/views/polder_selection.py` en `core/profile_match_a.py`. | Vervangen door `except Exception:`; alleen in `qgistools_plugin.py` staat er nog één (lokale wijzigingen van de ontwikkelaar in dat bestand). |
| 24 | 14 bestanden, 24 plekken (code `F841`) | Variabele krijgt een waarde die nooit wordt gebruikt, onder meer in `gui/views/legger_network_widget.py` (4) en `core/network.py` (3). | Ongebruikte toekenningen verwijderd; een aanroep met een neveneffect is blijven staan zonder naam. In `LeggerDatabase.create_db` blijft `db` staan, omdat de naam de gegevensbron openhoudt. |
| 25 | `gui/views/legger_network_tree.py:201`, `:203`, `:220`; `gui/views/legger_network_variants.py:64`; `gui/qt_models/` (4 plekken) | Vergelijking met `== None` en van typen met `==` (`E711`, `E721`). | `type(x) == y` is `type(x) is y` geworden; de twee vergelijkingen met `None` stonden in SQLAlchemy-filters en zijn `.is_(None)` en `.is_not(None)` geworden (zelfde SQL). |
| 26 | `tools/dev/debug_verhang_berekening.py` | De module voert bij het importeren meteen een query uit op een vaste database. | De inhoud staat in `main()` achter `if __name__ == "__main__":`. |
| 27 | `db/legger_views.py`, `core/network.py` en 12 andere bestanden | SQL-teksten bevatten witruimte aan het eind van regels (177 keer, `W291`/`W293`). | Witruimte aan regeleinden verwijderd in `core`, `db` en `gui`; de uitkomsten op de testset en op drie volledige databases zijn gelijk. |
| 31 | `utils/symbology-style.db` | Stijlendatabase van QGIS die in juli 2025 per ongeluk is meegecommit; de plugin gebruikt hem niet. Het is het enige bestand dat nog in `utils/` staat. | Verwijderd, na akkoord. |
| 35 | `db/export_to_demo_gpkg.py`, `write_view_to_geopackage` | De kolom `waarschuwing` staat in de view `hydroobj_sel_export_damo`, maar niet in de vaste veldenlijst van de export; hij komt dus niet in het GeoPackage. `CHANGES.md` (2.2.0) zegt dat de kolom in de DAMO-export staat. | De kolom staat in de export (`tests/test_damo_export.py`), na akkoord. |
| 37 | `core`, `db`, `gui` | Ongebruikte functies, constanten en debugresten (zie de lijst "dode code" in [bevindingen-docstrings.md](bevindingen-docstrings.md)). | Verwijderd wat nergens in de repo wordt aangeroepen, waaronder `calc_manning`, `calc_bos_bijkerk`, `get_profile_options`, `controlefig`, `peilperprofiel`, `Node.flow_modified` en de toets op lijn 957. `core/profile_match_a.py` importeert daardoor geen `matplotlib` meer en zet de backend niet meer op `AGG`. |

Herstelde fouten, na akkoord, elk met een test in `tests/test_herstelde_fouten.py`:

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 38 | `gui/views/polder_selection.py` | Na annuleren van de bestandsdialoog ging de code door met een leeg pad: bij "kies leggerdatabase" een fout op een lege database, bij "nieuwe leggerdatabase" de melding dat de DAMO-database mist. | Bij annuleren gebeurt er niets. |
| 39 | `gui/views/calculating_profiles.py`, `db/export_to_demo_gpkg.py` | De DAMO-export meldde altijd "Export gelukt.", ook na annuleren of een mislukte export. | De exportfunctie geeft terug of er is geschreven; het venster meldt "Export gelukt.", "Geen bestand gekozen, er is niets geëxporteerd." of "Export mislukt; zie de melding in de berichtenbalk." |
| 40 | `core/profile_match_a.py`, `haal_meetprofielen1` | Met een filter op één profiel kreeg de query een tweede `WHERE` (ongeldige SQL). De plugin roept de functie zonder filter aan. | `AND` in plaats van `WHERE`. |
| 41 | `gui/views/legger_network_tree.py`, `loop_tree` | Een keuze voor een variant die niet (meer) bestaat gaf een `IndexError`, door de volgorde van `or` en `and`. Bij het openen van een database treedt dit niet op (de view levert dan geen variant); alleen bij een directe aanroep met een onbekend id. | Haakjes gezet: bestaat de variant niet, dan wordt er niets gekozen. |

## Opgelost op 17 december 2026

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 1 | `tests/test_correct_flow.py` | Test schreef naar het vaste Windows-pad `d:\tmp\legger\legger_castricum.sqlite`; op de Mac ontstond een bestand met die naam in de pluginmap. | De test gebruikt `tests/data/legger_castricum.sqlite`, werkt op een kopie in een tijdelijke map en wordt overgeslagen als het bestand ontbreekt. |
| 2 | `tests/utilities.py`, `tests/qgis_interface.py` | Na een testrun stond er een `symbology-style.db` in de pluginmap. Oorzaak: de nagebootste QGIS-interface gebruikte nog onderdelen van QGIS 2, waardoor er stil geen QGIS-applicatie werd gestart. | De interface is bijgewerkt naar QGIS 3 en de testapplicatie krijgt een eigen, tijdelijke profielmap. |
| 3 | `db/sqlalchemy_add_columns.py:83` en `:84` | Reguliere expressie met `\d` in een gewone string. | Raw string. |
| 4 | `db/legger.py` | `declarative_base()` uit de oude plek in SQLAlchemy. | Import uit `sqlalchemy.orm`. |
| 5 | `tests/test_network.py`, `tests/test_gradient.py`, `gui/legger_map_manager.py`, `db/export_to_demo_gpkg.py` | `QgsField(..., QVariant.Double)` is verouderd in QGIS 3.44. | Vervangen door `QMetaType.Type.…`; gecontroleerd dat type, lengte en precisie van de velden gelijk blijven. |
| 6 | `tests/` | 23 tests faalden al vóór de refactor. | De 7 tests op theoretische netwerken draaien weer met ongewijzigde verwachte uitkomsten (alleen de aanroepen zijn bijgewerkt). De 13 tests op de verdwenen netwerkklasse worden overgeslagen; de netwerken en de verwachte uitkomsten voor het verhang zijn overgenomen in `tests/test_gradient_graph.py` en kloppen ongewijzigd. De 3 tests op een databasebestand horen nu bij `pixi run test-volledig` en worden overgeslagen als het bestand in `tests/data_lokaal/` ontbreekt. Zie ook open punt 11 en 12. |
| 9 | `tests/test_profile_match.py`, `tests/test_db_definition.py` | Er bleef een leeg bestand `tests/data/test_spatialite_with_matchprof.sqlite` achter als het bronbestand ontbrak. | De tests worden overgeslagen als het bestand ontbreekt en werken anders op een kopie in een tijdelijke map. |
| 17 | `db/export_to_demo_gpkg.py` | De export vroeg zelf het bestand op met een dialoog; het schrijven was daardoor niet los te testen. | Gesplitst zonder inhoudelijke wijziging: `export_sqlite_view_to_geopackage` vraagt het bestand en roept `write_view_to_geopackage` aan. De keten schrijft het GeoPackage en vergelijkt velden en inhoud met de referentie. |
| 18 | `tests/utilities.py` | De testapplicatie van QGIS vond in de pixi-omgeving de providers niet (alleen `ogr` en `memory`, geen `spatialite`). | Het prefix-pad van QGIS wordt gezet vóór het starten van de applicatie. |
| 28 | `pixi.toml`, Windows | In de pixi-omgeving op Windows mislukte `import qgis.core` met "DLL load failed ... The specified procedure could not be found". Oorzaak: QGIS 3.44.14 van conda-forge voor Windows is gebouwd tegen abseil 20260526, maar de omgeving kreeg libprotobuf dat tegen een nieuwere abseil is gebouwd. | abseil staat voor Windows vast op 20260526 (alleen de lock voor Windows is gewijzigd). Gevonden met `tools/dev/diagnose_qgis_import.py`, dat de importtabel van `qgis_core.dll` naloopt; de CI draait dit script als de Windows-tests falen. |
| 29 | `tests/testset_opbouw.py`, `tests/schermen.py` | Op Windows weken 8 referenties af: het teken van nul (`-0.0` tegenover `0.0`) verschilt per platform, en een Windows-pad werd in de schermtekst niet vervangen. | De vergelijking behandelt `-0.0` als `0.0` en vervangt ook paden met backslashes. Linux en Windows geven nu dezelfde uitkomsten als de Mac. |
