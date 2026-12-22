# Debieten herverdelen naar de hoofdwatergangen

Stap 2 van het rekenvenster (`gui/views/calculating_profiles.py`) roept `redirect_flows` aan
in `core/redirect_flows_to_main_branches.py`. Het 3Di-debiet wordt per knoop opnieuw
verdeeld, met voorrang voor primaire watergangen (categorie 1). Het rekenwerk staat in
`core/network.py`. De opbouw van het netwerk staat in [netwerk.md](netwerk.md).

## Verloop van `redirect_flows`

1. `build_graph_tables` maakt de tabellen `graph_nodes` en `graph_lines` opnieuw aan.
2. Met het vinkje "stroomrichting aanpasbaar": `force_direction` en daarna
   `re_distribute_flow`. Blijven er knopen over, dan geeft `redirect_flows` een waarschuwing
   terug met de hydrovakken rond die knopen; het rekenvenster toont die in de berichtenbalk.
3. Zonder het vinkje: eerst `re_distribute_flow` met de richting van 3Di. Lukt dat niet, dan
   `force_direction(only_without_flow=True)` (alleen voor lijnen die nog geen herverdeeld
   debiet hebben) en nog een keer `re_distribute_flow`. Lukt het weer niet, dan geeft
   `redirect_flows` een waarschuwing terug met de hydrovakken rond de knopen die overbleven;
   het rekenvenster toont die in de berichtenbalk.
4. `save_network_values` schrijft de uitkomst naar de database.

## Modi en `min_flow`

De modus bepaalt welk debiet de stroomrichting van een lijn geeft (`Definitions`):

| Modus | Debiet | Gebruik |
|---|---|---|
| `3di` | `debiet_3di` | richting volgens 3Di |
| `corrected` | `debiet_modified` | uitkomst van de herverdeling |
| `forced` | `debiet_3di` | als `3di`; opgelegde lijnen stromen van begin- naar eindknoop |
| `db` | `debiet_db` (`hydroobject.debiet`) | boom van het hoofdvenster en verhang |

`min_flow` (1e-07) is het debiet dat een lijn zonder aanvoer krijgt. Elke lijn houdt zo een
richting; een herverdeeld debiet is dus nooit precies nul.

## `force_direction`: richting bepalen

Vanuit de startknopen wordt een boom opgebouwd: elke knoop krijgt de lijn waarover hij naar
een startknoop afwatert en het gewicht van die route. Het gewicht van een stap is de lengte
van de lijn maal een factor. Een knoop wordt bijgewerkt zolang er een lichtere route is.
Na elke fase worden de bereikte knopen bevroren; latere fasen wijzigen ze niet meer.

1. **Voorbereiding.** Startknopen zijn de knopen uit `get_startnodes` met `min_category` tot
   en met `start_min_category`. Zij krijgen lijnnummer -1 en gewicht 0. In de modus `db`
   worden lijnen niet omgedraaid, tellen handmatige startknopen niet mee en gelden beide
   categoriegrenzen als 4. Met `only_without_flow` worden lijnen met een herverdeeld debiet
   overgeslagen.
2. **Primair, met de stroom mee.** Stroomopwaarts over instromende lijnen tot en met
   categorie `primary_forced_category`. Factor 1; 2 als het debiet ontbreekt.
3. **Primair, geforceerd.** Vanuit bereikte knopen met `min_category` 1 naar knopen die nog
   niet bereikt zijn, los van de stroomrichting. Over uitgaande lijnen: factor 1 bij een
   debiet van nul of hoger, 3 bij een negatief debiet. Over inkomende lijnen van categorie 1:
   factor 1 bij nul of lager, 3 bij een positief debiet. Factor 2 als het debiet ontbreekt.
4. **Overige categorieën, met de stroom mee.** Als fase 2 maar voor elke categorie, met de
   factor maal 1,5 voor categorie 2 en maal 2 voor elke andere categorie.
5. **Overige categorieën, geforceerd.** Als fase 3 maar voor alle lijnen, met de
   vermenigvuldiging van fase 4.
6. **Lijnen van de boom.** De lijn van elke knoop krijgt het gewicht van die knoop. Stroomt de
   lijn volgens het debiet niet van die knoop af, dan krijgt hij `forced_direction`. Is het
   debiet nul, positief of leeg en mag er omgedraaid worden, dan wordt de lijn omgedraaid.
7. **Lijnen buiten de boom.** Deze lijnen krijgen de markering `tree_end`: hier is het
   netwerk opengeknipt om een boom te krijgen. Met debiet krijgt de lijn het gewicht van zijn
   uitstroomknoop. Zonder debiet krijgt hij het hoogste gewicht van zijn twee knopen en wordt
   de richting zo nodig opgelegd en omgedraaid.
8. Stap 6 en 7 worden herhaald na een laatste fase voor startknopen zonder lijn.

De functie geeft de boom terug: per knoop het lijnnummer, het gewicht, of de knoop bevroren
is en `min_category`.

## `re_distribute_flow`: debiet verdelen

In- en uitstroom gelden in de modus `forced`. De knopen worden van boven- naar benedenstrooms
afgewerkt via een wachtrij.

1. De wachtrij begint met knopen die een uitstromende lijn zonder herverdeeld debiet hebben
   en waarvan alle instromende lijnen bekend zijn of ontbreken
   (`Graph.get_endnodes_of_unknown`). Zijn die er niet, dan stopt de functie met `False`.
2. Een knoop zonder uitstromende lijnen is klaar. Een knoop met een instromende lijn zonder
   herverdeeld debiet gaat achteraan de wachtrij.
3. Anders is het te verdelen debiet: het herverdeelde debiet van de instromende lijnen, plus
   wat er volgens 3Di op de knoop bijkomt (uitstromend min instromend 3Di-debiet), min het
   al bekende debiet van uitstromende lijnen, min het doorgegeven tekort (`surplus`) van de
   instromende lijnen.
4. Is dat minder dan `min_flow` per te vullen lijn, dan wordt het verschil als tekort
   doorgegeven aan de volgende lijnen en is het te verdelen debiet 0.
5. Verdeling over de uitstromende lijnen zonder herverdeeld debiet:
   - één primaire lijn: die krijgt alles, de overige krijgen `min_flow`;
   - meer primaire lijnen: naar rato van hun 3Di-debiet, de overige krijgen `min_flow`;
   - geen primaire lijn: de enige lijn krijgt alles, of meer lijnen naar rato van hun
     3Di-debiet.
   Elke lijn krijgt minimaal `min_flow`. Het teken volgt het 3Di-debiet, tenzij de richting is
   opgelegd (`Line.set_debiet_modified`).
6. De uitstroomknopen van de gevulde lijnen gaan in de wachtrij.
7. Is er een hele ronde niets verwerkt (bijvoorbeeld door een kringloop), dan krijgen
   `tree_end`-lijnen zonder debiet die op de wachtende knopen uitkomen `min_flow`, eerst
   alleen categorie 3 en hoger, vanaf de derde ronde ook categorie 2. In de zevende, negende
   en elfde ronde gebeurt dit voor alle `tree_end`-lijnen van de graaf (categorie 3 en hoger,
   daarna vanaf 2, daarna vanaf 1). Na dertien rondes zonder voortgang stopt de functie met
   een waarschuwing in het logboek.

De uitkomst is `(True, [])` of `(False, knopen die overbleven)`.

## Wat `save_network_values` wegschrijft

| Kolom | Inhoud |
|---|---|
| `hydroobject.eindpunt_potentieel` | de lijn komt uit op een startknoop (richting 3Di) |
| `hydroobject.geforceerd_omgedraaid` | de vlag `forced_direction` |
| `hydroobject.routing_gewicht` | het gewicht uit `force_direction` |
| `hydroobject.debiet_aangepast` | het herverdeelde debiet, in de richting van de geometrie |
| `hydroobject.debiet` | `debiet_opgelegd` als dat gevuld is; anders zie onder de tabel |
| `graph_nodes.org_wb`, `new_wb`, `wb_diff` | waterbalans per knoop: 3Di, herverdeeld, verschil |

Zonder `debiet_opgelegd` wordt `debiet` het herverdeelde debiet; voor categorie 1 de grootste
van het 3Di-debiet en het herverdeelde debiet (in absolute waarde). Een lijn zonder
herverdeeld debiet krijgt dan een leeg `debiet`. Daarna worden de laagstatistieken van
`hydroobject` bijgewerkt.

## Bekende aandachtspunten

- Startknopen hebben lijnnummer -1. Stap 6 van `force_direction` gebruikt dat nummer als
  index en komt zo bij de laatste lijn van de graaf uit; die krijgt een opgelegde richting en
  wordt soms omgedraaid. De uitkomst hangt daardoor af van de volgorde van de lijnen. Dit
  gedrag ligt vast in `tests/test_gradient_graph.py` (`TestHerverdelingHuidigGedrag`);
  aanpassen verandert de debieten van bestaande leggers.
- De laatste fase van `force_direction` (startknopen zonder lijn) krijgt nooit iets in de
  wachtrij; alleen de herhaling van stap 6 en 7 heeft effect.
- In fase 3 staat categorie 1 vast in de code voor de beginknopen en de inkomende lijnen;
  `primary_forced_category` geldt daar alleen voor de uitgaande lijnen.
- In stap 7 van `re_distribute_flow` staat de toets voor categorie 1 vóór die voor categorie
  2, die hem altijd overschrijft. Voor de wachtende knopen wordt de grens dus nooit 1.
- `only_without_flow` markeert lijnen als overgeslagen en zet dat niet terug.
- De parameter `attempt` van `re_distribute_flow` wordt niet gebruikt. Bij vastlopen wordt het
  id van de knoop met `print` naar de uitvoer geschreven.
- `False` met een lege lijst betekent alleen dat er geen beginknopen waren; dat is ook zo als
  alle debieten al bekend zijn. Met het vinkje aan geeft dat geval geen waarschuwing.
- Een lijn zonder categorie geeft een fout bij de vergelijkingen op categorie.
