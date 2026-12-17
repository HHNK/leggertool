# Import: leggerdatabase aanmaken uit brondata

Een nieuwe leggerdatabase wordt gemaakt uit een export van DAMO in een bestandsgeodatabase
(`.gdb`). De code staat in `db/read_data_and_make_leggerdatabase.py`, klasse
`CreateLeggerSpatialite`. Het scherm voor de polderselectie
(`gui/views/polder_selection.py`) roept `full_import_ogr2ogr` aan en maakt daarna de views
aan (zie `database.md`).

## Brontabellen

De import leest deze tabellen uit de geodatabase:

- `HydroObject`, `Waterdeel`, `Peilen`, `DuikerSifonHevel`
- `GW_PRO`, `GW_PRW`, `GW_PBP`, `IWS_GEO_BESCHR_PROFIELPUNTEN` (gemeten profielen)
- `Debieten_3Di_HR`

## Stappen van `full_import_ogr2ogr`

1. **`create_spatialite`**: verwijdert een bestaand bestand en maakt een lege database met
   alle tabellen van de modellen (`LeggerDatabase.create_db`).
2. **`dump_gdb_to_spatialite`**: kopieert elke brontabel met `ogr2ogr` naar een tabel
   `imp_<naam>` in de database, in EPSG:28992 en met geometriekolom `geometry`.
3. **`vul_queries`**: vult de leggertabellen met SQL uit de `imp`-tabellen (zie hieronder).
4. **`delete_imported_tables`**: verwijdert de `imp`-tabellen met hun ruimtelijke index en
   hun regel in `geometry_columns`, en voert `VACUUM` uit.
5. **`add_default_settings`**: voegt de standaardrijen toe aan `begroeiingsvariant` en
   `categorie`.

## Wat `vul_queries` doet

In deze volgorde:

1. **Profielpunten**: uit `GW_PBP`, `IWS_GEO_BESCHR_PROFIELPUNTEN` en `GW_PRW`; de geometrie
   wordt teruggebracht naar XY.
2. **Profielen**: uit `GW_PRO`. Het hydrovak wordt gevonden door te kijken welk hydrovak de
   geometrie van het profiel snijdt.
3. **Kenmerken**: uit `HydroObject`: diepte, bodemhoogte, breedte, lengte van de geometrie,
   taludvoorkeur, steilste talud (kleinste van links en rechts), grondsoort (leeg wordt
   `Onbekend`) en soort vak.
4. **Hydrovakken**: uit `HydroObject`: code, categorie, streefpeil (bronkolom `winterpeil`),
   zomerpeil, `debiet_inlaat` (bronkolom `debiet_aanvoer`, leeg wordt 0), `debiet_opgelegd`,
   `debiet_fme` (bronkolom `debiet_afvoer_prof`), `richting_fme` en `eindpunt_geselecteerd`.
   Daarna wordt de ruimtelijke index op `hydroobject` aangemaakt.
5. **Waterdelen, peilen en duikers**: rechtstreeks uit hun brontabel. Het debiet van een
   duiker wordt op 0 gezet.
6. **Tabel `debiet_3di`**: nieuwe tabel uit `Debieten_3Di_HR` met het debiet `q_abs`, positief
   bij een positieve `richting` en anders negatief. De tabel krijgt een geometriekolom en
   een ruimtelijke index.
7. **Koppeling van 3Di-debieten aan hydrovakken** (zie hieronder).
8. **`debiet_3di` en `debiet` van het hydrovak** (zie hieronder).
9. **Diepte uit gemeten profielen**: voor hydrovakken met profielpunten met omschrijving `Z1`
   wordt `kenmerken.bodemhoogte` de laagste gemeten hoogte, `kenmerken.diepte` het streefpeil
   min die hoogte en `kenmerken.bron_diepte` de tekst `meting`.
10. **Opschonen profielpunten**: per combinatie van `prw_id` en `pro_pro_id` worden de punten
    geteld; van elk profiel waarbij zo'n telling onder de vier ligt, worden de punten
    verwijderd.

## Hoe `debiet_3di` en `debiet` worden gevuld

De kolommen op `hydroobject` worden zo gevuld:

- `debiet_3di = debiet_fme * richting_fme`. Het debiet komt dus uit de bronkolommen
  `debiet_afvoer_prof` en `richting` van `HydroObject`, niet uit de tabel `debiet_3di`.
- `debiet = debiet_3di`. Bij de import zijn beide kolommen dus gelijk.

De koppeling met de tabel `debiet_3di` (stap 7) vult alleen `debiet_score_matched` en
`score`:

- Op elk hydrovak worden 24 punten gezet, op 1/25 tot en met 24/25 van de lengte.
- Rond elk punt wordt een zoekvak gemaakt van hooguit 1 meter, of een elfde van de lengte
  van het hydrovak als dat kleiner is.
- Elke 3Di-lijn die zo'n zoekvak snijdt telt als treffer, met als score 1 min de afstand
  tussen punt en lijn.
- Per combinatie van hydrovak en 3Di-lijn worden de scores opgeteld. Alleen combinaties met
  minstens twee treffers tellen mee; per hydrovak blijft één 3Di-lijn over.
- `debiet_score_matched` is het debiet van die lijn. Loopt de lijn tegen de richting van het
  hydrovak in, dan wordt het teken omgedraaid.
- `score` is de opgetelde score gedeeld door 45, maal 100, afgerond op twee decimalen.

## Standaardinstellingen

`add_default_settings` voegt toe:

| Begroeiingsvariant | id | Standaard | Manning | Begroeiing | Begroeid deel |
|---|---|---|---|---|---|
| kwart | 1 | nee | 34 | 30 | 0,25 |
| half | 2 | nee | 34 | 30 | 0,5 |
| vol | 3 | ja | 34 | 65 | 0,9 |

| Categorie | Naam | Kleinste diepte | Grootste diepte | Standaard talud |
|---|---|---|---|---|
| 1 | primair | 0,2 | 3 | 1,5 |
| 2 | secundair | 0,15 | 2,5 | 1,5 |
| 3 | tertaire | 0,15 | 1 | 1,5 |
| 4 | overig | 0,15 | 1 | 1,5 |

## Los draaien

De functie `main` in hetzelfde bestand maakt een testdatabase uit `tests/data/DAMO.gdb` en
koppelt daarna de duikers aan de hydrovakken met
`core/link_duikers_to_hydrovakken.py` (`link_duikers_to_hydrovakken`).

## Bekende aandachtspunten

- Het pad naar `ogr2ogr.exe` wordt afgeleid van de map van de Python-interpreter en gaat uit
  van Windows.
- Een foutcode van `ogr2ogr` wordt gelogd en in de lijst `process_errors` gezet, maar die
  lijst wordt niet teruggegeven: de import gaat door met een ontbrekende tabel.
- `ogr2ogr` wordt gestart met `subprocess.call` en `PIPE` voor de uitvoer, zonder dat die
  uitvoer wordt gelezen.
- De kolomnaam `debiet_3di` op `hydroobject` bevat het debiet uit FME; het debiet uit 3Di
  staat alleen in `debiet_score_matched`.
- De hulpfuncties `nonfloat`, `nonint` en `nonwkt` worden nergens in de repo gebruikt.
- De import zelf meldt niet of hij gelukt is; alleen het log laat fouten zien.
