# Ontwikkelen

## Omgeving

De ontwikkelomgeving staat in `pixi.toml`: QGIS 3.44 met Python 3.12, pytest, ruff en
pre-commit. Een losse QGIS-installatie is voor de tests niet nodig.

```bash
pixi install            # eenmalig: haalt QGIS en de tools op
pixi run postinstall    # eenmalig: zet de pre-commit-hooks
pixi run test           # de tests, ongeveer 10 seconden
```

Wat er op de machine moet staan: `.claude/vereiste-tools.md`.

Er zijn twee pixi-omgevingen met dezelfde versies:

| Omgeving | Inhoud | Gebruik |
|---|---|---|
| `default` | QGIS, de pakketten van de plugin, pytest, ruff, pre-commit | ontwikkelen en testen |
| `plugin` | alleen wat de plugin meebrengt in `external/` | `pixi run external` en de security-scan |

Python staat op 3.12, de versie die QGIS 3.44 op Windows meelevert. Voor Windows staat
`libabseil` vast op de versie waartegen QGIS 3.44.14 is gebouwd; zonder die regel laadt
`qgis.core` daar niet (`tools/dev/diagnose_qgis_import.py` zoekt zo'n fout uit).

## Structuur

| Map | Inhoud |
|---|---|
| `core/` | rekenlogica zonder Qt of QGIS: netwerk, debietverdeling, profielvarianten, verhang, standaardprofielen, datacontrole, undo-stapel |
| `db/` | SQLAlchemy-modellen, views, database openen, import en DAMO-export |
| `gui/views/` | de schermen; het hoofdvenster is verdeeld over `legger_network_widget.py` en de delen `legger_network_*.py` |
| `gui/qt_models/` | Qt-modellen achter de tabellen en bomen |
| `gui/tools/` | de knoppen van de plugin in de werkbalk van QGIS |
| `gui/` (los) | kaartlagen en stijlen, meldingen, logboek, opmaak van waarden, boomopbouw van het netwerk |
| `tests/` | tests, de testset en de referentie-uitkomsten |
| `tools/dev/` | hulpscripts: testset maken, `external/` vullen, `.grype.yaml` controleren, diagnose |
| `layer_styles/`, `media/` | stijlen van de kaartlagen, pictogrammen |

In de hoofdmap: `__init__.py` (zoekpad naar `external/`, start van de plugin),
`qgistools_plugin.py` (werkbalk), `settings.py` (kleuren), `resources.py` (gegenereerd uit
`resources.qrc`) en `metadata.txt`.

`tests/test_lagen.py` bewaakt de indeling: `core` importeert geen Qt, QGIS of `gui`, ook
niet via een andere module, en geen bestand in `gui` is groter dan 1000 regels. Eén
uitzondering staat in die test met naam genoemd.

Na het toevoegen van een pictogram aan `media/` en `resources.qrc` wordt `resources.py`
opnieuw gemaakt met `pyrcc5 -o resources.py resources.qrc`.

## Tests en testdata

```bash
pixi run test                                # alles op de kleine testset
pixi run pytest tests/test_keten.py -q       # één bestand
pixi run test-volledig                       # volledige bestanden, buiten git
```

- **Kleine testset.** Drie gekoppelde peilvakken uit Geestmerambacht (64 hydrovakken), als
  tekst in `tests/testset/invoer/`. `tests/testset_opbouw.py` bouwt daar per testrun een
  leggerdatabase van met de aanmaakcode van de plugin. Opbouw en kaart:
  `tests/testset/README.md`. De testset is gemaakt met `tools/dev/maak_testset.py`.
- **Vastgelegde rekenketen.** `tests/test_keten.py` voert de stappen uit (debieten
  herverdelen, varianten berekenen, standaardprofielen, datacontrole, automatisch invullen,
  verhang, DAMO-export) en vergelijkt na elke stap de tabellen en views met
  `tests/testset/referentie/`. Per stap staat alleen het verschil met de vorige stap.
- **Vastgelegde schermen.** `tests/test_schermen.py` en `tests/test_scenarios.py` leggen de
  vensters vast als tekst (widgets, tabellen, grafieklijnen) en als afbeelding. De tekst
  wordt vergeleken; de afbeelding is er voor het oog.
- **Volledige bestanden.** `pixi run test-volledig` draait de rekenketen op elke
  leggerdatabase (`*.sqlite`) in `tests/data_lokaal/` (buiten git), op een kopie. De test
  slaagt als de keten zonder fout doorloopt en schrijft per database de rekentijd per stap
  en een controlesom per tabel naar `tests/data_lokaal/uitkomst/<database>/<label>.json`.
  Het label is de korte sha van de commit, of de waarde van `LEGGER_VOLLEDIG_LABEL`. Twee
  runs naast elkaar: `pixi run python tools/dev/vergelijk_volledig.py <label_a> <label_b>`;
  dat toont de tijden per stap en welke tabellen een andere uitkomst hebben.

Een referentie bijwerken (`pixi run referentie-bijwerken`) gebeurt alleen bij een bewuste
wijziging van gedrag en na overleg; het verschil in `tests/testset/referentie/` gaat in
dezelfde commit als de wijziging. Meer in `.claude/skills/tests-lokaal/SKILL.md`.

## Richtlijnen

- **Opmaak en lint:** ruff, met de instellingen van de andere HHNK-repo's (`ruff.toml`,
  regellengte 119). `pixi run style` herstelt opmaak en volgorde van imports,
  `pixi run lint` controleert. Afwijkingen van HHNK staan in `ruff.toml` toegelicht.
- **Nulmeting:** de lintfouten van vóór december 2026 staan per bestand in `ruff.toml`
  (`per-file-ignores`). Nieuwe code moet schoon zijn; wordt een bestand opgeschoond, dan
  gaat zijn regel uit de lijst.
- **Docstrings:** NumPy-stijl, in het Nederlands, op elke module, klasse, functie en
  methode in `core`, `db` en `gui`.
- **Commits:** Nederlands, kleine letters, één onderwerp, ticketnummer tussen haakjes.
  Opmaak en verplaatsingen in een eigen commit; opmaak-commits staan in
  `.git-blame-ignore-revs`.
- **Pre-commit:** ruff, controles op yaml en toml, grote bestanden en commits op `main`.
- **Gedrag:** tabel-, kolom-, view- en laagnamen staan in bestaande databases en projecten
  en wijzigen niet zonder migratie. Gevonden fouten buiten de opdracht worden een ticket
  met het label `follow-up`.

De volledige werkwijze, ook voor agents, staat in `AGENTS.md`.

## CI

| Workflow | Wanneer | Wat |
|---|---|---|
| `ci.yml`, Linux | elke pull request, handmatig | `pixi run style-check`, `pixi run lint`, `pixi run test` |
| `ci.yml`, Windows | alleen handmatig (optie "ook op Windows draaien") | `pixi run test`; bij een fout de diagnose van het laden van QGIS |
| `security-scan.yml` | wekelijks, bij een PR die `pixi.toml`, `pixi.lock` of `.grype.yaml` wijzigt, handmatig | Grype op de omgeving `plugin` |

De Windows-run starten: `gh workflow run ci.yml --ref <branch> -f windows=true`. Doe dat bij
wijzigingen aan paden, `pixi.toml` of `pixi.lock` en vóór een release. Alle actions staan op
een volledige commit-sha.

## Beveiliging

- **Dependabot** (`.github/dependabot.yml`) werkt de GitHub Actions bij: wekelijks, minor en
  patch in één PR, majors genegeerd.
- **security-scan** scant de pakketten die de plugin meebrengt. De scan faalt op een vondst
  met ernst High of Critical waarvoor een fix bestaat. De wekelijkse run zet het rapport in
  één issue met een vaste titel.
- **Afhandelen:** `pixi update <pakket>`, `pixi run external`, `pixi run test`, daarna een PR.

### Een CVE accepteren

Alleen als er geen fix te installeren is of de kwetsbaarheid de plugin aantoonbaar niet
raakt. De opdrachtgever accepteert. Een regel in `.grype.yaml` heeft de CVE, het pakket, de
reden, de naam van wie accepteert, de datum en een vervaldatum van ten hoogste 90 dagen; het
voorbeeld staat bovenaan dat bestand. `python3 tools/dev/controleer_grype.py .grype.yaml`
controleert de vorm en de data; de scan faalt op een onvolledige of verlopen regel.

## Release

Het versienummer heeft één bron: `version=` in `metadata.txt`. `CHANGES.md` bevat per versie
wat er voor de gebruiker verandert; een korte samenvatting staat onder `changelog=` in
`metadata.txt`. De stappen, de rooktest op Windows en het maken van het zip-bestand staan in
`.claude/skills/release/SKILL.md`. Een tag zetten en mergen naar `main` gebeurt alleen op
uitdrukkelijke opdracht van de opdrachtgever.
