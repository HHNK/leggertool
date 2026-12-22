---
paths:
  - "gui/**"
  - "qgistools_plugin.py"
  - "tests/test_schermen.py"
  - "tests/test_scenarios.py"
  - "tests/schermtekst.py"
  - "tests/schermen.py"
---

# Interface

- Elk scherm heeft dezelfde opbouw: `__init__`, dan `setup_ui` (widgets en indeling), waar
  het scherm die heeft de teksten in `retranslateUi` (hoofdvenster: `retranslate_ui`), dan de
  handlers. Het hoofdvenster `LeggerWidget` is verdeeld over
  `gui/views/legger_network_widget.py` en vijf mixins van dezelfde klasse, die hun toestand
  delen via `self`: `_ui`, `_handlers`, `_undo`, `_tree` en `_variants`.
  `gui/views/legger_network_controls.py` is geen mixin: daar staan constanten en hulpwidgets.
- Geen bestand in `gui` boven 1000 regels (`tests/test_lagen.py`). Rekenlogica hoort in `core`.
- `LeggerWidget.__init__` heeft een vaste volgorde: toestand, modellen en sessie, widgets,
  kaartlagen en netwerk, inhoud van gebiedenboom en zoekveld, signalen koppelen
  (`_connect_signals`) en als laatste de beginstand (het eerste gebied kiezen). Koppel
  signalen niet eerder; draai na een wijziging de scenario's in `tests/test_scenarios.py`.
- De schermen zijn vastgelegd als tekst in `tests/testset/referentie/schermen/`. Een nieuwe
  knop, kolom of tekst wijzigt die referentie; dat is een bewuste wijziging en gaat via
  overleg (skill `tests-lokaal`).
- QGIS geeft lege waarden door als `NULL` (`QVariant`). Gebruik `gui/formats.py`
  (`make_type`, `transform_none`) in plaats van een eigen vergelijking met `None`.
- Bij het verwijderen van een lijn uit een pyqtgraph-grafiek verschijnt in het logboek
  `TypeError: unable to convert a QVariant back to a Python object`. Dat komt door de
  combinatie van pyqtgraph en QGIS, niet door de plugin; de grafiek wordt goed bijgewerkt.
- Namen en volgorde van kaartlagen en stijlen (`layer_styles/legger/*.qml`) staan in
  projecten van gebruikers; zie `gui/legger_map_manager.py` en `gui/map_layers.py`.
- Het venster "Aangepast profiel" onthoudt talud en begroeiingsgraad in `QSettings`
  (`leggertool/new_profile`); de tests wissen die instelling vooraf.
- Met de hand proberen op de Mac: de plugin staat in de pluginmap van QGIS; na een wijziging
  de plugin herladen. De gebruikers werken op Windows: zie de rooktest in de skill `release`.
