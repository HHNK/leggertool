# Spec: refactor zonder gedragswijziging

Datum: 17 december 2026. Status: akkoord op hoofdlijnen (17 december 2026).

## Doel

De leggertool krijgt dezelfde opmaak, tooling en werkwijze als de andere HHNK-repo's, een
testset die het huidige gedrag vastlegt, een duidelijker indeling van de code en bijgewerkte
documentatie. Het gedrag van de tool verandert niet. Daarna volgt een aparte, inhoudelijke
reviewronde; door eerst alles gelijk te houden is dan zichtbaar wat er inhoudelijk wijzigt.

## Uitgangspunten

- **Gedrag blijft gelijk.** Bugs en verdachte punten worden genoteerd, niet opgelost.
- **Uitzonderingen** op "gedrag blijft gelijk" zijn alleen de punten onder "Bewuste
  wijzigingen"; die komen als laatste, na het vastleggen van de interface.
- **Basis:** één branch `refactor` bovenop `verbeteringen-nov-26` (PR #37) en één PR, met een
  eigen commit (of enkele commits) per stap.
- **Lokaal testen eerst.** Pushen gebeurt op momenten dat een CI-run iets toevoegt, niet per
  commit.
- **Geen `src/`-indeling en geen samenvoeging met de hydro-stack.** De map blijft `legger` en
  de checkout blijft de plugin-map. Regels en tooling zijn wel gelijk aan HHNK, zodat een
  latere overstap mogelijk blijft.

## Buiten scope

- Inhoudelijke verbeteringen en bugfixes (volgende ronde).
- Het voorstel "één repo met vier libraries en drie apps".
- Ticket #27 (hydroobject niet selecteerbaar) en de keuze in #36.
- De zwaardere HHNK-hooks: mypy, bandit, detect-secrets, deadcode.

## Stappen

### 1. Tooling

- `pixi.toml` met QGIS 3.44, pytest, ruff en pre-commit, voor `osx-arm64`, `win-64` en
  `linux-64`. Python staat op 3.12, de versie die QGIS 3.44 op Windows meelevert (op de Mac
  is dat 3.13); dat is de ondergrens, ook voor `target-version` in `ruff.toml`. Taken: `test`, `test-volledig`, `style`, `style-check`, `lint`.
- Een aparte pixi-omgeving `plugin` met alleen de pakketten die in `external/` horen
  (SQLAlchemy, GeoAlchemy2, typing_extensions), met vaste versies in `pixi.lock`, en een taak
  die `external/` daaruit vult. Daarmee is `external/` reproduceerbaar en te scannen.
- `ruff.toml` gelijk aan `hhnk-hydro-qgis`: regellengte 119, `C4, D, E, F, I, N, W`,
  NumPy-docstrings, `D1` uit, `N802` en `N815` uit. `UP` blijft uit tot na de refactor.
  Uitgesloten: `external/`, `resources.py`, gegenereerde `views/ui/*`.
- `.pre-commit-config.yaml`: ruff (check en format), witruimte, regeleinden, yaml,
  merge-conflicten, grote bestanden, geen commit op `main`.

### 2. Gedrag vastzetten

- **Bestaande tests repareren:** alleen de opzet (verouderde aanroepen, ontbrekend
  testbestand). Verwachte uitkomsten wijzigen alleen na overleg.
- **Kleine testset in de repo:** drie gekoppelde peilvakken uit Geestmerambacht. De database
  wordt in de test opgebouwd uit tekstbestanden met de rijen, via de aanmaakcode van de
  plugin; er komt geen spatialite-bestand in git.
- **Referentie-uitkomsten** voor de hele keten op die testset: netwerk opbouwen, debieten
  herverdelen, varianten berekenen, automatisch invullen, peilen afleiden, views en
  DAMO-export. De referenties staan als tekst in de repo.
- **Volledige bestanden:** map `tests/data_lokaal/` (buiten git). Tests daarop draaien met
  `pixi run test-volledig` en worden overgeslagen als de bestanden ontbreken. De
  referenties daarvan staan ook in die map.
- **Interface:** per scherm de inhoud als tekst (boom, tabellen, knoppen, standaardwaarden)
  en een schermafbeelding op vaste grootte. De tekst vergelijkt automatisch; de afbeeldingen
  zijn voor visuele controle.
- **Scenario's** als herhaalbare tests: undo/redo/wissen, hydrovak zonder streefpeil,
  aangepast profiel opslaan met waarschuwing, stippellijn leggerdiepte, datacontrole.

### 3. Formatteren

- Eén commit met alleen `ruff format`, één met alleen import-sortering.
- Controle: de syntaxboom van elk bestand is voor en na de format-commit identiek.
- De format-commit staat in `.git-blame-ignore-revs`.

### 4. Lint-nulmeting

- Bestaande lintfouten worden per bestand als uitzondering vastgelegd in `ruff.toml`; nieuwe
  code moet schoon zijn.
- Fouten die op een bug wijzen (niet-bestaande namen, kale `except`, ongebruikte variabelen)
  gaan op de bevindingenlijst.

### 5. CI

- Workflow `ci.yml`: `pixi run style-check`, `pixi run lint` en `pixi run test` op Linux, bij
  PR's en handmatig. Actions staan op een volledige commit-sha.
- Dezelfde tests op een Windows-runner, alleen handmatig te starten; die dekt het criterium
  dat pixi en de tests op Windows werken.
- Pas toevoegen als de kleine testset lokaal snel en stabiel draait.

### 6. Structuur (alleen verplaatsen)

- Drie lagen binnen het pakket: `core` (rekenlogica zonder Qt of QGIS), `db` (modellen,
  views, import en export) en `gui` (schermen, Qt-modellen, tools).
- `views/legger_network_widget.py` wordt opgesplitst: logica naar `core`, het scherm in
  kleinere delen.
- Schermen krijgen één vaste opbouw: widgets opbouwen, signalen koppelen, handlers.
- Elke verplaatsing is een eigen commit; namen die in databases of QGIS-projecten staan
  blijven ongewijzigd.

Uitgevoerd op 18 december 2026:

| Laag | Inhoud |
|---|---|
| `core/` | profielberekening, netwerk en debietverdeling, verhang, standaardprofielen, datacontrole, punten snappen, undo-stapel, versie |
| `db/` | modellen, views, database openen, import (`read_data_and_make_leggerdatabase`) en DAMO-export |
| `gui/` | `views/` (schermen), `qt_models/`, `tools/` (knoppen in QGIS), kaartlagen, meldingen en logboek |

- `core/network.py` bevat de rekenkern; de opbouw van de boom met Qt-objecten staat als
  `TreeNetwork` in `gui/network_tree.py`.
- Het hoofdvenster is verdeeld over `gui/views/legger_network_widget.py` en vijf delen
  (`_ui`, `_handlers`, `_undo`, `_tree`, `_variants`, `_controls`). Na het toevoegen van de
  docstrings (stap 7) zijn de handlers en de kolommen van de leggerboom
  (`gui/qt_models/legger_tree_fields.py`) afgesplitst om onder de 1000 regels te blijven.
- `tests/test_lagen.py` bewaakt dat `core` geen Qt, QGIS of `gui` importeert (ook niet via
  een andere module) en dat geen bestand in `gui` groter is dan 1000 regels.
- Afwijkingen: één uitzondering in `core` (bevinding 30) en de volgorde binnen
  `LeggerWidget.__init__` is niet aangepast (bevinding 33).

### 7. Docstrings en documentatie

- NumPy-docstrings op alle functies en methoden in `core`, `db` en `gui`.
- `docs/`: bestaande bestanden blijven waar hun opzet goed is en worden bijgewerkt;
  anders gaan ze op in de nieuwe indeling:
  - installatie (plugin, `external/`, spatialite);
  - ontwikkelen (pixi, tests, testdata, structuur, richtlijnen, CI, release);
  - berekeningen en verwerkingen: opzet en uitgangspunten per onderdeel (netwerk opbouwen,
    debieten herverdelen, varianten, automatisch invullen, peilen afleiden, export).
- De berekeningen worden beschreven zoals de code nu werkt.

Uitgevoerd op 18 december 2026:

- Docstrings in `core`, `db` en `gui`; `ruff` controleert nu ook op ontbrekende docstrings
  (regel `D1`, behalve in tests). Met een syntaxboom-vergelijking is nagegaan dat buiten de
  docstrings niets is gewijzigd.
- `docs/installatie.md`, `docs/ontwikkelen.md`, `docs/berekeningen/` (tien onderdelen) en een
  bijgewerkt `docs/models.md`. De ontwerpdocumenten uit de beginperiode staan in
  `docs/archief/`.
- Wat bij het lezen van de code opviel staat in `docs/plannen/bevindingen-docstrings.md`.

### 8. Werkwijze: AGENTS.md, skills en beveiliging

- `AGENTS.md` met overzicht, structuur, werkwijze en commando's; `CLAUDE.md` verwijst ernaar.
- `.claude/rules/` per laag (netwerk, varianten, database en views, interface).
- `.claude/skills/`: `tests-lokaal`, `pre-pr-check`, `tickets`, `beveiliging`, `release`.
  De skills staan in de repo zelf en hangen niet af van een externe plugin.
- De skill `tickets` blijft beknopt: opbouw van een ticket, koppeling met PR's en het label
  `follow-up` voor wat onderweg wordt gevonden. Geen projectbord en geen statussen.
- `.claude/commands/`: `fix-issue` en `review`. `.claude/vereiste-tools.md`.
- **Beveiliging, zoals in waterworks:**
  - Dependabot voor GitHub Actions (wekelijks, minor en patch gegroepeerd, majors genegeerd).
  - Pixi en pypi dekt Dependabot niet. Daarvoor een workflow `security-scan.yml` die de
    pixi-omgeving `plugin` scant met Grype (`anchore/scan-action`): wekelijks, bij PR's die
    `pixi.toml`, `pixi.lock` of `.grype.yaml` wijzigen, en handmatig. De scan faalt op High
    of zwaarder met een beschikbare fix; de geplande run zet het rapport in één issue.
  - `.grype.yaml` met geaccepteerde CVE's (per regel de reden, de datum en een vervaldatum
    van ten hoogste 90 dagen). Accepteren doet de opdrachtgever. Een eenvoudige controle in
    de workflow laat de scan falen op een regel zonder die velden of met een verlopen datum;
    het uitgebreide script van waterworks wordt niet overgenomen.
  - Afhandelen: `pixi update <pakket>`, `external/` opnieuw vullen, tests draaien.
  - `.claude/dependabot-valkuilen.md` met wat hier anders loopt.

Uitgevoerd op 18 december 2026. Afwijkingen: de uitleg over de scan en het accepteren van
een CVE staat in `docs/ontwikkelen.md` (geen apart `docs/dependabot.md`); het controlescript
is `tools/dev/controleer_grype.py` met tests in `tests/test_controleer_grype.py`. Voor het
zip-bestand van een release bestaat nog geen script; de skill `release` beschrijft de
handmatige stappen.

### 9. Bewuste wijzigingen (na het vastleggen)

Het versienummer (2.2.0, zichtbaar in het venster voor het kiezen van de leggerdatabase), de
nieuwe opzet van `CHANGES.md` en `qgisMinimumVersion` 3.40 zijn op 17 december 2026 al in
PR #37 gedaan. Wat hier overblijft is het bijhouden van de changelog per PR.

- **Versienummer:** één bron (`metadata.txt`), zichtbaar in de interface en in het logboek
  bij het laden van de plugin.
- **Changelog:** `CHANGES.md` wordt per PR bijgehouden, met een kop per versie; bij een
  release gaat de tekst van die versie mee in `metadata.txt`.
- De referentie-uitkomsten van de interface worden voor deze twee punten bewust bijgewerkt.

Uitgevoerd op 21 december 2026: wat deze PR voor de gebruiker verandert staat in `CHANGES.md`
onder versie 2.3.0; 2.2.0 is gelijk aan die van PR #37. `metadata.txt` staat op 2.3.0. De
schermreferentie toont het versienummer als `<versie>` en hoefde niet te wijzigen.

## Rooktest op Windows

De gebruikers bij HHNK werken op Windows. Na stap 6 en na stap 9 wordt de plugin daarom met
de hand geladen in QGIS 3.44 op Windows (de VM in Parallels: Windows op ARM, QGIS 3.44.16 met
Python 3.12) en wordt de hoofdroute doorlopen: database kiezen, leggertool openen, profiel
kiezen, undo, aangepast profiel, datacontrole, export. Daarbij komt een set schermafbeeldingen
van Windows. De VM draait x64 via emulatie en is dus geen vervanging van de Windows-runner.

## Vervolg na deze slag

- **Testen met QGIS 4.4:** tegen het eind van de refactor komt hiervoor een ticket, aangemaakt
  met de nieuwe skill `tickets`. De uitvoering valt buiten deze spec.

## Bevindingenlijst

Eén GitHub-ticket met een regel per punt: bestand en regel, wat er opvalt, vermoedelijk
gevolg. Dit is de startlijst voor de inhoudelijke review.

## Acceptatiecriteria

Algemeen
1. De referentie-uitkomsten van de kleine testset zijn na elke stap ongewijzigd ten opzichte
   van stap 2, met uitzondering van de punten uit stap 9.
2. Hetzelfde geldt voor de volledige bestanden (`pixi run test-volledig`), gedraaid aan het
   eind van stap 3, 6 en 9.
   Uitgevoerd op 18 december 2026: de drie oude tests op volledige bestanden controleerden
   geen uitkomst en zijn vervangen door `tests/test_volledig.py`, dat de rekenketen draait op
   elke database in `tests/data_lokaal/` en per stap de rekentijd en een controlesom per
   tabel vastlegt. Op Bergermeer, Oudorp en Geestmerambacht geeft de code van vóór stap 6
   (`84aa557`) na elke stap dezelfde controlesommen als de code na stap 8; alleen de export
   verschilt, door de bewust toegevoegde kolom `waarschuwing`. De rekentijden zijn gelijk
   (Geestmerambacht 37,5 s tegen 37,7 s voor de zeven stappen).
3. De tekstuele vastlegging van de interface is ongewijzigd; de schermafbeeldingen zijn na
   stap 6 naast de uitgangssituatie gelegd en akkoord bevonden.
4. Er is in deze slag geen bug opgelost; elk gevonden punt staat op de bevindingenlijst.

Per stap
5. Stap 1: op een schone machine geeft `pixi install` gevolgd door `pixi run test` een
   werkende testrun op macOS, zonder losse QGIS-installatie; voor Windows toont de
   handmatige run op de Windows-runner dat aan (vanaf stap 5).
6. Stap 2: `pixi run test` slaagt volledig en duurt lokaal minder dan een minuut; de keten
   en de genoemde scenario's zijn gedekt; geen verwachte uitkomst is zonder overleg gewijzigd.
7. Stap 3: `pixi run style-check` is schoon en de syntaxboom-controle toont geen verschil.
8. Stap 4: `pixi run lint` is schoon; elke uitzondering staat per bestand en per regel in
   `ruff.toml`.
9. Stap 5: `ci.yml` is groen op de PR en draait niet bij elke push op een branch zonder PR.
10. Stap 6: modules in `core` importeren geen Qt of QGIS (afgedwongen met een test); geen
    bestand in `gui` is groter dan 1000 regels.
11. Stap 7: elke publieke functie en methode heeft een NumPy-docstring; `docs/` bevat
    installatie, ontwikkelen en een beschrijving per berekening, en verwijst niet meer naar
    verouderde werkwijzen.
12. Stap 8: de skills zijn te gebruiken zonder externe plugin; `security-scan.yml` heeft een
    geslaagde handmatige run gehad; Dependabot staat aan voor GitHub Actions.
13. De rooktest op Windows is na stap 6 en na stap 9 doorlopen zonder Python-fouten.
14. Stap 9: het versienummer in de interface is gelijk aan `metadata.txt`; `CHANGES.md`
    bevat de wijzigingen sinds versie 2.1.

## Open punten

Geen.
