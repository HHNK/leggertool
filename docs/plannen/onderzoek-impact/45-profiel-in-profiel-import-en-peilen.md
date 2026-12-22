# Uitkomst #45: profiel in profiel, import en peilen

Onderzocht op branch `onderzoek-impact` (PR #38), alleen lezend. Databases gekopieerd naar
een werkmap buiten de repo; scripts en uitvoer staan in
een werkmap buiten de repo (`p138_orm.py`,
`p138_qgis.py`, `p_docstring.py`, uitvoer in `p_docstring.out`). Er is niets in de repo of op
GitHub gewijzigd.

Databases: Bergermeer (`Bergermeer_check_wim.sqlite`, 1.726 hydrovakken), Oudorp
(`legger_Oudorp_leeg.sqlite`, 297 hydrovakken), Geestmerambacht (`legger_gga_20250716.sqlite`,
6.173 hydrovakken).

Algemene uitgangssituatie:

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| rijen `profielen` | 94 (2 zonder hydrovak) | 69 (1 zonder hydrovak) | **0** |
| rijen `profielpunten` | 10.150 | 5.096 | 60.266 (1.145 profielen) |
| rijen `profielfiguren` (m / t) | 92 / 9.114 | 68 / 7.500 | 0 / 0 |
| kenmerken met `bron_diepte = 'meting'` | 70 | 54 | 0 |
| gekozen profielen (`geselecteerd`) | 1.576 | 221 | 5.304 |

Geestmerambacht heeft geen enkele rij in `profielen`, terwijl er wel 60.266 profielpunten zijn. Er
is daar dus geen gemeten diepte overgenomen en geen "profiel in profiel" gedraaid. Waarom de
import `profielen` leeg liet (lege `imp_gw_pro` of geen snijding met de hydrovakken) is zonder de
brondata niet te bepalen; de `imp_`-tabellen zijn na de import verwijderd. Dit valt buiten de
punten van dit ticket, maar verklaart waarom alle punten hieronder in Geestmerambacht 0 opleveren.

---

## 138: dubbele rijen in `profielfiguren`

### Nu

- `core/profile_match_a.py:485-537` (`doe_profinprof`) schrijft per **gemeten profiel** een rij
  `m` en per gemeten profiel **en** per variant van dat hydrovak een rij `t`. Heeft een hydrovak
  twee of drie gemeten profielen, dan krijgt elke variant twee of drie `t`-rijen met dezelfde
  `profid` (de variant-id) en eigen fit, verschuiving, overdiepte en overbreedte. Dat is de
  oorzaak van de "dubbele" rijen; ze zijn niet door een fout bij het wegschrijven ontstaan.
- Nagemeten: in elke variant is het aantal `t`-rijen exact gelijk aan het aantal `m`-rijen van het
  hydrovak (Bergermeer 6.789 van 6.789 combinaties, Oudorp 5.958 van 5.958).
- De lezers gaan uit van één rij per variant:
  - `db/legger_views.py:183`: de view `hydroobjects_selected_legger` koppelt met
    `LEFT OUTER JOIN profielfiguren p ON v.id = p.profid`. Een gekozen variant met k gemeten
    profielen geeft k rijen voor het hydrovak.
  - `db/legger.py:416`: het ORM-model zegt dat `profid` de primaire sleutel is. Daardoor voegt
    SQLAlchemy de rijen met dezelfde `profid` samen: `variant.figuren` heeft in alle 1.881
    (Bergermeer) en 1.326 (Oudorp) gevallen precies één element, en dat is steeds de eerste rij in
    de volgorde van SQLite (rowid; de query heeft geen `ORDER BY`, dus dat is niet gegarandeerd).
  - `gui/views/legger_network_tree.py:110` en `gui/views/legger_network_variants.py:205` tonen
    als score `figuren[0].t_fit`, dus de fit tegen het eerst opgeslagen gemeten profiel; de andere
    gemeten profielen zijn onzichtbaar.
  - `gui/qt_models/legger_tree.py:223`: de achtergrondkleur in de boom hangt af van
    `score >= 0.98`.
- Wat de gebruiker ziet:
  - Kaartlagen op `hydroobjects_selected_legger`: in QGIS (nagebootst met `p138_qgis.py`, dezelfde
    bron-URI als `gui/map_layers.py:367`) heeft de laag 1.748 features voor 1.726 hydrovakken en
    maar 1.726 verschillende feature-id's (Oudorp 308 / 297 / 297). QGIS neemt `id` als sleutel;
    twee features met hetzelfde feature-id kan selecteren en identificeren onbetrouwbaar maken
    (niet in de QGIS-interface uitgeprobeerd).
  - De lijnen liggen op elkaar en tekenen in alle lagen gelijk, op één na: alleen "gekozen
    overbreedte totaal [m]" (`layer_styles/legger/overbreedte_totaal.qml`) gebruikt een kolom uit
    `profielfiguren` (`overbreedte_links/rechts`). Door punt 64 is die nu overal 0, dus nu zie je
    niets. Na herberekenen met de herstelde code (punt 64) krijgen dubbele rijen verschillende
    overbreedtes en tekent de laag voor die hydrovakken twee lijnen met verschillende breedte op
    elkaar. De laag "overdiepte [m]" rekent met `diepte - geselecteerde_diepte` uit `kenmerken`
    en varianten, niet met `t_overdiepte`.
  - De DAMO-export (`hydroobj_sel_export_damo`) heeft `SELECT DISTINCT` en geen kolommen uit
    `profielfiguren`, en geeft daardoor wel één rij per hydrovak. Geen effect op de export.
- Wat wordt gekozen: de score kiest niets automatisch (`t_fit` komt in `core/` niet voor); hij is
  alleen informatie en kleur voor de gebruiker die handmatig kiest.

### Bedoeld

Eén score per variant die rekening houdt met alle gemeten profielen van het hydrovak, en één rij
per hydrovak in de view. Welke samenvatting bedoeld is (de slechtste fit, het gemiddelde, of de
fit per gemeten profiel naast elkaar tonen) staat nergens vastgelegd; dat is een keuze voor de
opdrachtgever. De voor de hand liggende keuze is de slechtste fit (minimum), omdat het profiel
dan in elk gemeten profiel minstens zo goed past als de getoonde score.

### Fout?

Ja, in de lezers. Het wegschrijven van een rij per gemeten profiel is bewust ("Er kunnen meerdere
gemeten profielen per hydrovak zijn", `core/profile_match_a.py:78`). De view telt hydrovakken
dubbel en het ORM-model toont willekeurig de fit tegen één gemeten profiel.

### Herstelvoorstel (schets, niet toegepast)

View: per variant één rij nemen, die met de laagste fit (window-functies worden al gebruikt in
`vul_queries`, dus SpatiaLite in QGIS ondersteunt ze):

```diff
--- db/legger_views.py
-            LEFT OUTER JOIN profielfiguren p ON v.id = p.profid;
+            LEFT OUTER JOIN (
+                SELECT * FROM (
+                    SELECT pf.*, row_number() OVER (PARTITION BY pf.profid ORDER BY pf.t_fit, pf.rowid) AS nr
+                    FROM profielfiguren pf WHERE pf.type_prof = 't'
+                ) WHERE nr = 1
+            ) p ON v.id = p.profid;
```

Score in het leggerscherm: niet `figuren[0]` maar het minimum over alle rijen. Omdat het ORM-model
de rijen samenvoegt, moet ook de sleutel anders, bijvoorbeeld:

```diff
--- db/legger.py
-    profid = Column(String(16), ForeignKey(Varianten.__tablename__ + ".id"), primary_key=True, index=True)
+    profid = Column(String(16), ForeignKey(Varianten.__tablename__ + ".id"), primary_key=True, index=True)
+    coord = Column(String(), primary_key=True)   # samen uniek: één rij per gemeten profiel
--- gui/views/legger_network_tree.py  (en gelijk in legger_network_variants.py)
-            score = "{0:.2f}".format(figuren[0].t_fit) if len(figuren) > 0 else None
+            score = "{0:.2f}".format(min(f.t_fit for f in figuren)) if len(figuren) > 0 else None
```

Nagaan bij uitvoering: `db/sqlalchemy_add_columns.py` (`create_and_upgrade`) mag een gewijzigde
sleutel niet als schema-afwijking melden; anders de score met een losse SQL-query
(`SELECT min(t_fit) ... WHERE profid = ?`) ophalen en het model laten staan. De keuze minimum
tegenover iets anders hoort bij de opdrachtgever.

### Impact (per database, met aantallen)

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| varianten met meer dan één `t`-rij | 1.881 (444 met drie) | 1.326 (216 met drie) | 0 |
| hydrovakken waar dat speelt | 18 | 12 | 0 |
| hydrovakken dubbel in `hydroobjects_selected_legger` | 18 (22 extra rijen; 1.748 i.p.v. 1.726) | 9 (11 extra rijen; 308 i.p.v. 297) | 0 |
| varianten waar de getoonde score niet het minimum is | 629 | 448 | 0 |
| varianten met fit-verschil tussen de gemeten profielen > 0,1 | 701 (grootste 0,62) | 206 (grootste 0,67) | 0 |
| **gekozen** varianten waarvan de boomkleur (score ≥ 0,98) afhangt van welk profiel | 4 | 0 | 0 |

De vier in Bergermeer (hydrovak, variant, fit per gemeten profiel, getoonde score):
140715 `140715_0.60-2` [0,876; 1,0] toont 0,876; 140729 `140729_0.30-1` [0,968; 1,0; 1,0] toont
0,968; 1462560 `1462560_0.50-1` [0,984; 0,898] toont 0,984; 349936 `349936_0.70-1` [0,873; 0,986]
toont 0,873.

### Query voor de klant

```sql
-- hydrovakken die in de view dubbel staan
SELECT id, count(*) AS rijen FROM hydroobjects_selected_legger GROUP BY id HAVING count(*) > 1;

-- gekozen varianten met meer dan één gemeten profiel: getoonde score (eerste rij) naast min en max
SELECT g.hydro_id, g.variant_id, count(*) AS gemeten_profielen,
       (SELECT t_fit FROM profielfiguren p2 WHERE p2.profid = g.variant_id AND p2.type_prof = 't'
        ORDER BY p2.rowid LIMIT 1) AS getoonde_score,
       min(p.t_fit) AS laagste_fit, max(p.t_fit) AS hoogste_fit
FROM geselecteerd g
JOIN profielfiguren p ON p.profid = g.variant_id AND p.type_prof = 't'
GROUP BY g.hydro_id, g.variant_id
HAVING count(*) > 1;
```

### Advies (opnieuw doorrekenen ja/nee)

Nee. De gegevens in `profielfiguren` zijn goed; het herstel zit in de view en het scherm en werkt
zodra de database opnieuw wordt geopend (`create_legger_views` draait bij het openen,
`gui/views/polder_selection.py:316`). Wel de vier gekozen profielen in Bergermeer (en in het
algemeen de 18 en 9 hydrovakken) laten nakijken: daar heeft de gebruiker bij het kiezen de fit
tegen maar één van de gemeten profielen gezien.

---

## 136: diepte uit een profiel dat daarna wordt weggegooid (`vul_queries`)

### Nu

`db/read_data_and_make_leggerdatabase.py:458-472` vult `kenmerken.bodemhoogte`,
`kenmerken.diepte` (= streefpeil − laagste `Z1`-punt van alle profielen van het hydrovak) en
`kenmerken.bron_diepte = 'meting'`. Pas daarna (`:474-489`) worden de punten verwijderd van elk
profiel waarvan één meting (`prw_id`, dus `Z1` of `Z2` apart) minder dan vier punten heeft; dan
gaan **alle** punten van dat profiel weg, ook een volledige `Z1`-meting als alleen `Z2` te kort is.
Gevolg:

- `kenmerken.diepte` en `kenmerken.bodemhoogte` kunnen komen uit een profiel dat in de database
  geen punten meer heeft, met `bron_diepte = 'meting'`.
- Zo'n profiel doet niet mee aan "profiel in profiel" (het heeft geen `Z1`-punten meer).

Waar de kolom wordt gebruikt: `kenmerken.diepte` begrenst de diepte van de varianten
(`core/theoretical_profiles.py:832-835`, 1,2 × gemeten diepte, en de categoriegrens via
`hydroobjects_kenmerken`), het automatisch vullen (`core/automatic_fill_legger.py:130` en `:469`:
leggerdiepte ≤ gemeten diepte), de overdiepte in de boom (`gui/views/legger_network_tree.py:106`),
de kaartlaag "overdiepte [m]" en het venster voor een eigen profiel (`gui/views/input_widget.py:288`).

Het huidige gedrag is vastgelegd in `tests/test_import_vullen.py:256-257` (hydrovak H2 krijgt de
diepte uit profiel 20, waarvan de punten daarna weg zijn).

### Bedoeld

De punten-eis van vier is er om onbruikbare metingen weg te laten. Dan hoort de gemeten diepte ook
alleen uit bruikbare profielen te komen: eerst verwijderen, dan de diepte bepalen. Of bij een te
korte `Z2`-meting ook de `Z1`-meting weg moet, is niet vastgelegd; voor de diepte en voor
"profiel in profiel" wordt alleen `Z1` gebruikt.

### Fout?

Ja, een volgordefout in de import (diepte en punten zijn onderling niet consistent). In de drie
databases heeft hij geen gevolg gehad (zie Impact). Het weggooien van een heel profiel bij een te
korte `Z2`-meting is een keuze die de opdrachtgever moet bevestigen; daarvan is de impact niet te
meten.

### Herstelvoorstel (schets, niet toegepast)

```diff
--- db/read_data_and_make_leggerdatabase.py, vul_queries
-        session.execute(text("""WITH max_diepte AS (...) UPDATE kenmerken SET (bodemhoogte, diepte, bron_diepte) ..."""))
-        session.commit()
-
-        # profielpunten met te weinig punten er uit
-        session = self.db.get_session()
-        session.execute(text("""WITH cnt AS (...) DELETE FROM profielpunten WHERE pro_pro_id IN (... count < 4)"""))
-        session.commit()
+        # eerst profielpunten met te weinig punten er uit, daarna de diepte uit de overgebleven punten
+        session.execute(text("""WITH cnt AS (...) DELETE FROM profielpunten WHERE pro_pro_id IN (... count < 4)"""))
+        session.execute(text("""WITH max_diepte AS (...) UPDATE kenmerken SET (bodemhoogte, diepte, bron_diepte) ..."""))
+        session.commit()
```

Optioneel (na besluit): alleen de te korte meting verwijderen (`WHERE (pro_pro_id, prw_id) IN ...`)
in plaats van het hele profiel. Beide wijzigen de vastgelegde uitkomst in
`tests/test_import_vullen.py:256-257` (H2 krijgt dan diepte en bodemhoogte uit de export); die
test alleen aanpassen na overleg.

### Impact (per database, met aantallen)

De import zelf is niet opnieuw te draaien (de `imp_`-tabellen zijn weg). Reconstructie uit de
database: een profiel waarvan alle punten zijn weggegooid, staat nog wel in `profielen` maar heeft
geen punten meer. En als de opgeslagen bodemhoogte uit een weggegooid profiel komt, verschilt die
van het laagste `Z1`-punt dat nu nog over is.

| | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|
| profielen zonder punten | 1 (PRO-JL-3823, **geen hydrovak**) | 0 | niet te bepalen (`profielen` leeg) |
| kenmerken `meting` waarvan bodemhoogte ≠ laagste overgebleven `Z1`-punt | 0 van 70 | 0 van 54 | 0 (geen `meting`) |
| idem voor diepte (met huidig streefpeil) | 0 van 70 | 0 van 54 | 0 |
| hydrovakken met een verkeerde gemeten diepte | **0** | **0** | **0** |

Het ene lege profiel in Bergermeer hangt aan geen hydrovak en telt dus nergens mee. In beide
databases heeft elke overgebleven meting minstens 4 punten (Oudorp zelfs minstens 20). Niet te
bepalen: hoeveel `Z1`-metingen verloren zijn gegaan doordat alleen de `Z2`-meting te kort was
(de weggegooide punten staan nergens meer), en welke versie van de importcode Bergermeer heeft
gemaakt.

### Query voor de klant

```sql
-- hydrovakken met diepte 'meting' die niet (meer) uit de overgebleven punten volgt
WITH md AS (
    SELECT pr.hydro_id, min(pp.iws_hoogte) AS bodemhoogte
    FROM profielpunten pp JOIN profielen pr ON pp.pro_pro_id = pr.pro_id
    WHERE pp.osmomsch = 'Z1' GROUP BY pr.hydro_id)
SELECT k.hydro_id, k.diepte, k.bodemhoogte, md.bodemhoogte AS bodemhoogte_uit_punten
FROM kenmerken k LEFT JOIN md ON md.hydro_id = k.hydro_id
WHERE k.bron_diepte = 'meting'
  AND (md.hydro_id IS NULL OR abs(k.bodemhoogte - md.bodemhoogte) > 0.000001);

-- profielen waarvan alle punten weg zijn (of die nooit punten hadden)
SELECT p.* FROM profielen p
WHERE NOT EXISTS (SELECT 1 FROM profielpunten pp WHERE pp.pro_pro_id = p.pro_id);
```

### Advies (opnieuw doorrekenen ja/nee)

Nee voor de drie databases: geen enkel hydrovak heeft een diepte uit een weggegooid profiel. Voor
andere gebieden de eerste query draaien; levert die rijen op, dan voor die hydrovakken de diepte
herstellen en de varianten opnieuw berekenen (de diepte begrenst de varianten). Het herstel in de
import geldt alleen voor nieuwe imports.

---

## Docstringpunten uit `core/profile_match_a.py`

Gemeten door alle paren gemeten profiel × variant opnieuw door de huidige `prof_in_prof` te halen
en door een geïnstrumenteerde kopie (`scripts/p_docstring.py`): 10.698 paren in Bergermeer, 7.500
in Oudorp. Geestmerambacht heeft geen gemeten profielen.

### a. `traject.find("1") > 0` mist een traject dat op de eerste stap begint

#### Nu

`core/profile_match_a.py:360` en `:366` testen met `> 0`. Staat de eerste `1` (of bij een niet
passend profiel de eerste `2`) op positie 0, dan wordt het midden van het traject niet berekend en
blijft de plek die van de lus (de eerste stap met het grootste oppervlak), dus de linkerrand van
het traject in plaats van het midden.

Wanneer dat kan: positie 0 is de eerste verschuiving met één stap
(`stap = (breedte gemeten + 2 × breedte theoretisch) / 200`). Een `1` daar vraagt dat het
theoretisch profiel na één stap al helemaal in het gemeten profiel past, dus ruwweg een gemeten
profiel dat ongeveer 200 keer zo breed is als de variant. Een `2` op positie 0 blijft alleen staan
als de eerste stap al het grootste oppervlak geeft; bij elke latere toename wordt hij `0`.

#### Bedoeld

`>= 0` (of `"1" in traject`): ook een traject vanaf de eerste stap krijgt zijn midden.

#### Fout?

Ja, maar alleen theoretisch. In alle 18.198 paren is het eerste teken van het traject `0`.

#### Herstelvoorstel (schets)

```diff
-    if traject.find("1") > 0:  # er zijn 1 tekens in traject
+    if "1" in traject:  # er zijn 1 tekens in traject
 ...
-    elif traject.find("2") > 0:  # er zijn trajecten met een kleiner oppervlak
+    elif "2" in traject:  # er zijn trajecten met een kleiner oppervlak
```

#### Impact

Bergermeer 0 van 10.698 paren, Oudorp 0 van 7.500, Geestmerambacht niet van toepassing. Met het
herstel verandert geen enkele plek.

#### Query voor de klant

Niet uit de database te halen (het traject wordt niet opgeslagen); alleen door herberekenen.

#### Advies

Niet opnieuw doorrekenen.

### b. Drie lijnstukken op de meetdiepte: stuk 1 en 2 in plaats van 0 en 2

#### Nu

`core/profile_match_a.py:393-396`: bestaat de doorsnede op de meetdiepte uit drie lijnstukken,
dan wordt de overbreedte links `delen[1]` en rechts `delen[2]`; de controle kijkt wel naar
`delen[0]` en `delen[2]`.

Uit de meetkunde: de doorsnede is het lijnstuk van het gemeten profiel op de meetdiepte min het
ene lijnstuk van het trapezium; dat geeft hooguit twee stukken. Drie stukken kunnen alleen door
afrondingsresten van GEOS ontstaan.

#### Bedoeld

Links het eerste en rechts het laatste stuk (`delen[0]` en `delen[-1]`).

#### Fout?

Waarschijnlijk wel (de controle en de toewijzing gebruiken andere stukken), maar de tak wordt niet
bereikt.

#### Herstelvoorstel (schets)

```diff
-                        linksover = delen[1].length
+                        linksover = delen[0].length
```

#### Impact

Aantal stukken op de meetdiepte, met de huidige code: Bergermeer 0 stukken in 4.957 paren, 2
stukken in 5.741, 3 stukken in **0**; Oudorp 0 stukken in 2.297, 2 stukken in 5.203, 3 stukken in
**0**. Geestmerambacht niet van toepassing.

#### Query voor de klant

Niet uit de database te halen; alleen door herberekenen.

#### Advies

Niet opnieuw doorrekenen.

### Bijvangst bij het nameten (buiten de punten van het ticket, niet verder onderzocht)

- **Plek een halve stap te ver naar rechts.** Teken i van het traject hoort bij verschuiving
  (i + 1) × stap, dus het midden van een reeks van a tot a + L − 1 ligt op
  (a + (L − 1)/2 + 1) × stap; de code rekent met (a + L/2 + 1) × stap
  (`core/profile_match_a.py:363` en `:368`). Dat is een halve stap (0,25 % van gemeten plus twee
  keer theoretische breedte) naar rechts. De fit verandert niet (die is vóór de plek bepaald);
  overdiepte en overbreedte links/rechts wel iets. Impact niet gemeten.
- **Gelijke oppervlakken met `==`.** `inter.area == maxopp` (`:348`) vergelijkt kommagetallen
  exact. Een andere volgorde van optellen (`wgem + wtheo + wtheo` tegenover `wgem + 2 * wtheo`)
  gaf in 4 van de 18.198 paren een andere plek, tot 0,47 m (Oudorp hydrovak 73657, variant
  `73657_0.85-2`). Alleen relevant voor profielen die nergens volledig passen.
- **Bergermeer: `profielfiguren` loopt achter op `varianten`.** 1.344 varianten in 56 hydrovakken
  met een gemeten profiel hebben geen `t`-rij (7 daarvan zijn gekozen); 7 van de 70 gekozen
  profielen in hydrovakken met een gemeten profiel hebben dus geen score. Waarschijnlijk zijn de
  varianten na "profiel in profiel" opnieuw berekend; niet nagegaan. Oudorp: 0.

---

## Punten 64, 73 en 76 (al gemeten in PR #38)

- **64** (overbreedte altijd 0 onder shapely 2): opgetreden in Bergermeer en Oudorp; na
  herberekenen 49 van 70 en 38 van 47 gekozen profielen met overbreedte. Geestmerambacht heeft geen
  gemeten profielen. Let op de wisselwerking met 138: na herberekenen tekent "gekozen overbreedte
  totaal [m]" voor 18 en 9 hydrovakken twee verschillende lijnen op elkaar, tenzij 138 eerst is
  hersteld. Sinds welke QGIS-versie shapely 2 wordt meegeleverd is in dit onderzoek niet
  vastgesteld.
- **73** (rijen kunnen ontbreken): oude en nieuwe code geven dezelfde rijen in Bergermeer en Oudorp.
- **76** (peilen niet afgeleid zonder ruimtelijke index): alle drie de databases hebben de index.

---

## Samenvatting

- **138** is een fout in de lezers, niet in de gegevens. `profielfiguren` heeft bewust een rij per
  gemeten profiel per variant, maar de view telt hydrovakken daardoor dubbel (Bergermeer 18,
  Oudorp 9, Geestmerambacht 0) en het scherm toont de fit tegen maar één gemeten profiel. Bij 4
  gekozen profielen in Bergermeer hangt de kleur in de boom af van welk profiel dat is. De
  DAMO-export klopt. Herstel in view en scherm; niet opnieuw doorrekenen. De keuze voor de
  samenvatting (minimum) ligt bij de opdrachtgever.
- **136** is een volgordefout in de import (diepte bepaald vóór het weggooien van korte profielen),
  maar zonder gevolg in de drie databases: 0 hydrovakken met een verkeerde gemeten diepte. Herstel
  geldt alleen voor nieuwe imports en wijzigt een vastgelegde test (overleg nodig).
- **Docstringpunten** (`find(...) > 0` en drie lijnstukken): kloppen als fout, maar komen in 18.198
  paren nergens voor; geen impact.
- **Geestmerambacht** heeft een lege tabel `profielen` (terwijl er 60.266 profielpunten zijn): geen
  gemeten diepte en geen "profiel in profiel". De oorzaak is zonder brondata niet te bepalen; voorstel
  voor een apart ticket.
- Niets hoeft opnieuw te worden doorgerekend vanwege de punten in dit ticket; voor punt 64 geldt
  dat wel (Bergermeer en Oudorp), al vastgesteld in PR #38.
