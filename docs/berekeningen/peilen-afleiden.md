# Data controleren en peilen afleiden

Code: `core/validate_database.py`, functies `run_validation`, `validate_database`,
`fill_missing_levels` en `derive_levels`.

De datacontrole gaat na of de leggerdatabase goed klaarstaat. Ontbrekende streefpeilen en
zomerpeilen worden waar dat eenduidig kan aangevuld vanuit de aanliggende hydrovakken. De
uitkomst is een lijst bevindingen.

## Verloop

`run_validation(pad, fill=True)`:

1. Open de database en voeg de kolom `hydroobject.waarschuwing` toe als die ontbreekt.
2. Vul ontbrekende peilen aan (`fill_missing_levels`), tenzij `fill=False`.
3. Voer de controles uit en geef de bevindingen terug.
4. Sluit de verbinding.

De controle wordt aangeroepen vanuit het rekenvenster (`gui/views/calculating_profiles.py`) en
voordat het hoofdvenster opent (`gui/tools/legger_network_tool.py`).

## Peilen afleiden

Voor `streefpeil` en daarna voor `zomerpeil`, elk apart:

1. Zoek de hydrovakken waarvan het peil ontbreekt.
2. Zoek per zo'n hydrovak de aansluitende hydrovakken (`get_neighbours`): hydrovakken waarvan
   de geometrie op minder dan 0,05 m ligt (`CONNECT_TOLERANCE`). Als er een ruimtelijke index
   is, wordt die gebruikt; anders wordt zonder index gezocht.
3. Vorm groepen: hydrovakken zonder peil die op elkaar aansluiten horen bij dezelfde groep
   (`derive_levels`).
4. Verzamel per groep de peilen van de aansluitende hydrovakken die wel een peil hebben,
   afgerond op 3 decimalen.
5. Is er precies één peil gevonden, dan krijgt de hele groep dat peil.

Het peil wordt niet afgeleid als:

- de groep aan hydrovakken met verschillende peilen grenst (een peilgrens);
- de groep aan geen enkel hydrovak met een peil grenst.

De groep blijft dan leeg.

Het zomerpeil wordt op dezelfde manier en los van het streefpeil afgeleid, uit de zomerpeilen
van de aansluitende hydrovakken.

## De kolom waarschuwing

Een afgeleid peil wordt opgeslagen in `hydroobject` en gemarkeerd in `hydroobject.waarschuwing`:

| Afgeleid | Tekst |
|---|---|
| streefpeil | `streefpeil aangenomen op basis van aanliggende hydrovakken` |
| zomerpeil | `zomerpeil aangenomen op basis van aanliggende hydrovakken` |
| beide | `streefpeil en zomerpeil aangenomen op basis van aanliggende hydrovakken` |

Staat er al een andere tekst in de kolom, dan wordt de nieuwe tekst erachter gezet, gescheiden
door `; `. Staat dezelfde tekst er al in, dan wordt de kolom gevuld met alleen de nieuwe tekst.

## Controles

Elke controle is een query; levert die rijen op, dan komt er een bevinding met het aantal en de
codes van de hydrovakken. "Niet pseudo" betekent: `kenmerken.soort_vak` is niet 3 of 4.

| Zwaarte | Bevinding | Voorwaarde |
|---|---|---|
| fout | Hydrovakken zonder streefpeil, niet af te leiden | `streefpeil` leeg |
| waarschuwing | Hydrovakken met een aangenomen peil | `waarschuwing` bevat "aangenomen" |
| waarschuwing | Hydrovakken zonder zomerpeil | `zomerpeil` leeg en `streefpeil` gevuld |
| waarschuwing | Hydrovakken zonder debiet | niet pseudo en `debiet` leeg |
| waarschuwing | Hydrovakken zonder kenmerken | geen rij in `kenmerken` |
| info | Hydrovakken zonder waterbreedte | niet pseudo, wel kenmerken, `breedte` leeg |
| info | Hydrovakken zonder profielvarianten | niet pseudo en geen rij in `varianten` |

Bij elke bevinding hoort een toelichting voor de gebruiker, bijvoorbeeld dat bij een ontbrekend
zomerpeil voor de inlaat met hetzelfde peil wordt gerekend als voor de afvoer.

Een controle die een databasefout geeft (bijvoorbeeld omdat een tabel ontbreekt) wordt
overgeslagen; dat wordt gelogd.

## Uitvoer

- `validate_database` geeft een lijst van bevindingen, elk met `level`, `title`, `count`,
  `codes` en `hint`. Een lege lijst betekent dat er niets is gevonden.
- `summarize` maakt één regel van de fouten en waarschuwingen (bevindingen ter informatie tellen
  daarin niet mee).
- `format_report` maakt een rapport in HTML, met per bevinding hooguit 25 codes en daarna
  "en nog N". Het rapport wordt getoond in `gui/views/validation_dialog.py`.

## Bekende aandachtspunten

- De afgeleide peilen worden in de database opgeslagen. Een tweede controle ziet ze als gewone
  peilen; alleen de tekst in `waarschuwing` laat zien dat ze zijn aangenomen.
- De controle "aangenomen peil" zoekt op het woord "aangenomen" in `waarschuwing`, dus ook in
  tekst die daar op een andere manier is gekomen.
- Bij het afleiden tellen alle hydrovakken mee, ook pseudovakken en kunstwerkvakken.
- Peilen van buren worden op 3 decimalen afgerond voordat ze worden vergeleken; het afgeronde
  peil wordt ook opgeslagen.
