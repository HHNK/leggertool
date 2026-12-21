# Bevindingen tijdens de refactor

Punten die tijdens de refactor opvallen. Open punten zijn bewust niet opgelost: ze vormen de
startlijst voor de inhoudelijke review daarna en gaan aan het eind naar een GitHub-ticket.

## Indeling van de open punten (21 december 2026)

Vastgesteld met de opdrachtgever. De vraag is steeds of een punt de uitkomst van het aanwijzen
van de legger kan beïnvloeden of hebben beïnvloed: netwerkbepaling, debietverdeling, varianten,
standaardprofielen, het gekozen profiel en het verhang. Opmerkingen en het kijkprofiel tellen
daarbij niet mee.

**Mogelijk effect, later onderzoeken (ook met terugwerkende kracht); de code blijft tot dan
ongewijzigd:** 11, 60, 63, 65, 66, 67, 75, 116.

**Mogelijk effect gehad, inmiddels hersteld; meenemen in het onderzoek met terugwerkende
kracht:**

| Punt | Wat kan er in een bestaande database staan |
|---|---|
| 92 | Na een wissel van het categoriefilter kon doortrekken profielen wijzigen bij hydrovakken die niet in de getoonde boom stonden. |
| 102 | Een handmatig profiel met eigen talud dat via "Bewerk profiel" opnieuw is opgeslagen, heeft het standaardtalud gekregen; de oorspronkelijke variant staat nog in `varianten`. |
| 105 | Een open rekenvenster werkte na een databasewissel door op de vorige database. |
| 69, 70 | Alleen als het zomerpeil onder het streefpeil ligt: `verhang_inlaat` 999 of een betekenisloos getal, soms een bredere variant dan nodig. De datacontrole meldt zulke hydrovakken nu. |
| 74 | Bij handmatige startknopen op gelijke afstand kon de route en daarmee `tot_verhang` per run verschillen. |
| 76 | Zonder ruimtelijke index op `hydroobject` zijn peilen niet afgeleid. |
| 77 | Een duiker op een knooppunt kan bij het andere hydrovak zijn geteld: 1 cm in `tot_verhang`. |
| 73 | In `profielfiguren` kunnen rijen ontbreken (fit en overdiepte van varianten na een fout). |
| 80 | Het opgeslagen verhang van een handmatige variant zonder overdiepte kan na heropenen zijn herberekend met het debiet van dat moment. Volgens de opdrachtgever wijzigt het debiet niet meer nadat het aanwijzen is begonnen; dan is het herberekende verhang gelijk aan het oude. |
| 64 | Met shapely 2 (QGIS 3.44 op Windows heeft 2.0.6) is de overbreedte links en rechts in `profielfiguren` altijd 0. De kolommen worden alleen gebruikt in de kaartlaag "gekozen overbreedte totaal [m]", niet in de score, de keuze of de DAMO-export. Te herkennen met `SELECT count(*), sum(t_overbreedte_l > 0 OR t_overbreedte_r > 0) FROM profielfiguren WHERE type_prof = 't'`: is de som 0 bij duizenden rijen, dan is er met shapely 2 gerekend. Bergermeer en Oudorp zijn zo berekend. |

**Mogelijk effect, nog open en nog te beoordelen:** 68 (snappen in een keten), 71 (dubbele of
lege code), 78 (taludvoorkeur) en de waarnemingen 136, 138, 139 en 140.

**Geen effect:** 19, 81, 82, 83, 84, 85, 86, 88, 89, 90, 91, 93, 94 tot en met 101, 103, 104,
106 tot en met 115, 117 tot en met 126, 134, 135 en 137. Punt 87 raakt alleen de DAMO-export.

**Testen of nog beoordelen:** 34, 36.

## Open

| Nr | Waar | Wat | Vermoedelijk gevolg |
|---|---|---|---|
| 11 | `core/network.py`, `Network.force_direction` | Startknopen krijgen in de boom lijnnummer `-1`. Verderop wordt dat nummer gebruikt als index (`self.graph.line(line_nr)`), en `-1` is in Python de laatste lijn van de lijst. Die laatste lijn wordt daardoor behandeld als de lijn van elke startknoop en kan worden omgekeerd en op "richting geforceerd" gezet. | De uitkomst van het herverdelen hangt af van de volgorde van de lijnen. In het testnetwerk met lus krijgt de uitstroomlijn 0,0000001 in plaats van 2,6 m³/s (verwachting van de oude test). Het huidige gedrag is vastgelegd in `tests/test_gradient_graph.py`, voor twee volgordes. |
| 19 | pyqtgraph samen met QGIS; `layer_styles/legger/` | Bij elk `removeItem` van een lijn uit een grafiek verschijnt `TypeError: unable to convert a QVariant back to a Python object` uit pyqtgraph (`itemChange`), zodra `qgis.core` is geladen. Ook in pyqtgraph 0.14.0 niet opgelost. De melding `QPen::setWidthF: Setting a pen width that is out of range` komt niet uit de grafieken maar uit drie kaartlagen ("gekozen bodembreedte [m]", "gekozen waterbreedte [m]", "gekozen overbreedte totaal [m]"): hun stijl geeft een hydrovak zonder gekozen profiel de lijnbreedte `-1`. | Alleen foutregels in het log. De QVariant-fout voorkomen vraagt lijnen hergebruiken in plaats van verwijderen, op zes plekken. Voor de penbreedte: `-1` vervangen door `0` of zulke hydrovakken niet tekenen; dat verandert wat de gebruiker ziet en vraagt een keuze. |
| 34 | `gui/views/input_widget.py`, `LeggerPlotWidget.draw_lines` | Direct na het openen van "Aangepast profiel" staat de grafiek ruimer ingezoomd (marge 14% en 42%) dan na de eerste wijziging (6 tot 8%): `autoRange()` loopt voordat het venster is opgemaakt. De vastgelegde afbeelding `scenario_aangepast_profiel_invoer.png` is met de ruime marge gemaakt en wijkt daardoor af van een nieuwe run. | Cosmetisch. De tekstvergelijking bewaakt het bereik niet. Voorstel: één regel per grafiek met de marge als klasse (krap of ruim) in de schermtekst; dat wijzigt zes schermreferenties. |
| 36 | alle lagen | Bij het schrijven van de docstrings is elke functie gelezen; de punten die daarbij opvielen staan in [bevindingen-docstrings.md](bevindingen-docstrings.md). | Startlijst voor de inhoudelijke review. |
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
| 65 | `core/calc_gradient.py:96-98` | Startknopen worden bepaald in modus 3Di, het doorlopen gebeurt in modus db. Een lijn met omgekeerde richting midden in een keten telt als startknoop en begint weer bij 0. | Nagerekend: keten van drie lijnen van 1000 m met 2 cm/km, de middelste met tegengesteld 3Di-debiet; de bovenste krijgt `tot_verhang` 0,02 in plaats van 0,06. Het mechanisme staat in `docs/berekeningen/verhang.md`. |
| 66 | `core/redirect_flows_to_main_branches.py:44-46` | Met "stroomrichting aanpasbaar" wordt de uitkomst van `re_distribute_flow()` weggegooid; de waarschuwing bestaat alleen in de andere tak. | Loopt de herverdeling vast (kringloop), dan wordt een bestaand debiet NULL en meldt het scherm alleen "Debieten zijn aangepast." |
| 67 | `core/calc_gradient.py:79-80` | Recursie per hydrovak stroomopwaarts. | Nagerekend: een keten van 1200 hydrovakken geeft een `RecursionError`. Of zulke routes voorkomen is niet nagegaan. |
| 68 | `core/snap_points.py` | Elk punt krijgt de oorspronkelijke plek van het gekoppelde punt met de kleinste sleutel; snappen werkt niet door in een keten. Sinds 21 december telt de stap de punten die nog binnen 0,5 m van een ander punt liggen en meldt het rekenvenster dat de stap nog een keer moet draaien. | Het snappen zelf is ongewijzigd. Niet gevangen (beredeneerd): heeft C een kleinere sleutel dan B, dan blijft C liggen en ligt het daarna buiten de snapafstand van A; een tweede keer helpt dan niet en er komt geen melding. Op de drie volledige databases: 0 losse punten na één keer. |
| 71 | `core/automatic_fill_legger.py` | Het variant-id van een standaardprofiel is `<code>_stand_<profiel>`; bij twee hydrovakken met dezelfde of een lege code blijft `hydro_id` van het eerste. | Het tweede hydrovak vindt geen eigen standaardprofielen; bij invullen kan een rij in `geselecteerd` komen met `variant_id` NULL. In de testset komen geen dubbele of lege codes voor. Richting: een controle op dubbele en lege codes in de datacontrole; het id anders opbouwen vraagt een migratie. |
| 75 | `core/network.py:1338-1342` | Een lijn met 3Di-debiet precies 0,0 die tegen de boom in ligt, krijgt `forced_direction` maar wordt niet omgedraaid (toets `> 0`). | Niet nagegaan of een debiet van exact 0 uit de import komt. |
| 78 | `core/automatic_fill_legger.py`, `core/theoretical_profiles.py` | `kenmerken.taludvoorkeur` (uit de import) werkt op drie plekken: het talud van berekende varianten, welke standaardprofielen worden toegevoegd, en bij automatisch invullen als filter vóór de keuze van de debietklasse. Debietklassen zonder profiel met dat talud vervallen. | De gekozen klasse kan veel groter zijn dan het debiet vraagt, of er wordt niets gekozen. In de testset bij 8 van de 64 hydrovakken: 3 krijgen een grotere klasse, 5 geen klasse. Of dat de bedoeling is, is een keuze van de opdrachtgever. |

### Database en import (`db`)

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 87 | `db/legger_views.py`, view `hydroobj_sel_export_damo`, kolom `WS_MAX_BEGROEIING` | Begroeiingsvariant 1, 2, 3 staan vast op 25, 50, 100 procent, terwijl de tabel aanpasbaar is en variant 3 standaard `begroeiingsdeel` 0,9 heeft. Een variant met id 4 of hoger geeft een lege waarde. | Inhoudelijke vraag voor de DAMO-export; ticket #39. |
| 89 | `db/legger.py`; `db/read_data_and_make_leggerdatabase.py` | `vormkoker` is `Float`; de waarde `'tertaire'` staat in de tabel `categorie` van bestaande databases. (`datetime.utcnow` is op 21 december vervangen.) | Geen gevolg in de praktijk: de plugin leest `vormkoker` en `categorie.naam` nergens. `'tertaire'` verbeteren in bestaande databases wijzigt een opgeslagen waarde. |

### Leggerscherm (`gui/views/legger_network_*`)

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|

### Overige vensters en knoppen

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|

### Modellen en kaartlagen

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 116 | `gui/network_tree.py:178`, `:429` | Index `-1` pakt de laatste lijn (zelfde patroon als punt 11, nu afgevangen); het eindpunt krijgt in `hydro_id` de feature-id. | Meenemen bij punt 11. |

### Tests en CI

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|

### Nieuw op 21 december 2026

| Nr | Waar | Wat | Gevolg of scenario |
|---|---|---|---|
| 136 | `db/read_data_and_make_leggerdatabase.py`, `vul_queries` | Waarneming bij het schrijven van `tests/test_import_vullen.py`: de diepte van een hydrovak komt ook uit een profiel waarvan de punten direct daarna worden weggegooid (minder dan vier punten), en `bron_diepte` blijft "meting". Heeft één meting van een profiel minder dan vier punten, dan gaan alle punten van dat profiel weg. | Niet als fout bevestigd. |
| 138 | `profielfiguren`, view `hydroobjects_selected_legger` | In Bergermeer staan 1.881 varianten twee keer in `profielfiguren`; de view geeft daardoor 1.748 rijen voor 1.726 hydrovakken (22 dubbel). De DAMO-exportview geeft wel 1.726 rijen. | De elf kaartlagen op deze view tekenen die hydrovakken dubbel. Hoe de dubbele rijen zijn ontstaan en of ze verder doorwerken, is niet onderzocht. |
| 139 | `core/profile_match_a.py`, `doe_profinprof` | Waarnemingen bij het schrijven van `tests/test_profiel_in_profiel.py`: een variant met precies de maten van het gemeten profiel krijgt fit 0,994 (het schuiven gaat in 200 stappen en komt 0,075 m naast de juiste plaats uit); een te diepe variant komt tegen de rechteroever te liggen in plaats van in het midden. | Niet als fout bevestigd; raakt fit en overbreedte in `profielfiguren`. |
| 140 | `gui/views/legger_network_tree.py`, doortrekken | Waarnemingen bij het schrijven van `tests/test_doortrekken.py`: een standaardprofiel doortrekken geeft bovenstrooms een berekende variant van dezelfde diepte, geen standaardprofiel; bovenstrooms wordt op totale diepte gezocht; het filter "kwart" toont ook het gekozen profiel met een andere begroeiingsvariant. | Niet als fout bevestigd; nagaan of dit de bedoeling is. |

### Blijft liggen na het opruimen

- `db/read_data_and_make_leggerdatabase.py` is niet opgeruimd (lokale wijziging van de
  ontwikkelaar in dat bestand; blijft op verzoek zo): verouderde docstrings over doorgaan na een
  foutcode, de todo-lijst boven de moduledocstring, `print(cmd)`, `import os.path` en de
  tekst `'tertaire'` (punt 89).
- `pixi.toml`: `pandas` blijft, omdat `tools/dev/debug_verhang_berekening.py` het gebruikt.
- `score_color` en `over_depth_color` in `gui/qt_models/profile.py` zijn ongebruikt, maar
  weghalen verschuift kolommen en wijzigt vijf schermreferenties.
- Schermteksten die zijn blijven staan: "undo", "redo" en "wis" in kleine letters en de
  spatie achter "bovenstrooms (met zijtakken) tot waarde ".

## Opgelost op 21 december 2026

Punten zonder effect op het aanwijzen van profielen, na de indeling hierboven. Gecontroleerd met
`pixi run test`, lint en opmaak, en met de rekenketen op drie volledige databases
(`pixi run test-volledig`): Bergermeer, Oudorp en Geestmerambacht zijn op elke stap gelijk aan
de stand van 20 december.

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 21 | `gui/views/input_widget.py` | Het venster "Aangepast profiel" onthoudt talud en begroeiingsgraad. | Bewust gedrag; blijft zo. Zie punt 103 voor de toets op de onthouden waarde. |
| 32 | logboek | Loggernamen in vier vormen, waaronder `legger.legger.…` en één vaste naam voor de delen van het leggerscherm. | Elke module gebruikt `logging.getLogger(__name__)`: de naam is het pad van de module. |
| 33 | `gui/views/legger_network_widget.py`, `LeggerWidget.__init__` | Modellen, kaartlagen en signalen door elkaar; het zoekveld startte tijdens de opbouw een zoekactie op een lege tekst. | Vaste volgorde: toestand, modellen en sessie, widgets, kaartlagen en netwerk, inhoud, signalen koppelen (`_connect_signals`), beginstand. Het kiezen van het eerste gebied is de laatste, expliciete stap. Schermreferenties ongewijzigd. |
| 55 | `db/sqlalchemy_add_columns.py` | Ontbrekende kolommen in de volgorde van een set. | Volgorde van het model. |
| 59 | `db/legger_database.py`, `get_metadata` | `no such module: VirtualKNN2` bij een database van SpatiaLite 5.1 in een QGIS met een oudere SpatiaLite; de gebruiker zag het Python-foutvenster. | De plugin leest alleen nog de eigen twaalf tabellen in. Niet uitgeprobeerd in een QGIS met oude SpatiaLite. |
| 69 | `core/validate_database.py` | Geen melding als het zomerpeil onder het streefpeil ligt. | Nieuwe waarschuwing in de datacontrole, met wat daardoor niet goed werkt. De rekenlogica is ongewijzigd. |
| 70 | `core/theoretical_profiles.py` (sinds augustus 2023) | `Decimal(0.05)` is iets groter dan 0,05. | `Decimal("0.05")`. Speelt alleen bij een zomerpeil onder het streefpeil; referenties en de drie volledige databases zijn gelijk. |
| 72 | `core/validate_database.py` | Een bestaande waarschuwing werd overschreven. | De melding komt achter de bestaande tekst, en niet dubbel. |
| 73 | `core/profile_match_a.py` | `KeyError` bij een profiel zonder `Z1`-punten; één fout sloeg de volgende varianten over. | Overslaan met een logregel; elke variant heeft een eigen afvang. |
| 74 | `core/network.py` | `list(set(...))` van knopen. | `list(dict.fromkeys(...))`: volgorde van eerste voorkomen. Op ruim 20.000 willekeurige netwerken herhaalbaar en steeds één van de uitkomsten van de oude code. |
| 76 | `core/validate_database.py` | Zonder ruimtelijke index een lege uitkomst (uitgeprobeerd). | Terugval op de zoekvraag zonder index, met een logregel. |
| 77 | `core/link_duikers_to_hydrovakken.py` | Een duiker met twee kandidaten kreeg er één zonder vaste volgorde. | Het dichtstbijzijnde hydrovak, bij gelijke afstand het kleinste id. Werkt pas bij een nieuwe import. |
| 81 | `db/legger_views.py` | Een onvolledige handmatige variant gaf een fout bij openen. | Overslaan met een waarschuwing in het log. |
| 83 | `db/read_data_and_make_leggerdatabase.py`, `gui/views/polder_selection.py` | Ontbrekende `imp_`-tabel gaf `no such table` en een half gevulde database. | De import stopt met een melding in de berichtenbalk en verwijdert de nieuwe database. |
| 84 | `db/read_data_and_make_leggerdatabase.py` | Ongelezen pipes van `ogr2ogr`. | `subprocess.run` met uitgelezen uitvoer; de foutuitvoer staat in het log. |
| 85 | `db/read_data_and_make_leggerdatabase.py`, `vul_queries` | `GROUP BY h_id` koos een willekeurige rij. De query loopt nog bij elke import; de uitkomst (`debiet_score_matched`, `score`) wordt nergens gelezen. | Vastgelegd met `row_number()`: hoogste score, dan grootste debiet. |
| 86 | `db/read_data_and_make_leggerdatabase.py`, `core/profile_match_a.py` | Tekst tussen dubbele aanhalingstekens in SQL. | Enkele aanhalingstekens; een aanhalingsteken in een naam wordt verdubbeld. |
| 88 | `db/export_to_demo_gpkg.py`, `gui/export_dialog.py` | `options.crs` en `options.writeBBox` bestaan niet in QGIS 3.44; de terugval op de thuismap werkte nooit. | De twee regels zijn weg; de dialoog begint bij eerste gebruik in de thuismap. Hetzelfde patroon staat nog in `gui/views/polder_selection.py`. |
| 89 | `db/legger.py` | `datetime.utcnow`. | Vervangen; de opgeslagen waarde blijft een UTC-tijd zonder tijdzone. De rest van punt 89 staat open. |
| 90 | `gui/views/legger_network_variants.py` | `ValueError` als het begroeiingsfilter de nieuwe variant verbergt. | Het filter gaat op "alle", met een melding, en het profiel wordt gekozen. |
| 91 | `gui/views/legger_network_widget.py` | Het eerste hydrovak van een gebied was niet te selecteren via kaart of zoekveld. | `select_hydrovak` gebruikt `_find_tree_node`. |
| 92 | `gui/views/legger_network_widget.py`, `category_change` | Selectie en variantentabel bleven aan de oude boom hangen. | De wissel laat de selectie los en selecteert het hydrovak opnieuw als het in de nieuwe boom staat. Zie de indeling. |
| 93 | `gui/views/legger_network_variants.py` | Na een mislukte opslag bleef het vinkje staan. | De variantentabel wordt opnieuw gevuld. |
| 95 | `gui/views/legger_network_variants.py` | `TypeError` bij hover op een verdwenen variant. | Afgevangen. |
| 96 | `gui/views/legger_network_variants.py` | "Bewerk profiel" bleef aan na wissen of undo en opende dan een nieuw profiel. | De knop staat aan als het hydrovak een gekozen variant heeft. Wijzigt één regel in de schermreferentie `scenario_profiel_gewist`. |
| 97 | `gui/views/legger_network_widget.py`, `closeEvent` | Niet bestand tegen een fout halverwege; de sessie bleef open. | Sluiten gaat door met een melding; de sessie wordt gesloten. |
| 98 | `gui/views/legger_network_widget.py` | `click_tool_active` volgde een ander kaartgereedschap niet. | Het venster luistert naar `mapToolSet`. |
| 99 | `gui/views/legger_network_ui.py` | Dockvensters werden verborgen, niet verwijderd. | `removeDockWidget` en `deleteLater`. Niet in QGIS bekeken. |
| 100 | `gui/views/kijk_legger_popup.py` | De opgeslagen reden werd niet getoond en bij opslaan leeggemaakt. | De reden staat in de keuzelijst. |
| 101 | `gui/views/kijk_legger_popup.py` | Het hydrovak werd pas bij opslaan uit de selectie gelezen. | Het hydrovak wordt vastgelegd bij openen. |
| 102 | `gui/views/input_widget.py` (sinds oktober 2025) | "Custom talud" stond bij bewerken altijd uit; opslaan gaf het standaardtalud. | Vinkje en taludveld volgen de opgeslagen variant. Zie de indeling. |
| 103 | `gui/views/input_widget.py` | Fout bij een onthouden begroeiingsgraad die in deze database niet bestaat. | Getoetst aan de varianten van de database; melding bij een lege tabel. |
| 104 | `gui/views/input_widget.py` | Geen `closeEvent`. | Het kruisje doet hetzelfde als de knop. |
| 105 | `qgistools_plugin.py`, `gui/views/calculating_profiles.py`, de tools | Rekenvenster en leggerscherm openden zonder database; open vensters werkten na een wissel door op de oude. | Knoppen staan uit zolang er geen leggerdatabase is gekozen. Bij een wissel leest het rekenvenster het nieuwe pad en sluit het leggerscherm met een melding. |
| 106 | `gui/views/calculating_profiles.py` | Vier stappen zonder foutafhandeling. | Melding in het tekstvak, fout in het log. |
| 107 | `gui/views/polder_selection.py` | Pad en instelling werden gezet vóór de controles. | Pas na de controle op de DAMO-map, en na `create_and_check_fields`. |
| 108 | `gui/views/calculating_profiles.py` | Elke klik op "Controleer data" gaf een nieuw venster. | Eén rapportvenster. |
| 110 | `gui/tools/set_begroeiingsvariant.py` | Menukeuzes bleven bestaan; telling en melding onjuist. | Opgeruimd; alleen gelukte wijzigingen tellen; melding bij nul hydrovakken. |
| 111 | `qgistools_plugin.py` | Werkbalk bleef na uitladen bestaan; `locale/userLocale` zonder controle. | Hersteld. Het zoekpad van `external/` staat open. |
| 112 | `gui/formats.py`, `make_type` | Toets op de ingebouwde `round` in plaats van op `round_digits`. | De laag "Verbonden hydrovakken" toont decimalen. |
| 113, 114, 115, 118 | `gui/qt_models/`, `gui/qlogging.py` | `insertRows` met een lege lijst; `__repr__` zonder streefpeil; dubbele loghandlers; `Qt.TextColorRole`. | Hersteld; `Qt.ForegroundRole` werkt in Qt 5 en Qt 6. |
| 120 tot en met 124 | `tests/`, `.github/`, `.pre-commit-config.yaml` | Zie de punten. | Test met een ontbrekende kolom; de ketenvergelijking telt dubbele rijen (geen verschil op de referenties); tests doen wat hun naam zegt; de grype-test hangt niet meer af van de datum en een verlopen acceptatie opent een issue; de scan telt alleen vondsten in pakketten die de plugin uitlevert; de ruff-hooks lopen via pixi en de CI draait de overige pre-commit-controles. De workflows zijn niet op GitHub uitgeprobeerd. |
| 64 | `core/profile_match_a.py` | `len(hlijn)` en `hlijn[0]` bestaan in shapely 2 niet voor een multigeometrie; de fout werd ingeslikt en de overbreedte was altijd 0. | De delen komen uit `.geoms` (werkt in shapely 1.7 en 2.x); een fout wordt gelogd. Vergeleken op Bergermeer en Oudorp: de nieuwe code onder shapely 2.2 geeft dezelfde overbreedte als de oude onder shapely 1.7 (5.493 en 4.350 rijen groter dan 0; drie rijen verschillen door de nieuwere GEOS). De tak met drie lijnstukken (stuk 1 en 2 in plaats van 0 en 2) is ongewijzigd en komt in beide databases niet voor. Zie de indeling. |
| 79 | `core/theoretical_profiles.py`, `gui/views/input_widget.py` | Globale `getcontext().prec = 8`; `Decimal`-waarden uit een float; vergelijkingen van een `Decimal` met de float `0.05`. | Constanten uit tekst, waarden uit de database via `to_decimal`, de precisie alleen binnen de berekening (`met_rekenprecisie`). De varianten van de drie volledige databases zijn rij voor rij gelijk (Oudorp 25.719, Bergermeer 164.675, Geestmerambacht 594.305). Een float32-breedte als 10.500000095 wordt niet afgerond; afronden zou één verhang wijzigen (631,96 naar 631,97). |
| 80 | `db/legger_views.py`, `update_handmatige_varianten_oude_versie` (sinds juni 2025, PR #22) | De voorwaarde voor oude handmatige varianten gold ook voor elke nieuwe handmatige variant zonder overdiepte: het verhang daarvan werd bij elke opening opnieuw berekend. `LIKE 'm_%'` pakte elk id dat met m of M begint. | Alleen varianten met een hydraulische diepte kleiner dan de diepte worden hersteld; het id moet letterlijk met `m_` beginnen. De drie volledige databases geven dezelfde uitkomst. |
| 82 | `db/legger_database.py`, `db/sqlalchemy_add_columns.py`, `gui/views/polder_selection.py` | De controle op afwijkende kolommen vergeleek de database met zichzelf. | Vergelijking met de modellen; afwijkingen in het log en als één waarschuwing in de berichtenbalk bij "kies leggerdatabase". Typen die SQLite gelijk behandelt, `NOT NULL` en `geselecteerd.hydro_verhang` tellen niet mee; de drie volledige databases geven geen melding. |
| 94 | `gui/views/legger_network_handlers.py`, `loop_rec` | Het hydrovak direct onder een splitsing met drie of meer aftakkingen ontbrak in het gekleurde traject. | Een tak-regel wordt overgeslagen zonder een regel op te schuiven. Alleen de kaartweergave. |
| 134 | `gui/views/legger_network_handlers.py`, `_commit` | Een commit kan mislukken met `database is locked` terwijl de kaart tekent (journal mode `delete`). Eén keer gemeten in de tests (ongeveer 1 op 10, met meerdere processen tegelijk); bij een tweede poging niet op te roepen (0 van ruim 250). | Eén plek voor de commits van het leggerscherm: eerst het tekenen stoppen, bij een vergrendeling één keer herhalen, daarna de kaart verversen. Het kijkprofiel en het rekenvenster schrijven via een eigen verbinding en zijn niet gedekt. Niet in QGIS geprobeerd. |
| 135 | doortrekken "bovenstrooms (met zijtakken)" | Waarneming dat ook andere takken wijzigen. | Vervallen: nagegaan op de testset tegen het netwerk; er wordt niets gewijzigd dat niet bovenstrooms ligt. Het stopt bij de grens van het peilgebied en volgt het categoriefilter. |
| 109 | `gui/views/network_table_widgets.py` | Twee `closeEvent`-methoden die nooit werden aangeroepen. | Verwijderd; ze koppelden alleen signalen van de widget naar zichzelf los. |
| 111, 126 | `__init__.py`, `tests/test_vul_external.py` | Niet te zien met welke versies van `pyqtgraph`, `sqlalchemy` en `geoalchemy2` de plugin draait. | Bij het laden staat per pakket de versie en de herkomst (`external` of elders, met pad) in het log. Het zoekpad is bewust ongewijzigd. De test op de inhoud van `external/` wordt overgeslagen als `external/uit` bestaat (bewuste lokale opstelling). |
| 117 | `gui/qlogging.py`, `gui/map_layers.py`, `gui/legger_map_manager.py` | Vermoeden dat het aanmaken van de kaartlagen de trage opening verklaart. | Het logbestand heeft een tijdstip per regel en de duur per kaartlaag met een totaal. Gemeten op Bergermeer en Geestmerambacht: alle lagen samen onder de seconde; "vertrouw laagmetadata" scheelt niets. De 45 s is hiermee niet verklaard; lui laden is op deze cijfers niet nodig. Het tekenen van de kaart is niet gemeten. |
| 119 | `tests/` | Ontbrekende tests. | Toegevoegd: hover, undo over een ander gebied, `save_remarks`, `doe_profinprof`, het begroeiingsfilter met doortrekken, en de import met een echte `ogr2ogr` op een nagebouwde bestandsgeodatabase. Niet gedekt: een echte DAMO-export van HHNK. |
| 134 (rest) | `gui/kaart.py`, `gui/views/kijk_legger_popup.py`, `gui/views/calculating_profiles.py` | Kijkprofiel en rekenvenster schreven terwijl de kaart kon tekenen. | Gedeelde hulp: tekenen stoppen vóór het schrijven, kaart verversen erna; het kijkprofiel herhaalt één keer en meldt daarna dat de database in gebruik is. Niet in QGIS geprobeerd. |
| 137 | `layer_styles/legger/gekozen_diepte.qml` | Sinds december 2023 (commit `80838ba`) kleurde "gekozen onderhouds diepte [m]" op de hydraulische diepte, net als "gekozen legger diepte [m]". | De laag kleurt weer op `geselecteerde_diepte`. |
| 12 | `tests/test_network.py` | Oude tests op de boomopbouw niet overgenomen. | Vervallen: de boomopbouw is vastgelegd met de referenties en met `tests/test_doortrekken.py`. |
| opruimen | `layer_styles/`, `gui/qt_models/`, `gui/tools/`, logniveaus, `ruff.toml` | Ongebruikte stijlbestanden en parameters; voortgang op `warning`. | Vijf stijlbestanden en `layer_styles/generated/` weg; `ts_datasources`, `ts_datasource`, `signal`, `to_index`, `clear` en `iface` in `LayerManager` weg waar ongebruikt; voortgang op `info`, kolomcontrole op `debug`; `load_spatialite` overal uit `legger.db.spatialite`; de uitzondering `N806` voor het hulpscript weg. |
| 125 | `tests/conftest.py` | `test_undo_redo_en_wissen` faalde één keer onverklaard. | Oorzaak gevonden (punt 134). In de tests tekent de kaart niet, worden kaartlagen opgeruimd en faalt een test als de plugin een fout logt. |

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
