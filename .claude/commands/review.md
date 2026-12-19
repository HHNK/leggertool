---
description: Loop de wijzigingen op deze branch na vóór de PR
---

## Gewijzigde bestanden

!`git diff --name-only main...HEAD`

## Diff

!`git diff main...HEAD`

Beoordeel de wijzigingen op:

1. Fouten in de logica en gedrag dat ongemerkt verandert (let op de vastgelegde uitkomsten in
   `tests/testset/referentie/`: is een verschil daar bedoeld en toegelicht?).
2. De lagen uit `AGENTS.md`: geen Qt of QGIS in `core`, geen te grote bestanden in `gui`.
3. Ontbrekende tests en docstrings.
4. Namen van tabellen, kolommen, views en kaartlagen die zonder migratie zijn gewijzigd.
5. Leesbaarheid en dubbel werk.

Geef per bestand concrete punten met `pad/bestand.py:regel`. Meld de bevindingen aan de
opdrachtgever; plaats ze niet zelf op GitHub tenzij daarom is gevraagd.
