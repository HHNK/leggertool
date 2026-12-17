# Netwerk opbouwen

De hydrovakken vormen samen een netwerk: een gerichte graaf van lijnen (hydrovakken) en
knopen (de punten waar hydrovakken beginnen of eindigen). De rekenkern staat in
`core/network.py` (klassen `Line`, `Node`, `Graph` en `Network`). De boom die het hoofdvenster
toont, wordt daaruit opgebouwd in `gui/network_tree.py` (klasse `TreeNetwork`).

## Tabellen in de database

`Network.build_graph_tables` maakt twee tabellen opnieuw aan uit `hydroobject`:

1. Van elk hydrovak worden het beginpunt en het eindpunt van de geometrie genomen.
2. Punten met exact dezelfde geometrie worden samengevoegd tot één knoop in `graph_nodes`.
   De tabel krijgt ook de kolommen `org_wb`, `new_wb` en `wb_diff` (waterbalans, begint op
   0.0) en is geregistreerd als puntgeometrie in EPSG:28992.
3. `graph_lines` krijgt per hydrovak het id van het hydrovak (`hydro_id`), het id van de
   beginknoop en de eindknoop en de coördinaten van beide.
4. De tijdelijke tabel wordt verwijderd en de database wordt opgeschoond met `VACUUM`.

Er is geen tolerantie: twee hydrovakken sluiten alleen op elkaar aan als hun uiteinden exact
samenvallen. `build_graph_tables` wordt aangeroepen door de stap "debieten herverdelen"
(`core/redirect_flows_to_main_branches.py`, `redirect_flows`).

## De graaf in het geheugen

De eigenschap `Network.graph` leest de graaf bij het eerste gebruik uit de database en
bewaart hem daarna:

- knopen uit `graph_nodes` (id en coördinaten);
- lijnen uit `graph_lines`, aangevuld met gegevens uit `hydroobject` (categorie, `debiet_3di`,
  `debiet`, streefpeil, `duiker_count`, `eindpunt_geselecteerd`), het soort vak uit
  `kenmerken` en het verhang van de geselecteerde profielvariant (`geselecteerd` en
  `varianten`).

Een pseudovak (`soort_vak` 4) krijgt lengte 0. Het herverdeelde debiet (`debiet_modified`)
begint voor elke lijn leeg.

### Line

Een lijn is één hydrovak met een beginknoop en een eindknoop. De vastgelegde richting loopt
van begin naar eind. Een positief debiet (of een ontbrekend debiet) stroomt in die richting,
een negatief debiet er tegenin. Belangrijke onderdelen:

- drie debieten: `debiet_3di` (uit 3Di), `debiet_db` (kolom `hydroobject.debiet`) en
  `debiet_modified` (uitkomst van de herverdeling);
- `inflow_node` en `outflow_node`: de knoop waar het water de lijn in- en uitstroomt, afgeleid
  uit het teken van het debiet;
- `reverse`: wisselt begin- en eindknoop en keert het teken van de drie debieten om. Het
  water blijft dezelfde kant op stromen; alleen de definitie van de lijn draait. De vlag
  `reversed` onthoudt dat de lijn anders ligt dan in de database;
- `forced_direction`: de stroomrichting is opgelegd door `Network.force_direction`.

### Node

Een knoop kent de lijnen die er eindigen (`incoming`) en beginnen (`outgoing`). Daaruit
volgen, met het teken van het debiet, de lijnen waarover water naar de knoop toe stroomt
(`inflow`) en ervan af stroomt (`outflow`). `flow` telt die lijnen en hun debiet op en
`waterbalance` geeft uitstromend min instromend debiet. `min_category` is de laagste categorie
van de aangesloten lijnen (1 is primair).

### Graph

`Graph` nummert de knopen en lijnen (het volgnummer is de index in de lijst), koppelt elke
lijn aan zijn knopen en vult `min_category`.

### Modi

Bij bijna elke vraag aan lijn of knoop hoort een modus die bepaalt welk debiet de richting
geeft: `3di`, `corrected`, `forced` of `db`. Zie
[debieten-herverdelen.md](debieten-herverdelen.md).

## Startknopen en eindknopen

- **Startknopen** (`Graph.get_startnodes`) zijn de benedenstroomse eindpunten: knopen zonder
  uitstromende lijn. Van hieruit wordt het netwerk stroomopwaarts doorlopen.
- **Handmatige startknopen**: is bij een hydrovak `eindpunt_geselecteerd` gezet, dan is de
  uitstroomknoop van die lijn (volgens het 3Di-debiet) een handmatige startknoop. Zijn er
  handmatige startknopen, dan geeft `get_startnodes` alleen die terug, tenzij de aanroeper
  ze uitzet.
- **Eindknopen** (`Graph.get_endnodes`) zijn de bovenstroomse uiteinden: knopen zonder
  instromende lijn.

## De boom voor het hoofdvenster

Het hoofdvenster (`gui/views/legger_network_widget.py`) maakt een `TreeNetwork` met de laag
met hydrovakken en de twee lagen waarin de actieve boom en de eindpunten worden getoond.

### Opbouw: `build_tree`

1. `hydrovak_class_tree_with_data` roept `force_direction` aan in de modus `db` (richting
   volgens `hydroobject.debiet`, lijnen worden niet omgedraaid) en maakt per lijn een
   hydrovak-object. Dat krijgt onder meer de in- en uitstroomknoop, de lengte als gewicht, de
   categorie en de benedenstroomse lijn uit de boom van `force_direction`.
2. Een hydrovak is een **startlijn** als het geen benedenstroomse lijn heeft of als de
   uitstroomknoop geen uitstromende lijn heeft.
3. Een hydrovak is een **tussenlijn** als het streefpeil afwijkt van dat van de
   benedenstroomse lijn (en beide gevuld zijn). Een tussenlijn is het begin van een gebied
   met een ander streefpeil.
4. Per hydrovak worden de bovenstroomse lijnen gezet: de instromende lijnen van de
   instroomknoop. Een hydrovak dat `tree_end` is (zie `force_direction`) krijgt er geen.
5. Vanaf elke startlijn en tussenlijn wordt het cumulatieve gewicht berekend (de som van de
   lengtes bovenstrooms) en de laagste categorie in het pad. De bovenstroomse lijnen worden
   aflopend op cumulatief gewicht gesorteerd, zodat de langste tak de hoofdtak is.
6. Elk hydrovak krijgt de start- of tussenlijn van het gebied waar het in ligt. Tussenlijnen
   worden als kind onder de start- of tussenlijn van het benedenstroomse gebied gehangen.
7. De startlijnen en hun kinderen worden aflopend op cumulatief gewicht gesorteerd.

`get_start_arc_tree` geeft deze startlijnen met hun geneste tussenlijnen; daaruit kiest de
gebruiker een startpunt. `set_tree_start_arc` legt de keuze vast.

### Tonen: `get_tree_data`

Na de keuze van een startlijn loopt `get_tree_data` stroomopwaarts en vult het boommodel en
de kaartlagen:

- de eerste bovenstroomse lijn (de hoofdtak) komt op hetzelfde niveau als het hydrovak zelf,
  de tweede eronder en elke volgende onder een tussenregel "tak n";
- een tak stopt waar het streefpeil verandert (eindpunt van het type `target`) en waar geen
  hydrovak meer volgt (type `end`);
- takken waarin geen categorie tot en met de gekozen categorie voorkomt, worden overgeslagen;
- onderweg worden de kleinste diepte, de grenzen van de variantdiepte en de afstand tot de
  startlijn doorgegeven.

## Bekende aandachtspunten

- Startknopen krijgen in de boom van `force_direction` het lijnnummer -1. Voor een hydrovak
  dat op een startknoop uitkomt is de benedenstroomse lijn dus -1; `get_start_arc_of_arc`
  houdt daar rekening mee.
- Hydrovakken zonder rij in `kenmerken` komen niet in de graaf.
- `Node.flow` telt in de modus `db` het 3Di-debiet op, terwijl de richting uit
  `hydroobject.debiet` komt. `Node.flow_modified` geeft door een onbekende modusnaam ook het
  3Di-debiet en wordt nergens gebruikt.
- `Line.is_start_arc` wordt in de rekenkern nooit gezet; alleen het hydrovak-object in
  `build_tree` krijgt die vlag.
- In `build_tree` blijven `parent` en `distance` van de startlijnen leeg. De lijst met
  uitstromende lijnen op debiet en streefpeil wordt gesorteerd, maar alleen gebruikt om te
  zien of er een uitstromende lijn is.
- `hydrovak_class_tree_with_data` geeft `do_reverse=True` mee; in de modus `db` zet
  `force_direction` dat zelf uit.
- `get_arc_by_hydro_id` zoekt op het veld `code` van het hydrovak.
