# Uitkomst onderzoek #42: varianten berekenen

Branch `onderzoek-impact` (PR #38). Er is niets in de repo gewijzigd. Alle metingen zijn gedaan op kopieën in
een werkmap buiten de repo, met deze scripts in de submap `scripts/`:

- `maak_instr.py`: maakt `tp_instr.py`, een kopie van `core/theoretical_profiles.py` die combinaties zonder variant
  bijhoudt, het aantal iteraties telt, de breedte desgewenst afrondt en niets wegschrijft (de rekenlogica zelf is
  ongewijzigd);
- `draai.py <db> <modus>`: rekent alle varianten in het geheugen uit (modus `geen`, `stabiel`, `prec8`, `f32`, `cm`);
- `keten01.py`: voert eerst "database openen" en stap 01 (debieten herverdelen) uit, zoals `tests/volledig.py`;
- `analyse_mislukt.py`, `vergelijk.py`, `tel_f32.py`, `stabiel.py`, `test_punt42.py`: analyse en tests.

Twee uitgangssituaties per database:

- **zoals opgeslagen**: varianten berekend op de debieten die nu in `hydroobject.debiet` staan. Dit is wat de
  gebruiker bij de laatste run had; de opgeslagen tabel `varianten` past hierbij (zie punt 1).
- **na keten**: eerst stap 01 opnieuw, zoals de volledige tests doen. Dat verandert in Geestmerambacht een paar
  debieten.

Aantallen automatisch berekende varianten (zonder standaard- en handmatige profielen): Oudorp 20.151, Bergermeer
123.251 (na keten 122.549), Geestmerambacht 465.148 (na keten 462.228).

---

## Punt 1: geen variant na 1000 iteraties

Code: `core/theoretical_profiles.py:860-977` (`create_variants`).

### Nu

Per diepte en begroeiingsvariant wordt de bodem in stappen van 0,1 m verbreed tot het verhang (afvoer én inlaat) aan
de norm voldoet, of tot de maximale waterbreedte is bereikt. De teller `i` begint per begroeiingsvariant opnieuw,
maar de bodembreedte loopt door vanaf de vorige begroeiingsvariant. Na 1000 stappen stopt de `while` zonder `break`:
er komt dan **geen rij**, zonder log, zonder melding in het scherm (`gui/views/calculating_profiles.py:535` meldt
gewoon "Profielen zijn berekend.").

1000 stappen is ongeveer 100 m extra bodembreedte. Het treedt dus op als de maximale waterbreedte meer dan
~100 m verder ligt dan waar het zoeken begint en de norm daarvoor niet wordt gehaald. Dat is vooral zo als
`kenmerken.breedte` leeg is: de maximale waterbreedte is dan 999 m (`core/theoretical_profiles.py:362`).

Bijkomend: een variant die bij een eerdere run wél is berekend en nu niet meer, blijft met de oude waarden in de
tabel staan (alleen UPDATE/INSERT, geen DELETE, `core/theoretical_profiles.py:1091-1129`).

### Bedoeld

Volgens `docs/berekeningen/profielvarianten.md` ("Lukt dat niet binnen de breedte van de watergang, dan wordt het
breedste profiel vastgelegd met een opmerking") hoort er altijd een variant te komen. De grens van 1000 is een
noodrem tegen een eindeloze lus, geen inhoudelijke regel. Minimaal hoort de gebruiker te zien dát er combinaties
zonder variant zijn, en hoort er geen verouderde rij met dat id te blijven staan.

### Fout?

Ja, maar een kleine: het stil weglaten is een fout in de terugkoppeling. Inhoudelijk gaat het steeds om
begroeiingsvariant 3 ("vol") op geringe dieptes (0,15-0,65 m), waar het profiel al 117-190 m breed is. Zo'n variant
zou in de praktijk niet gekozen worden. Twee gevallen in Geestmerambacht laten zien dat de grens zelf de oorzaak is:
342230 stopte op 117,1 m met een maximum van 117,8 m, en 1053214 op 118,6 m met een maximum van 120,2 m. Met een paar
stappen meer was daar het breedste profiel met "voldoet niet aan de norm." vastgelegd.

### Herstelvoorstel (schets, niet toegepast)

Minimaal: melden en geen verouderde rij laten staan. De rekenuitkomst blijft gelijk.

```diff
@@ create_variants
-    variants_table = []
+    variants_table = []
+    zonder_variant = []  # (hydro_id, hydraulische diepte, begroeiingsvariant)
@@
                     while i < 1000:
                         ...
                         else:
                             # increase bottom width
                             bottom_width += Decimal("0.1")
                             bottom_width = round(bottom_width, 1)
+                    else:
+                        # na 1000 stappen geen profiel: niet stil overslaan
+                        zonder_variant.append(
+                            "{0}_{1:.2f}-{2:.0f}".format(hydro_object.object_id, hydraulic_depth, bv["id"])
+                        )
@@
+    if zonder_variant:
+        log.warning("Geen profiel gevonden binnen 1000 stappen voor %i combinaties: %s",
+                    len(zonder_variant), ", ".join(zonder_variant[:20]))
+        # een rij van een eerdere berekening met dit id is verouderd
+        cursor.execute(f"DELETE FROM varianten WHERE id IN ({','.join('?' * len(zonder_variant))}) "
+                       "AND id NOT IN (SELECT variant_id FROM geselecteerd WHERE variant_id IS NOT NULL)",
+                       zonder_variant)
+    return zonder_variant
```

En in `gui/views/calculating_profiles.py:535` het aantal in `feedbackmessage` zetten ("Voor N combinaties van
hydrovak, diepte en begroeiing is geen profiel gevonden; zie log."). Test: een hydrovak zonder breedte met een groot
debiet in een kleine database; verwacht een lijst met de ids en geen rij in `varianten`.

Alternatief (gedragswijziging, alleen na akkoord): in de `else` het breedste profiel vastleggen met opmerking
"voldoet niet aan de norm.", zoals de documentatie zegt. Bij een lege breedte is dat een profiel van 999 m; dat is
eerder verwarrend dan nuttig. Daarom is melden het voorstel.

### Impact

Gemeten met de geïnstrumenteerde kopie (`draai.py`, `analyse_mislukt.py`).

| Database | Combinaties zonder variant | Hydrovakken | Begroeiing | Waarvan lege breedte | Gekozen? | Verouderde rij in db? |
|---|---|---|---|---|---|---|
| Oudorp | 0 | 0 | - | - | - | - |
| Bergermeer | 1 | 1 (485119, OAF-S-507, diepte 0,20) | vol | 1 | nee (gekozen 485119_0.30-3) | nee |
| Geestmerambacht, zoals opgeslagen | 35 | 9 | alle vol | 29 | nee | nee |
| Geestmerambacht, na keten | 42 | 9 | alle vol | 37 | nee | ja: 8 rijen (341738 en 341749, dieptes 0,50-0,65, `-3`) |

Hydrovakken in Geestmerambacht (zoals opgeslagen): 73720 (OAF-A-9273, 0,20-0,35 m), 341738 (OAF-QJ-44304,
0,20-0,45), 341749 (OAF-QJ-44306, 0,20-0,45), 342230 (OAF-QJ-45501, 0,40; breedte 117,75 m), 363216 (OAF-JF-213,
0,15-0,20; breedte 323,63 m), 1053214 (OAF-M-4610, 0,50-0,60; breedte 120,21 m), 1628617 (OAF-Q-74334, 0,20-0,30),
1684941 (OAF-CB-41979, 0,20-0,40), 1684943 (OAF-A-16690, 0,20-0,40). Bij 73720 voldoet de afvoer wel (0,75 cm/km)
maar het inlaatdebiet (0,169 m3/s, groter dan het afvoerdebiet) niet.

De SQL-query hieronder vindt op de opgeslagen databases precies dezelfde 1 en 35 combinaties; de opgeslagen tabel
past dus bij de huidige debieten. De 8 verouderde rijen bij "na keten" ontstaan alleen als stap 01 opnieuw draait en
de debieten daardoor groter worden: dan houden 341738_0.50-3 t/m _0.65-3 (en idem 341749) hun oude waarden
(verhang 3,0, zonder opmerking) terwijl ze met het nieuwe debiet niet meer gevonden worden.

Bij herstel (minimaal voorstel): geen enkele gekozen variant en geen enkel verhang verandert; de gebruiker krijgt een
melding met 1 (Bergermeer) of 35 (Geestmerambacht) combinaties. Iteraties: in Oudorp maximaal 232; Bergermeer 6
combinaties boven 500; Geestmerambacht 258 boven 500 (zoals opgeslagen).

### Query voor de klant

Combinaties van hydrovak en diepte waar niet voor elke begroeiingsvariant een automatische variant is. Een
verouderde rij van een eerdere run kan een gat verbergen; de query vindt dus een ondergrens.

```sql
SELECT v.hydro_id, h.code, v.hydraulische_diepte,
       group_concat(v.begroeiingsvariant_id) AS aanwezige_begroeiing,
       km.breedte, h.debiet, h.debiet_inlaat,
       (SELECT g.variant_id FROM geselecteerd g WHERE g.hydro_id = v.hydro_id) AS gekozen
FROM varianten v
JOIN hydroobject h ON h.id = v.hydro_id
LEFT JOIN kenmerken km ON km.hydro_id = v.hydro_id
WHERE v.id NOT LIKE 'm\_%' ESCAPE '\'
  AND v.id NOT LIKE '%\_stand\_%' ESCAPE '\'
GROUP BY v.hydro_id, v.hydraulische_diepte
HAVING count(DISTINCT v.begroeiingsvariant_id) < (SELECT count(*) FROM begroeiingsvariant)
ORDER BY v.hydro_id, v.hydraulische_diepte;
```

### Advies

Niet opnieuw doorrekenen. Geen gekozen profiel ligt op een ontbrekende combinatie, en de ontbrekende varianten zijn
profielen van meer dan 100 m breed bij 0,15-0,65 m diepte. Wel de melding inbouwen. Wie stap 01 opnieuw draait
na een eerdere berekening, kan met het herstel verouderde rijen kwijtraken (in Geestmerambacht na keten 8, niet
gekozen).

---

## Punt 2: vaste waarde bij `B == 0`

Code: `core/theoretical_profiles.py:134-215` (`calc_pitlo_griffioen`).

### Nu

Met `B = begroeiingsdeel * A * friction_begroeiing` geeft de functie 99999999 als `B == 0`, zonder terugval op
Manning. `B` is nul als (a) `begroeiingsdeel` 0 is, (b) `friction_begroeiing` 0 is, of (c) de natte doorsnede 0 is,
dus bij diepte 0. Een `TypeError` (bij negatieve diepte wordt `R` negatief, `R**(2/3)` complex en `sqrt` geeft een
`TypeError`) geeft 99999.

Nagerekend (`scripts/test_punt42.py`, `scripts/stabiel.py`, met het testgeval uit `tests/test_pitlo_griffioen.py`:
Q 0,4508, b 7,55, d 0,76, talud 1,8, km 34, kb 30):

| begroeiingsdeel | huidige uitkomst [cm/km] | stabiele vorm [cm/km] |
|---|---|---|
| 0,25 | 1,99421725109 | 1,99421725110 |
| 0,01 | 0,82791 | 0,82791 |
| 0,0001 | 0,80207 | 0,80232 |
| 0,000001 | 4,40 | 0,80207 |
| 0,0000001 | 0,0 | 0,80207 |
| 0,000000001 | -4.399.725 | 0,80207 |
| 0 | 99999999 | 0,80207 (= Manning) |

Naast de sprong bij precies 0 is er dus een tweede probleem: de formule `(2BQ + C^2 - C*sqrt(4BQ + C^2)) / (2B^2)`
verliest bij kleine `B` door aftrekking haar nauwkeurigheid en geeft zelfs negatieve uitkomsten. In de drie databases
zie je dat terug als `verhang = -0.00` bij een debiet van bijna nul (Oudorp 56, Bergermeer 351, Geestmerambacht 1.361
varianten, na keten).

Waar `B == 0` in de rekenketen kan voorkomen:

- `create_variants`: alleen met een begroeiingsvariant met deel of weerstand 0; de inlaatdiepte wordt op ≥ 0,05 m
  bewaakt. De variant krijgt dan steeds 99999999, wordt verbreed tot de maximale breedte (of valt onder punt 1) en
  krijgt "voldoet niet aan de norm.".
- `core/automatic_fill_legger.py:263-282` (standaardprofielen) en `db/legger_views.py:338-355` (handmatige varianten):
  daar is geen ondergrens op `hydraulische diepte + zomerpeil - streefpeil`. Bij precies 0 volgt 99999999, bij een
  negatieve waarde 99999 of een onzinnig getal. Dit hoort bij punt 69/70 (zomerpeil onder streefpeil).

Over de natte omtrek `P = W + 2 * (1 - begroeiingsdeel) * d`: dit is niet de omtrek van bodem en taluds
(`b + 2d*sqrt(1 + talud^2)`). Het past wel bij een model waarin de begroeiing als laag van dikte
`begroeiingsdeel * d` op de bodem staat: het open deel is dan een strook van dikte `(1 - begroeiingsdeel) * d` en
ongeveer breedte `W`, met als omtrek het grensvlak met de begroeiing (`W`) plus twee zijkanten. Of dat de bedoeling
van de oorspronkelijke methode is, kon ik uit de code en docs niet vaststellen: er staat geen bron bij. De
testwaarden in `tests/test_pitlo_griffioen.py` (1,99 / 7,16 / 86) volgen de huidige formule, de herkomst ervan staat
er niet bij. Een andere omtrek verandert alle varianten van alle gebieden; dat is geen herstel maar een keuze voor de
opdrachtgever, met een bron (handboek of oorspronkelijke spreadsheet) erbij.

### Bedoeld

Bij `B = 0` is er geen begroeid deel en gaat de formule `Q = C*sqrt(i) + B*i` over in Manning: `i = (Q/C)^2`. De
huidige formule nadert die waarde ook als `B` naar 0 gaat; de vaste waarde 99999999 is dus een sprong die niet uit de
methode volgt. Bij diepte ≤ 0 (geen water) hoort er geen verhang te zijn (None of een duidelijke melding), geen
getal dat als verhang wordt opgeteld.

### Fout?

Ja, maar met de standaardinstellingen niet bereikbaar in `create_variants`: alle drie databases hebben dezelfde
begroeiingsvarianten (kwart 0,25/30, half 0,5/30, vol 0,9/65), dus `B > 0`. Een scherm om begroeiingsvarianten aan te
passen is er niet (de tabel wordt alleen gevuld in `db/read_data_and_make_leggerdatabase.py:514`). Het numerieke
verlies bij kleine `B` is met deze instellingen ook niet zichtbaar, behalve als het teken van een verhang van
nagenoeg 0.

### Herstelvoorstel (schets, niet toegepast)

Een algebraïsch gelijke, stabiele vorm, die bij `B = 0` vanzelf Manning geeft:
`sqrt(i) = (-C + sqrt(C^2 + 4BQ)) / (2B) = 2Q / (C + sqrt(C^2 + 4BQ))`.

```diff
@@ calc_pitlo_griffioen
-    if B == 0:
-        gradient = 99999999
-    else:
-        try:
-            gradient = 100000 * (2 * B * flow + C**2 - C * sqrt(4 * B * flow + C**2)) / (2 * B**2)
-        except TypeError:
-            gradient = 99999
+    if water_depth <= 0 or C + B == 0:
+        return None  # geen water of geen doorstroming: geen verhang
+    # zelfde oplossing van Q = C*sqrt(i) + B*i, maar zonder aftrekking; bij B == 0 is dit Manning
+    gradient = 100000 * (2 * flow / (C + sqrt(C**2 + 4 * B * flow))) ** 2
```

Aanroepers die `None` niet verwachten (vergelijking met de norm in `create_variants`, `automatic_fill_legger`,
`legger_views`) moeten dat afvangen; in `create_variants` kan het niet voorkomen (diepte ≥ 0,05 m). Wie `None` te
ingrijpend vindt, kan bij diepte ≤ 0 de bestaande 999 gebruiken, zoals `create_variants` al doet bij een te kleine
inlaatdiepte. Tests: `B == 0` geeft het Manning-verhang; begroeiingsdeel 1e-9 geeft hetzelfde; de drie bestaande
gevallen in `tests/test_pitlo_griffioen.py` blijven gelijk.

### Impact

| Database | Begroeiingsvariant met B = 0 | Varianten met 99999999 of 99999 | Rijen anders na stabiele vorm | Waarvan gekozen |
|---|---|---|---|---|
| Oudorp | 0 | 0 | 56, alleen `-0.00` wordt `0.00` | 0 |
| Bergermeer | 0 | 0 | 351, alleen `-0.00` wordt `0.00` | 0 |
| Geestmerambacht | 0 | 0 | 1.361, alleen `-0.00` wordt `0.00` | 0 |

Gecontroleerd met `vergelijk.py`: in alle verschillende rijen is de enige wijziging het teken van een verhang dat op
twee decimalen 0 is; alle andere kolommen zijn gelijk. -0,0 en 0,0 zijn in SQLite en Python gelijk bij vergelijken,
dus ook `tot_verhang` en de keuze veranderen niet. De vaste waarde staat in geen van de drie databases opgeslagen.
Een gekozen variant met een inlaatdiepte ≤ 0 is er niet; in Geestmerambacht zijn er 20 varianten met inlaatdiepte
< 0,05 m (de 6 hydrovakken van punt 69/70, 0,11 m onder streefpeil, diepte 0,15), geen ervan gekozen.

### Query voor de klant

```sql
-- begroeiingsvarianten waarbij de formule de vaste waarde geeft
SELECT * FROM begroeiingsvariant
WHERE coalesce(begroeiingsdeel, 0) = 0 OR coalesce(friction_begroeiing, 0) = 0;

-- opgeslagen vaste waarden en varianten zonder water bij inlaat
SELECT v.id, v.verhang, v.verhang_inlaat,
       v.hydraulische_diepte + coalesce(h.zomerpeil - h.streefpeil, 0) AS inlaatdiepte,
       v.id IN (SELECT variant_id FROM geselecteerd) AS gekozen
FROM varianten v JOIN hydroobject h ON h.id = v.hydro_id
WHERE v.verhang IN (99999, 99999999) OR v.verhang_inlaat IN (99999, 99999999)
   OR v.hydraulische_diepte + coalesce(h.zomerpeil - h.streefpeil, 0) <= 0;
```

### Advies

Niet opnieuw doorrekenen: in geen van de drie databases komt `B = 0` of een vaste waarde voor, en de stabiele vorm
verandert geen enkel getal behalve het teken van nul. Herstel wel, omdat de huidige vorm bij een andere
begroeiingsinstelling stil foute of negatieve verhangen geeft. Voor de natte omtrek: navragen bij de opdrachtgever
welke bron geldt, niet zonder bron wijzigen.

---

## Punten 69, 70 en 79 (al hersteld in PR #38)

- **69/70** (zomerpeil onder streefpeil): met SQL nagegaan op de opgeslagen databases: Geestmerambacht 6 hydrovakken,
  alle 0,11 m onder streefpeil; Bergermeer en Oudorp 0. Dat bevestigt de meting in PR #38 (9 varianten terecht 999,
  geen gekozen). Bij de standaardprofielen in Geestmerambacht zijn 5 profielen met inlaatdiepte 0,04 m berekend
  zonder de grens van 0,05 m (verhang_inlaat 0; 0,25; 22,8; 49,1; 0), geen gekozen. Zie ook punt 2 hierboven.
- **79** (`Decimal` uit float): opnieuw nagerekend met afronden op 8 cijfers (zie open keuze). Geen actie nodig.

---

## Open keuze: breedte met float32-rest afronden of niet

### Nu

`to_decimal` neemt de breedte uit de database over zoals ze is (`core/theoretical_profiles.py:56-81`). Breedtes die
ooit als float32 zijn opgeslagen staan er als bijvoorbeeld 10.50000009536743 of 3.9399997711181642. Aantallen
(`tel_f32.py`): Bergermeer 58 van 1.503 breedtes, Oudorp 1 van 230, Geestmerambacht 105 van 5.220.

### Vraag aan de opdrachtgever

> Een deel van de gemeten breedtes staat met een kleine rest in de database (10,5 als 10,500000095). Moet de
> leggertool de breedte vóór het rekenen afronden, en zo ja op hoeveel? De opties:

| Optie | Wat | Bergermeer | Oudorp | Geestmerambacht |
|---|---|---|---|---|
| A. Niet afronden (nu) | rekent met 10,500000095 | 0 | 0 | 0 |
| B. Afronden op 8 significante cijfers (de rekenprecisie) | 10,500000095 wordt 10,5 | 0 rijen | 0 | 1 rij: 357197_0.40-2, verhang 631,96 wordt 631,97; niet gekozen |
| C. Terug naar de kortste float32-schrijfwijze | 3,9399998 wordt 3,94 | 15 rijen (hydrovak 1106345), waterbreedte/bodembreedte 0,01 m anders; niet gekozen | 0 | 11 rijen (357197 en 1052889), 0,01 m of 0,01 cm/km; niet gekozen |
| D. Afronden op hele centimeters | 1,82500006 wordt 1,83 | 68 rijen in 2 hydrovakken, 1 gekozen: 1712776_0.65-1 verhang 6,08 wordt 6,09 | 0 | 49 rijen in 6 hydrovakken, 2 gekozen: 341256_0.25-3 verhang 4,45→4,43 (inlaat 7,34→7,31), 341421_0.25-3 verhang 3,73→3,71 (inlaat 2,15→2,14) |

Gemeten met `draai.py` (modus `geen`, `prec8`, `f32`, `cm`) op de situatie na keten, vergeleken op twee decimalen zoals
weggeschreven (`vergelijk.py`). Optie B reproduceert precies de meting uit PR #38. Bij optie C ontstaan de
verschillen doordat een breedte die exact op ...5 eindigt bij het wegschrijven op twee decimalen half-even wordt
afgerond (1,825 wordt 1,82), waar 1,82500006 naar 1,83 ging: afronden maakt het hier dus niet "netter". Optie D
verandert ook gekozen profielen en daarmee `tot_verhang`, en wijzigt de gemeten breedte met tot 0,5 cm.

Advies voor de keuze: A (niets doen) of B. Het verschil tussen A en B is één niet-gekozen verhang in één gebied; C en D
leveren meer verschillen op zonder dat de uitkomst beter wordt.

### Query voor de klant

Breedtes met een float32-rest (benadering; vindt 54 in Bergermeer, 1 in Oudorp en 105 in Geestmerambacht; de vier die
in Bergermeer ontbreken ten opzichte van de exacte telling zijn float64-resten als 1.0999999999999999, die geen
gevolg hebben):

```sql
SELECT km.hydro_id, h.code, km.breedte
FROM kenmerken km JOIN hydroobject h ON h.id = km.hydro_id
WHERE km.soort_vak IS NULL AND km.breedte IS NOT NULL
  AND abs(km.breedte - round(km.breedte, 4)) > 1e-12
  AND abs(km.breedte - round(km.breedte, 4)) <= 1e-6 * abs(km.breedte);
```

### Advies

Bij optie A of B niet opnieuw doorrekenen (geen gekozen profiel verandert). Kiest de opdrachtgever D, dan moeten in
Bergermeer 1 en in Geestmerambacht 2 gekozen profielen opnieuw worden bekeken, en het verhang (stap 06) opnieuw.

---

## Wat ik niet kon bepalen

- De bron van de formule van Pitlo en Griffioen en dus of de natte omtrek `W + 2(1 - begroeiingsdeel)d` zo bedoeld
  is. Er staat geen bron in de code of in `docs/`.
- Of de debieten in de opgeslagen databases precies die van de laatste run van "varianten berekenen" zijn. De
  query van punt 1 geeft op de opgeslagen tabel dezelfde gaten als de herberekening, wat erop wijst; zekerheid heb ik
  niet.
- Andere gebieden dan deze drie: daarvoor zijn de queries hierboven.

## Samenvatting

- **1000 iteraties**: fout in de terugkoppeling (stil geen variant, en een verouderde rij blijft staan). Komt voor in
  Bergermeer (1 combinatie) en Geestmerambacht (35 combinaties, 9 hydrovakken), altijd begroeiing "vol" op
  0,15-0,65 m diepte, meestal zonder gemeten breedte; geen ervan gekozen. Voorstel: melden en verouderde rij
  verwijderen. Niet opnieuw doorrekenen.
- **`B == 0`**: fout (sprong naar 99999999 in plaats van Manning, en numeriek verlies bij kleine `B`), maar met de
  standaardbegroeiing nergens bereikt; geen vaste waarde opgeslagen. Voorstel: stabiele vorm `i = (2Q / (C +
  sqrt(C^2 + 4BQ)))^2`; verandert in de drie databases alleen `-0.00` in `0.00`. Niet opnieuw doorrekenen. De natte
  omtrek is een vraag aan de opdrachtgever (bron nodig).
- **69/70/79**: bevestigd; zomerpeil onder streefpeil alleen in Geestmerambacht (6 hydrovakken), geen gekozen
  variant geraakt.
- **Open keuze afronden**: niet afronden of afronden op 8 cijfers verschilt in één niet-gekozen verhang; afronden
  op centimeters verandert 3 gekozen profielen. Advies: A of B, geen herberekening.
