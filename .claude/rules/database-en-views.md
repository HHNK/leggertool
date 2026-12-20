---
paths:
  - "db/**"
  - "tests/testset_opbouw.py"
  - "tests/test_db_definition.py"
---

# Database en views

Beschrijving: `docs/berekeningen/database.md`, `import.md` en `damo-export.md`.

- Een leggerdatabase is een spatialite-bestand per polder en leeft jaren. Tabel-, kolom- en
  viewnamen staan ook in QGIS-projecten en in exports. Hernoemen of verwijderen kan alleen
  met een migratie bij het openen en na overleg.
- Bij het openen van een database lopen achter elkaar: `create_and_check_fields` (voegt
  ontbrekende kolommen toe), `create_legger_views`, `create_legger_view_export_damo` en
  `update_handmatige_varianten_oude_versie`. Een nieuwe kolom of view moet via die weg ook
  in bestaande databases komen.
- De modellen staan in `db/legger.py`; de views zijn SQL-tekst in `db/legger_views.py`. Een
  kolom toevoegen betekent meestal beide aanpassen, plus de export.
- SQL-teksten bevatten witruimte aan het eind van regels; ruff laat die staan. Haal ze niet
  weg in een commit die ook iets anders doet.
- `load_spatialite` staat in `db/spatialite.py`; `db/legger_database.py` geeft dezelfde
  functie door. Ontbreekt de extensie, dan volgt een `RuntimeError`.
- `db/export_to_demo_gpkg.py`: `write_view_to_geopackage` schrijft en geeft terug of het is
  gelukt, met de melding. De dialoog en de berichtenbalk staan in `gui/export_dialog.py`
  (`export_sqlite_view_to_geopackage`). Test het schrijven via de eerste.
- De testdatabase wordt gebouwd met de aanmaakcode van de plugin (`tests/testset_opbouw.py`);
  een wijziging in het schema is dus direct zichtbaar in `tests/testset/referentie/00_opbouw/`.
