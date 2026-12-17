# Punten snappen, duikers koppelen en profiel in profiel

Code: `core/snap_points.py`, `core/link_duikers_to_hydrovakken.py` en `core/profile_match_a.py`.

## Punten snappen

Functie `snap_points(db_cursor)`. Begin- en eindpunten van hydrovakken die vlak bij elkaar
liggen worden op hetzelfde punt gelegd, zodat de hydrovakken een aaneengesloten netwerk vormen.

1. Maak van elk hydrovak het beginpunt en het eindpunt, elk met een eigen uuid (tabel `nodes`).
2. Koppel elk punt aan alle punten die op minder dan 0,5 m liggen, ook aan zichzelf (tabel
   `nodes_join`).
3. Kies per punt één van de gekoppelde punten als nieuwe plek: het punt met het kleinste uuid.
   Welke dat is, is dus willekeurig (tabel `nodes_new`).
4. Zet de punten op hun nieuwe plek.
5. Vervang in `hydroobject` het begin- en eindpunt van de geometrie (`SetStartPoint`,
   `SetEndPoint`).
6. Verwijder de hulptabellen en schoon de database op met `vacuum`.

De rest van de lijn blijft zoals die was; alleen het eerste en het laatste punt verschuiven.

## Duikers koppelen aan hydrovakken

Functie `link_duikers_to_hydrovakken(pad)`. Wordt aangeroepen aan het begin van de berekening
van het verhang (`core/calc_gradient.py`, `calc_gradient`).

1. Voeg de kolommen `duikersifonhevel.hydro_id` en `hydroobject.duiker_count` toe als ze
   ontbreken.
2. Koppel een duiker aan een hydrovak als aan alle drie de voorwaarden is voldaan:
   - de geometrieën snijden elkaar;
   - het beginpunt van de duiker ligt binnen 0,2 m van het hydrovak;
   - het eindpunt van de duiker ligt binnen 0,2 m van het hydrovak.
3. Zet het id van het hydrovak in `duikersifonhevel.hydro_id`.
4. Tel per hydrovak het aantal gekoppelde duikers en zet dat in `hydroobject.duiker_count`.

Bij de berekening van de totale opstuwing telt elke duiker voor 0,01 m (`core/calc_gradient.py`,
`calc_and_set_tot_verhang`).

## Profiel in profiel

Functies `maaktabellen` en `doe_profinprof` in `core/profile_match_a.py`. Per gemeten profiel
wordt bepaald hoe goed elke profielvariant van het hydrovak in het gemeten profiel past. De
uitkomst komt in de tabel `profielfiguren`.

De module importeert `matplotlib`, `shapely` en `sqlite3`. `pandas` wordt in deze module niet
geïmporteerd; het staat wel als afhankelijkheid in `pixi.toml` en `requirements.txt`.

Werkwijze:

1. `maaktabellen` verwijdert de tabel `profielfiguren` en maakt die opnieuw aan.
2. `haal_meetprofielen1` haalt de gemeten profielen op van hydrovakken met een streefpeil, met
   de punten van de vaste bodem (puntsoort `Z1`). Het eerste en het laatste punt worden 1000 m
   opgehoogd, zodat het profiel aan beide kanten boven het peil uitkomt. De punten worden
   geprojecteerd op de rechte lijn tussen het eerste en het laatste punt.
3. `mkgemprof` maakt de natte doorsnede: het deel van het gemeten profiel onder het streefpeil.
   Ligt het profiel op meerdere plekken onder het peil, dan telt het breedste deel. De doorsnede
   wordt opgeslagen als rij van type `m`.
4. Voor elke variant van het hydrovak maakt `mkmogelijktheoprofiel` een trapezium uit talud,
   diepte en bodembreedte, met de bovenkant op het streefpeil.
5. `prof_in_prof` schuift het trapezium in 200 stappen over het gemeten profiel, van links
   zonder overlap tot rechts zonder overlap, en bepaalt per stap het oppervlak van de overlap.
   - Past het trapezium ergens volledig, dan is de beste plek het midden van het traject
     waarover het volledig past.
   - Past het nergens volledig, dan is de beste plek die met de grootste overlap.
6. De variant wordt op de beste plek opgeslagen als rij van type `t`, met deze waarden:

| Kolom | Betekenis |
|---|---|
| `t_fit` | deel van het theoretisch profiel dat binnen het gemeten profiel past |
| `t_afst` | verschuiving van het theoretisch profiel |
| `g_rest` | deel van het gemeten profiel dat niet wordt bedekt |
| `t_overdiepte` | gemiddelde diepte van het gemeten profiel onder de bodem van de variant |
| `t_overbreedte_l`, `t_overbreedte_r` | ruimte links en rechts, gemeten 0,001 m onder het peil |

Een gemeten profiel met een lege doorsnede wordt overgeslagen. Een fout bij één profiel wordt
gelogd, waarna het volgende profiel wordt verwerkt. Aan het eind worden indexen op
`profielfiguren` aangemaakt. De functie commit niet zelf.

## Bekende aandachtspunten

Punten snappen en duikers:

- Bij het snappen is de keuze van het punt dat de anderen vervangt willekeurig (kleinste uuid).
- Een duiker die eerder is gekoppeld en nu aan geen enkel hydrovak voldoet, houdt zijn oude
  `hydro_id`; `duiker_count` telt die duiker dan nog mee.
- `link_duikers_to_hydrovakken` sluit de verbinding met de database niet.

Profiel in profiel:

- Met de parameter `profiel_id` (één profiel verwerken) krijgt de query in `haal_meetprofielen1`
  een tweede `WHERE`; dat is geen geldige SQL.
- `prof_in_prof` test met `traject.find(...) > 0` of er een traject is; een traject dat op de
  eerste stap begint wordt daarmee niet gezien.
- Geeft de berekening van de doorsnede een `TopologicalError`, dan worden alle zes uitkomsten
  -99 en wordt de variant zo opgeslagen.
- `controlefig` gebruikt `PolygonPatch`, waarvan de import uitstaat; een aanroep geeft een
  `NameError`.
- `verrijkgemprof` gebruikt het vijfde element van een punt als `OGC_FID`, terwijl
  `haal_meetprofielen1` daar het id van het hydrovak zet.
- `controlefig`, `mk_pro_x_hy_kompas`, `peilperprofiel`, `verrijkgemprof` en `altertable` worden
  niet aangeroepen. De parameter `debug` wordt nergens gebruikt.
