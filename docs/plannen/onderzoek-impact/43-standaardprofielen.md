# Uitkomst onderzoek #43: impact standaardprofielen

Branch `onderzoek-impact` (PR #38), code `core/automatic_fill_legger.py`, tabel `core/standaard_profielen.csv`.
In de repo is niets gewijzigd. Werkmap: een werkmap buiten de repo.

## Werkwijze

- De drie volledige databases zijn gekopieerd naar `.../43/orig/`. Per database is een basiskopie gemaakt
  (`open_database`, daarna `geselecteerd` leeggemaakt, zodat alleen de automatische keuze overblijft;
  `.../43/werk/<db>_base.sqlite`).
- Per scenario is op een verse kopie "standaardprofielen toevoegen" en "invullen" gedraaid:
  - `huidig_repo`: de echte code uit de repo (`automatic_fill_legger(add_only=True)` en daarna
    `fill_where_possible=True`), uitkomst gelezen uit `geselecteerd`;
  - de subklasse `Variant` in `.../43/hersteld.py` met schakelaars voor elk herstelvoorstel. Met alle
    schakelaars uit (`huidig_sub`) geeft die per hydrovak precies dezelfde keuze als `huidig_repo`
    (gecontroleerd op alle drie de databases: 973, 188 en 4058 keuzes gelijk).
- Scripts: `.../43/run.py` (draaien), `.../43/vergelijk.py` (vergelijken), `queries/43-query_klasse.sql` (query
  voor de klant, zie punt 78). Uitkomsten per scenario: `.../43/uit/<db>_<scenario>.json`.
- Het debiet is niet opnieuw herverdeeld: er is gerekend met de debieten die nu in de databases staan.

### Belangrijke context voor alle punten

| | Bergermeer | Oudorp | Geestmerambacht (gga) |
|---|---|---|---|
| hydrovakken (`soort_vak` leeg) | 1515 | 232 | 5321 |
| rijen in `geselecteerd` | 1576 | 221 | 5304 |
| waarvan een standaardprofiel | 441 | 221 | 2551 |
| `selected_on` van de keuzes | 2024-04 t/m 2025-01 | 2025-06 | 2025-07 t/m 2026-01 |

- Het talud-filter (punt 78) kwam in de code op 6 november 2025 (commit `0be1ea2`). De automatische
  keuzes in alle drie de databases zijn ouder: Oudorp juni 2025, gga vooral juli 2025 (1857 van de 2551
  standaardkeuzes), Bergermeer 2024. **Het filter heeft de bestaande uitkomsten dus niet beïnvloed**; het
  speelt pas als een gebied nu opnieuw wordt ingevuld.
- Bewijs voor Oudorp: alle 221 bestaande keuzes zijn identiek aan een herhaling zonder talud-filter, en
  80 wijken af van een herhaling met de huidige code. Voor gga zijn 2018 van de 2551 bestaande
  standaardkeuzes gelijk aan "zonder filter" en maar 631 gelijk aan "huidige code". De overige gga- en
  Bergermeer-keuzes zijn niet te reproduceren: de debieten of keuzes zijn later gewijzigd, en
  Bergermeer is ingevuld met de csv van vóór mei 2025 (`a44b975` wijzigde de hydraulische breedte van
  R1k, R1h en T1k). Welke van de twee het was, kon ik niet bepalen.
- De code van vóór november 2025 koos `items[0]` in plaats van `valid_items[0]` (het eerste profiel, ook
  als dat niet aan de inlaatnorm voldeed). Nagebootst (scenario `oud`): op alle drie de databases
  identiek aan "zonder filter", dus zonder effect op deze gebieden.
- **Let op bij opnieuw invullen:** `fill_default_profiles` overschrijft elke bestaande keuze van een
  hydrovak waarvoor het een standaardprofiel vindt, ook een handmatig gekozen of berekende variant.
  Opnieuw invullen met de huidige code zou in Bergermeer 702 en in gga 1677 niet-standaard keuzes
  overschrijven (zonder filter: 799 en 1930). In Oudorp staan alleen standaardkeuzes. Dit valt buiten
  #43; voorstel voor een `follow-up`-ticket: invullen alleen voor hydrovakken zonder keuze (of met een
  bevestiging).

---

## Punt 71: dubbele of lege code

### Nu
Het id van een standaardvariant is `<code>_stand_<profiel_code>` (`add_default_variants`). Bij een
tweede hydrovak met dezelfde (of lege) code botst het id; `ON CONFLICT` werkt dan maten en verhangen bij,
maar `hydro_id` blijft van het eerste hydrovak. De daaropvolgende `SELECT ... WHERE hydro_id = ?` vindt
voor het tweede hydrovak niets, dus `variant_id` wordt None. Daarnaast houdt `fill_default_profiles` de
keuzes bij in `hydrovak_selected[code]`: hydrovakken met dezelfde code overschrijven elkaar, en de
overgebleven keuze kan een rij in `geselecteerd` geven met `variant_id` NULL (zie ook docstring-punt 4).

### Bedoeld
Elk hydrovak heeft eigen standaardprofielen en een eigen keuze.

### Fout?
Ja, maar alleen bij invoer met dubbele of lege codes. `hydroobject.code` heeft geen unieke beperking
(`db/legger.py`, `Column(String(50), index=True)`).

### Herstelvoorstel (schets, niet toegepast)
Zonder migratie: melden in de datacontrole en de keuze per `hydro_id` bijhouden.

```diff
--- core/validate_database.py
+        (
+            WARNING,
+            "Hydrovakken met een dubbele of lege code",
+            "SELECT coalesce(nullif(h.code, ''), '(leeg, id ' || h.id || ')') FROM hydroobject h "
+            "WHERE h.code IS NULL OR h.code = '' "
+            "OR h.code IN (SELECT code FROM hydroobject GROUP BY code HAVING count(*) > 1) ORDER BY h.code",
+            "De standaardprofielen van deze hydrovakken krijgen hetzelfde id; alleen het eerste hydrovak "
+            "krijgt ze. Geef elk hydrovak een eigen code in de invoer.",
+        ),
--- core/automatic_fill_legger.py  (fill_default_profiles)
-            hydrovak_selected[code] = selected_variants
+            hydrovak_selected[hydro_id] = selected_variants
```
Het id van de variant anders opbouwen (bijv. met `hydro_id`) vraagt een migratie en overleg (namen in
bestaande databases). Test: een kopie van de testset met twee hydrovakken met dezelfde code; verwacht
een melding in de datacontrole en geen rij met `variant_id` NULL.

### Impact
| Database | dubbele codes | lege codes | `geselecteerd.variant_id` NULL |
|---|---|---|---|
| Bergermeer | 0 | 0 | 0 |
| Oudorp | 0 | 0 | 0 |
| gga | 0 | 0 | 0 |

Ook in alle herhalingen op de kopieën (alle scenario's) kreeg geen enkele keuze `variant_id` None.
**Impact: 0 hydrovakken.**

### Query voor de klant
```sql
SELECT code, count(*) FROM hydroobject GROUP BY code HAVING count(*) > 1 OR code IS NULL OR code = '';
SELECT count(*) FROM geselecteerd WHERE variant_id IS NULL;
```

### Advies
Niet opnieuw doorrekenen. Wel de datacontrole uitbreiden (klein, laag risico).

---

## Punt 78: taludvoorkeur filtert debietklassen weg

### Nu
`kenmerken.taludvoorkeur` wordt in `get_profile_options_for_hydrovak` als filter toegepast vóórdat de
debietklasse wordt gekozen: alleen profielen met `ltalud` gelijk aan de voorkeur blijven over, en een
debietklasse zonder zo'n profiel vervalt helemaal. Daarna kiest `filter_options_on_debiet` de kleinste
**overgebleven** klasse. Dat werkt door in beide stappen:

- **toevoegen**: alleen de profielen met dat talud worden als variant toegevoegd;
- **invullen**: de klasse wordt gekozen uit de overgebleven klassen.

Welke klassen overblijven, volgt uit de csv:

| tabel | taludvoorkeur | profielen | klassen die overblijven |
|---|---|---|---|
| overig | 1,5 | 17 van 24 | R T A B C D E H (alles) |
| overig | 2 | 7 | A B C D E H (**R en T vallen weg**) |
| overig | 3 of 4 | 0 | **geen** |
| Veen | 2 | 12 | R S T (**alles boven T valt weg**) |
| Veen | 3 | 11 | R S T A B C |
| Veen | 4 | 16 | T A B C D E H (**R en S vallen weg**) |

Concreet effect bij automatisch invullen (alle "overig"-hydrovakken met taludvoorkeur 2, de grootste
groep): een sloot met een debiet van bijvoorbeeld 0,0007 m3/s hoort in klasse R (tot 0,0017 m3/s, profiel
R1v: 2,55 m breed, 0,40 m diep). Met het filter is de kleinste klasse A (tot 0,0167 m3/s, tien keer zo
veel), en daarin is alleen het volle profiel A1v over: 6,20 m breed en 1,00 m diep. Past A1v niet binnen
de gemeten breedte en diepte, dan krijgt het hydrovak niets, terwijl een kleiner profiel wel zou passen.
Bij hydrovakken onder 0,042 m3/s toetst de terugvalregel alleen op breedte; daardoor krijgen veel sloten
A1v toegewezen terwijl ze ondieper zijn dan 1,00 m (gga: 833 van de 1931 hydrovakken die nu A1v krijgen
in plaats van R1v, T1v of A1h; Bergermeer 56 van 111; Oudorp 24 van 45). Bij taludvoorkeur 3 of 4 op
"overig" krijgt het hydrovak helemaal geen standaardprofielen, ook niet als variant.

### Bedoeld
Niet vast te stellen uit de code; dit is een keuze van de opdrachtgever. Het filter is ingevoerd met
commit `0be1ea2` (6 november 2025, "fix filter standaardprofielen voor talud voorkeur"), na
`5ae2b65` (16 oktober 2025, voorkeurstalud voor de berekende varianten). Een toelichting op de
bedoeling heb ik niet gevonden.

### Fout?
Waarschijnlijk niet zo bedoeld: het filter laat het debiet niet meer bepalen welke klasse gekozen wordt.
Een bevestiging moet van de opdrachtgever komen (zie vraag hieronder).

### Vraag aan de opdrachtgever
"Bij automatisch invullen gebruikt de tool het voorkeurstalud als filter vóór de keuze van de
debietklasse. Watergangen met voorkeurstalud 1:2 op niet-veen krijgen daardoor nooit klasse R of T, maar
minimaal het volle profiel A1v (6,20 m breed, 1,00 m diep), ook als het debiet tien keer kleiner is.
Watergangen met voorkeurstalud 1:3 of 1:4 op niet-veen krijgen geen standaardprofiel. Is dat de
bedoeling?" Opties:

| Optie | Wat er gebeurt | Gevolg t.o.v. de huidige code (Bergermeer / Oudorp / gga) |
|---|---|---|
| A. Zo laten | zoals nu | geen wijziging; wel te grote profielen of geen profiel (zie impact) |
| B. Voorkeur binnen de klasse | klasse uit het debiet; daarbinnen gaan profielen met het voorkeurstalud voor, anders de andere profielen | 249 / 80 / 2328 hydrovakken anders; op deze drie databases **gelijk aan C** |
| C. Geen filter (zoals vóór nov. 2025) | taludvoorkeur speelt geen rol bij standaardprofielen | 249 / 80 / 2328 hydrovakken anders |
| D. Strikt binnen de klasse | klasse uit het debiet; alleen profielen met het voorkeurstalud, anders niets | 101 / 43 / 1870 hydrovakken krijgen **geen** profiel meer (in plaats van een te grote klasse) |

Optie B en C geven op deze drie databases per hydrovak dezelfde keuze, maar B voegt bij "toevoegen" alle
profielen toe en geeft bij een andere csv of andere data wel voorrang aan het voorkeurstalud. Mijn voorstel
is B, met D als alternatief als het voorkeurstalud hard moet zijn.

### Herstelvoorstel (schets voor optie B, niet toegepast)
```diff
--- core/automatic_fill_legger.py
     def get_profile_options_for_hydrovak(self, grondsoort, taludvoorkeur):
 ...
         options = deepcopy(gsr)
-
-        if taludvoorkeur:
-            options = self.filter_table_on_talud(options, taludvoorkeur)
-
         return options
 ...
     def fill_default_profiles(self):
 ...
             varianten = profile_options.get("varianten")
             varianten.reverse()
+            if taludvoorkeur:
+                # voorkeurstalud gaat voor binnen de klasse; anders de overige profielen
+                voorkeur = [o for o in varianten if abs(float(o["ltalud"]) - float(taludvoorkeur)) < 0.00001]
+                varianten = voorkeur + [o for o in varianten if o not in voorkeur]
```
`filter_table_on_talud` wordt dan niet meer gebruikt. Voor optie D: `varianten = voorkeur` in plaats van
`voorkeur + rest`. Werkende versie van alle opties: `.../43/hersteld.py` (schakelaar `talud=`).
Test: in de testset de 8 hydrovakken uit het ticket (3 grotere klasse, 5 geen klasse) vastleggen;
bij optie B krijgen ze de klasse die bij het debiet hoort. Dit verandert referentie-uitkomsten in
`tests/testset/referentie/` (stap 03 en 05) en vraagt dus een eigen commit en overleg.

### Impact (huidige code tegenover zonder filter, zelfde data)
| | Bergermeer | Oudorp | gga |
|---|---|---|---|
| hydrovakken met taludvoorkeur 1,5 / 2 / 3 / 4 | 1116 / 359 / 20 / 20 | 123 / 109 / 0 / 0 | 2218 / 3027 / 53 / 23 (Veen: 0 / 19 / 53 / 23) |
| automatische keuzes huidige code | 973 | 188 | 4058 |
| automatische keuzes zonder filter | 1105 | 221 | 4407 |
| **anders door het filter** | **249** | **80** | **2328** |
| waarvan grotere klasse (bijna altijd A1v i.p.v. R1v/T1v) | 101 | 43 | 1870 |
| waarvan geen profiel (zonder filter wel) | 132 | 33 | 349 |
| &nbsp;&nbsp;daarvan helemaal geen standaardprofielen (talud 3/4, overig) | 40 | 0 | 0 |
| waarvan zelfde klasse, ander profiel (A1v i.p.v. A1h, B1v i.p.v. B1h, S3v2 i.p.v. S3h2) | 16 | 4 | 109 |

Alle verschillen zitten bij taludvoorkeur 2, 3 of 4; bij taludvoorkeur 1,5 geeft het filter geen enkel
verschil. **Op de bestaande uitkomsten: 0 hydrovakken**, want alle drie de gebieden zijn ingevuld vóór het
filter bestond (zie context). Wie een gebied nu opnieuw invult met de huidige code, krijgt bovenstaande
verschillen. Zichtbaar effect van zo'n herhaling op wat er nu in de database staat: Oudorp 47 andere
standaardprofielen, gga 1750, Bergermeer 118 (plus de overschreven niet-standaard keuzes uit de context).

Controle met de query hieronder: op de kopieën na invullen met de huidige code geeft hij precies 101 /
43 / 1870 rijen. Op de huidige databases: Bergermeer 49, Oudorp 0, gga 289. Die laatste komen niet door
het filter (de keuzes zijn ouder dan het filter); waarschijnlijk is het debiet na het invullen gewijzigd
of is er met de hand een groter standaardprofiel gekozen. Welke van de twee kon ik niet bepalen.

### Query voor de klant
Standaardprofielen uit een grotere debietklasse dan het debiet vraagt (`queries/43-query_klasse.sql`):
```sql
WITH klasse(grond, letter, debiet) AS (
  VALUES ('overig','R',0.001666667),('overig','T',0.008333333),('overig','A',0.016666667),
         ('overig','B',0.041666667),('overig','C',0.066666667),('overig','D',0.083333333),
         ('overig','E',0.125),('overig','H',0.166666667),
         ('Veen','R',0.001666667),('Veen','S',0.004166667),('Veen','T',0.008333333),
         ('Veen','A',0.016666667),('Veen','B',0.041666667),('Veen','C',0.066666667),
         ('Veen','D',0.083333333),('Veen','E',0.125),('Veen','H',0.166666667)
),
hv AS (
  SELECT ho.id, ho.code, k.taludvoorkeur,
         CASE WHEN k.grondsoort = 'Veen' THEN 'Veen' ELSE 'overig' END AS grond,
         max(abs(coalesce(ho.debiet, 0)), abs(coalesce(ho.debiet_inlaat, 0))) AS q,
         v.standaard_profiel_code AS gekozen
  FROM hydroobject ho
  JOIN kenmerken k ON k.hydro_id = ho.id AND k.soort_vak IS NULL
  JOIN geselecteerd g ON g.hydro_id = ho.id
  JOIN varianten v ON v.id = g.variant_id AND v.standaard_profiel_code IS NOT NULL
)
SELECT hv.code, hv.taludvoorkeur, round(hv.q, 4) AS debiet_voor_keuze,
       (SELECT k.letter FROM klasse k WHERE k.grond = hv.grond AND k.debiet >= hv.q
        ORDER BY k.debiet LIMIT 1) AS klasse_volgens_debiet,
       hv.gekozen
FROM hv
JOIN klasse kg ON kg.grond = hv.grond AND kg.letter = substr(hv.gekozen, 1, 1)
WHERE kg.debiet > (SELECT min(k.debiet) FROM klasse k WHERE k.grond = hv.grond AND k.debiet >= hv.q)
ORDER BY hv.code;
```
Welke hydrovakken risico lopen (lees af met de tabel onder "Nu"):
```sql
SELECT CASE WHEN grondsoort = 'Veen' THEN 'Veen' ELSE 'overig' END AS tabel, taludvoorkeur, count(*)
FROM kenmerken WHERE soort_vak IS NULL GROUP BY 1, 2;
```
De query werkt met de csv-klassen van nu; met een eigen csv moeten de klassen in `VALUES` mee veranderen.

### Advies
Voor de drie onderzochte gebieden: **niet opnieuw doorrekenen**; hun keuzes zijn gemaakt zonder het filter.
**Ook niet opnieuw "standaardprofielen invullen" zolang de vraag aan de opdrachtgever open staat**: met de
huidige code zou dat in gga 1870 sloten een te groot profiel geven, en het overschrijft handmatige keuzes.
Gebieden die na 6 november 2025 zijn ingevuld, moeten met de query worden nagelopen; na het besluit over
optie B/C/D kunnen die (alleen de getroffen hydrovakken) opnieuw.

---

## Docstring-punt 1: grondsoort hoofdlettergevoelig

### Nu
`get_profile_options_for_hydrovak` zoekt `grondsoort` letterlijk op in de csv (`overig`, `Veen`); alles
wat niet letterlijk `Veen` is, krijgt de profielen van `overig`. `get_gradient_norm` vergelijkt wel
hoofdletterongevoelig, dus bij `veen` gelden profielen van "overig" met de norm van veen (2,0 cm/km).

### Bedoeld
`veen`, `VEEN` en `Veen` krijgen dezelfde (veen)profielen.

### Fout?
Ja, een robuustheidsfout; treedt alleen op als de import een andere schrijfwijze levert.

### Herstelvoorstel
```diff
--- core/automatic_fill_legger.py  (get_profile_options_for_hydrovak)
-        if grondsoort in prof_table:
-            gsr = prof_table[grondsoort]
-        else:
-            gsr = prof_table["overig"]
+        sleutels = {naam.lower(): naam for naam in prof_table}
+        gsr = prof_table[sleutels.get((grondsoort or "").lower(), "overig")]
```
Test: hydrovak met grondsoort `veen` krijgt de profielen met code `..3..` (Veen).

### Impact
Grondsoorten in de databases: Bergermeer Bebouwing/Klei/Water/Zand, Oudorp Bebouwing/Water, gga
Bebouwing/Klei/Veen/Water/Zand. Geen enkele `veen` in een andere schrijfwijze. Herhaling met het
herstel (scenario `grondsoort_ci`) geeft op alle drie de databases 0 verschillen. **0 hydrovakken.**

### Query voor de klant
```sql
SELECT grondsoort, count(*) FROM kenmerken WHERE lower(grondsoort) = 'veen' AND grondsoort <> 'Veen' GROUP BY 1;
```

### Advies
Niet opnieuw doorrekenen. Herstel klein en veilig.

---

## Docstring-punt 2: alleen het verhang bij inlaat wordt aan de norm getoetst

### Nu
Bij de keuze telt alleen `verhang_inlaat <= norm` (of geen inlaatverhang). Het verhang bij afvoer wordt
niet getoetst.

### Bedoeld
De standaardprofielen zijn zo ontworpen dat ze bij het debiet van hun klasse ongeveer op de norm uitkomen:
ik heb het verhang van alle 63 profielen berekend bij de bovengrens van hun klasse (ruwheden uit de
databases, alle drie gelijk). 22 profielen komen er net boven, maximaal 5% (T1v 3,14 en R3h2 2,10 cm/km;
de rest ≤ 3,05 resp. 2,05). Omdat de klasse de kleinste is waarvan de bovengrens ≥ het debiet is, voldoet
het afvoerverhang dus vrijwel per definitie. De inlaattoets is nodig omdat daar met een ander debiet en
een andere diepte (zomerpeil) wordt gerekend.

### Fout?
Nee, een ontwerpkeuze. Wel goed om zo in de documentatie te zetten.

### Herstelvoorstel
Geen codewijziging. Eventueel in `docs/berekeningen/automatisch-invullen.md` toelichten dat de profielen
bij de bovengrens van hun klasse op de norm (±5%) zijn ontworpen.

### Impact
Met afvoertoets (scenario `afvoer`): Bergermeer 0, Oudorp 0, gga 2 hydrovakken minder
(OAF-QJ-23825: B1k, verhang 3,034; OAF-A-18796: B1h, verhang 3,015; beide met een debiet vlak onder de
klassegrens 0,0417). **Praktisch geen impact.**

### Query voor de klant
```sql
SELECT ho.code, v.standaard_profiel_code, v.verhang, k.grondsoort
FROM geselecteerd g
JOIN varianten v ON v.id = g.variant_id AND v.standaard_profiel_code IS NOT NULL
JOIN hydroobject ho ON ho.id = g.hydro_id
JOIN kenmerken k ON k.hydro_id = ho.id
WHERE v.verhang > CASE WHEN lower(k.grondsoort) = 'veen' THEN 2.0 ELSE 3.0 END;
```

### Advies
Niet opnieuw doorrekenen; niet wijzigen.

---

## Docstring-punt 3: kolom `prioriteit` wordt niet gebruikt

### Nu
Binnen de klasse geldt de omgekeerde csv-volgorde. Voor `overig` en voor `Veen` vanaf klasse B is dat
gelijk aan oplopende `prioriteit` (vol 1, half 2, kwart 3). Voor `Veen` klassen R, S, T en A (twee
varianten per begroeiingsgraad) niet: de csv-volgorde kiest eerst variant 2 (bijv. R3h2, prioriteit 4),
de prioriteit zegt eerst variant 1 (R3h, prioriteit 3).

### Bedoeld
Onbekend. Als `prioriteit` de bedoelde voorkeur is, hoort variant 1 vóór variant 2 te gaan.

### Fout?
Mogelijk; alleen bij Veen in de kleine klassen. Vraag aan de opdrachtgever: "Bij veen staan in de kleine
klassen twee profielen per begroeiingsgraad. De tool kiest nu eerst variant 2 (bijv. R3h2), terwijl de
kolom prioriteit variant 1 (R3h) voorrang geeft. Welke is bedoeld?"

### Herstelvoorstel
```diff
--- core/automatic_fill_legger.py  (fill_default_profiles)
-            varianten.reverse()
+            varianten.sort(key=lambda o: float(o["prioriteit"]))
```

### Impact
Scenario `prioriteit`: Bergermeer 0, Oudorp 0 (geen veen), gga **6 hydrovakken** (3× R3h2 → R3h,
3× S3h2 → S3h).

### Query voor de klant
```sql
SELECT ho.code, v.standaard_profiel_code
FROM geselecteerd g
JOIN varianten v ON v.id = g.variant_id
JOIN hydroobject ho ON ho.id = g.hydro_id
WHERE v.standaard_profiel_code GLOB '[RSTA]3*2';
```

### Advies
Niet opnieuw doorrekenen; eerst de vraag beantwoorden. Hooguit 6 hydrovakken in gga, handmatig te
herzien.

---

## Docstring-punt 4: `save_to_database` filtert op `option["variant"]`

### Nu
Een keuze wordt alleen overgeslagen als de csv-kolom `variant` ontbreekt; die is altijd gevuld. Een keuze
met `variant_id` None komt dus als NULL in `geselecteerd`.

### Bedoeld
Geen rij met `variant_id` NULL schrijven.

### Fout?
Ja, klein. Treedt alleen op in combinatie met punt 71 (dubbele of lege code); verder wordt `variant_id`
altijd gevonden.

### Herstelvoorstel
```diff
--- core/automatic_fill_legger.py  (save_to_database)
-            if selected is not None and selected["option"].get("variant") is not None
+            if selected is not None and selected["option"].get("variant_id") is not None
```
Test: samen met de test van punt 71.

### Impact
0 rijen met `variant_id` NULL in de drie databases en in alle herhalingen. **0 hydrovakken.**

### Query voor de klant
```sql
SELECT count(*) FROM geselecteerd WHERE variant_id IS NULL;
```

### Advies
Niet opnieuw doorrekenen.

---

## Waarneming: hydrovak zonder debiet

### Nu
`debiet_def = max(|debiet|, |debiet_inlaat|)`, met een ontbrekend debiet als 0. Een hydrovak zonder
debiet krijgt dus de klasse van het inlaatdebiet; alleen als ook dat ontbreekt (of ≤ 0,0017 m3/s) de
kleinste klasse. Bij het toevoegen wordt het verhang bij afvoer met debiet 0 berekend (verhang 0).
`CHANGES.md` ("daar geldt de kleinste debietklasse"), `docs/plannen/bevindingen.md` punt 57 en
`docs/berekeningen/automatisch-invullen.md` ("Bekende aandachtspunten") zeggen "kleinste debietklasse".

### Bedoeld
Hetzelfde als voor elk ander hydrovak: de klasse past bij het grootste van afvoer en inlaat. De code doet
dat; de tekst klopt niet.

### Fout?
Nee in de code; ja in de documentatie.

### Herstelvoorstel
```diff
--- CHANGES.md
-- Standaardprofielen worden ook toegevoegd en ingevuld voor een hydrovak zonder debiet; daar
-  geldt de kleinste debietklasse.
+- Standaardprofielen worden ook toegevoegd en ingevuld voor een hydrovak zonder debiet; het
+  debiet telt dan als 0 en de debietklasse volgt uit het inlaatdebiet (zonder inlaatdebiet de
+  kleinste klasse).
```
Dezelfde zin in `docs/berekeningen/automatisch-invullen.md` en punt 57. Test: hydrovak met debiet NULL en
inlaatdebiet 0,03 krijgt een profiel uit klasse B.

### Impact
Hydrovakken (`soort_vak` leeg) met debiet NULL: 0 in alle drie de databases. Met debiet 0: Bergermeer 2,
Oudorp 2, gga 6; daarvan heeft er 1 (gga) een inlaatdebiet boven de kleinste klasse. Dat is gedrag dat
altijd al zo was (geen wijziging op deze branch). Vóór `1624b12` (19 december 2026) gaf een hydrovak met
debiet NULL een fout en stopte het invullen; de drie databases hebben er geen, dus ook daar geen impact.
**0 hydrovakken.**

### Query voor de klant
```sql
SELECT ho.code, ho.debiet, ho.debiet_inlaat
FROM hydroobject ho JOIN kenmerken k ON k.hydro_id = ho.id AND k.soort_vak IS NULL
WHERE (ho.debiet IS NULL OR ho.debiet = 0) AND abs(coalesce(ho.debiet_inlaat, 0)) > 0.001666667;
```

### Advies
Niet opnieuw doorrekenen; alleen de documentatie aanpassen.

---

## Samenvatting

| Punt | Fout? | Impact bestaande uitkomsten (Bergermeer / Oudorp / gga) | Opnieuw doorrekenen? |
|---|---|---|---|
| 71 dubbele/lege code | ja, bij zulke invoer | 0 / 0 / 0 | nee; datacontrole uitbreiden |
| 78 taludvoorkeur-filter | waarschijnlijk niet bedoeld; vraag aan opdrachtgever | 0 / 0 / 0 (ingevuld vóór het filter); bij herhaling nu 249 / 80 / 2328 anders | nee; niet opnieuw invullen tot besluit |
| grondsoort hoofdletters | ja, robuustheid | 0 / 0 / 0 | nee |
| alleen inlaat getoetst | nee, ontwerpkeuze | 0 / 0 / 2 bij afvoertoets | nee |
| prioriteit ongebruikt | mogelijk (alleen Veen, kleine klassen); vraag | 0 / 0 / 6 | nee, eerst vraag |
| `save_to_database` filter | ja, klein | 0 / 0 / 0 | nee |
| zonder debiet → klasse inlaat | nee in code, ja in docs | 0 / 0 / 0 | nee |

- De drie onderzochte gebieden zijn ingevuld vóór het talud-filter van 6 november 2025; geen van de punten
  heeft hun bestaande uitkomst aantoonbaar beïnvloed. Opnieuw doorrekenen is daarvoor niet nodig.
- Het talud-filter (78) heeft wel grote gevolgen voor elk gebied dat sindsdien is of wordt ingevuld:
  sloten met voorkeurstalud 1:2 krijgen minimaal A1v (6,20 × 1,00 m) of niets. Voorstel: optie B (voorkeur
  binnen de klasse), na akkoord van de opdrachtgever. Gebieden die na november 2025 zijn ingevuld, nalopen
  met `query_klasse.sql`.
- Bijvangst (buiten #43, voorstel `follow-up`): opnieuw "standaardprofielen invullen" overschrijft ook
  handmatige keuzes (Bergermeer 702, gga 1677 met de huidige code).
- Niet bepaald: waarom 533 bestaande gga- en 223 bestaande Bergermeer-standaardkeuzes niet te reproduceren
  zijn (later gewijzigd debiet, handmatige keuze, of de oudere csv bij Bergermeer). De testsetcijfers uit
  het ticket (8 van 64) heb ik niet opnieuw nagerekend.
