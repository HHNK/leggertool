# Verhang berekenen

Het rekenvenster (`gui/views/calculating_profiles.py`, `post_process`) roept `calc_gradient`
aan in `core/calc_gradient.py`. De stap telt het verhang van de gekozen profielvarianten op
langs het netwerk, van het benedenstroomse eindpunt stroomopwaarts. De uitkomst per hydrovak
is het totale verhang tot aan het eindpunt of tot aan de laatste overgang van streefpeil.

De opbouw van het netwerk staat in [netwerk.md](netwerk.md).

## Verloop van `calc_gradient`

1. `link_duikers_to_hydrovakken` (`core/link_duikers_to_hydrovakken.py`) koppelt de duikers
   aan hydrovakken en telt ze per hydrovak.
2. Een `Network` wordt gemaakt op de leggerdatabase. De graaf wordt gelezen uit de bestaande
   tabellen `graph_nodes` en `graph_lines`.
3. `calc_gradient_for_network` berekent per lijn het totale verhang.
4. De kolom `geselecteerd.tot_verhang` wordt voor alle rijen overschreven en daarna per
   hydrovak gevuld met de uitkomst.

## Gegevens die erin gaan

Per hydrovak (lijn van de graaf, zie `Network.graph`):

| Gegeven | Herkomst |
|---|---|
| lengte | lengte van de geometrie; 0 voor een pseudovak |
| verhang | `varianten.verhang` van de geselecteerde profielvariant (`geselecteerd`) |
| streefpeil | `hydroobject.streefpeil` |
| soort vak | `kenmerken.soort_vak` (3 is kunstwerkvak, 4 is pseudovak) |
| aantal duikers | `hydroobject.duiker_count` |
| stroomrichting | het teken van `hydroobject.debiet` (modus `db`) |

### Duikers koppelen

`link_duikers_to_hydrovakken` koppelt een duiker (tabel `duikersifonhevel`) aan een hydrovak
als de geometrieën elkaar snijden en zowel het begin- als het eindpunt van de duiker binnen
0,2 m van het hydrovak ligt. Het id van het hydrovak komt in `duikersifonhevel.hydro_id` en
het aantal gekoppelde duikers in `hydroobject.duiker_count`. Beide kolommen worden toegevoegd
als ze ontbreken.

## Optellen langs het netwerk

`calc_gradient_for_network` begint bij de startknopen van de graaf (`Graph.get_startnodes`,
de benedenstroomse eindpunten). Voor elke lijn die op een startknoop uitkomt, start
`calc_and_set_tot_verhang` met een totaal van 0 en het streefpeil van die lijn. Die functie
doet per lijn het volgende en gaat daarna verder met de bovenstroomse lijnen:

1. **Streefpeil.** Wijkt het streefpeil van de lijn af van dat van de vorige
   (benedenstroomse) lijn, dan begint het totaal opnieuw op 0.
2. **Verhang van de lijn.** Het verhang van de lijn is `lengte * verhang / 100000`. Dat wordt
   bij het totaal opgeteld. Een pseudovak, een kunstwerkvak en een lijn zonder verhang
   (bijvoorbeeld zonder geselecteerde profielvariant) tellen niets op.
3. **Duikers.** Voor elke duiker in het hydrovak komt er 0,01 bij (1 cm opstuwing). Dat geldt
   ook voor een pseudovak of kunstwerkvak.
4. **Laagste waarde blijft.** Heeft de lijn al een totaal dat gelijk of lager is, dan stopt
   deze route hier. Bij meer routes naar dezelfde lijn blijft dus het laagste totaal staan.
   Anders wordt het nieuwe totaal bij de lijn bewaard (`Line.tot_verhang`).
5. **Stroomopwaarts.** De instroomknoop van de lijn wordt bepaald in de modus `db`. Voor elke
   lijn die op die knoop instroomt, herhaalt de berekening zich met het nieuwe totaal en het
   streefpeil van de huidige lijn. Eerst wordt de hele tak boven de eerste instromende lijn
   doorlopen, dan die boven de volgende. Dat gebeurt met een eigen stapel en niet met
   recursie, zodat ook een heel lange route lukt.

Het totaal bij een lijn is dus inclusief het verhang van de lijn zelf: het geldt aan het
bovenstroomse einde van het hydrovak.

### Eenheden

De deling door 100000 past bij een lengte in meters, een verhang in cm per km en een totaal
in meters. De 0,01 per duiker is dan 1 cm. De eenheid van `varianten.verhang` staat niet in
`core/calc_gradient.py`; zie [profielvarianten.md](profielvarianten.md).

## Wat er wordt opgeslagen

- `geselecteerd.tot_verhang`: het totaal van het hydrovak, voor elke lijn die bereikt is.
  De rij wordt gezocht op `geselecteerd.hydro_id`.
- `duikersifonhevel.hydro_id` en `hydroobject.duiker_count` uit de koppeling van duikers.

Een hydrovak zonder rij in `geselecteerd` krijgt geen waarde opgeslagen, ook als het wel
bereikt is; het telt onderweg mee met een verhang van nul (plus duikers).

Vóór het wegschrijven wordt `tot_verhang` in alle rijen leeggemaakt (NULL). Een hydrovak dat
niet bereikt wordt, houdt die lege waarde.

## Bekende aandachtspunten

- De startknopen worden bepaald met de standaardmodus (`3di`, en handmatige startknopen gaan
  voor), terwijl het doorlopen in de modus `db` gebeurt. Na het herverdelen kunnen die twee
  richtingen verschillen.
- `calc_gradient` roept `build_graph_tables` niet aan. De tabellen `graph_nodes` en
  `graph_lines` moeten er dus al zijn uit de stap "debieten herverdelen", en zijn zo oud als
  die stap.
- De vergelijking van streefpeilen is een gewone ongelijkheid: een leeg streefpeil naast een
  gevuld streefpeil telt ook als overgang en zet het totaal op 0.
- De parameters `network` en `category` van `calc_and_set_tot_verhang` worden niet gebruikt.
  In de code staat een todo om alleen naar primaire lijnen te kijken; er is nu geen
  onderscheid naar categorie.
- Een leeg totaal (`None`) met duikers zou een fout geven bij het optellen; in de huidige
  aanroepen begint het totaal altijd op 0.
- `calc_gradient` opent twee verbindingen met de database: één eigen en één via `Network`.
  De import van `load_spatialite` staat twee keer bovenaan het bestand.
- Bij het koppelen van duikers wordt een eerder gezette `hydro_id` van een duiker die nu bij
  geen hydrovak past, niet leeggemaakt.
