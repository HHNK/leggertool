# Leggertool

QGIS-plugin van HHNK voor het toekennen van leggerprofielen aan watergangen (hydrovakken),
op basis van debieten uit 3Di en het verhang dat daarbij hoort. De plugin heet in QGIS
`legger` en importeert zichzelf ook zo (`from legger.core...`).

- Doelversie: QGIS 3.44 (Python 3.12, Qt 5). De gebruikers werken op Windows.
- Gegevens staan in een spatialite-database per polder (de "leggerdatabase").
- Uitleg voor mensen staat in `docs/`: [installatie](docs/installatie.md),
  [ontwikkelen](docs/ontwikkelen.md) en de [berekeningen](docs/berekeningen/README.md).

## Structuur

| Map | Inhoud | Mag importeren |
|---|---|---|
| `core/` | Rekenlogica: netwerk en debietverdeling, profielvarianten, verhang, standaardprofielen, datacontrole | `db`, geen Qt, geen QGIS, geen `gui` |
| `db/` | SQLAlchemy-modellen, views, database openen, import en DAMO-export | `core`, geen `gui` |
| `gui/` | `views/` (schermen), `qt_models/` (modellen achter tabellen en bomen), `tools/` (knoppen in QGIS), kaartlagen, meldingen | alles |
| `tests/` | Tests, de kleine testset (`tests/testset/`) en de referentie-uitkomsten | |
| `tools/dev/` | Hulpscripts voor ontwikkelaars (testset maken, `external/` vullen, diagnose) | |
| `external/` | Pakketten die de plugin zelf meebrengt; buiten git, gevuld met `pixi run external` | |
| `layer_styles/`, `media/` | Stijlen van de kaartlagen en pictogrammen | |

In de hoofdmap staan `__init__.py` (laadt `external/` en start de plugin),
`qgistools_plugin.py` (werkbalk en knoppen), `settings.py` (kleuren) en `metadata.txt`
(naam, versie en changelog voor QGIS).

`tests/test_lagen.py` bewaakt de lagen: `core` importeert geen Qt, QGIS of `gui`, ook niet
via een andere module, `db` importeert geen `gui`, en geen bestand in `gui` is groter dan
1000 regels. Per laag staan
de aandachtspunten in `.claude/rules/`.

## Commando's

Alles draait in de pixi-omgeving (`pixi install` eenmalig; een losse QGIS is niet nodig).

| Commando | Wat |
|---|---|
| `pixi run test` | alle tests op de kleine testset, ongeveer 10 seconden |
| `pixi run test-volledig` | tests op volledige bestanden in `tests/data_lokaal/` (buiten git) |
| `pixi run style` | opmaak en volgorde van imports herstellen |
| `pixi run style-check` | hetzelfde, alleen controleren |
| `pixi run lint` | lintcontrole (ruff) |
| `pixi run pre-commit-run` | alle pre-commit-controles op alle bestanden |
| `pixi run referentie-bijwerken` | referentie-uitkomsten opnieuw schrijven (alleen na overleg, zie hieronder) |
| `pixi run external` | `external/` vullen met de versies uit `pixi.lock` |

## Werkwijze

- **Branch en PR.** Werk op een eigen branch, nooit op `main`. Eén onderwerp per PR; de
  PR-tekst heeft kopjes en opsommingen en noemt het ticket (`Closes #nr`).
- **Commits.** Nederlands, kleine letters, één onderwerp per commit, met het ticketnummer
  tussen haakjes als er een ticket is. Verplaatsen en opmaak gaan in een eigen commit, los
  van inhoudelijke wijzigingen.
- **Eerst lokaal groen.** Vóór een push: `pixi run test`, `pixi run lint` en
  `pixi run style-check` (skill `pre-pr-check`). Push niet bij elke commit; elke push op een
  PR start de CI.
- **Uitkomsten zijn vastgelegd.** De rekenketen en de schermen zijn vastgelegd als
  referentie in `tests/testset/referentie/`. Wijkt een test af, zoek dan eerst de oorzaak.
  Pas een verwachte uitkomst of een referentie niet aan zonder overleg met de opdrachtgever;
  een bewuste wijziging van gedrag krijgt een eigen commit waarin het verschil in de
  referentie te beoordelen is.
- **Gevonden fouten.** Een fout die buiten de opdracht valt, los je niet stilzwijgend op:
  maak een ticket met het label `follow-up` (skill `tickets`).
- **Docstrings.** NumPy-stijl, in het Nederlands, op elke functie, methode en klasse. Beschrijf
  wat de code doet, niet wat de naam belooft.
- **Namen in databases en projecten.** Tabel-, kolom-, view- en laagnamen staan in bestaande
  leggerdatabases en QGIS-projecten. Hernoem ze niet zonder migratie en overleg.
- **Afhankelijkheden.** Wat de plugin zelf meebrengt staat in `pixi.toml` onder
  `feature.plugin`; na een wijziging `pixi run external` en de tests. De wekelijkse scan en
  het accepteren van een CVE staan in de skill `beveiliging`.
- **Release.** Versienummer en changelog volgens de skill `release`. Een tag zetten en
  mergen naar `main` gebeurt alleen op uitdrukkelijke opdracht.

## Skills en commando's voor agents

| Naam | Wanneer |
|---|---|
| skill `tests-lokaal` | tests draaien, één test kiezen, een afwijkende referentie beoordelen |
| skill `pre-pr-check` | vóór een push of PR; welke CI-check bij welk lokaal commando hoort |
| skill `tickets` | een ticket schrijven of aan een PR koppelen |
| skill `beveiliging` | een melding van de security-scan of een Dependabot-PR afhandelen |
| skill `release` | een versie uitbrengen |
| `/fix-issue <nr>`, `/review` | een ticket oppakken; de branch nalopen vóór de PR |

De skills staan in `.claude/skills/` in deze repo en hebben geen externe plugin nodig. Wat
er op de machine moet staan, staat in `.claude/vereiste-tools.md`.
