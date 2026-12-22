---
paths:
  - "core/theoretical_profiles.py"
  - "core/automatic_fill_legger.py"
  - "core/selected_profile.py"
  - "core/validate_database.py"
  - "core/snap_points.py"
  - "core/standaard_profielen.csv"
---

# Profielvarianten, standaardprofielen en controles

Beschrijving: `docs/berekeningen/profielvarianten.md`, `automatisch-invullen.md`,
`peilen-afleiden.md` en `verhang.md`.

- De varianten worden berekend met `Decimal` (8 cijfers, gezet binnen de berekening met
  `met_rekenprecisie`; maak een `Decimal` uit tekst of via `to_decimal`, nooit uit een float) en daarna als
  kommagetal opgeslagen. Kleine wijzigingen in afronding of volgorde van bewerkingen
  veranderen honderden regels in `tests/testset/referentie/02_varianten_berekenen/`.
- De naam van een variant (`<hydro_id>_<diepte>-<nr>`, standaardprofielen `<code>_stand_<type>`,
  handmatig `m_<hydro_id>_<diepte>_<breedte>`) staat in bestaande leggerdatabases en wordt
  gebruikt om een gekozen profiel terug te vinden. Verander de opbouw niet zonder migratie.
- `core/standaard_profielen.csv` staat naast `core/automatic_fill_legger.py` en wordt met een
  pad relatief aan dat bestand gelezen; verplaats ze samen.
- `core/snap_points.py` kiest per groep punten het punt met de kleinste vaste sleutel (kleinste
  hydrovak-id, beginpunt vóór eindpunt), zodat de uitkomst herhaalbaar is
  (`tests/test_snap_points.py`).
- De datacontrole (`core/validate_database.py`) vult ontbrekende peilen aan uit aanliggende
  hydrovakken en schrijft dan de kolom `waarschuwing`. Dat is een wijziging in de database,
  geen alleen-lezen controle.
