---
name: tests-lokaal
description: Gebruik bij het draaien van de tests van de leggertool, bij het kiezen van één test, als een test afwijkt van de referentie-uitkomst, of als de tests op volledige bestanden nodig zijn.
---

# Tests lokaal draaien

De tests draaien in de pixi-omgeving met QGIS 3.44; een losse QGIS-installatie is niet
nodig. Vensters worden zonder scherm getekend (`QT_QPA_PLATFORM=offscreen`).

## Commando's

```bash
pixi run test                                   # alles op de kleine testset, ongeveer 10 s
pixi run pytest tests/test_keten.py -q          # één bestand
pixi run pytest tests/test_scenarios.py -k undo # tests met "undo" in de naam
pixi run pytest -x -q                           # stop bij de eerste fout
pixi run test-volledig                          # volledige bestanden, zie onder
```

## Wat er is

| Bestand | Dekt |
|---|---|
| `tests/test_keten.py` | de rekenketen op de testset, stap voor stap vergeleken met `tests/testset/referentie/` |
| `tests/test_schermen.py` | de vensters als tekst, vergeleken met `tests/testset/referentie/schermen/*.txt` |
| `tests/test_scenarios.py` | handelingen in het hoofdvenster: undo, redo, wissen, aangepast profiel, afgeleid peil |
| `tests/test_lagen.py` | de lagen: geen Qt of QGIS in `core`, geen bestand in `gui` boven 1000 regels |
| `tests/test_correct_flow.py`, `tests/test_gradient_graph.py` | debietverdeling en verhang op kleine, met de hand gemaakte netwerken |
| `tests/test_snap_points.py` | punten snappen; de test op herhaalbaarheid staat uit (bekende fout) |
| overige `tests/test_*.py` | losse onderdelen (undo-stapel, gekozen profiel, datacontrole, versie, hulpscripts) |

De testset is drie gekoppelde peilvakken uit Geestmerambacht (64 hydrovakken), als tekst in
`tests/testset/invoer/`. `tests/testset_opbouw.py` bouwt daar per testrun een database van
met de aanmaakcode van de plugin en voert de keten uit. Uitleg: `tests/testset/README.md`.

## Een test wijkt af van de referentie

1. Lees het verschil in de foutmelding: regels met `-` zijn de referentie, met `+` de uitkomst.
2. Zoek de oorzaak. Is het gedrag onbedoeld veranderd, herstel dan de code.
3. Is de wijziging bedoeld, leg het verschil dan voor aan de opdrachtgever. Pas na akkoord:

   ```bash
   pixi run referentie-bijwerken   # schrijft tests/testset/referentie/ opnieuw
   git diff --stat tests/testset   # beoordeel wat er is veranderd
   ```

   Zet de bijgewerkte referentie in dezelfde commit als de wijziging die hem veroorzaakt.
4. Na het toevoegen van een nieuwe stap of een nieuw scherm faalt de eerste run van
   `referentie-bijwerken` op "elke stap heeft referenties"; de tweede run slaagt.

Een afbeelding (`schermen/*.png`) wordt alleen vernieuwd als de tekst van dat scherm
verandert. Voor een vergelijking op het oog:
`LEGGER_SCHERMAFBEELDINGEN=<map> pixi run pytest tests/test_schermen.py tests/test_scenarios.py`.

## Volledige bestanden

`pixi run test-volledig` draait de tests met de markering `volledig`
(`@volledig_bestand(...)` uit `tests/volledig.py`). Die hebben volledige leggerdatabases
nodig in `tests/data_lokaal/` (buiten git); ontbreekt een bestand, dan wordt de test
overgeslagen. Op dit moment zijn er geen tests met die markering.

## Valkuilen

- De tests wissen de instellingen `leggertool/new_profile` en `leggertool/filepaths` alleen
  in hun eigen instellingenmap, niet die van een echte QGIS.
- Meldingen `RecoverGeometryColumn() error` en `ResourceWarning` in de uitvoer zijn bekend
  en geen fout van de test.
- Op Windows draaien dezelfde tests via de workflow `ci` met de optie "ook op Windows draaien".
