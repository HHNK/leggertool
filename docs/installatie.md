# Installatie

De leggertool is een plugin voor QGIS 3.44 (ondergrens in `metadata.txt`: QGIS 3.40). De
gebruikers bij HHNK werken op Windows; de plugin draait ook op macOS en Linux.

## De plugin plaatsen

1. Pak het zip-bestand van de versie uit. Het bevat één map met de naam `legger`.
2. Zet die map in de pluginmap van het QGIS-profiel:
   - Windows: `%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\legger`
   - macOS: `~/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins/legger`
   - Linux: `~/.local/share/QGIS/QGIS3/profiles/default/python/plugins/legger`
3. De map moet `legger` heten: de plugin importeert zichzelf onder die naam.
4. Start QGIS en zet de plugin aan via *Plugins, Beheer en installeer plugins*. `metadata.txt`
   markeert de plugin als experimenteel; vink onder *Instellingen* "Ook experimentele plugins
   tonen" aan als hij niet in de lijst staat.

Het versienummer staat in de titel van het venster voor het kiezen van de leggerdatabase.

## Pakketten in `external/`

De plugin gebruikt vier pakketten die QGIS niet (altijd) meelevert:

| Pakket | Waarvoor |
|---|---|
| `sqlalchemy` (2.0) | modellen en queries op de leggerdatabase |
| `geoalchemy2` | geometriekolommen in SQLAlchemy |
| `typing-extensions` | nodig voor SQLAlchemy 2; ontbreekt in sommige QGIS-versies |
| `pyqtgraph` | dwarsdoorsnede en lengteprofiel |

Bij het laden probeert `__init__.py` `pyqtgraph`, `sqlalchemy` en `geoalchemy2` te importeren.
Lukt dat niet, dan wordt de map `external/` in de plugin aan het zoekpad toegevoegd. Het
zip-bestand van een release bevat een gevulde `external/`.

Bij een checkout uit git is `external/` leeg (de map staat niet in git). Vullen gaat met de
versies uit `pixi.lock`:

```bash
pixi run external                                   # met de Python van de pixi-omgeving
pixi run external --python <pad naar QGIS-python>   # met de Python van een QGIS-installatie
```

Gebruik de tweede vorm voor een map die in een echte QGIS moet draaien: een pakket met
gecompileerde onderdelen moet bij de Python-versie van die QGIS passen. Op Windows staat de
Python van QGIS in `C:\Program Files\QGIS <versie>\apps\Python312\python.exe`.

Daarnaast gebruikt de plugin `numpy` en `shapely` (grafieken) en, alleen voor de stap
"profiel in profiel", `matplotlib`. Die levert QGIS op Windows en macOS zelf mee.

## Spatialite

De leggerdatabase is een spatialite-bestand (`.sqlite`). De plugin laadt de spatialite-
uitbreiding van SQLite die bij QGIS hoort (`mod_spatialite`); een aparte installatie is niet
nodig. Meldt de plugin dat spatialite niet te laden is, dan draait hij buiten QGIS of in een
QGIS zonder die uitbreiding.

## Een leggerdatabase

- **Bestaande database openen:** knop voor het kiezen van de leggerdatabase, daarna het
  bestand kiezen. Bij het openen voegt de plugin ontbrekende kolommen toe en maakt hij de
  views opnieuw aan; een database van een oudere versie wordt zo bijgewerkt.
- **Nieuwe database maken:** uit de brondata (uitvoer van FME als geodatabase of
  GeoPackage). Zie [berekeningen/import.md](berekeningen/import.md).
- Maak een kopie van de database voordat je een nieuwe versie van de plugin gebruikt: het
  bijwerken van kolommen en views is niet terug te draaien.

## Problemen

| Melding | Oorzaak en oplossing |
|---|---|
| `ModuleNotFoundError: No module named 'sqlalchemy'` (of `geoalchemy2`, `pyqtgraph`, `typing_extensions`) | `external/` is leeg of onvolledig; vul hem met `pixi run external --python ...` of gebruik het zip-bestand van de release |
| De plugin staat niet in de lijst | de map heet niet `legger`, of experimentele plugins staan uit |
| `TypeError: unable to convert a QVariant back to a Python object` in het logboek | bekende melding van pyqtgraph in combinatie met QGIS; de grafiek werkt gewoon |
