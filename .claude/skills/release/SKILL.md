---
name: release
description: Gebruik bij het uitbrengen van een nieuwe versie van de leggertool, het ophogen van het versienummer, het bijwerken van de changelog of het maken van het zip-bestand voor de gebruikers.
---

# Een versie uitbrengen

Het versienummer heeft één bron: `version=` in `metadata.txt`. `core/version.py` leest het
daar en toont het in de titel van het venster voor het kiezen van de leggerdatabase.

## Stappen

1. **Changelog.** Zet in `CHANGES.md` bovenaan de nieuwe versie met datum, en daaronder per
   kopje (Nieuw, Gewijzigd, Opgelost) wat er voor de gebruiker verandert, met ticketnummers.
   Schrijf voor de gebruiker, niet voor de ontwikkelaar.
2. **Versienummer.** Hoog `version=` in `metadata.txt` op en zet onder `changelog=` een korte
   samenvatting van deze versie (de volledige lijst blijft in `CHANGES.md`).
3. **Controleren.** `pixi run test`, `pixi run lint`, `pixi run style-check`, en de
   Windows-run van `ci` (`gh workflow run ci.yml --ref <branch> -f windows=true`).
4. **Rooktest op Windows.** Laad de plugin met de hand in QGIS 3.44 op Windows: database
   kiezen, rekenvenster openen, hoofdvenster openen, een profiel kiezen, undo, export. Geen
   Python-fouten in het logboek.
5. **PR en merge.** De PR gaat naar `main`. Mergen en een tag zetten gebeuren alleen op
   uitdrukkelijke opdracht van de opdrachtgever.
6. **Tag.** Na de merge, op opdracht: `git tag -a v<versie> -m "versie <versie>"` op `main`
   en `git push origin v<versie>`.
7. **Zip voor de gebruikers.** Zie hieronder.

## Het zip-bestand

De gebruikers krijgen een map `legger` voor
`%APPDATA%\QGIS\QGIS3\profiles\default\python\plugins\`. Daarin zit de code en een gevulde
map `external/` (die staat niet in git).

1. Maak op Windows een schone checkout van de tag in een map met de naam `legger`.
2. Vul `external/` met de Python van de QGIS-versie van de gebruikers:

   ```bash
   pixi run external --python "C:\Program Files\QGIS 3.44.16\apps\Python312\python.exe"
   ```

3. Laat weg wat de gebruiker niet nodig heeft:
   - mappen: `.git`, `.github`, `.pixi`, `.claude`, `tests`, `tools`, `docs`;
   - omgeving en controles: `pixi.toml`, `pixi.lock`, `ruff.toml`, `pytest.ini`,
     `conftest.py`, `.pre-commit-config.yaml`, `.grype.yaml`, `pb_tool.cfg`;
   - git: `.gitignore`, `.gitattributes`, `.git-blame-ignore-revs`;
   - voor ontwikkelaars: `AGENTS.md`, `CLAUDE.md`, `core/standaard_profielen.xlsx`.

   `docs/Handleiding.docx` valt met `docs` weg; lever die zo nodig los mee.
4. Zip de map `legger` en test het zip in een schone QGIS-profielmap.

Er is nog geen script of workflow die het zip maakt; dit zijn handmatige stappen.

## Niet vergeten

- Het veld `qgisMinimumVersion` in `metadata.txt` als de ondersteunde QGIS-versie wijzigt.
- Wijzigt een tabel, kolom of view, dan moet een bestaande leggerdatabase bij het openen
  worden bijgewerkt (`db/legger_database.py`, `create_and_check_fields`, en de views).
  Noem dat in de changelog.
