# Bevindingen tijdens de refactor

Punten die tijdens de refactor opvallen. Open punten zijn bewust niet opgelost: ze vormen de
startlijst voor de inhoudelijke review daarna en gaan aan het eind naar een GitHub-ticket.

## Open

| Nr | Waar | Wat | Vermoedelijk gevolg |
|---|---|---|---|
| 6 | hele repo | 23 van de bestaande tests falen al vóór de refactor (verouderde aanroepen, ontbrekend testbestand). | Wordt in stap 2 onderzocht; verwachte uitkomsten wijzigen alleen na overleg. |
| 7 | hele repo | 4 keer een niet-bestaande naam (ruff `F821`). | Vermoedelijk een fout zodra die regel wordt uitgevoerd. Locaties volgen bij de lint-nulmeting (stap 4). |
| 8 | `tests/test_correct_flow.py`, `test_reflow_castricum` | De lokale testdatabase `tests/data/legger_castricum.sqlite` (2021) heeft de kolom `kenmerken.soort_vak` niet; de test faalt op `no such column: kn.soort_vak`. | De test draait pas weer met een bijgewerkte database. Hoort bij punt 6. |
| 9 | `tests/test_profile_match.py` | De test laat een leeg bestand `tests/data/test_spatialite_with_matchprof.sqlite` achter als het bronbestand ontbreekt. | Vervuilt de testdata-map (staat buiten git). Hoort bij punt 6. |
| 10 | `tests/utilities.py`, `get_qgis_app` | Een `ImportError` wordt ingeslikt en de functie geeft dan vier keer `None` terug. Daardoor viel jarenlang niet op dat de tests zonder QGIS-applicatie draaiden (zie opgelost punt 2). | Een kapotte testopzet blijft onzichtbaar. |

## Opgelost op 17 december 2026

| Nr | Waar | Wat was er | Wat is er gedaan |
|---|---|---|---|
| 1 | `tests/test_correct_flow.py` | Test schreef naar het vaste Windows-pad `d:\tmp\legger\legger_castricum.sqlite`; op de Mac ontstond een bestand met die naam in de pluginmap. | De test gebruikt `tests/data/legger_castricum.sqlite`, werkt op een kopie in een tijdelijke map en wordt overgeslagen als het bestand ontbreekt. |
| 2 | `tests/utilities.py`, `tests/qgis_interface.py` | Na een testrun stond er een `symbology-style.db` in de pluginmap. Oorzaak: de nagebootste QGIS-interface gebruikte nog onderdelen van QGIS 2, waardoor er stil geen QGIS-applicatie werd gestart. | De interface is bijgewerkt naar QGIS 3 en de testapplicatie krijgt een eigen, tijdelijke profielmap. |
| 3 | `sql_models/sqlalchemy_add_columns.py:83` en `:84` | Reguliere expressie met `\d` in een gewone string. | Raw string. |
| 4 | `sql_models/legger.py` | `declarative_base()` uit de oude plek in SQLAlchemy. | Import uit `sqlalchemy.orm`. |
| 5 | `tests/test_network.py`, `tests/test_gradient.py`, `utils/legger_map_manager.py`, `utils/export_to_demo_gpkg.py` | `QgsField(..., QVariant.Double)` is verouderd in QGIS 3.44. | Vervangen door `QMetaType.Type.…`; gecontroleerd dat type, lengte en precisie van de velden gelijk blijven. |
