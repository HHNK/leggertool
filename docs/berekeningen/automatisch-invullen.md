# Standaardprofielen toevoegen en automatisch invullen

Code: `core/automatic_fill_legger.py` (klasse `AutomaticFillLegger`, functie
`automatic_fill_legger`), `core/standaard_profielen.csv` en `core/selected_profile.py`.

Standaardprofielen zijn vaste profielen per grondsoort en debietklasse. Ze worden per hydrovak
als profielvariant toegevoegd. Daarna kan per hydrovak automatisch een standaardprofiel worden
gekozen dat bij het debiet past en binnen de gemeten watergang valt.

## Wat er in de csv staat

Eén regel per standaardprofiel.

| Kolom | Inhoud |
|---|---|
| `grondsoort` | `overig` of `Veen` |
| `debiet` | bovengrens van de debietklasse [m3/s] |
| `variant`, `prioriteit` | volgnummers; worden bij de keuze niet gebruikt |
| `begroeiingsgraad` | `kwart`, `half` of `vol` |
| `ltalud`, `ldiepte`, `lbbreedte`, `lwbreedte` | talud, diepte, bodem- en waterbreedte legger |
| `htalud`, `hdiepte`, `hbbreedte`, `hwbreedte` | dezelfde maten van het hydraulische profiel |
| `profiel_code` | code van het profiel, bijvoorbeeld `R1k` |

De debietklassen lopen van 0,001666667 tot 0,166666667 m3/s. Per klasse staan er profielen voor
de drie begroeiingsgraden; bij `Veen` staan er soms twee per begroeiingsgraad (`variant` 1 en 2).

De begroeiingsgraad wordt op naam gekoppeld aan de tabel `begroeiingsvariant`
(`begroeiingsvariant_mapping`). Staat daar de naam `basis` in, dan geldt `kwart` = `basis`,
`half` = `half vol` en `vol` = `volledig begroeid`.

## Twee stappen

`automatic_fill_legger(pad, add_only, fill_where_possible)`:

| Aanroep | Wat er gebeurt |
|---|---|
| `add_only=True` | alleen standaardprofielen toevoegen als variant (`add_default_profiles`) |
| `fill_where_possible=True` | toevoegen en per hydrovak kiezen (`fill_default_profiles`) |
| geen van beide | `run`: eerst toevoegen, daarna invullen |

`add_only` gaat voor als beide zijn opgegeven. In het rekenvenster zijn het twee losse knoppen
(`gui/views/calculating_profiles.py`).

Beide stappen werken op hydrovakken met een rij in `kenmerken` waarvan `soort_vak` leeg is
(`get_hydrovakken`).

## Standaardprofielen toevoegen

Per hydrovak (`add_default_variants`):

1. Neem de standaardprofielen van de grondsoort van het hydrovak. Komt de grondsoort niet
   letterlijk in de csv voor, dan die van `overig`.
2. Heeft het hydrovak een voorkeurstalud, houd dan alleen de profielen over waarvan `ltalud`
   daaraan gelijk is.
3. Bereken voor elk profiel, van alle debietklassen, het verhang met
   `calc_pitlo_griffioen` (zie [profielvarianten.md](profielvarianten.md)). Invoer: de absolute
   waarde van het debiet van het hydrovak, `hbbreedte`, `hdiepte`, `htalud` en de ruwheden van
   de begroeiingsgraad.
4. Is er een inlaatdebiet, bereken dan ook het verhang bij inlaat, met als diepte `hdiepte` plus
   het verschil tussen zomerpeil en streefpeil.
5. `afvoer_leidend` is 0 als het verhang bij inlaat groter is dan dat bij afvoer, anders 1.
6. Schrijf de profielen naar de tabel `varianten`, met id `<hydrovakcode>_stand_<profiel_code>`
   en de profielcode in `standaard_profiel_code`. Bestaat het id al, dan worden maten en
   verhangen bijgewerkt. Hoort een van de ids al bij een ander hydrovak (een dubbele of lege
   code), dan wordt het hydrovak overgeslagen: er komt een waarschuwing in het log, het hydrovak
   krijgt geen standaardprofielen en geen keuze, en de profielen van het andere hydrovak blijven
   ongewijzigd. De datacontrole meldt deze hydrovakken ("Hydrovakken met een dubbele of lege
   code").

## Automatisch invullen

Per hydrovak (`fill_default_profiles`):

1. Voeg de standaardprofielen toe zoals hierboven.
2. Bepaal het debiet voor de keuze: het grootste van het debiet bij afvoer en het debiet bij
   inlaat, beide als absolute waarde.
3. Kies de debietklasse: de kleinste klasse waarvan het debiet groter dan of gelijk aan dat
   debiet is. Is het debiet groter dan de grootste klasse, dan wordt er niets gekozen.
4. Neem uit die klasse de profielen waarvan `lwbreedte` en `ldiepte` kleiner dan of gelijk aan
   de gemeten breedte en diepte van het hydrovak zijn. Breedte en diepte moeten allebei bekend
   zijn.
5. Is er zo niets gevonden, de breedte bekend, het inlaatdebiet ingevuld en zijn debiet en
   inlaatdebiet allebei hoogstens 0,042 m3/s (ongeveer 25 ha): toets dan alleen op de breedte.
6. Kies van de overgebleven profielen het eerste waarvan het verhang bij inlaat aan de norm
   voldoet, of waarvoor geen verhang bij inlaat is berekend. De norm is 2,0 cm/km voor veen en
   3,0 cm/km voor de rest (`get_gradient_norm`). De volgorde is die van de csv, omgekeerd. In
   het meegeleverde bestand komt daardoor binnen een klasse `vol` voor `half` en `half` voor
   `kwart`.
7. Is er geen profiel over, dan blijft het hydrovak ongemoeid.

## Wat er in geselecteerd komt

`save_to_database` schrijft per gekozen hydrovak een rij in de tabel `geselecteerd`: `hydro_id`,
`variant_id` (het id van de standaardvariant) en `selected_on` (tijdstip van nu). Een bestaande
keuze voor het hydrovak wordt overschreven.

De keuzes die de gebruiker in het hoofdvenster maakt lopen niet via deze module maar via
`core/selected_profile.py`, functie `set_selected_variant`: die maakt de rij in `geselecteerd`
aan, wijzigt die, of verwijdert die als er geen variant is opgegeven. De functie geeft de vorige
keuze terug en commit niet zelf.

## Bekende aandachtspunten

- Een hydrovak zonder debiet telt als een hydrovak met debiet 0: de standaardprofielen worden
  toegevoegd met een verhang van 0 en bij het invullen geldt de kleinste debietklasse. De
  datacontrole meldt deze hydrovakken.
- Bij het invullen geeft een hydrovak zonder grondsoort een fout in `get_gradient_norm`. Daar
  wordt niet op gecontroleerd.
- De grondsoort wordt hoofdlettergevoelig met de csv vergeleken. In de csv staat `Veen`; een
  grondsoort `veen` krijgt dus de profielen van `overig`. `get_gradient_norm` vergelijkt wel
  ongeacht hoofdletters, dus de norm is dan wel die van veen.
- Bij de keuze wordt alleen het verhang bij inlaat aan de norm getoetst, niet dat bij afvoer.
- De kolom `prioriteit` wordt niet gebruikt; de volgorde volgt uit de regelvolgorde van de csv.
- In stap 5 worden de debieten met teken vergeleken, in stap 2 als absolute waarde.
- Bij het verhang voor inlaat geldt geen ondergrens voor de diepte, anders dan bij het berekenen
  van de profielvarianten (daar 0,05 m).
- `save_to_database` slaat een keuze alleen over als de csv-kolom `variant` ontbreekt, niet als
  `variant_id` ontbreekt.
- Bij een bestaande variant worden `hydraulische_talud`, `hydro_id` en `standaard_profiel_code`
  niet bijgewerkt.
- De controle op een lege uitkomst van `get_profile_options_for_hydrovak` heeft geen effect. Blijft er door het voorkeurstalud geen
  profiel over, dan wordt er niets toegevoegd en niets gekozen.
