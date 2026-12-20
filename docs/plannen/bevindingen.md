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
| 55 | `db/sqlalchemy_add_columns.py`, `create_and_upgrade` | Ontbrekende kolommen worden toegevoegd in de volgorde van een Python-set; die volgorde verschilt per keer dat de plugin start. In Bergermeer (mist `waarschuwing` en `debiet_score_matched`) staan die twee kolommen daardoor de ene keer andersom dan de andere keer. | Geen effect op de inhoud. De controlesom van `tests/volledig.py` telt de kolomvolgorde mee: een vergelijking van twee runs op een oudere database kan daardoor "ANDERS" melden zonder dat er iets verschilt. Vergelijk in dat geval met `PYTHONHASHSEED=0` voor beide runs. |
| 59 | `db/legger_database.py`, `get_metadata` | Een leggerdatabase die met een nieuwere SpatiaLite is gemaakt, bevat de virtuele tabel `KNN2`. In een QGIS met een oudere SpatiaLite (gezien in QGIS 3.40.5 op de Mac, met Oudorp) geeft het kiezen van de database `no such module: VirtualKNN2`, omdat `metadata.reflect` alle tabellen naloopt. De regel stond al in de code vóór de refactor. | De database is in die QGIS niet te openen; het pad is dan al wel als gekozen database gezet. Bergermeer (met `KNN`) opent wel. Voor de doelversie 3.44 nog niet nagegaan. |
| 60 | `gui/views/legger_network_tree.py`, `loop_tree` | Bij een hydrovak met `soort_vak` 3 of 4 is een variant in de tabel aan te vinken, maar `loop_tree` slaat het hydrovak over: er wordt niets opgeslagen en er volgt geen melding. | Het vinkje staat aan terwijl de keuze in de database niet is gewijzigd. Gezien in QGIS op Bergermeer (hydrovak 2217). |

## Open, uit de review van 20 december 2026

Uitkomst van een review van de hele branch, per laag nagelezen en waar mogelijk vergeleken met
`verbeteringen-nov-26`. Alle punten hieronder bestonden al vóór de refactor, tenzij anders
vermeld. Ze zijn uit de code gelezen; waar iets is nagerekend of uitgeprobeerd staat dat erbij.
Van elk punt moet eerst de impact worden bepaald. De regelnummers zijn die van vóór het opruimen
van 20 december; zoek op de naam van de functie.

### Rekenlogica (`core`)

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 63 | `core/network.py:1620-1649`, `re_distribute_flow` | Komt er bij een knoop minder binnen dan `min_flow` per lijn, dan wordt de factor 0 en krijgt elke lijn met een 3Di-debiet `flow * 0 = 0.0`, met surplus 0. Strijdig met de docstring en met `docs/berekeningen/debieten-herverdelen.md` ("nooit precies nul"). | Nagerekend op een klein netwerk: twee lijnen na een zijtak krijgen `0.0`. `hydroobject.debiet` wordt 0, `create_variants` slaat het hydrovak over en de datacontrole meldt het niet (toetst alleen `IS NULL`). |
| 64 | `core/profile_match_a.py:388-399` | `len(hlijn)` en `hlijn[0]` bestaan sinds shapely 2 niet meer voor een multigeometrie; de `TypeError` wordt ingeslikt door `except Exception: pass`. | De overbreedte links en rechts is voor elk profiel 0,0. Nagegaan met shapely 2.2 in de pixi-omgeving; welke shapely QGIS 3.44 op Windows meebrengt is niet nagegaan. In de tak met drie lijnstukken worden bovendien stuk 1 en 2 gebruikt, waar 0 en 2 logischer lijkt. |
| 65 | `core/calc_gradient.py:96-98` | Startknopen worden bepaald in modus 3Di, het doorlopen gebeurt in modus db. Een lijn met omgekeerde richting midden in een keten telt als startknoop en begint weer bij 0. | Nagerekend: keten van drie lijnen van 1000 m met 2 cm/km, de middelste met tegengesteld 3Di-debiet; de bovenste krijgt `tot_verhang` 0,02 in plaats van 0,06. Het mechanisme staat in `docs/berekeningen/verhang.md`. |
| 66 | `core/redirect_flows_to_main_branches.py:44-46` | Met "stroomrichting aanpasbaar" wordt de uitkomst van `re_distribute_flow()` weggegooid; de waarschuwing bestaat alleen in de andere tak. | Loopt de herverdeling vast (kringloop), dan wordt een bestaand debiet NULL en meldt het scherm alleen "Debieten zijn aangepast." |
| 67 | `core/calc_gradient.py:79-80` | Recursie per hydrovak stroomopwaarts. | Nagerekend: een keten van 1200 hydrovakken geeft een `RecursionError`. Of zulke routes voorkomen is niet nagegaan. |
| 68 | `core/snap_points.py:55-65` | Elk punt krijgt de oorspronkelijke plek van het gekoppelde punt met de kleinste sleutel; snappen werkt niet door in een keten. | Liggen A–B en B–C binnen 0,5 m maar A–C niet, dan sluit C na één run nog niet aan. Uit de SQL gelezen. |
| 69 | `core/automatic_fill_legger.py:277-286` | Is `hdiepte + zpeil_diff` negatief, dan geeft `calc_pitlo_griffioen` een betekenisloos getal (nagerekend: 2,7 miljoen cm/km) dat in `varianten.verhang_inlaat` komt. `create_variants` zet in dat geval 999. | Het profiel valt bij de keuze wel af; alleen de opgeslagen waarde is onzin. |
| 70 | `core/theoretical_profiles.py:882`, `:912` | `Decimal(0.05)` is iets groter dan 0,05; een inlaatdiepte van precies 0,05 m voldoet niet aan `>=`. | Die variant krijgt verhang 999 bij inlaat. |
| 71 | `core/automatic_fill_legger.py:322`, `:352-355` | Het variant-id is `<code>_stand_<profiel>`; bij twee hydrovakken met dezelfde of een lege code blijft `hydro_id` van het eerste. | Het tweede hydrovak vindt geen eigen varianten; bij invullen kan een rij in `geselecteerd` komen met `variant_id` NULL. |
| 72 | `core/validate_database.py:176-183` | Staat de melding al in `waarschuwing` naast andere tekst, dan wordt de kolom overschreven met alleen de nieuwe melding. | Een bestaande waarschuwing kan verdwijnen als een peil opnieuw wordt afgeleid. |
| 73 | `core/profile_match_a.py:493` | Een gemeten profiel zonder punten van soort `Z1` geeft een `KeyError`; één fout bij een variant slaat alle volgende varianten van dat profiel over. | Fout met traceback in het log in plaats van overslaan; al geschreven rijen blijven staan. |
| 74 | `core/network.py:568`, `:1705` | `list(set(...))` van `Node`-objecten heeft een volgorde die per run kan verschillen. | Aangetoond bij het vergelijken van oude en nieuwe code op willekeurige netwerken: twee runs van dezelfde code op hetzelfde netwerk gaven verschillende uitkomsten, bij handmatige startknopen en bij vastgelopen rondes. Met een vaste `Node.__hash__` zijn de uitkomsten gelijk. |
| 75 | `core/network.py:1338-1342` | Een lijn met 3Di-debiet precies 0,0 die tegen de boom in ligt, krijgt `forced_direction` maar wordt niet omgedraaid (toets `> 0`). | Niet nagegaan of een debiet van exact 0 uit de import komt. |
| 76 | `core/validate_database.py:111-131` | Zonder ruimtelijke index op `hydroobject` geeft `SpatialIndex` vermoedelijk een lege uitkomst en geen fout. | Alle peilen blijven "niet af te leiden", zonder terugval op de trage query. Niet geprobeerd. |
| 77 | `core/link_duikers_to_hydrovakken.py:57-66` | Een duiker die aan twee hydrovakken voldoet, krijgt er één zonder vaste volgorde. | Niet nagegaan of dit in de data voorkomt. |
| 78 | `core/automatic_fill_legger.py:430-431`, `:521-534` | Met een `taludvoorkeur` vervallen debietklassen zonder profiel met dat talud. | De gekozen klasse kan veel groter zijn dan het debiet vraagt. Of dat de bedoeling is, is niet bekend. |
| 79 | `core/theoretical_profiles.py:25` | `getcontext().prec = 8` geldt voor alle `Decimal`-berekeningen in dezelfde thread van QGIS. | Kan andere plugins raken; geen effect aangetoond. |

### Database en import (`db`)

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 80 | `db/legger_views.py:281-362`, `update_handmatige_varianten_oude_versie` | Draait bij elke opening van een database, en de voorwaarde (`hydraulische_bodembreedte = bodembreedte`) geldt ook voor elke nieuwe handmatige variant zonder overdiepte. In `LIKE 'm_%'` is `_` bovendien een jokerteken (elk id dat met `m` begint). | Handmatig profiel aanmaken, debieten herverdelen, database opnieuw openen: het verhang van de handmatige variant verandert stil; `afvoer_leidend` en `geselecteerd.tot_verhang` niet. |
| 81 | `db/legger_views.py:330-351` | Een handmatige variant zonder verhang met een lege of onbekende `begroeiingsvariant_id` geeft een `KeyError`; een lege hydraulische maat een `TypeError`. Er staat geen afvang omheen. | De database is dan niet te openen. Niet nagegaan of zulke rijen bestaan. |
| 82 | `db/legger_database.py:141`, `db/sqlalchemy_add_columns.py:58-110` | `reflect(extend_existing=True)` vervangt de modelkolommen door die uit de database; de controle op afwijkende en overtollige kolommen vergelijkt de database daarna met zichzelf. Nagebootst met de SQLAlchemy uit pixi. | De waarschuwingen over afwijkende kolommen verschijnen nooit. Toevoegen van ontbrekende kolommen werkt wel. Treedt een `CompileError` op bij de eerste kolom, dan volgt een `UnboundLocalError` (`:88-95`). |
| 83 | `db/read_data_and_make_leggerdatabase.py:85-88` (aanvulling op punt 42) | Ontbreekt een `imp_`-tabel (niet in de gdb, of `ogr2ogr` niet gevonden), dan stopt de import alsnog in `vul_queries` met `no such table`. | De waarschuwing in het scherm wordt niet bereikt en er blijft een half gevulde database staan. |
| 84 | `db/read_data_and_make_leggerdatabase.py:155` | `subprocess.call(..., stdout=PIPE, stderr=PIPE)` leest de pipes niet uit. | Bij veel uitvoer van `ogr2ogr` blokkeert het proces en hangt QGIS; de foutmelding gaat verloren. |
| 85 | `db/read_data_and_make_leggerdatabase.py:363` | `SELECT distinct * ... GROUP BY h_id` kiest per hydrovak een willekeurige rij. | Welke 3Di-lijn wordt gekoppeld (`debiet_score_matched`, `score`) is niet gegarandeerd de beste. |
| 86 | `db/read_data_and_make_leggerdatabase.py:308`, `core/profile_match_a.py:485-488` | Tekst tussen dubbele aanhalingstekens in SQL; werkt alleen zolang SQLite dat als tekst toestaat. | Een SQLite-build zonder die terugval geeft een fout. Niet nagegaan voor QGIS op Windows. |
| 87 | `db/legger_views.py:224-229` | Begroeiingsvariant 1, 2, 3 staan vast op 25, 50, 100 procent, terwijl de tabel aanpasbaar is en variant 3 standaard `begroeiingsdeel` 0,9 heeft. | Inhoudelijke vraag voor de DAMO-export. |
| 88 | `db/export_to_demo_gpkg.py:129-130`, `:51-54` | `options.crs` en `options.writeBBox` lijken geen attributen van `SaveVectorOptions`; `settings.value(..., type=str)` geeft bij een ontbrekende instelling vermoedelijk een lege tekst, zodat de terugval op de thuismap nooit geldt. | Niet nagegaan tegen QGIS 3.44. |
| 89 | `db/legger.py:458`, `:536`; `db/read_data_and_make_leggerdatabase.py:469` | `datetime.utcnow` is verouderd sinds Python 3.12; `vormkoker` is `Float`; de waarde `'tertaire'` staat in de tabel `categorie` van bestaande databases. | Niet zomaar aanpassen: raakt opgeslagen waarden. |

### Leggerscherm (`gui/views/legger_network_*`)

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 90 | `gui/views/legger_network_variants.py:334-335` | Handmatig profiel opslaan terwijl het begroeiingsfilter de nieuwe variant verbergt: `rows.index(None)` geeft een `ValueError`. | Variant en opmerking zijn al opgeslagen, maar de variant wordt niet gekozen en de gebruiker ziet een fout. |
| 91 | `gui/views/legger_network_widget.py:375-378`, `:403-406` | `find_younger` telt de startknoop niet mee. | Het eerste hydrovak van een gebied is niet te selecteren via de kaart of het zoekveld, en na undo of redo met wisselen van boom niet geselecteerd. `_find_tree_node` vangt dit wel af. |
| 92 | `gui/views/legger_network_widget.py:475-495` | Na wisselen van het categoriefilter blijven `selected`, `sp`, `ep`, `hover`, `selected_hydrovak` en de variantentabel aan de oude boom hangen. | Een variant aanvinken wijzigt de database, maar niet de getoonde boom. Uit de code gelezen. |
| 93 | `gui/views/legger_network_variants.py:441-452` | Na een mislukte opslag wordt de boom teruggezet, de variantentabel niet. | De aangevinkte rij blijft aan terwijl de melding zegt dat de keuze is teruggedraaid. |
| 94 | `gui/views/legger_network_handlers.py:183-203` | Bij een `tak`-item wordt het hydrovak van de splitsing niet aan het traject toegevoegd. | Alleen de weergave op de kaart; het doortrekken gebruikt een andere route. |
| 95 | `gui/views/legger_network_variants.py:497-512` | `loop_tree` kan `None` teruggeven; het hover-pad vangt dat niet af. | `TypeError` bij hover als de varianten zijn herberekend terwijl het venster open staat. |
| 96 | `gui/views/legger_network_undo.py:381-396`, `:306-334` | De knop "Bewerk profiel" volgt wissen en undo niet. | Klikken opent het invoervenster als nieuw profiel. |
| 97 | `gui/views/legger_network_widget.py:587-651` | `closeEvent` sluit de sessie niet en is niet bestand tegen een fout halverwege (`save_remarks`). | Kaartlagen en signalen blijven dan staan. Of een open sessie op Windows het bestand vergrendelt, is niet nagegaan. |
| 98 | `gui/views/legger_network_widget.py:416-431` | `click_tool_active` loopt uit de pas als de gebruiker in QGIS zelf een ander kaartgereedschap kiest. | De volgende klik op "selecteer op kaart" zet het gereedschap uit in plaats van aan. |
| 99 | `gui/views/legger_network_ui.py:303-341`; `gui/tools/legger_network_tool.py:54-59` | Dockvensters worden bij terugzetten en sluiten verborgen, niet verwijderd. | Vermoedelijk blijven er lege panelen in het menu Beeld > Panelen. Niet in QGIS bekeken. |

### Overige vensters en knoppen

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 100 | `gui/views/kijk_legger_popup.py:123-125`, `:307` | De opgeslagen reden wordt nooit getoond; de lijst staat op de lege keuze. | "Opslaan" zonder de reden opnieuw te kiezen overschrijft `kijkp_reden` met een lege tekst. |
| 101 | `gui/views/kijk_legger_popup.py:257` | Het venster leest het hydrovak pas bij opslaan uit de selectie en sluit niet als de selectie wijzigt. | Openen voor A, B selecteren, "Opslaan": de waarden van A komen bij B; "Maak leeg" wist die van B. |
| 102 | `gui/views/input_widget.py:409-415`, `:466`, `:685-689` | Bij "profiel bewerken" start het vinkje "Custom talud" altijd uit; de eerste berekening zet het talud van de grondsoort in het veld. | Opslaan zonder het vinkje opnieuw te zetten wijzigt het talud ongemerkt. |
| 103 | `gui/views/input_widget.py:389`, `:404`, `:339` | De onthouden begroeiingsgraad wordt niet getoetst aan de varianten van deze database. Hangt samen met punt 21. | `ValueError` bij "Voeg profiel toe" als de naam hier niet bestaat; `IndexError` bij een database zonder begroeiingsvarianten. |
| 104 | `gui/views/input_widget.py:630` | `close()` is overschreven, maar er is geen `closeEvent`. | Sluiten met het kruisje geeft `closeSignal` niet af; voor hetzelfde hydrovak komt daarna het oude venster met de oude invoer terug. |
| 105 | `gui/tools/profile_variant_calculations.py:92-98`, `gui/views/calculating_profiles.py:70` | Het rekenvenster opent zonder gekozen database; het pad wordt bij openen vastgelegd. | Ruwe Python-fout bij elke stap; na een databasewissel werken open vensters door op de oude. |
| 106 | `gui/views/calculating_profiles.py:415`, `:527`, `:546`, `:560` | Herverdelen, stap 5, snappen en opstuwing hebben geen foutafhandeling. | Een fout komt als Python-foutvenster en het tekstvak houdt de melding van de vorige stap. |
| 107 | `gui/views/polder_selection.py:380-392`, `:332` | Bij "Aanmaken" komt het pad in het tekstveld en de instellingen vóór de controle op de DAMO-map; `polder_datasource` wordt gezet vóór `create_and_check_fields`. | Het tekstveld toont een database die niet bestaat; bij een oudere database kan het begroeiingsmenu leeg blijven. |
| 108 | `gui/views/calculating_profiles.py:511` | Elke klik op "Controleer data" maakt een nieuw rapportvenster. | Eerdere blijven open met een verouderd rapport. |
| 109 | `gui/views/network_table_widgets.py:280`, `:511`, `:348-356` | De `closeEvent` van de twee boomwidgets wordt nooit aangeroepen; `_last_hovered_item` bewaart een index over een modelwissel heen. | Signalen en gebeurtenisfilter worden niet losgekoppeld; mogelijk een verkeerd item bij hover. Niet gereproduceerd. |
| 110 | `gui/tools/set_begroeiingsvariant.py:106`, `:112-116`, `:164-165` | Menukeuzes blijven na een databasewissel als object bestaan; `count` telt ook features waarvan `updateFeature` mislukt; bij nul features volgt "0 features ... gezet". | Kleine onjuistheden in melding en opruimen. |
| 111 | `qgistools_plugin.py:207`, `:45`; `__init__.py:29-45` | Bij uitladen wordt de werkbalk verborgen, niet verwijderd; `locale/userLocale` wordt zonder controle gelezen; een pakket in de Python van QGIS gaat vóór `external/`. | Tweede werkbalk na opnieuw inschakelen; de plugin kan met andere versies draaien dan `pixi.lock`. |

### Modellen en kaartlagen

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 112 | `gui/network_tree.py:399-403`, `:450` (gevolg van `make_type` in `gui/formats.py`) | `make_type(x, float)` zonder `round_digits` geeft een geheel getal. | De laag "Verbonden hydrovakken" toont `min_depth`, `var_min_depth`, `var_max_depth` en `target_level` afgerond op hele meters. |
| 113 | `gui/qt_models/base.py:415` | `insertRows` met een lege lijst roept `beginInsertRows(parent, n, n-1)` aan. | In strijd met het modelcontract; meestal zonder zichtbaar gevolg. |
| 114 | `gui/qt_models/area_tree.py:41`, `:259-262` | `__repr__` doet `"%.2f" % None` bij een peilgebied zonder streefpeil; `hover` wordt niet op `None` gezet en `selected` bestaat pas na de eerste selectie. | `TypeError` bij loggen van zo'n item. |
| 115 | `gui/qlogging.py:94-107` | `setup_logging` voegt bij elke aanroep handlers toe. | Na herladen van de plugin staat elke logregel dubbel. |
| 116 | `gui/network_tree.py:178`, `:429` | Index `-1` pakt de laatste lijn (zelfde patroon als punt 11, nu afgevangen); het eindpunt krijgt in `hydro_id` de feature-id. | Meenemen bij punt 11. |
| 117 | `gui/map_layers.py:385`, `gui/legger_map_manager.py:93` | Per opening worden ongeveer 20 lagen op een view aangemaakt; elke laag rekent de view door (gemeten op een nagebouwde database: 0,1 tot 0,6 s per laag). | Verklaart mogelijk de ene keer dat het leggerscherm 45 s nodig had. Laagbronnen staan in projecten; samenvoegen vraagt overleg. |
| 118 | `gui/qt_models/legger_tree.py:193` | `Qt.TextColorRole` bestaat niet in Qt 6. | Pas bij een QGIS op Qt 6. |

### Tests en CI

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 119 | `tests/` | Geen test voor: doortrekken met de strategieën en het traject, begroeiingsfilter en -strategie, hover, undo over een ander gebied, `save_remarks`, `category_change`, de knoppen van het rekenvenster, `vul_queries` en de hele import, `doe_profinprof`, de verdeling naar rato in `re_distribute_flow`, het laden van de plugin en de tools, kaartlaagnamen en -velden. | Fouten in die paden vallen niet op. |
| 120 | `tests/testset_opbouw.py:99` | De testdatabase heeft alle kolommen; `create_and_upgrade` voegt in `pixi run test` nooit een kolom toe. | Het pad dat bij elke gebruiker met een oudere database loopt, is alleen geraakt door `test-volledig`. |
| 121 | `tests/testset_opbouw.py:319` | De ketenvergelijking werkt met `set(...)`. | Een view die een rij twee keer gaat teruggeven, geeft geen verschil. |
| 122 | `tests/test_correct_flow.py:165`, `:206`; `tests/test_herstelde_fouten.py:80`, `:106`, `:132` | Tests die minder bewijzen dan de naam zegt (geen herverdeling, geen boom, geen assert, geen controle op `geselecteerd`). | Punt 57 is alleen deels vastgelegd. |
| 123 | `tests/test_controleer_grype.py:34`, `.github/workflows/security-scan.yml:54`, `:68` | De test hangt af van de datum (een verlopen acceptatie maakt `pixi run test` rood); de geplande scan opent dan geen issue; de scan omvat ook Python en pip, die de plugin niet uitlevert. | Een vondst buiten `external/` laat de scan falen. |
| 124 | `.pre-commit-config.yaml:29`, `:34`; `.github/workflows/ci.yml` | De ruff-hooks vinden `ruff` alleen binnen pixi; de CI draait de overige pre-commit-controles niet. | Een commit vanuit PyCharm faalt of gebruikt een andere ruff. Niet uitgeprobeerd. |
| 125 | `tests/test_scenarios.py:98`, `test_undo_redo_en_wissen` | Eén keer onverklaard gefaald. Een mislukte commit wordt in het scherm afgevangen en is voor de test onzichtbaar; drie partijen lezen en schrijven hetzelfde sqlite-bestand; kaartlagen van eerdere tests blijven in het project. | Geen zekere oorzaak. Een controle op gelogde fouten en het opruimen van de lagen in de fixture zijn een eerste stap. |
| 126 | `tools/dev/vul_external.py`, `__init__.py:30-46` | `external/` wordt gevuld met `--no-deps` en nergens getest; het zoekpad wordt alleen toegevoegd als `pyqtgraph`, `sqlalchemy` of `geoalchemy2` ontbreekt. | Of de plugin in een kale QGIS laadt, is niet bewaakt. |

### Blijft liggen na het opruimen

- `db/read_data_and_make_leggerdatabase.py` is niet opgeruimd (lokale wijziging van de
  ontwikkelaar in dat bestand): verouderde docstrings over doorgaan na een foutcode, de
  todo-lijst boven de moduledocstring, `print(cmd)` en `import os.path`.
- `pixi.toml`: `matplotlib-base` wordt nergens meer geïmporteerd en `pandas` alleen nog in
  `tools/dev/debug_verhang_berekening.py`; weghalen wijzigt `pixi.lock`.
- `ruff.toml`: de uitzondering `N806` voor `tools/dev/debug_verhang_berekening.py` is
  vermoedelijk overbodig.
- `layer_styles/legger/`: `debiet_3di_resultaat.qml`, `gekozen_begroeiingsvariant.qml`,
  `min_max_line.qml`, `min_max_point.qml`, `group_breedte.qlr` en de map
  `layer_styles/generated/` worden door de code niet gebruikt.
- Ongebruikte onderdelen die een signatuur of kolomindeling raken en daarom zijn blijven
  staan: `score_color` en `over_depth_color` in `gui/qt_models/profile.py`, `ts_datasources`
  in `gui/qt_models/base.py`, de parameters `signal`, `to_index` en `clear`, `iface` in
  `LayerManager`, en `ts_datasource` van het rekenvenster.
- Logniveaus zijn niet aangepast: voortgangsregels op `warning`, een hydrovak zonder debiet op
  `critical`, "Checking column" op `info`.
- De tests en `tools/dev/maak_testset.py` importeren `load_spatialite` nog uit
  `legger.db.legger_database`; `core` gebruikt `legger.db.spatialite`.
- Schermteksten die zijn blijven staan: "undo", "redo" en "wis" in kleine letters en de
  spatie achter "bovenstrooms (met zijtakken) tot waarde ".

## Opgelost op 20 december 2026

Na de review, na akkoord. Gecontroleerd met `pixi run test` (205 tests), lint en opmaak, en met
de rekenketen op drie volledige databases (`pixi run test-volledig`): Oudorp en Geestmerambacht
zijn gelijk aan de stand van 19 december, Bergermeer is gelijk aan de run met vaste
kolomvolgorde (zie punt 55).

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 127 | `gui/window_utils.py`, de tools en `gui/views/legger_network_widget.py` (gevolg van punt 62) | Een venster dat aan het hoofdvenster van QGIS hangt, bleef na sluiten verborgen bestaan tot QGIS sloot. Elke klik op de kijkprofielknop maakte een nieuw venster; het vorige bleef open en kon nog opslaan. | `release_window` ruimt het venster op waar de verwijzing wordt losgelaten. Een open kijkprofielvenster wordt eerst gesloten (`tests/test_vensters.py`). |
| 128 | `db/export_to_demo_gpkg.py` | `db` importeerde `legger.gui.user_message`, `QFileDialog` en `QSettings`, in strijd met de lagen; ontstaan bij het verplaatsen. | De dialoog en de berichtenbalk staan in `gui/export_dialog.py`; `write_view_to_geopackage` geeft terug of het is gelukt, met de melding. `tests/test_lagen.py` bewaakt nu ook dat `db` geen `gui` importeert. |
| 129 | `gui/tools/set_begroeiingsvariant.py`, `attach_variant` (gevolg van punt 58) | Stond de laag al in bewerking, dan werden wijzigingen van de gebruiker mee opgeslagen, of bij een fout weggegooid. | Een laag in bewerking wordt niet gewijzigd; er volgt een melding (`tests/test_begroeiingsvariant.py`). |
| 130 | `core`, `db`, `gui`, `tools/dev`, hoofdmap | Oppervlakkige punten uit de review: verouderde docstrings, dode code, `__main__`-blokken met persoonlijke paden, uitgecommentarieerde code, imports uit `qgis._core` en `PyQt5`, `print`-regels, herhaalde blokken. | Opgeruimd zonder wijziging van gedrag. Onder meer weg: `calc_hydraulic_radius`, `get_or_create`, `fix_views`, `run_vacuum`, `_new_sa_ddl`, `python_value`, `ValueWithChangeSignal`, `track_nodes`, de Qt 4-takken van `_translate`, de lussen met `setHeaderData`, `connectSlotsByName` in vier vensters, de map `gui/views/ui/`, `version.txt`, `requirements.txt` en `bin/`. `LeggerDatabase` heeft alleen nog de parameter `path`. De rekenlogica in `core` is vóór en na vergeleken op ruim 19.000 willekeurige netwerken en op een database met varianten. |
| 131 | `gui/legger_map_manager.py` | Het coördinatenstelsel werd voor elk van de zes geheugenlagen opnieuw bepaald door een laag op de view `hydroobjects_kenmerken` aan te maken. | Het wordt één keer bepaald en bewaard; namen, velden, stijlen en volgorde van de lagen zijn gelijk. Zie ook punt 117. |
| 132 | schermteksten | Typfouten: "de de juiste eindpunten", "stroomrichting omkeerbaar", "extentie", een ontbrekende sluit-tag, knop "Cancel", "bijelkaar", "Definieer brede kijkprofiel", "Hydrovak not found...", "De fit % zijn berekend.", "Totaal gradient berekend". | Hersteld; de knop heet "Sluiten", de meldingen "De fitpercentages zijn berekend." en "Totaal verhang berekend." In de schermreferentie zijn alleen deze teksten gewijzigd. |
| 133 | `CHANGES.md`, `metadata.txt`, documentatie | De changelog miste de zichtbare wijzigingen van 18 tot en met 20 december; `about` was niet ingevuld; documentatie verwees naar het verdwenen `docs/bron_per_kolom.md` en beschreef vier in plaats van vijf delen van het hoofdvenster. | Bijgewerkt. |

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
| 56 | `gui/network_utils.py`, `LeggerMapVisualisation` | De klasse werd in het hoofdvenster aangemaakt maar nooit gebruikt; ze zette een lege lijn en een kruisje op coördinaat (0, 0) op de kaart, die bij sluiten niet werden opgeruimd. De methoden gebruikten `mapRenderer()` van QGIS 2. | Verwijderd, met het bestand. |
| 57 | `core/automatic_fill_legger.py` | Een hydrovak zonder debiet gaf een `TypeError` bij het toevoegen en invullen van standaardprofielen. | Een ontbrekend debiet telt als 0: de standaardprofielen worden toegevoegd (verhang 0) en bij het invullen geldt de kleinste debietklasse. |
| 58 | `gui/tools/set_begroeiingsvariant.py`, `attach_variant` | De knop "zet begroeiing" gebruikte de API van QGIS 2 en gaf in QGIS 3 bij elke keuze een fout. | Omgezet naar QGIS 3 (`tests/test_begroeiingsvariant.py`); mislukt het opslaan, dan volgt een foutmelding. Geprobeerd in QGIS 3.40 op Bergermeer: het menu is gevuld en de keuze staat daarna in `hydroobject`. |
| 61 | `qgistools_plugin.py`, `remote_debugger_settings.py` | De plugin laadde bij het starten een koppeling met de debugger van PyCharm. Luistert er een ander programma op poort 5555, dan blijft QGIS bij het opstarten hangen (gezien op de Mac, met Docker op die poort). | De koppeling en het bestand zijn verwijderd, met de uitzonderingen in `ruff.toml` en `.gitignore`. |
| 62 | `gui/window_utils.py`, vier vensters | De losse vensters (database kiezen, rekenvenster, aangepast profiel, kijkprofiel) verdwenen achter QGIS na een klik in QGIS; het venster "Aangepast profiel" bleef juist vóór alle programma's staan. | De vensters hangen aan het hoofdvenster van QGIS en blijven daar vóór (`tests/test_vensters.py`). Gecontroleerd in QGIS 3.40 op de Mac dat ze zo worden aangemaakt; het gedrag op Windows is nog niet gezien. |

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
