# Leggerdatabase: tabellen, views en herkomst van kolommen

De leggerdatabase is een SQLite-bestand met SpatiaLite. De tabellen staan als
SQLAlchemy-modellen in `db/legger.py`, de views als SQL in `db/legger_views.py`.
Alle geometrie staat in RD (SRID 28992).

## Tabellen

| Tabel | Model | Een rij is |
|---|---|---|
| `hydroobject` | `HydroObject` | een hydrovak (lijn) met peilen, debieten en routinggegevens |
| `kenmerken` | `Kenmerken` | de huidige maten, taluds, grondsoort en soort vak van een hydrovak |
| `varianten` | `Varianten` | een profielvariant van een hydrovak bij een begroeiingsvariant |
| `geselecteerd` | `GeselecteerdeProfielen` | de gekozen profielvariant van een hydrovak |
| `profielfiguren` | `ProfielFiguren` | de inpassing van een profielvariant in het gemeten profiel |
| `profielen` | `Profielen` | een gemeten dwarsprofiel, gekoppeld aan een hydrovak |
| `profielpunten` | `Profielpunten` | een meetpunt van een gemeten dwarsprofiel |
| `begroeiingsvariant` | `BegroeiingsVariant` | een begroeiingsgraad met ruwheden en begroeid deel |
| `categorie` | `Categorie` | instellingen per categorie watergang (dieptebereik, talud) |
| `peilen` | `Peilen` | een peilgebied (vlak) met zomerpeil en winterpeil |
| `waterdeel` | `Waterdeel` | een watervlak |
| `duikersifonhevel` | `DuikerSifonHevel` | een duiker, sifon of hevel (lijn) |

Sleutels en koppelingen:

- `kenmerken.hydro_id`, `varianten.hydro_id`, `profielen.hydro_id` en
  `duikersifonhevel.hydro_id` verwijzen naar `hydroobject.id`.
- `geselecteerd.hydro_id` is de sleutel van `geselecteerd`: hooguit één keuze per hydrovak.
  `geselecteerd.variant_id` verwijst naar `varianten.id` (tekst).
- `profielfiguren.profid` is de sleutel en verwijst naar `varianten.id`; de kolom
  `id_hydro` verwijst naar het hydrovak.
- `profielpunten.pro_pro_id` verwijst naar `profielen.pro_id`.
- `varianten.begroeiingsvariant_id` en `hydroobject.begroeiingsvariant_id` verwijzen naar
  `begroeiingsvariant.id`.

Naast deze tabellen maakt de import de tabel `debiet_3di` aan (geen model), zie
`import.md`.

## Herkomst van de belangrijkste kolommen

Wat de import vult staat in `db/read_data_and_make_leggerdatabase.py`, functie
`vul_queries`. De bron is steeds de tabel `HydroObject` uit de export van DAMO, tenzij
anders vermeld.

| Kolom | Herkomst |
|---|---|
| `hydroobject.streefpeil` | bronkolom `winterpeil` |
| `hydroobject.zomerpeil` | bronkolom `zomerpeil` |
| `hydroobject.debiet_inlaat` | bronkolom `debiet_aanvoer`; leeg wordt 0 |
| `hydroobject.debiet_opgelegd` | bronkolom `debiet_opgelegd_m3s` |
| `hydroobject.debiet_fme` | bronkolom `debiet_afvoer_prof` |
| `hydroobject.richting_fme` | bronkolom `richting` |
| `hydroobject.debiet_3di` | `debiet_fme * richting_fme` |
| `hydroobject.debiet` | bij de import gelijk aan `debiet_3di` |
| `hydroobject.debiet_score_matched` | brontabel `Debieten_3Di_HR`, gekoppeld op geometrie |
| `hydroobject.score` | score van die koppeling |
| `hydroobject.eindpunt_geselecteerd` | waar als bronkolom `eindpunt` 1 is |
| `hydroobject.waarschuwing` | melding van de databasecontrole (`core/validate_database.py`) |
| `kenmerken.diepte`, `bodemhoogte` | bronkolommen `diepte` en `bodemhoogtenap`; daarna |
| | overschreven uit de gemeten profielen waar die er zijn (`bron_diepte` = `meting`) |
| `kenmerken.breedte` | bronkolom `breedte` |
| `kenmerken.lengte` | lengte van de geometrie |
| `kenmerken.steilste_talud` | kleinste van `ws_talud_links` en `ws_talud_rechts` |
| `kenmerken.grondsoort` | bronkolom `grondsoort`; leeg wordt `Onbekend` |
| `kenmerken.soort_vak` | bronkolom `ws_soort_vak` (3 = kunstwerkvak, 4 = pseudovak) |
| `duikersifonhevel.debiet` | bij de import 0 |

Uit `docs/bron_per_kolom.md` klopt nog met de code:

- `debiet_inlaat` komt uit de tabel `HydroObject`, kolom voor het aanvoerdebiet.
- Het debiet uit FME wordt gebruikt voor `debiet_3di`. De oude methode (koppeling met
  `Debieten_3Di_HR` op geometrie, in de richting van het hydrovak) staat in
  `debiet_score_matched`.

Niet uit de import: `debiet_aangepast` en de latere bepaling van `debiet` uit
`debiet_opgelegd`, `debiet_aangepast` en `debiet_3di` die `docs/bron_per_kolom.md` noemt.
Die staan niet in de hier beschreven bestanden.

## Views

De views worden aangemaakt in `db/legger_views.py` en bij het openen of aanmaken van een
database aangeroepen vanuit `gui/views/polder_selection.py`.

- `hydroobjects_kenmerken` (`create_legger_views`): per hydrovak de gegevens van
  `hydroobject` en `kenmerken`, de kleinste en grootste diepte en waterbreedte over de
  profielvarianten, en de gekozen profielvariant. Debieten staan er als absolute waarde in.
  Bij een negatief `debiet_aangepast` is de geometrie omgedraaid, is `direction` 3 (anders
  1) en `reversed` 1 (anders 0). De view heeft twee geometriekolommen: de lijn zelf en
  `line`, een rechte lijn van begin naar eind. De lengte is 0 voor een pseudovak.
- `hydroobjects_selected_legger` (`create_legger_views`): per hydrovak de gekozen
  profielvariant (maten, hydraulische maten, verhang) en de uitkomst van de inpassing uit
  `profielfiguren` (fit, verschuiving, overdiepte, overbreedte links en rechts).
- `hydroobj_sel_export_damo` (`create_legger_view_export_damo`): de kolommen voor de
  DAMO-export, zie `damo-export.md`.

`update_handmatige_varianten_oude_versie` in hetzelfde bestand is geen view maar een
correctie: handmatige varianten (id begint met `m_`) uit een oudere versie krijgen een
opnieuw afgeleide hydraulische bodembreedte en een opnieuw berekend verhang.

## Database openen en bijwerken

- `db/legger_database.py`, klasse `LeggerDatabase`: engine, sessie en metadata van
  SQLAlchemy. `create_db` maakt het bestand met alle tabellen; `create_and_check_fields`
  voegt via `db/sqlalchemy_add_columns.py` (`create_and_upgrade`) ontbrekende tabellen en
  kolommen toe en logt afwijkingen.
- SpatiaLite laden kan op twee manieren, die bijna gelijk zijn:
  - `db/legger_database.py`: `load_spatialite` en `load_spatialite_base`. Geeft een
    `RuntimeError` als geen van de bibliotheken laadt. Wordt ook door de engine gebruikt.
  - `db/spatialite.py`: `load_spatialite` en `set_spatial_extension`. Geeft geen fout als
    het laden mislukt; de mislukte pogingen staan alleen in het log.

## Bekende aandachtspunten

- `LeggerDatabase.get_metadata` staat twee keer in de klasse; de tweede definitie
  (standaard inclusief bestaande tabellen) geldt, de eerste is dode code.
- De twee `load_spatialite`-functies worden door elkaar geïmporteerd; alleen die in
  `db/legger_database.py` meldt een mislukte lading als fout.
- `extend_existing = True` staat in vijf modellen als los klasse-attribuut en niet in
  `__table_args__`; het heeft waarschijnlijk geen effect.
- De `UniqueConstraint` in `GeselecteerdeProfielen` staat als losse uitdrukking in de klasse
  en komt waarschijnlijk niet op de tabel.
- `create_and_upgrade` vangt elke fout bij het toevoegen van een kolom af en logt alleen
  een waarschuwing. Na een `CompileError` vergelijkt het verder met de specificatie van een
  eerdere kolom.
- `update_handmatige_varianten_oude_versie` zet `row_factory` van de verbinding blijvend op
  `sqlite3.Row` en geeft een `KeyError` bij een variant zonder bekende begroeiingsvariant.
- Het eerste deel van `docs/bron_per_kolom.md` (`debiet_3di` uit `Debieten_3Di_HR`) klopt
  niet meer met de import.
