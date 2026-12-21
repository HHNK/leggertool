# DAMO-export naar GeoPackage

De gekozen leggerprofielen worden geëxporteerd via de view `hydroobj_sel_export_damo`. De
view staat in `db/legger_views.py` (`create_legger_view_export_damo`), het wegschrijven in
`db/export_to_demo_gpkg.py`. De export wordt gestart vanuit
`gui/views/calculating_profiles.py`.

## De view `hydroobj_sel_export_damo`

De view leest uit de view `hydroobjects_selected_legger` (zie `database.md`) en geeft per
hydrovak één rij (`SELECT DISTINCT`). Hydrovakken zonder gekozen profielvariant staan er
ook in, met lege waarden voor de gekozen maten.

| Kolom in de view | Inhoud |
|---|---|
| `CODE` | code van het hydrovak |
| `CATEGORIE` | `categorieoppwaterlichaam` |
| `grondsoort`, `soort_vak` | uit `kenmerken` |
| `streefpeil`, `zomerpeil` | afgerond op 2 decimalen |
| `waterbreedte_BGT` | `kenmerken.breedte`, 2 decimalen |
| `WS_AANVOERDEBIET` | `debiet_inlaat`, 6 decimalen |
| `WS_AFVOERDEBIET` | `debiet`, 6 decimalen |
| `WS_BODEMBREEDTE` | hydraulische bodembreedte van de gekozen variant |
| `geselecteerde_hydraulische_diepte` | hydraulische diepte van de gekozen variant |
| `geselecteerde_hydraulische_waterbreedte` | hydraulische waterbreedte van de variant |
| `geselecteerde_overbreedte` | `kenmerken.breedte` min de hydraulische waterbreedte |
| `WS_TALUD_LINKS`, `WS_TALUD_RECHTS` | beide het talud van de gekozen variant |
| `WS_MAX_BEGROEIING` | begroeiingsvariant als percentage (zie hieronder) |
| `afvoerverhang`, `inlaatverhang` | verhang bij afvoer en bij inlaat, 2 decimalen |
| `WS_BODEMHOOGTE` | streefpeil min de hydraulische diepte |
| `WS_DIEPTE_DROGE_BEDDING` | altijd leeg |
| `opmerkingen`, `waarschuwing` | uit `hydroobject` |
| `geselecteerde_bodembreedte_onderhoud` | bodembreedte van de gekozen variant |
| `geselecteerde_diepte_onderhoud` | diepte van de gekozen variant |
| `geometry` | lijn van het hydrovak |

`WS_MAX_BEGROEIING` komt uit een vaste omzetting van het id van de begroeiingsvariant van
de gekozen profielvariant: 1 wordt 25, 2 wordt 50 en 3 wordt 100. Een ander id geeft een
lege waarde.

### Klasse, geen rekenwaarde

De waarden 25, 50 en 100 zijn klassen van de begroeiingsgraad (kwart, half en vol), geen
percentages waarmee is gerekend. Ze zijn dus bewust niet gelijk aan het `begroeiingsdeel` uit
de tabel `begroeiingsvariant` (zie [profielvarianten](profielvarianten.md#begroeiingsvarianten-en-normen)).

Bij "vol" staat er 100 in de export, terwijl het verhang is berekend met een begroeid deel van
0,9:

- De opstuwing geeft een waterschijf bovenop het streefpeil waarin, met uitzondering van riet,
  geen begroeiing staat. Rekenen met 1,0 is daardoor te conservatief.
- Het begroeide deel in de berekening is een maximale begroeiingsgraad.

Omdat de export alleen naar het id kijkt, verandert de waarde niet als het `begroeiingsdeel`
van een variant in de database wordt aangepast. Een eigen begroeiingsvariant met id 4 of hoger
krijgt geen klasse en geeft een lege `WS_MAX_BEGROEIING`.

Vastgesteld met de opdrachtgever in #39 (december 2026).

## Schrijven naar GeoPackage

### `export_sqlite_view_to_geopackage` (`gui/export_dialog.py`)

- Toont een dialoog om het GeoPackage te kiezen of aan te maken. De map van de vorige export
  wordt als beginmap gebruikt en na de keuze opnieuw onthouden (`QSettings`, sleutel
  `last_used_damo_export_path`).
- Kiest de gebruiker niets, dan komt er een regel in het log en gebeurt er verder niets.
- Zet `.gpkg` achter de naam als die er niet staat, roept `write_view_to_geopackage` aan en
  toont de melding die terugkomt in de berichtenbalk.

### `write_view_to_geopackage`

1. Een bestaand bestand op het doelpad wordt verwijderd.
2. De view wordt als laag geladen met de provider `spatialite`, via
   `SELECT * FROM <view>` en geometriekolom `GEOMETRY`. Lukt dat niet, dan volgt een melding
   in het log, stopt de export en gaat de melding terug naar de aanroeper.
3. Er wordt een laag in het geheugen gemaakt met hetzelfde geometrietype en hetzelfde
   coördinatenstelsel als de geladen laag, en met een vaste lijst velden.
4. Alle objecten worden met hun geometrie naar die laag gekopieerd.
5. De laag wordt met `QgsVectorFileWriter.writeAsVectorFormatV3` weggeschreven met driver
   `GPKG`. Het resultaat of de fout komt in het log en in de berichtenbalk.

### Velden in het GeoPackage

| Veld | Type |
|---|---|
| `CODE` | tekst, lengte 50 |
| `CATEGORIE`, `soort_vak` | geheel getal |
| `grondsoort`, `opmerkingen`, `waarschuwing` | tekst |
| `WS_MAX_BEGROEIING` | geheel getal |
| `streefpeil`, `zomerpeil` | kommagetal, precisie 6 |
| `waterbreedte_BGT`, `WS_AANVOERDEBIET`, `WS_AFVOERDEBIET` | kommagetal, precisie 8 |
| `WS_BODEMBREEDTE`, `WS_BODEMHOOGTE`, `WS_DIEPTE_DROGE_BEDDING` | kommagetal, precisie 6 |
| `WS_TALUD_LINKS`, `WS_TALUD_RECHTS` | kommagetal, precisie 6 |
| `geselecteerde_hydraulische_diepte` | kommagetal, precisie 6 |
| `geselecteerde_hydraulische_waterbreedte` | kommagetal, precisie 6 |
| `geselecteerde_overbreedte` | kommagetal, precisie 6 |
| `afvoerverhang`, `inlaatverhang` | kommagetal, precisie 6 |
| `geselecteerde_bodembreedte_onderhoud` | kommagetal, precisie 6 |
| `geselecteerde_diepte_onderhoud` | kommagetal, precisie 6 |

### Geometrietype

Het geometrietype staat niet vast in de code: de laag in het geheugen neemt het type over
dat QGIS bij het laden van de view vaststelt. De brongeometrie is de lijn van het hydrovak;
de onderliggende view `hydroobjects_selected_legger` is in SpatiaLite geregistreerd als
`LineString` in SRID 28992. Voor `hydroobj_sel_export_damo` zelf is er geen registratie.

### Wat er niet in komt

- Elke kolom die later aan de view wordt toegevoegd zonder de lijst in
  `write_view_to_geopackage` aan te passen.

## Bekende aandachtspunten

- De lijst velden staat op twee plekken: in de view en in `write_view_to_geopackage`. Ze
  moeten met de hand gelijk worden gehouden.
- De export maakt de view niet aan en werkt hem niet bij; dat gebeurt bij het openen van de
  database.
- `WS_TALUD_LINKS` en `WS_TALUD_RECHTS` zijn altijd gelijk en `WS_DIEPTE_DROGE_BEDDING` is
  altijd leeg.
- De functie `my_callback` in het `__main__`-blok wordt nergens aangeroepen, en dat blok
  bevat een vast pad naar een lokale testdatabase.
- De bestandsnaam `export_to_demo_gpkg.py` zegt "demo" waar DAMO bedoeld is.
