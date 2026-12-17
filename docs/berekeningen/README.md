# Berekeningen en verwerkingen

Per onderdeel de opzet en de uitgangspunten, beschreven zoals de code nu werkt. De volgorde
is die van het rekenvenster ("Bereken de profielvarianten van de polder") en daarna het
hoofdvenster.

| Onderdeel | Beschrijving | Code |
|---|---|---|
| Database: tabellen, views en herkomst van kolommen | [database.md](database.md) | `db/legger.py`, `db/legger_views.py` |
| Leggerdatabase aanmaken uit de brondata | [import.md](import.md) | `db/read_data_and_make_leggerdatabase.py` |
| Netwerk opbouwen | [netwerk.md](netwerk.md) | `core/network.py`, `gui/network_tree.py` |
| Debieten herverdelen naar de hoofdwatergangen | [debieten-herverdelen.md](debieten-herverdelen.md) | `core/redirect_flows_to_main_branches.py`, `core/network.py` |
| Profielvarianten berekenen | [profielvarianten.md](profielvarianten.md) | `core/theoretical_profiles.py` |
| Standaardprofielen toevoegen en automatisch invullen | [automatisch-invullen.md](automatisch-invullen.md) | `core/automatic_fill_legger.py` |
| Data controleren en peilen afleiden | [peilen-afleiden.md](peilen-afleiden.md) | `core/validate_database.py` |
| Verhang berekenen | [verhang.md](verhang.md) | `core/calc_gradient.py`, `core/network.py` |
| Punten snappen en duikers koppelen | [punten-en-duikers.md](punten-en-duikers.md) | `core/snap_points.py`, `core/link_duikers_to_hydrovakken.py` |
| DAMO-export | [damo-export.md](damo-export.md) | `db/export_to_demo_gpkg.py` |

De uitkomst van elke stap op de kleine testset ligt vast in `tests/testset/referentie/`; zie
[ontwikkelen.md](../ontwikkelen.md).

De modellen en kaartlagen van het hoofdvenster staan in [models.md](../models.md).
