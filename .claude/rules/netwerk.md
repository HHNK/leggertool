---
paths:
  - "core/network.py"
  - "core/redirect_flows_to_main_branches.py"
  - "core/calc_gradient.py"
  - "core/link_duikers_to_hydrovakken.py"
  - "gui/network_tree.py"
  - "tests/test_correct_flow.py"
  - "tests/test_gradient_graph.py"
  - "tests/netwerk_opbouw.py"
---

# Netwerk en debietverdeling

Beschrijving: `docs/berekeningen/netwerk.md` en `docs/berekeningen/debieten-herverdelen.md`.

- `core/network.py` is de rekenkern (`Line`, `Node`, `Graph`, `Network`) en importeert geen
  Qt of QGIS. De opbouw van de boom voor de schermen staat in `gui/network_tree.py`
  (`TreeNetwork`, een subklasse van `Network`). Nieuwe rekenlogica hoort in `core`.
- De uitkomst van `force_direction` en `re_distribute_flow` hangt af van de volgorde van de
  lijnen (startknopen krijgen lijnnummer `-1`, dat verderop als index wordt gebruikt). Dat
  is bekend gedrag en vastgelegd in `tests/test_gradient_graph.py`
  (`TestHerverdelingHuidigGedrag`). Niet "even" herstellen: het verandert de debieten van
  bestaande leggers.
- `min_flow` (1e-07) is het debiet dat een lijn zonder aanvoer krijgt; vergelijk debieten
  daarom niet met nul.
- Tests op het netwerk bouwen een netwerk in het geheugen met `tests/netwerk_opbouw.py`. De
  oude tests op een vorige netwerkklasse (`tests/test_network.py`, `tests/test_gradient.py`)
  zijn op 19 december 2026 verwijderd; ze staan in de git-geschiedenis.
- `redirect_flows` geeft een waarschuwing terug als de herverdeling niet helemaal lukt; het
  scherm toont hem. Een rekenstap in `core` toont zelf geen melding (`tests/test_lagen.py`
  kent geen uitzonderingen meer).
