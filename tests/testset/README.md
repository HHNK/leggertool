# Kleine testset: drie gekoppelde peilvakken

De testset is een uitsnede van de leggerdatabase van Geestmerambacht (`legger_gga_20250716.sqlite`):
drie aaneengesloten peilvakken met samen 64 hydrovakken.

![Kaart van de testset](kaart.png)

| Peilvak | Hydrovakken | Bijzonderheden |
|---|---|---|
| peil −1,20 | 41 | 3 primaire hydrovakken, 9 kunstwerkvakken, 1 met de hand aangemaakt profiel (`OAF-QJ-45561`) |
| peil −1,45 | 13 | het middelste peilvak, 1 kunstwerkvak |
| peil −1,90 | 10 | 1 kunstwerkvak |

Verder zitten erin: 10 hydrovakken met inlaatdebiet 0, 1 hydrovak zonder waterbreedte, 37 watervlakken en
17 duikers. Er zitten geen pseudovakken en geen hydrovakken zonder streefpeil in; die situaties worden in
de tests gemaakt door de testdatabase aan te passen.

## Opbouw

- `invoer/` – per tabel de rijen als tekst (één rij per regel, geometrie als WKT). Samengesteld met
  `tools/dev/maak_testset.py`.
- `referentie/` – per stap van de rekenketen wat er in de tabellen en views is veranderd: eerst de
  kolomnamen, dan de vervallen rijen (`-`) en de nieuwe of gewijzigde rijen (`+`).

- `referentie/schermen/` – per venster de inhoud als tekst (teksten, keuzelijsten, rijen van tabellen en
  bomen, lijnen in grafieken) en een schermafbeelding. De tekst wordt automatisch vergeleken
  (`tests/test_schermen.py`, `tests/test_scenarios.py`); de afbeelding is voor visuele controle en wordt
  alleen vernieuwd als de tekst verandert. Een referentie die niet meer wordt gebruikt verwijder je zelf.

De tests bouwen de database zelf op (`tests/testset_opbouw.py`), met de aanmaakcode van de plugin. Er
staat geen spatialite-bestand in git.

## Referenties bijwerken

`tests/test_keten.py` vergelijkt de uitkomst van de keten met de referenties. Een verschil betekent dat
het gedrag is veranderd. Is dat de bedoeling:

    pixi run referentie-bijwerken

en beoordeel daarna het verschil in git. Kommagetallen worden vergeleken op 10 significante cijfers; de
datum van vandaag en tijdstippen van de run zijn vervangen door `<vandaag>` en `<nu>`.

## Wat de keten niet dekt

- Het inlezen van de DAMO-export (ogr2ogr); de testset begint bij de gevulde tabellen.
- "Punten snappen" zit niet in de keten omdat de uitkomst niet herhaalbaar is; er zijn aparte tests in
  `tests/test_snap_points.py`, waarvan de test op herhaalbaarheid nog uit staat.
- De profielvergelijking met gemeten profielen (de database van Geestmerambacht heeft geen gemeten
  profielen).
