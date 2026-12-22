# Uitkomst ticket #41: onderzoek impact verhang

Branch `onderzoek-impact` (PR #38). Er is niets gewijzigd in de repo. Scripts, een herstelde kopie van de code en de kopieën van de databases staan in
een werkmap buiten de repo:

| Bestand | Wat |
|---|---|
| `cur/legger`, `fix/legger` | kopie van de huidige code en de herstelde kopie (alleen `core/calc_gradient.py` verschilt) |
| `run.py` | draait `calc_gradient` (huidig of hersteld) op een verse kopie en schrijft per rij `geselecteerd` de uitkomst naar json |
| `vergelijk.py`, `analyse.py` | vergelijkt huidig met hersteld; probeert verschillende keuzes voor de startknopen uit en meet de recursiediepte |
| `run_na_herverdelen.py` | draait eerst "debieten herverdelen" met de huidige code (`change_flow_direction=True`) en daarna dezelfde vergelijking |
| `test_voorbeelden.py` | kleine voorbeelden voor #65 (keten van 3) en #67 (ketens van 900 tot 5000) |
| `testset05.py` | kleine testset tot en met stap 05, voor het verschil in de referentie |
| `qgis_null.py` | laadt de view `hydroobjects_selected_legger` in QGIS met de stijl `totaal_verhang.qml` en kijkt wat er met de tekst `'NULL'` gebeurt |
| `query65.sql`, `diepte_snippet.py` | de query en het consolescript voor de klant (zie hieronder) |

**Uitgangssituatie van de drie databases.** In alle drie staat `geselecteerd.tot_verhang` overal op een echte NULL (Bergermeer 1576 rijen, Oudorp 221, Geestmerambacht 5304). In deze bestanden is "verhang berekenen" dus nooit gedraaid, of de waarden zijn later leeggemaakt. Er is daarom geen opgeslagen uitkomst om na te rekenen. De impact is bepaald door de stap op kopieën te draaien, één keer met de huidige en één keer met de herstelde code: (a) op de database zoals die is opgeslagen, en (b) na een nieuwe "debieten herverdelen" met de huidige code.

**Waar `tot_verhang` terechtkomt** (vastgesteld met grep op de hele plugin, `external/` niet meegeteld):
- `geselecteerd.tot_verhang`, dat in de view `hydroobjects_selected_legger` terugkomt als `totaal_verhang` (`db/legger_views.py:161`);
- de kaartlaag "Opstuwing/Totale opstuwing" (`gui/map_layers.py:186-191`, stijl `layer_styles/legger/totaal_verhang.qml`, klassen op `totaal_verhang*100`).

`tot_verhang` komt **niet** voor in de DAMO-export (`db/legger_views.py:200-238`, `db/export_to_demo_gpkg.py:71-89`; daar staan alleen `afvoerverhang` en `inlaatverhang` per hydrovak). Het komt ook niet voor in de norm-toets of de profielkeuze: de norm van 4 cm/km in `gui/qt_models/legger_tree.py:213-235` en de kleuren in `gui/views/legger_network_variants.py` gebruiken `varianten.verhang` per hydrovak, en `automatic_fill_legger` en de datacontrole lezen `tot_verhang` niet. "Verhang berekenen" is stap 06, ná het kiezen van de profielen. Wat het ticket zegt ("raakt de DAMO-export") klopt dus niet. Een andere uitkomst van `tot_verhang` verandert geen gekozen profiel en geen export, alleen wat de kaartlaag laat zien.

---

## 65: `tot_verhang` onderschat bij een omgekeerde lijn in een keten

### Nu
`calc_gradient_for_network` (`core/calc_gradient.py:82`) haalt de startknopen op met `network.graph.get_startnodes()`, dus in de standaardmodus `3di` (`core/network.py:590`). Daarna loopt de berekening stroomopwaarts met de richting uit de database (`DEBIET_DB`, `core/calc_gradient.py:64-65, 83`). Na het herverdelen hebben omgedraaide lijnen in de database een debiet van ±1e-07 met het andere teken dan in 3Di. Op zo'n plek is een knoop zonder uitstroom in 3Di een startknoop, terwijl hij in de database gewoon doorstroomt. Het hydrovak dat daar uitkomt begint dan op 0. Omdat bij meer routes de laagste waarde blijft staan (`core/calc_gradient.py:57-61`), wint die te lage waarde.

Er is één belangrijke beperking: **zijn er handmatige eindpunten (`eindpunt_geselecteerd`), dan geeft `get_startnodes` alleen die terug, welke modus er ook wordt gevraagd** (`core/network.py:609-610`). De fout speelt dus alleen in gebieden zonder handmatige eindpunten. Dit gedrag zit erin sinds commit `d5504be` (24-11-2023, "fix verhang berekening").

Nagerekend met `test_voorbeelden.py`: een keten van drie lijnen van 1000 m met 2 cm/km, waarvan de middelste in 3Di is omgekeerd. De huidige code geeft {1: 0,02; 2: 0,04; **3: 0,02**} en de herstelde code {1: 0,02; 2: 0,04; 3: 0,06}.

### Bedoeld
Het verhang telt door langs de hele route, van het benedenstroomse eindpunt stroomopwaarts, in één en dezelfde stroomrichting. Zie `docs/berekeningen/verhang.md` ("telt het verhang ... op langs het netwerk, van het benedenstroomse eindpunt stroomopwaarts"; het verschil in modus staat daar onder "Bekende aandachtspunten") en de docstring van `calc_and_set_tot_verhang` (bovenstrooms bepaald met `DEBIET_DB`). De startknopen horen dus ook in modus `db` te worden bepaald.

### Fout?
Ja. Het hydrovak waar de omgekeerde lijn op aansluit krijgt systematisch een te lage waarde, en alle hydrovakken die daarboven liggen ook.

### Herstelvoorstel
```diff
--- a/core/calc_gradient.py
+++ b/core/calc_gradient.py
-from legger.core.network import Network
+from legger.core.network import Definitions, Network
@@ def calc_gradient_for_network(network: Network):
-    for start_node in network.graph.get_startnodes():
+    for start_node in network.graph.get_startnodes(modus=Definitions.DEBIET_DB):
         for start_line in start_node.inflow(modus=start_node.DEBIET_DB):
```
De handmatige startknopen worden in `Graph.__init__` nog bepaald als `outflow_node()` in modus 3Di. In de drie databases heeft geen enkel handmatig eindpunt een databasedebiet met een ander teken dan het 3Di-debiet (0 van 8 en 0 van 3, ook na opnieuw herverdelen). Dat laat het voorstel daarom buiten beschouwing.

Test voor het herstel: de keten van drie hierboven (zie `test_voorbeelden.py`). Hij past naast `tests/test_gradient_graph.py`, met een eigen opbouw, want `tests/netwerk_opbouw.py` zet `debiet_3di` gelijk aan `debiet`.

**Gevolg voor de referentie:** in de kleine testset (zonder handmatige eindpunten) krijgen 30 van de 53 rijen in `geselecteerd` een andere waarde: 29 rijen 1 cm meer en 1 rij 4 cm meer. `tests/test_keten.py` faalt dan op `06_verhang_berekenen/geselecteerd.jsonl` en `hydroobjects_selected_legger.jsonl`. Volgens AGENTS.md mag de referentie alleen na overleg worden bijgewerkt, in een eigen commit.

### Impact (aantal rijen in `geselecteerd` met een andere `tot_verhang`, hersteld min huidig)

| Database | Handmatige eindpunten | Startknopen 3Di / db | Zoals opgeslagen | Na opnieuw herverdelen |
|---|---|---|---|---|
| Bergermeer_check_wim | 8 | 8 / 8 (alleen de handmatige) | 0 van 1576 | 0 van 1576 |
| legger_Oudorp_leeg | 0 | 10 / 6 | **1 van 221**: hydrovak 1159492, van 0,00002 naar 0,135 m (+13,5 cm) | hetzelfde: 1 van 221, +13,5 cm |
| legger_gga_20250716 | 3 | 3 / 3 (alleen de handmatige) | 0 van 5304 | 0 van 5304 |

- Oudorp: max = mediaan = 0,135 m, en de waarde gaat omhoog. Het gaat om een categorie-2-hydrovak (73 m) dat uitkomt op knoop 143, waar lijn 363765 in 3Di −0,0003 heeft en in de database +1e-07. Van de vier knopen die alleen in 3Di startknoop zijn, heeft alleen deze een hydrovak dat er in de database op uitkomt. De andere drie hebben geen gevolg.
- Norm-toets en gekozen profiel: **niet geraakt**. `tot_verhang` wordt daar niet gebruikt (zie boven). Het verschil is alleen te zien op de kaartlaag "Totale opstuwing": hydrovak 1159492 valt daar nu in de klasse 0-10 cm en hoort in 10-20 cm.
- Bergermeer en Geestmerambacht: geen effect, omdat de handmatige eindpunten voorgaan.

### Query voor de klant
Draai deze query in de leggerdatabase, bijvoorbeeld met DB Manager in QGIS. Hij gebruikt `graph_lines` van de laatste "debieten herverdelen", net als de berekening zelf. Komt er geen rij terug, dan speelt #65 niet. Elke rij is een knoop waar de berekening nu ten onrechte op 0 begint, met de hydrovakken die daar beginnen. Alles wat daarboven ligt, kan te laag zijn.
```sql
WITH l AS (
    SELECT g.hydro_id, g.startnode_id AS s, g.endnode_id AS e, h.debiet_3di AS q3, h.debiet AS qd
    FROM graph_lines g
    JOIN hydroobject h ON h.id = g.hydro_id
    JOIN kenmerken k ON k.hydro_id = h.id
),
knopen AS (SELECT s AS n FROM l UNION SELECT e FROM l),
bron_3di AS (SELECT CASE WHEN q3 IS NULL OR q3 >= 0 THEN s ELSE e END AS n FROM l),
bron_db AS (SELECT CASE WHEN qd IS NULL OR qd >= 0 THEN s ELSE e END AS n FROM l),
start_3di AS (SELECT n FROM knopen WHERE n NOT IN (SELECT n FROM bron_3di)),
start_db AS (SELECT n FROM knopen WHERE n NOT IN (SELECT n FROM bron_db))
SELECT * FROM (
    SELECT
        n AS knoop,
        (SELECT group_concat(hydro_id) FROM l
          WHERE (e = n AND (qd IS NULL OR qd >= 0)) OR (s = n AND qd < 0)) AS hydrovakken_ten_onrechte_op_0
    FROM start_3di
    WHERE n NOT IN (SELECT n FROM start_db)
      -- met handmatige eindpunten gebruikt de berekening alleen die; dan speelt dit niet
      AND (SELECT count(*) FROM hydroobject WHERE eindpunt_geselecteerd) = 0
)
WHERE hydrovakken_ten_onrechte_op_0 IS NOT NULL;
```
Getest: Oudorp geeft `143 | 1159492`, de kleine testset geeft drie knopen (1526240, 1440786, 798448), Bergermeer en Geestmerambacht geven niets.

### Advies
Opnieuw doorrekenen hoeft niet. De gekozen profielen en de DAMO-export veranderen niet. Alleen in gebieden **zonder** handmatige eindpunten waar de query rijen geeft, en waar iemand de kaartlaag "Totale opstuwing" heeft gebruikt om te beoordelen, is het zinvol "verhang berekenen" opnieuw te draaien nadat het herstel er is. Die stap duurt enkele seconden en schrijft alleen `tot_verhang` en de koppeling van de duikers.

---

## 67: `RecursionError` bij een lange route

### Nu
`calc_and_set_tot_verhang` roept zichzelf aan voor elk bovenstrooms hydrovak (`core/calc_gradient.py:65-66`), dus één Python-frame per hydrovak in de route. De standaardlimiet van Python is 1000 (gemeten in de pixi-omgeving). Gemeten met `test_voorbeelden.py`: ketens van 900 en 990 hydrovakken lukken, ketens van 1200 en 5000 geven `RecursionError`. Gaat het mis, dan breekt `calc_gradient` af vóór de `UPDATE`. Het venster meldt dan "fout bij berekenen van de opstuwing: ..." (`gui/views/calculating_profiles.py:670-675`). Er komt dan geen verkeerde waarde in de database, maar de oude `tot_verhang` blijft staan. De koppeling van de duikers is op dat moment al opgeslagen.

### Bedoeld
De berekening werkt bij elke lengte van het netwerk.

### Fout?
Het is een zwakke plek, maar het gaat in de praktijk niet mis. De diepste route die de berekening werkelijk doorloopt (recursiediepte, in hydrovakken, gemeten met `analyse.py`):

| Database | Hydrovakken | Zoals opgeslagen | Na opnieuw herverdelen | Met herstel #65 |
|---|---|---|---|---|
| Bergermeer_check_wim | 1726 | 67 | 70 | 67 / 70 |
| legger_Oudorp_leeg | 297 | 55 | 55 | 55 |
| legger_gga_20250716 | 6173 | 152 | 162 | 152 / 162 |
| kleine testset | 64 | 31 | | 33 |

Zelfs Geestmerambacht, het grootste gebied, blijft ruim zes keer onder de limiet. Ook als alle eindpunten worden gebruikt in plaats van alleen de handmatige, wordt de route niet langer dan 162. Niet nagegaan: hoeveel frames QGIS op Windows al gebruikt voordat de knop de berekening start, en of QGIS daar een andere limiet zet. De marge maakt dat in de praktijk niet uit.

### Herstelvoorstel
Gebruik een eigen stapel in plaats van recursie, in dezelfde volgorde:
```diff
 def calc_and_set_tot_verhang(network, line, tot_verhang, target_level, category=None):
-    line_target_level = line.target_level
-    if target_level != line_target_level:
-        tot_verhang = 0
-    ...
-    line.tot_verhang = tot_verhang
-    upstream_node = line.inflow_node(modus=line.DEBIET_DB)
-    for line_upstream in upstream_node.inflow(modus=line.DEBIET_DB):
-        calc_and_set_tot_verhang(network, line_upstream, tot_verhang, line_target_level)
+    stapel = [(line, tot_verhang, target_level)]
+    while stapel:
+        line, tot_verhang, target_level = stapel.pop()
+        line_target_level = line.target_level
+        if target_level != line_target_level:
+            tot_verhang = 0
+        ...  # verhang en duikers optellen, ongewijzigd
+        if line.tot_verhang is not None and line.tot_verhang <= tot_verhang:
+            continue
+        line.tot_verhang = tot_verhang
+        upstream_node = line.inflow_node(modus=line.DEBIET_DB)
+        for line_upstream in reversed(upstream_node.inflow(modus=line.DEBIET_DB)):
+            stapel.append((line_upstream, tot_verhang, line_target_level))
```
De volledige versie staat in `fix/legger/core/calc_gradient.py` in de werkmap. Op Bergermeer (889 waarden) en Geestmerambacht (2393 waarden) geeft hij exact dezelfde uitkomst als de recursieve versie: daar zijn de startknopen gelijk, omdat de handmatige eindpunten voorgaan. `tests/test_gradient_graph.py` blijft groen. Test voor het herstel: een keten van 1200 hydrovakken geeft 24,00 m in plaats van een `RecursionError` (`test_voorbeelden.py`).

### Impact
Geen, in alle drie de databases. De stap mislukt niet en de uitkomst blijft gelijk.

### Query voor de klant
Met SQL is het niet goed na te gaan, want de diepte hangt af van de volgorde waarin de berekening de route doorloopt. Plak daarom in de Python-console van QGIS, met de plugin geladen, het script `diepte_snippet.py` uit de werkmap. Vul bij `pad` het pad van de database in. Het doet dezelfde berekening zonder recursie en drukt de diepste route af. Getest: 67, 55 en 152 voor de drie databases, gelijk aan de meting hierboven. Het eenvoudigste signaal blijft wel de foutmelding "maximum recursion depth exceeded" bij "verhang berekenen".

### Advies
Opnieuw doorrekenen: nee. Het herstel is alleen voor de robuustheid.

---

## `tot_verhang='NULL'` (tekst in plaats van een lege waarde)

### Nu
`core/calc_gradient.py:111` zet eerst `UPDATE geselecteerd SET tot_verhang='NULL'`. Dat is de tekst `NULL`. Daarna krijgen alleen de bereikte hydrovakken een getal. Een rij die niet bereikt wordt, houdt de tekst. Dit zit erin sinds `d5504be` (24-11-2023).

### Bedoeld
Een hydrovak zonder uitkomst krijgt een lege waarde (NULL), net als een hydrovak zonder rij in `geselecteerd`. De kolom is gedefinieerd als `Float` (`db/legger.py:398`).

### Fout?
Ja. Het type in de kolom klopt niet. De gevolgen zijn klein maar wel te zien (zie Impact).

### Herstelvoorstel
```diff
-    con_legger.execute("UPDATE geselecteerd SET tot_verhang='NULL'")
+    con_legger.execute("UPDATE geselecteerd SET tot_verhang=NULL")
```
Daarna is in de herstelde kopie elke `'NULL'` een echte NULL en blijven alle getallen gelijk. Test voor het herstel: na `calc_gradient` geeft `SELECT count(*) FROM geselecteerd WHERE typeof(tot_verhang) = 'text'` 0.

### Impact

Aantal rijen in `geselecteerd` met de tekst `'NULL'`:

| Database | Zoals opgeslagen | Na "verhang berekenen" met de huidige code | Na opnieuw herverdelen en "verhang berekenen" |
|---|---|---|---|
| Bergermeer_check_wim | 0 | **687 van 1576 (44%)** | 113 |
| legger_Oudorp_leeg | 0 | 0 | 0 |
| legger_gga_20250716 | 0 | **2911 van 5304 (55%)** | 179 |
| kleine testset | | 0 | |

Gemeten wat er met de tekst gebeurt (`qgis_null.py`, Bergermeer na de huidige code):
- **Kaartlaag "Totale opstuwing":** QGIS ziet het veld als `float`. De waarde komt binnen als de tekst `'NULL'`, en de uitdrukking `totaal_verhang*100` geeft dan de fout "Cannot convert 'NULL' to double". Het label wordt ook leeg. Zo'n hydrovak valt in geen enkele klasse en ziet er dus uit als een lege waarde. Dat de lijn echt niet getekend wordt, kon ik headless niet controleren: de symboolcontrole gaf ook bij gewone getallen geen symbool terug.
- **Filteren en sorteren:** in SQLite is tekst groter dan elk getal. `"totaal_verhang" > 0.05` geeft in QGIS 1078 objecten, waarvan 692 met de tekst `'NULL'` en maar 386 echte getallen boven 5 cm. `SELECT max(tot_verhang)` geeft `'NULL'` en `maximumValue` in QGIS geeft NULL. `"totaal_verhang" IS NULL` vindt deze rijen juist niet. Een gebruiker die op "meer dan x cm opstuwing" selecteert, krijgt dus alle niet-bereikte hydrovakken erbij.
- **DAMO-export:** geen effect, want het veld zit niet in de export.
- **Norm-toets en profielkeuze:** geen effect.

**Bijvangst (buiten dit ticket, nog geen ticket gemaakt):** het grote aantal niet-bereikte rijen in Bergermeer en Geestmerambacht komt door de handmatige eindpunten. De berekening start alleen daar, en wat in de databaserichting naar een ander eindpunt stroomt, krijgt geen waarde. In de opgeslagen databases zijn dat hydrovakken met echt debiet: in Geestmerambacht 548 primaire en in totaal 147 m³/s aan |debiet|. Na opnieuw herverdelen met de huidige code blijven er 113 en 179 rijen over, waarvan 54 en 82 met |debiet| ≤ 1e-6 en 4 en 16 primair. Of de berekening ook vanaf de andere eindpunten moet starten, is een inhoudelijke keuze. Starten vanaf alle eindpunten in de databaserichting maakt na herverdelen alles bereikbaar, maar verlaagt in Geestmerambacht ook 248 bestaande waarden (max 4,2 cm, mediaan 1,4 cm) en in Bergermeer 1 waarde (6,5 cm). Voorstel: een `follow-up`-ticket.

### Query voor de klant
```sql
-- aantal rijen met de tekst 'NULL'
SELECT count(*) FROM geselecteerd WHERE typeof(tot_verhang) = 'text';
-- herstel in de eigen database, zonder opnieuw te rekenen
UPDATE geselecteerd SET tot_verhang = NULL WHERE typeof(tot_verhang) = 'text';
```
`WHERE tot_verhang = 'NULL'` werkt ook (gecontroleerd: 687 in Bergermeer), maar `typeof` is eenduidiger.

### Advies
Opnieuw doorrekenen: nee. De getallen zijn juist. Wie op de kaart of met een filter op `totaal_verhang` heeft geselecteerd, kan beter de `UPDATE` hierboven draaien, of na het herstel "verhang berekenen" opnieuw draaien.

---

## 77, 80, 74 (al gemeten in PR #38)
Zie `docs/plannen/bevindingen.md:24-27`. Bij 77 koppelen de oude en de nieuwe code dezelfde duikers. Bij 80 zijn er geen handmatige profielen zonder overdiepte. Bij 74 gaven vijf runs met de oude code per database steeds dezelfde uitkomst, gelijk aan die van de nieuwe code. Voor `tot_verhang` heeft geen van de drie effect, dus hier hoeft niets opnieuw te worden doorgerekend.

---

## Samenvatting
- **`tot_verhang` raakt alleen de kaartlaag "Totale opstuwing"**, niet de norm-toets, niet de profielkeuze en niet de DAMO-export. Wat het ticket over de export zegt, klopt niet.
- **65 is een fout**, maar speelt alleen in gebieden zonder handmatige eindpunten. In Oudorp krijgt 1 van de 221 hydrovakken een andere waarde (+13,5 cm). In Bergermeer en Geestmerambacht is het effect 0. Het herstel is één regel. Het verandert de referentie van de kleine testset (30 van de 53 rijen, +1 tot +4 cm), dus dat vraagt overleg.
- **67 gaat in de praktijk niet mis.** De diepste route is 55 tot 162 hydrovakken, tegen een limiet van ongeveer 1000. Een versie zonder recursie geeft dezelfde uitkomst.
- **`'NULL'` is een fout in het type.** Na de stap met de huidige code staat de tekst in 687 rijen in Bergermeer en 2911 in Geestmerambacht (113 en 179 na opnieuw herverdelen). Een filter als "> x cm" pakt die rijen mee. Een `UPDATE` lost het op zonder opnieuw te rekenen.
- **Opnieuw doorrekenen is niet nodig** voor de uitgevoerde gebieden. In de drie aangeleverde databases is "verhang berekenen" nooit opgeslagen (overal NULL).
- **Bijvangst:** met handmatige eindpunten krijgt een flink deel van de hydrovakken geen `tot_verhang`. Dat is een inhoudelijke vraag; voorstel: een follow-up-ticket.
