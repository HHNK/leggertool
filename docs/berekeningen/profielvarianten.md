# Profielvarianten berekenen

Code: `core/theoretical_profiles.py`, functie `create_variants` en de klasse `HydroObject`.

Per hydrovak wordt voor een reeks dieptes en voor elke begroeiingsvariant één profielvariant
gemaakt: het smalste profiel waarvan het verhang aan de norm voldoet. Lukt dat niet binnen de
breedte van de watergang, dan wordt het breedste profiel vastgelegd met een opmerking.

Eenheden: breedte en diepte in m, debiet in m3/s, verhang in cm/km.

## Invoer per hydrovak

Alleen hydrovakken waarvan `kenmerken.soort_vak` leeg is (of die geen rij in `kenmerken` hebben).

| Gegeven | Herkomst | Als het ontbreekt |
|---|---|---|
| Gemeten diepte | `kenmerken.diepte` | geen extra bovengrens voor de diepte |
| Gemeten waterbreedte | `kenmerken.breedte` | 999 m (geen grens in de praktijk) |
| Verschil zomerpeil en streefpeil | `hydroobject.zomerpeil - streefpeil` | 0 |
| Categorie | `hydroobject.categorieoppwaterlichaam` | standaardgrenzen voor de diepte |
| Voorkeurstalud | `kenmerken.taludvoorkeur` | talud uit de tabel hieronder |
| Grondsoort | `kenmerken.grondsoort` (kleine letters) | regels van "overig" |
| Debiet afvoer | `hydroobject.debiet` | hydrovak wordt overgeslagen (ook bij 0) |
| Debiet inlaat | `hydroobject.debiet_inlaat` | geen toets op inlaat |

## Profiel: leggerdiepte en hydraulische diepte

Een profiel is een trapezium: `waterbreedte = bodembreedte + 2 * talud * diepte`. De
leggerdiepte is de hydraulische diepte plus de overdiepte. Het hydraulische profiel heeft
dezelfde waterbreedte en hetzelfde talud, maar is de overdiepte minder diep en heeft daardoor
een bredere bodem. Het verhang wordt op het hydraulische profiel berekend.

Talud en overdiepte hangen af van grondsoort en waterbreedte (`HydroObject.slopes` en
`HydroObject.over_depth`). Een ingevuld voorkeurstalud gaat boven de tabel.

| Grondsoort | Waterbreedte | Talud | | Waterbreedte | Overdiepte |
|---|---|---|---|---|---|
| veen | t/m 4 m | 1:2 | | t/m 2 m | 0,25 m |
| veen | t/m 10 m | 1:3 | | boven 2 m | 0,35 m |
| veen | boven 10 m | 1:4 | | | |
| overig | t/m 6 m | 1:1,5 | | t/m 6 m | 0,15 m |
| overig | boven 6 m | 1:2 | | boven 6 m | 0,20 m |

## Verhang volgens Pitlo en Griffioen

Functie `calc_pitlo_griffioen`. Een deel van de natte doorsnede is begroeid. Door het open deel
stroomt het water volgens Manning, door het begroeide deel evenredig met het verhang. Met
`b` de hydraulische bodembreedte, `d` de hydraulische diepte en `Q` de absolute waarde van het
debiet:

    W  = b + 2 * d * talud                      waterbreedte
    A  = 0.5 * (W - b) * d + b * d              natte doorsnede
    A1 = (1 - begroeiingsdeel) * A              open deel
    A2 = begroeiingsdeel * A                    begroeid deel
    P  = W + 2 * (1 - begroeiingsdeel) * d      omtrek
    R  = A1 / P
    C  = friction_manning * A1 * R^(2/3)
    B  = A2 * friction_begroeiing

    Q = C * sqrt(i) + B * i
    i = (2*B*Q + C^2 - C * sqrt(4*B*Q + C^2)) / (2 * B^2)
    verhang [cm/km] = 100000 * i

Bijzondere uitkomsten: 0 zonder debiet, 99999999 als `B` nul is, 99999 bij een `TypeError`.

## Begroeiingsvarianten en normen

De ruwheden komen uit de tabel `begroeiingsvariant` (`friction_manning`, `friction_begroeiing`,
`begroeiingsdeel`). Bij het aanmaken van de database
(`db/read_data_and_make_leggerdatabase.py`, `add_default_settings`) worden deze rijen gezet:

| Naam | friction_manning | friction_begroeiing | begroeiingsdeel |
|---|---|---|---|
| kwart | 34 | 30 | 0,25 |
| half | 34 | 30 | 0,5 |
| vol | 34 | 65 | 0,9 |

Bij "vol" is het begroeide deel 0,9 en niet 1,0. Door de opstuwing ligt er een waterschijf
bovenop het streefpeil waarin, met uitzondering van riet, geen begroeiing staat; rekenen met
1,0 is daardoor te conservatief. Het begroeide deel is bovendien een maximale
begroeiingsgraad. In de DAMO-export staat "vol" als klasse 100 (zie
[DAMO-export](damo-export.md#klasse-geen-rekenwaarde)).

Norm voor het verhang (`HydroObject.gradient_norm_table`): 2,0 cm/km voor veen, 3,0 cm/km voor
alle andere grondsoorten, ook voor inlaat.

## Grenzen

- Minimale bodembreedte: 0,2 m (`DEFAULT_MINIMAL_BOTTOM_WIDTH`).
- Maximale waterbreedte: de gemeten waterbreedte. Is de bodem daarbij smaller dan 0,2 m, dan
  wordt de bodem 0,2 m en volgt de waterbreedte daaruit (breder dan de watergang).
- Kleinste hydraulische diepte: `categorie.variant_diepte_min`, anders 0,3 m.
- Grootste hydraulische diepte: `categorie.variant_diepte_max`. Zijn er in de categorie gemeten
  dieptes (tussen 0 en 10 m), dan het kleinste van die instelling, 1,2 keer de grootste gemeten
  diepte in de categorie en 15 m. Zonder instelling: de grootste gemeten diepte in de categorie.
  Is er niets bekend: 8 m.
- Is 1,2 keer de gemeten diepte van het hydrovak zelf groter, dan geldt die waarde.
- Stappen in de diepte (`get_depth_list`): 0,05 m tot 1 m, 0,10 m tot 2 m, daarboven 0,20 m.

## Zoeken van het profiel

Per hydrovak, per hydraulische diepte:

1. Bepaal het smalste profiel (bodem 0,2 m) en het breedste profiel (zie Grenzen).
2. Doorloop de begroeiingsvarianten van weinig naar veel begroeiing. De eerste begint met de
   bodem van 0,2 m, elke volgende met de bodembreedte waar de vorige op uitkwam.
3. Bepaal bij de bodembreedte het talud, de overdiepte en de waterbreedte. Is de waterbreedte
   groter dan of gelijk aan die van het breedste profiel, neem dan het breedste profiel.
4. Bereken het verhang bij afvoer.
5. Voldoet dat aan de norm en is er een inlaatdebiet, bereken dan het verhang bij inlaat. De
   diepte is daarbij de hydraulische diepte plus het verschil tussen zomerpeil en streefpeil. Is
   die diepte kleiner dan 0,05 m, dan krijgt het verhang bij inlaat de waarde 999.
6. Voldoen afvoer en inlaat aan de norm, of is de maximale waterbreedte bereikt: leg de variant
   vast. Anders: bodem 0,1 m breder en terug naar stap 3, hooguit 1000 keer.

## Wat er in de tabel varianten komt

Het id is `<hydro_id>_<hydraulische diepte met twee decimalen>-<id begroeiingsvariant>`.

| Kolom | Inhoud |
|---|---|
| `diepte` | hydraulische diepte plus overdiepte |
| `waterbreedte`, `bodembreedte`, `talud` | maten van het leggerprofiel |
| `hydraulische_diepte`, `hydraulische_bodembreedte` | maten van het hydraulische profiel |
| `hydraulische_waterbreedte`, `hydraulische_talud` | gelijk aan die van het leggerprofiel |
| `verhang`, `verhang_inlaat` | cm/km; inlaat leeg zonder inlaatdebiet, 0 bij debiet 0 |
| `afvoer_leidend` | 0 als het verhang bij inlaat groter is dan bij afvoer, anders 1 |
| `opmerkingen` | "voldoet niet aan de norm." of "inlaat voldoet niet aan de norm." |

Bestaande varianten met hetzelfde id worden bijgewerkt, nieuwe toegevoegd; andere blijven
staan, behalve een variant waarvoor nu binnen 1000 stappen geen profiel is gevonden (zie
hieronder). Getallen worden met twee decimalen weggeschreven.

## Aangepast profiel

Het venster "Aangepast profiel" (`gui/views/input_widget.py`, `calculate_and_set_values`)
gebruikt dezelfde rekenregels. De gebruiker geeft waterbreedte, leggerdiepte, eventueel talud en
overdiepte op. `HydroObject.get_profile_and_gradient_from_water_width_and_legger_depth` bepaalt
de bodembreedte en het hydraulische profiel; het verhang volgt uit `calc_pitlo_griffioen`, voor
afvoer en inlaat alleen als de betreffende hydraulische diepte minstens 0,05 m is.

## Bekende aandachtspunten

- Is er geen begroeid deel (`begroeiingsdeel` of `friction_begroeiing` nul), dan geeft de formule
  de vaste waarde 99999999 en valt niet terug op Manning.
- De omtrek `P` wordt berekend met de waterbreedte, niet met de lengte van bodem en taluds.
- Is na 1000 stappen geen profiel gevonden, dan komt er voor die diepte en begroeiingsvariant
  geen variant. Elke combinatie wordt gelogd met hydrovak, diepte en begroeiingsvariant, het
  rekenvenster meldt het aantal in de meldingenbalk, en een rij met dat id van een eerdere
  berekening wordt verwijderd. Een gekozen variant blijft wel staan, met zijn oude waarden; dat
  wordt gelogd.
- Is er geen enkele variant berekend, dan wordt er niets weggeschreven en blijft de tabel
  `varianten` zoals hij was.
- De bovengrens van 15 m staat in een variabele met de naam `last_category`.
- `HydroObject.set_grondsoort` past de norm aan, maar niet de lijst met breedtegrenzen
  (`check_water_widths`); die blijft horen bij de grondsoort waarmee het object is gemaakt.
- `get_profile_and_gradient_from_water_width_and_legger_depth` berekent geen verhang, anders
  dan de naam zegt.
