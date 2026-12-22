# Ticket #40: impact van netwerk en debietverdeling

Onderzocht op branch `onderzoek-impact` (PR #38), zonder iets in de repo te wijzigen. Alle
scripts, de gewijzigde kopie van de code en de uitkomsten staan in
een werkmap buiten de repo.

## Werkwijze

- `orig/legger/` is een ongewijzigde kopie van de plugin, `fix/legger/` een kopie waarin elk
  herstel achter een vlag staat (`LEGGER_FIX=p11,p75,p63,drempel,fase3,extra,p66`; script
  `patch_fix.py`). Zonder vlaggen geeft `fix` precies dezelfde uitkomst als `orig` (gecontroleerd
  op alle drie de databases).
- `run_keten.py` draait op een kopie van de database de stappen 00 tot en met 06 van de keten
  (openen, debieten herverdelen met "stroomrichting aanpasbaar" aan, varianten,
  standaardprofielen toevoegen, datacontrole, standaardprofielen invullen, verhang), net als
  `tests/volledig.py`. `vergelijk.py` en `detail.py` tellen de verschillen per hydrovak:
  `hydroobject.debiet`, het teken van het debiet (richting t.o.v. de geometrie),
  `geforceerd_omgedraaid`, de gekozen variant in `geselecteerd` en `geselecteerd.tot_verhang`.
- De keten is herhaalbaar: twee runs met de huidige code geven op alle drie de databases
  identieke uitkomsten (dat bevestigt ook punt 74).
- "Relevant" verschil in de tabellen hieronder: debiet meer dan 0,1 l/s **en** meer dan 1 %
  anders; richting alleen als beide debieten groter zijn dan 1e-6 m³/s (een omslag van 0 naar
  ±`min_flow` telt dan niet); `tot_verhang` meer dan 1 mm anders of van leeg naar gevuld.
- `test_bedoeld.py` legt de bedoelde uitkomst van 11, 63 en 75 vast als test: 3 van de 4 tests
  falen op de huidige code en alle 4 slagen met `LEGGER_FIX=p11,p75,p63,drempel`.

**Belangrijke kanttekening bij de impactcijfers.** De cijfers vergelijken *huidige code* met
*herstelde code* op dezelfde invoer. Ze vergelijken niet met wat nu in de geleverde databases
staat. Dat is bewust: de opgeslagen debieten in Bergermeer en Geestmerambacht wijken al sterk af
van een herberekening met de huidige code (418 van 1726 en 2672 van 6173 hydrovakken een ander
`debiet`; Oudorp: 0 verschillen). Die databases zijn dus met een oudere versie of met andere
instellingen (vinkje, handmatige eindpunten) doorgerekend; welke, is uit de database niet te
bepalen.

---

## 11 en 116: lijnnummer `-1` van startknopen

### Nu
`force_direction` (`core/network.py:1116`) geeft elke startknoop in de boom lijnnummer `-1`.
Stap 6 (`core/network.py:1318-1330` en `:1415-1426`) slaat alleen `None` over en doet
`self.graph.line(-1)`: de laatste lijn van de graaf. Voor elke startknoop gebeurt dan:

- de laatste lijn krijgt `extra_data["weight"] = 0` (en daardoor later geen `tree_end`);
- de instroomknoop van die lijn is (bijna) nooit de startknoop, want een startknoop heeft geen
  uitstroom; dus krijgt de lijn `forced_direction = True` en wordt hij bij een positief of
  ontbrekend 3Di-debiet omgedraaid.

Gevolg: in de modus `forced` stroomt de laatste lijn **tegen de 3Di-richting in**, ongeacht de
boom. De "laatste lijn" is de laatste rij van `graph_lines`; in alle drie de databases is dat
het hydrovak met het hoogste id (Bergermeer 1716707, categorie 2; Oudorp 1804627, categorie 2;
Geestmerambacht 1842052, categorie 1).

Punt 116 (`gui/network_tree.py:177`): `self.graph.lines[-1]` als benedenstroomse lijn. Dat
wordt alleen gebruikt in de `elif` voor tussenlijnen; een lijn die op een startknoop uitkomt
heeft in de modus `db` altijd een uitstroomknoop zonder uitstromende lijn, dus de eerste tak
(`not downstream_line_old`) wint. Nagerekend: op alle drie de databases 0 knopen met lijnnummer
-1 die toch een uitstromende lijn hebben (`boom_db.py`). De tweede helft van 116 (`:429`,
feature-id in `hydro_id` van het eindpunt) raakt alleen de kaartlaag met eindpunten.

### Bedoeld
Een startknoop heeft geen lijn naar benedenstrooms; stap 6 hoort hem over te slaan. Zie de
docstring van `force_direction` (stap 6: "Voor elke knoop **met een lijn in de boom**") en
`docs/berekeningen/debieten-herverdelen.md`, stap 6 ("De lijn van elke knoop ..."). De
uitkomst mag niet van de volgorde van de lijnen afhangen; nu wel (vastgelegd in
`tests/test_gradient_graph.py::TestHerverdelingHuidigGedrag`, twee volgordes met verschillende
debieten).

### Fout?
Ja. Index `-1` is in Python "laatste element"; dat is geen bewuste keuze. De test
`test_11_volgorde_lijnen_maakt_niet_uit` in `test_bedoeld.py` faalt nu en slaagt na herstel.

### Herstelvoorstel
```diff
         for node_nr, [line_nr, weight, _, _] in enumerate(tree):
-            if line_nr is not None:
+            if line_nr is not None and line_nr >= 0:
                 line = self.graph.line(line_nr)
```
Twee keer (stap 6 en de herhaling na "extra eindpunten"). Netter: een eigen constante
`STARTKNOOP = -1` en die overal expliciet toetsen. In `gui/network_tree.py:177` hetzelfde
(`>= 0`), al heeft het daar geen effect. `TestHerverdelingHuidigGedrag` moet dan de nieuwe
(voor beide volgordes gelijke) uitkomst krijgen; dat is een wijziging van verwachte uitkomst en
dus overleg met de opdrachtgever.

### Impact (huidige code tegen herstel, keten 00-06)

| | Bergermeer (1726) | Oudorp (297) | Geestmerambacht (6173) |
|---|---|---|---|
| laatste lijn anders gericht/geforceerd | 1 (1716707) | 1 (1804627) | 1 (1842052, primair) |
| debiet anders (alle) | 10 | 39 | 29 |
| debiet relevant anders | 9 (+0,3 l/s) | 6 (tot 1,6 l/s) | 13 (tot 6 l/s) |
| richting omgeslagen | 1 | 0 (wel 2× van 0 naar 1,6 l/s) | 1 |
| hydrovakken met debiet precies 0 (voor → na) | 10 → 10 | 2 → 0 | 54 → 54 |
| gekozen profiel anders | 0 | 0 | 0 |
| `tot_verhang` anders > 1 mm of leeg→gevuld | 0 (53 < 1 mm) | 0 (21 < 1 mm) | 40 (39 leeg→gevuld, 1 × 2,7 cm; 2171 < 1 mm) |

Opvallend: in Oudorp zijn de twee hydrovakken met debiet precies 0 (363780 en 1804627) een
gevolg van punt 11 (samen met punt 63): na herstel van 11 krijgen ze hun 3Di-debiet van
1,6 l/s. In de geleverde Oudorp-database staan precies deze twee met `debiet = 0` en
1804627 met `geforceerd_omgedraaid = 1`; het effect zit dus al in die database. In
Geestmerambacht wordt de primaire lijn 1842052 nu tegen 3Di in gelegd; na herstel stroomt hij
weer mee en worden 39 hydrovakken bereikbaar voor de verhangberekening die nu geen
`tot_verhang` krijgen.

Effect op de boom van het hoofdvenster (`force_direction` in modus `db`): 1 lijn in Bergermeer
krijgt na herstel `tree_end` (de laatste lijn krijgt nu gewicht 0 en daardoor geen `tree_end`);
verder geen verschil in boomlijnen of benedenstroomse lijnen.

### Query voor de klant
De laatste lijn van het netwerk, en of die tegen 3Di in is gelegd:
```sql
SELECT h.id, h.categorieoppwaterlichaam, h.debiet_3di, h.debiet, h.geforceerd_omgedraaid,
       CASE WHEN h.geforceerd_omgedraaid = 1 AND (h.debiet * h.debiet_3di <= 0 OR h.debiet_3di IS NULL)
            THEN 'mogelijk geraakt' ELSE 'niet geraakt' END AS oordeel
FROM hydroobject h
WHERE h.id = (SELECT hydro_id FROM graph_lines ORDER BY rowid DESC LIMIT 1);
```
`graph_lines` wordt bij elke herverdeling opnieuw opgebouwd; is die tabel er niet, dan is het in
de praktijk het hydrovak met de laatste `rowid` in `hydroobject`. Het oordeel "mogelijk geraakt"
is een aanwijzing, geen bewijs: een lijn kan ook terecht geforceerd zijn. De omvang
(hoeveel hydrovakken benedenstrooms een ander debiet krijgen) is alleen met een herberekening te
zien.

### Advies
Herstellen. Opnieuw doorrekenen alleen voor gebieden waar de query "mogelijk geraakt" geeft
**en** de laatste lijn primair is of op een hoofdtak ligt (zoals Geestmerambacht). Voor
Bergermeer en Oudorp is het effect op het gekozen profiel en het verhang verwaarloosbaar
(0 profielen, < 1 mm), al staan in Oudorp twee hydrovakken op debiet 0 die na herstel 1,6 l/s
krijgen.

---

## 63: debiet precies 0 na herverdelen

### Nu
In de verdeling naar rato (`core/network.py:1594-1631`, meer niet-primaire of meer primaire
uitstromende lijnen) wordt het te verdelen debiet 0 als er minder binnenkomt dan `min_flow` per
lijn. De factor wordt 0 en elke lijn met een 3Di-debiet krijgt `line_flow * 0 = 0.0`. Ook het
tekort gaat verloren: `surplus * factor` is dan ook 0 (bij een positief surplus is de factor
altijd 0), dus in de verdeling naar rato wordt nooit een tekort doorgegeven.

### Bedoeld
Docstring van `re_distribute_flow` stap 5 ("verdeling naar rato ... minimaal `min_flow` per
lijn") en `docs/berekeningen/debieten-herverdelen.md`: "Elke lijn krijgt minimaal `min_flow`" en
"een herverdeeld debiet is dus nooit precies nul". Ook `.claude/rules/netwerk.md` gaat daarvan
uit.

### Fout?
Ja. De takken met één uitstromende lijn gebruiken wel `max(modified_flow_in, min_flow)`; de
takken naar rato niet. Het gevolg is concreet: `hydroobject.debiet = 0`, `create_variants`
slaat zo'n hydrovak over (`core/theoretical_profiles.py`, "zonder debiet (None of 0)"), de
datacontrole meldt het niet en het teken (de richting) is weg, zodat ook de route van de
verhangberekening (modus `db`) kan veranderen.

### Herstelvoorstel
```diff
-                                    line.set_debiet_modified(
-                                        line_flow * factor if line_flow != min_flow else min_flow, surplus * factor
-                                    )
+                                    line.set_debiet_modified(
+                                        max(line_flow * factor, min_flow), surplus * factor
+                                    )
```
Idem in de tak voor meer primaire lijnen (`factor * surplus`). Het verloren tekort (`surplus *
factor`) is een tweede, aparte afwijking van de documentatie ("wordt het verschil als tekort
doorgegeven"); een herstel daarvan zou `surplus * line_flow / total_outflow` zijn. Dat is niet
gemeten en verandert meer; apart beoordelen.

### Impact

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| debiet precies 0 (voor → na) | 10 → 0 | 2 → 0 | 54 → 0 |
| debiet anders (alle) | 84 | 36 | 629 |
| debiet relevant anders | 0 | 0 | 0 |
| richting omgeslagen (beide \|q\| > 1e-6) | 1 (1680452) | 0 | 0 |
| gekozen profiel anders | 0 | 0 | 0 |
| `tot_verhang` > 1 mm of leeg→gevuld | 10 (8 > 1 cm, max 6,5 cm) | 1 (gevuld→leeg) | 30 (leeg→gevuld) |

De debieten zelf veranderen alleen in de orde van `min_flow` (1e-7 m³/s). Het effect zit in de
**richting**: een debiet 0 geldt in de modus `db` als "met de geometrie mee", `min_flow` heeft
het teken van 3Di. Daardoor loopt de verhangberekening anders en verandert `tot_verhang` op
enkele hydrovakken flink (Bergermeer 349672: 2,7 → 9,1 cm). In de geleverde databases staan nu
2 (Bergermeer), 2 (Oudorp) en 8 (Geestmerambacht) hydrovakken met debiet 0; met de huidige code
opnieuw doorgerekend zijn dat er 10, 2 en 54.

### Query voor de klant
```sql
SELECT h.id, h.code, h.categorieoppwaterlichaam, h.debiet_3di, h.debiet,
       g.variant_id, g.tot_verhang
FROM hydroobject h
LEFT JOIN geselecteerd g ON g.hydro_id = h.id
WHERE h.debiet = 0 AND h.debiet_opgelegd IS NULL;
```
Elke rij is een hydrovak waar dit is opgetreden (geen varianten op basis van het debiet; een
geselecteerd profiel is dan van een eerdere run of handmatig).

### Advies
Herstellen. Opnieuw doorrekenen alleen voor gebieden waar de query rijen geeft; dan stap 2 en
verder (herverdelen, varianten, verhang). Het gekozen profiel verandert in de drie databases
niet; `tot_verhang` wel op enkele hydrovakken (tot 6,5 cm in Bergermeer).

---

## 66: waarschuwing verdwijnt bij "stroomrichting aanpasbaar"

### Nu
`core/redirect_flows_to_main_branches.py:36-38`: met het vinkje aan (de standaard in het
rekenvenster, `gui/views/calculating_profiles.py:156`) wordt de uitkomst van
`re_distribute_flow()` niet gelezen. Loopt de herverdeling vast, dan krijgen de lijnen zonder
herverdeeld debiet `debiet = NULL` en meldt het scherm alleen "Debieten zijn aangepast.".

### Bedoeld
De docstring van `redirect_flows` beschrijft de waarschuwing alleen voor
`change_flow_direction=False`, dus het huidige gedrag is "gedocumenteerd". Maar
`docs/berekeningen/debieten-herverdelen.md` zegt zelf bij de aandachtspunten "Met het vinkje
aan wordt de uitkomst niet gecontroleerd", en `.claude/rules/netwerk.md`: "`redirect_flows` geeft
een waarschuwing terug als de herverdeling niet helemaal lukt". De bedoeling (gebruiker
informeren over lege debieten) geldt evengoed met het vinkje aan.

### Fout?
Ja, een ontbrekende melding; de berekening zelf is niet fout.

### Herstelvoorstel
```diff
     if change_flow_direction:
         network.force_direction()
-        network.re_distribute_flow()
+        success, left_overs = network.re_distribute_flow()
+        if not success and left_overs:
+            waarschuwing = _waarschuwing(left_overs)  # zelfde tekst als in de andere tak
```
De tekst uit de `else`-tak naar een hulpfunctie halen. Let op: `success=False` met een lege lijst
betekent "geen beginknopen" en hoeft geen waarschuwing te geven.

### Impact
Op alle drie de databases loopt de herverdeling met het vinkje aan door (`success=True`, 0
knopen over) en heeft geen enkel hydrovak een leeg debiet, niet na de herberekening en niet in
de geleverde databases. Er is dus geen waarschuwing gemist.

### Query voor de klant
```sql
SELECT count(*) FROM hydroobject WHERE debiet IS NULL AND debiet_opgelegd IS NULL;
```
Meer dan 0 (na een run met het vinkje aan) betekent dat de herverdeling is vastgelopen zonder
melding.

### Advies
Herstellen (alleen een melding). Opnieuw doorrekenen niet nodig, tenzij de query rijen geeft.

---

## 75: lijn met 3Di-debiet precies 0 tegen de boom in

### Nu
Stap 6 van `force_direction` (`core/network.py:1326-1330` en `:1422-1426`): ligt een lijn tegen de
boom in, dan krijgt hij `forced_direction`, maar omdraaien gebeurt alleen bij `debiet is None or
debiet > 0`. Een lijn met debiet precies 0 wordt dus niet omgedraaid. Omdat `inflow_node` 0 als
"met de geometrie mee" ziet, stroomt zo'n lijn in de modus `forced` dan van begin- naar eindknoop,
dus juist **naar** de knoop toe in plaats van ervan af: tegen de boom in. (Bevindingen noemt
`:1338-1342`; na de refactor staat de toets op `:1327` en `:1423`.)

### Nagaan: komt debiet precies 0 uit de import?
Ja. `db/read_data_and_make_leggerdatabase.py:447` zet `debiet_3di = debiet_fme * richting_fme`;
`debiet_fme = 0` geeft precies 0. In de databases:

| | `debiet_3di = 0` | waarvan `debiet_fme = 0` | `debiet_fme` leeg |
|---|---|---|---|
| Bergermeer | 20 | 1 | 19 (oudere import) |
| Oudorp | 10 | 10 | 0 |
| Geestmerambacht | 1 | 1 | 0 |

### Bedoeld
De lijn hoort na stap 6 van de knoop af te stromen, net als bij een positief of ontbrekend debiet
(docstring stap 6 en `debieten-herverdelen.md` stap 6: "Stroomt de lijn volgens het debiet niet van
die knoop af, dan krijgt hij `forced_direction`"; de grens `>= 0` van `inflow_node` hoort hier
ook te gelden).

### Fout?
Ja. Test `test_75_debiet_nul_tegen_de_boom_in_wordt_omgedraaid` in `test_bedoeld.py`: op de
huidige code stroomt de lijn in de modus `forced` naar de verkeerde kant.

### Herstelvoorstel
```diff
-                    if line.debiet(mode) is None or line.debiet(mode) > 0:
+                    if line.debiet(mode) is None or line.debiet(mode) >= 0:
```
Twee keer (stap 6 en de herhaling).

### Impact

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| debiet anders (alle) | 43 | 52 | 64 |
| debiet relevant anders | 0 | 0 | 0 |
| richting omgeslagen (beide \|q\| > 1e-6) | 0 | 0 | 0 |
| gekozen profiel anders | 0 | 0 | 0 |
| `tot_verhang` > 1 mm of leeg→gevuld | 5 (leeg→gevuld) | 4 (max 5,4 cm) | 0 |

De debieten veranderen alleen in de orde van `min_flow`. Net als bij 63 zit het effect in de
richting van lijnen met (bijna) nul debiet en daarmee in de route van het verhang (Oudorp
1765232/1765234: `tot_verhang` 0 → 5,4 cm).

### Query voor de klant
```sql
SELECT id, code, categorieoppwaterlichaam, debiet_3di, debiet, geforceerd_omgedraaid
FROM hydroobject
WHERE debiet_3di = 0 AND geforceerd_omgedraaid = 1;
```
Elke rij is een kandidaat (geforceerd, debiet 0, dus niet omgedraaid). Bergermeer na herberekening:
het effect op `tot_verhang` raakt ook hydrovakken bovenstrooms daarvan, dat is alleen met een
herberekening te zien.

### Advies
Herstellen. Opnieuw doorrekenen niet nodig voor het gekozen profiel; wel als `tot_verhang` voor de
hydrovakken rond een rij uit de query belangrijk is (enkele cm op 4-5 hydrovakken).

---

## 68: snappen werkt niet door in een keten

### Nu
`core/snap_points.py`: elk punt gaat naar de oorspronkelijke plek van het gekoppelde punt (binnen
0,5 m) met de kleinste sleutel. In een keten A-B-C vallen niet alle punten samen; sinds PR #38
telt de stap de punten die daarna nog binnen 0,5 m van een ander liggen. Niet gevangen: komt C
na het snappen meer dan 0,5 m van de rest te liggen, dan is de telling 0.

### Bedoeld
Alle punten die via een keten van onderlinge afstanden < 0,5 m verbonden zijn, horen op één punt
te komen (de docstring noemt het niet-doorwerken als bekende beperking; de bedoeling van de stap
is aansluiting van hydrovakken, `docs/berekeningen/netwerk.md`: "Er is geen tolerantie" bij het
bouwen van de graaf, dus aansluiten moet hier gebeuren).

### Fout?
Ja, een beperking met mogelijk een hydrovak dat niet aansluit, zonder melding in het geval
hierboven.

### Herstelvoorstel
Groeperen per keten in plaats van per paar, bijvoorbeeld met een recursieve CTE:
```sql
WITH RECURSIVE keten(uuid, root) AS (
    SELECT uuid, uuid FROM nodes
    UNION
    SELECT j.target, k.root FROM keten k JOIN nodes_join j ON j.uuid = k.uuid
)
SELECT uuid, MIN(root) AS replace FROM keten GROUP BY uuid;
```
en `replace` gebruiken in plaats van `MIN(target)` (of in Python een union-find over de paren uit
`nodes_join`). Een alternatief zonder nieuwe logica is de stap herhalen tot er niets meer
verschuift; dat vangt het "niet gevangen" geval niet altijd.

### Impact
Niet te bepalen op deze databases, omdat ze al gesnapt zijn: `snap_analyse.py` laat zien dat alle
11.041/2.912/529 eindpunten met een buur binnen 0,5 m al exact samenvallen; het snappen
verplaatst 0 punten en een keten die niet samenvalt komt 0 keer voor. Wat nog wel te zien is:
losse eindpunten (zonder exact samenvallend ander eindpunt) met een ander eindpunt op 0,5-1,5 m,
het spoor dat een keten na één keer snappen achterlaat (`snap_query.py`):

| | losse eindpunten met buur op 0,5-1,5 m | hydrovakken |
|---|---|---|
| Bergermeer | 3 (1443091 begin↔eind 0,87 m; 605122 1,32 m; 1106345 1,41 m) | 3 |
| Oudorp | 1 paar (363820 ↔ 1057044, 0,88 m) | 2 |
| Geestmerambacht | 1 paar (342296 ↔ 342300, 1,43 m) | 2 |

Of dit door het snappen komt of al zo in de bron lag, is zonder de oorspronkelijke DAMO-geometrie
niet te bepalen (1443091 is begin en eind van hetzelfde hydrovak: geen keten).

### Query voor de klant
Losse eindpunten met een ander eindpunt binnen 1,5 m (de grootste afstand die een keten na één
keer snappen kan achterlaten is < 1,5 m: elk punt verschuift hooguit 0,5 m):
```sql
WITH p AS (
  SELECT id, 'begin' AS kant, ST_X(ST_StartPoint(geometry)) AS x, ST_Y(ST_StartPoint(geometry)) AS y FROM hydroobject
  UNION ALL
  SELECT id, 'eind', ST_X(ST_EndPoint(geometry)), ST_Y(ST_EndPoint(geometry)) FROM hydroobject
), los AS (
  SELECT a.* FROM p a
  WHERE NOT EXISTS (SELECT 1 FROM p b WHERE b.x = a.x AND b.y = a.y AND NOT (b.id = a.id AND b.kant = a.kant))
)
SELECT l.id, l.kant, b.id AS buur, b.kant AS buur_kant,
       round(sqrt((l.x - b.x) * (l.x - b.x) + (l.y - b.y) * (l.y - b.y)), 3) AS afstand
FROM los l JOIN p b
  ON b.x BETWEEN l.x - 1.5 AND l.x + 1.5 AND b.y BETWEEN l.y - 1.5 AND l.y + 1.5
 AND NOT (b.id = l.id AND b.kant = l.kant)
WHERE (l.x - b.x) * (l.x - b.x) + (l.y - b.y) * (l.y - b.y) < 2.25
ORDER BY afstand;
```
(Spatialite; op Geestmerambacht duurt dit ruim een minuut.)

### Advies
Herstel kan later; voor de drie onderzochte gebieden geen herberekening nodig (er valt niets te
snappen). De klant kan met de query de paar kandidaten op de kaart nalopen.

---

## Docstringronde: drempel in `re_distribute_flow`

### Nu
`core/network.py:1651-1660`: `if c_last_repeated >= 4: category = 1` staat vóór `if
c_last_repeated >= 2: category = 2`, die hem overschrijft. De drempel voor de wachtende knopen
wordt nooit 1.

### Bedoeld
Uit de documentatie niet af te leiden: docstring en `debieten-herverdelen.md` beschrijven het
huidige gedrag (3, vanaf de derde ronde 2). Wel uit de code en de geschiedenis: de regel `>= 4 →
1` heeft anders geen functie, en de vorige versie (vóór commit 6b7b079, januari 2022) liep
oplopend af van 3 via 2 naar 1 (`<= 15: 3`, `<= 30: 2`, anders 1). De bedoeling is
waarschijnlijk 3 → 2 (ronde 3) → 1 (ronde 5).

### Fout?
Waarschijnlijk wel (dode code met een herkenbare bedoeling), maar het is een heuristiek om
kringlopen open te breken; of de uitkomst met drempel 1 "beter" is, is niet vast te stellen.
Overleg met de opdrachtgever nodig.

### Herstelvoorstel
```diff
-                        if c_last_repeated >= 4:
-                            category = 1
                         if c_last_repeated >= 2:
                             category = 2
+                        if c_last_repeated >= 4:
+                            category = 1
```

### Impact
Alleen in gebieden waar de herverdeling minstens 5 rondes vastloopt. Gemeten hoogste teller
(`c_last_repeated`): Bergermeer 10, Geestmerambacht 10, Oudorp 2. Met het herstel lost
Bergermeer al bij ronde 4 op.

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| debiet anders (alle) | 61 | 0 | 128 |
| debiet relevant anders | 49 (primair tot +2,4 l/s; 3 zijtakken naar `min_flow`) | 0 | 91 (55 primair; drie primaire hydrovakken van 1,1 m³/s naar 0,04-0,08 m³/s) |
| richting omgeslagen | 0 | 0 | 0 |
| gekozen profiel anders | **5** | 0 | **23** |
| `tot_verhang` > 1 mm | 71 (max 6 mm) | 0 | 181 (73577: 11,97 m → 0,10 m) |

Welke uitkomst beter is, is niet eenduidig. Vergeleken met het 3Di-debiet van hetzelfde
hydrovak: in Geestmerambacht komt het herverdeelde debiet na herstel dichter bij 3Di in 65 van
de 91 relevante gevallen (o.a. 73579, 356988, 363608: primair, 3Di 0,01-0,08 m³/s, nu 1,1 m³/s
met profielen met een verhang tot 208 cm/km, na herstel 0,04-0,08 m³/s), in Bergermeer juist
verder van 3Di in 37 van de 49.

Bergermeer, gekozen profiel anders: 151585 (A1h → R1v, debiet 9,1 l/s → `min_flow`), 151587
(C1h → B1h, 46 → 23 l/s), 152771 (T1k → R1v, 1,9 l/s → `min_flow`), 152789 (A1h → B1h, 11 → 19
l/s), 911740 (E1k → D1h, 102 → 78 l/s). Geestmerambacht: 23 hydrovakken, de lijst staat in de
uitvoer van `detail.py legger_gga_20250716 drempel`; drie ervan hadden een niet-standaard
profiel (356988, 363608, 1287823) dat na herstel door een standaardprofiel wordt vervangen omdat
het lagere debiet in een klasse past.

### Query voor de klant
Niet uit de database af te leiden (het aantal vastgelopen rondes wordt niet opgeslagen). Alleen
met een herberekening.

### Advies
Niet zelfstandig herstellen; eerst met de opdrachtgever beslissen of drempel 1 gewenst is. Als
ja: Bergermeer en Geestmerambacht opnieuw doorrekenen (gekozen profielen veranderen).

---

## Docstringronde: categorie 1 vast in fase 3, en de fase "extra eindpunten" van `force_direction`

### Nu
- Fase 3 (`core/network.py:1156-1204`): de beginwachtrij gebruikt `min_cat == 1` en de inkomende
  lijnen `line.category == 1`; `primary_forced_category` geldt alleen voor de uitgaande lijnen.
- Fase "extra eindpunten" (`:1354-1358`): de wachtrij bevat startknopen met lijnnummer `None`,
  maar elke startknoop heeft lijnnummer `-1`. De wachtrij is altijd leeg; alleen de herhaling van
  stap 6 en 7 heeft effect.

### Bedoeld
- Fase 3: docstring en `debieten-herverdelen.md` noemen de categorie-1-toets als bekend
  aandachtspunt; de naam `primary_forced_category` en fase 2 (die hem overal gebruikt) wijzen op
  `<= primary_forced_category` ook voor de wachtrij en de inkomende lijnen.
- Extra eindpunten: niet vast te stellen. Het commentaar ("add additional endnodes", gewicht
  100000) en commit ddaf686 (mei 2022) wijzen op eindpunten die niet bij de startknopen zijn
  meegenomen; de meest voor de hand liggende lezing is: startknopen met `min_category >
  start_min_category` (uitstroompunten van alleen secundaire/tertiaire watergangen) als
  eindpunt met een hoog gewicht. Dat is als vlag `extra` gemeten.

### Fout?
- Fase 3: inconsistentie, maar **zonder effect bij de huidige aanroepen**: `redirect_flows`
  gebruikt de standaard `primary_forced_category=1` (dan is `<= 1` hetzelfde als `== 1`), en in de
  modus `db` (boom van het hoofdvenster, `primary_forced_category=4`) gemeten: 0 verschillen in
  boomlijnen, `tree_end` of benedenstroomse lijnen op alle drie de databases.
- Extra eindpunten: dode code; of hij moet werken is een inhoudelijke keuze.

### Herstelvoorstel
- Fase 3:
  ```diff
  -            if line_nr is not None and min_cat == 1
  +            if line_nr is not None and min_cat <= primary_forced_category
  ...
  -                if line.category == 1:
  +                if line.category <= primary_forced_category:
  ```
- Extra eindpunten: óf de dode wachtrij verwijderen (geen gedragsverandering), óf (na overleg)
  startknopen buiten `start_min_category` toevoegen met gewicht 100000 (zie `patch_fix.py`, vlag
  `extra`).

### Impact

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| fase 3 herstel: verschillen (keten en boom hoofdvenster) | 0 | 0 | 0 |
| extra eindpunten (vlag `extra`): extra startknopen | 1 | 2 | 0 |
| extra: debiet relevant anders | 2 (1611336, 1611338 → `min_flow`, geforceerd) | 0 | 0 |
| extra: gekozen profiel anders | 0 | 0 | 0 |
| extra: `tot_verhang` leeg→gevuld | 4 | 0 | 0 |

### Query voor de klant
Niet van toepassing (geen effect bij de huidige aanroepen resp. dode code).

### Advies
Fase 3: herstellen voor de consistentie, niet opnieuw doorrekenen. Extra eindpunten: dode code
opruimen of bewust activeren na overleg; niet opnieuw doorrekenen.

---

## 74 (al hersteld in PR #38)

Al gemeten in `docs/plannen/bevindingen.md`: vijf runs met de oude code per database steeds gelijk
en gelijk aan de nieuwe code; geen effect. In dit onderzoek opnieuw bevestigd dat twee runs van de
huidige keten op alle drie de databases identiek zijn.

---

## Alle herstellen samen (p11, p75, p63, drempel)

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| debiet relevant anders | 58 | 6 | 104 |
| richting omgeslagen | 2 | 0 | 1 |
| debiet precies 0 (voor → na) | 10 → 0 | 2 → 0 | 54 → 0 |
| gekozen profiel anders | 5 (alle door de drempel) | 0 | 23 (alle door de drempel) |
| `tot_verhang` > 1 mm of leeg→gevuld | 89 (5 leeg→gevuld, 8 > 1 cm) | 4 (alle > 1 cm) | 250 (46 leeg→gevuld, 96 > 1 cm) |

Zonder de drempel (alleen p11, p75 en p63, de duidelijke fouten) verandert in geen van de drie
databases een gekozen profiel; dan gaat het om richting en debiet van enkele lijnen, lijnen met
debiet 0 en `tot_verhang` op tientallen hydrovakken.

Bestaande tests in de repo die met het herstel een andere verwachte uitkomst krijgen (overleg
nodig): `tests/test_gradient_graph.py::TestHerverdelingHuidigGedrag` (beide tests, punt 11) en
`tests/test_herverdelen_naar_rato.py::test_twee_lijnen_achter_een_zijtak_krijgen_nul` (punt 63).
De overige tests in `test_gradient_graph.py`, `test_herverdelen_naar_rato.py` en
`test_correct_flow.py` blijven groen. De referentie van de kleine testset is niet gedraaid.

## Samenvatting

- **11/116 (lijnnummer -1):** fout. De laatste lijn van elk netwerk wordt tegen 3Di in gelegd.
  Klein effect in Bergermeer en Oudorp (0 profielen, < 1 mm verhang; in Oudorp wel 2 hydrovakken
  op debiet 0); in Geestmerambacht een primaire lijn en 39 hydrovakken zonder `tot_verhang`. 116
  heeft geen effect. Herstellen; opnieuw doorrekenen waar de query "mogelijk geraakt" geeft en de
  lijn op een hoofdtak ligt.
- **63 (debiet precies 0):** fout. Na herberekening met de huidige code 10/2/54 hydrovakken op 0
  (geleverd: 2/2/8). Geen profielwijziging, wel `tot_verhang` op 10/1/30 hydrovakken via de
  richting. Herstellen; opnieuw doorrekenen waar `debiet = 0` voorkomt.
- **66 (waarschuwing):** ontbrekende melding; op de drie databases niet opgetreden (geen leeg
  debiet). Herstellen, niet opnieuw doorrekenen.
- **75 (debiet precies 0 tegen de boom in):** fout; 0 komt uit de import (20/10/1 hydrovakken).
  Alleen effect op de richting van lijnen met (bijna) nul debiet: `tot_verhang` op 5/4/0
  hydrovakken. Herstellen, niet opnieuw doorrekenen voor de profielen.
- **68 (snappen):** beperking; niet te meten omdat de drie databases al gesnapt zijn. 1-3
  kandidaten per database met de query; niet opnieuw doorrekenen.
- **Drempel in `re_distribute_flow`:** waarschijnlijk bedoeld als 3 → 2 → 1, maar een
  heuristiek. Grootste effect van allemaal: 5 (Bergermeer) en 23 (Geestmerambacht) andere
  gekozen profielen. Eerst beslissen met de opdrachtgever; zo ja, die twee gebieden opnieuw
  doorrekenen.
- **Fase 3 en "extra eindpunten" in `force_direction`:** zonder effect bij de huidige aanroepen
  resp. dode code; opruimen, niet opnieuw doorrekenen.
- **74:** geen effect (al gemeten, opnieuw bevestigd).
- Niet te bepalen: of de drempelwijziging een betere uitkomst geeft, wat de "extra eindpunten"
  hadden moeten doen, en of de losse eindpunten uit punt 68 door het snappen komen. De geleverde
  databases van Bergermeer en Geestmerambacht zijn met een andere versie of andere instellingen
  doorgerekend dan de huidige code; de impactcijfers gelden voor een herberekening.
