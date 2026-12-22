# Uitkomst onderzoek #44: aanwijzen in het leggerscherm

Branch `onderzoek-impact` (PR #38). Er is niets in de repo gewijzigd. Alles staat in de werkmap
een werkmap buiten de repo:

- `tests/test_ticket44.py`: tests op de kleine testset (punten 60, 140 en de docstringpunten);
- `tests/test_bergermeer_2217.py`: punt 60 op een kopie van Bergermeer (hydrovak 2217);
- `tests/conftest.py`: laadt de fixtures van de repo (`hoofdvenster`, `ketendatabase`);
- `q60.sql`, `q60b.sql`, `q140.sql`: queries voor de klant;
- `scripts/acties_140.py`, `scripts/volgorde.py`: analyse op de drie databases;
- kopieën van de drie databases en `testset_keten.sqlite` (testset na de rekenketen).

Draaien vanuit de repomap:
`pixi run pytest <werkmap>/tests/test_ticket44.py -p no:cacheprovider --rootdir . -s`.
Uitkomst: 11 tests geslaagd, en 1 geslaagd voor Bergermeer.

Achtergrond bij de databases:

- **Oudorp** heeft alleen keuzes uit het automatisch invullen: 221 keuzes, allemaal met hetzelfde
  tijdstip `2025-06-23 08:21:42` en zonder microseconden. In het leggerscherm is daar nog niets
  aangewezen.
- **Bergermeer**: 1.375 keuzes uit het leggerscherm, van 2024-04-29 tot 2025-01-22.
- **Geestmerambacht (GGA)**: 3.557 keuzes uit het leggerscherm, van 2025-07-22 tot 2026-01-30.
- Een keuze uit het leggerscherm herken je aan microseconden in `selected_on`. Het automatisch
  invullen schrijft het tijdstip zonder microseconden.

---

## Punt 60: variant aanvinken bij `soort_vak` 3 of 4

### Nu
- `loop_tree` (`gui/views/legger_network_tree.py:296`) slaat een hydrovak met `soort_vak` 3 of 4
  over, ook als het het hydrovak is waar de gebruiker zelf een variant aanvinkt (`variant_id`
  gegeven). Er wordt niets opgeslagen en er komt geen melding. Het vinkje blijft aan, en het
  vinkje van de opgeslagen keuze gaat uit (`data_changed_variant`,
  `gui/views/legger_network_variants.py:405`).
- Aangetoond op Bergermeer, hydrovak 2217 (`soort_vak` 3, opgeslagen keuze `US_0040A_stand_C1k`).
  Wie `US_0040A_stand_R1k` aanvinkt, ziet in de tabel alleen R1k aangevinkt. In de database staat
  nog C1k, er is niets gewijzigd en de undo-stapel is leeg.
- Hetzelfde op de testset, met een standaardvariant toegevoegd aan kunstwerkvak 339688
  (`test_60_vinkje_bij_kunstwerkvak_slaat_niets_op`).
- **Nieuw gevonden bijeffect** (`test_60_bovenstrooms_wordt_wel_doorgetrokken`): de doorloop
  stopt niet bij het kunstwerkvak. Met "bovenstrooms (met zijtakken) tot eind" kregen 29
  bovenstroomse hydrovakken een profiel met de diepte van de variant die bij het kunstwerkvak is
  aangevinkt. Het kunstwerkvak zelf kreeg niets.
  - De begroeiingsvariant van die variant gaat daarbij niet mee, ook niet bij "alle bovenstroomse
    hydrovakken". De overname staat in de overgeslagen tak (regel 304-305).
  - Daardoor kregen de bovenstroomse hydrovakken hun eigen begroeiingsvariant (`_0.35-3`) en niet
    die van de aangevinkte variant (2).
- Ook een handmatig profiel bij een kunstwerk- of pseudovak loopt hier vast.
  `update_available_profiles` slaat de variant op en vinkt hem aan (via `data_changed_variant`),
  maar de keuze wordt niet opgeslagen.
- Een **al opgeslagen** keuze bij een kunstwerkvak (uit een oudere versie) wordt goed getoond in
  de boom en de tabel, en "wis" en "undo" werken (`test_60_bestaande_keuze_kunstwerkvak`).
- Doortrekken over een kunstwerkvak heen slaat het over, ook als het een passende variant heeft
  (`test_60_doortrekken_over_kunstwerkvak_heen`).

### Bedoeld
Sinds commit `116706d` ("omgang pseudo en kunstwerkvakken", 23 mei 2025) is de lijn dat
kunstwerk- en pseudovakken geen profiel krijgen. Dat blijkt uit vier plekken:

- standaardprofielen en het automatisch invullen alleen bij `soort_vak` leeg
  (`core/automatic_fill_legger.py:140`, `core/theoretical_profiles.py:770`);
- de datacontrole slaat ze over (`core/validate_database.py:286`);
- het verhang telt hun profiel niet mee (`core/calc_gradient.py:49`);
- het doortrekken slaat ze over.

Het vinkje is dus niet bedoeld om een keuze op te slaan. Bedoeld is: niet aan te vinken, of
terugspringen met een melding, en niet bovenstrooms doortrekken.

### Fout?
Ja, in de bediening:

- het scherm toont een keuze die niet is opgeslagen;
- er wordt bovenstrooms doorgetrokken vanaf een hydrovak dat zelf niets krijgt, en daarbij gaat
  de begroeiingsvariant niet mee.

### Herstelvoorstel (schets, niet toegepast)
```diff
--- gui/views/legger_network_variants.py  (data_changed_variant, kolom active)
         item = self.variant_model.rows[index.row()]
         if self.variant_model.columns[index.column()].name == "active":
             if item.active.value:
+                if self.legger_model.selected.hydrovak.get("soort_vak") in (3, 4):
+                    # kunstwerk- en pseudovakken krijgen geen profiel; vinkje terug naar de opgeslagen keuze
+                    messagebar_message("Profielkeuze",
+                        "Een kunstwerkvak of pseudovak krijgt geen profiel; er is niets opgeslagen.", 1, 15)
+                    self.update_available_variants()
+                    return
                 self.show_edit_manual_input_button.setDisabled(False)
--- gui/views/legger_network_variants.py  (update_available_variants)
+        is_kunstwerk = item.hydrovak.get("soort_vak") in (3, 4)
+        self.show_manual_input_button.setDisabled(is_kunstwerk)   # geen handmatig profiel op 3/4
```
Er is een alternatief als de opdrachtgever wél een keuze bij 3 en 4 wil. Laat in `loop_tree` de
overslag alleen gelden voor bovenstroomse hydrovakken:

```diff
-        elif node.hydrovak["variant_min_depth"] is None or node.hydrovak.get("soort_vak") in [3, 4]:
+        elif node.hydrovak["variant_min_depth"] is None or (
+            variant_id is None and node.hydrovak.get("soort_vak") in [3, 4]
+        ):
```
Beide varianten wijzigen gedrag en de referentie van de schermen. Dat gaat via overleg.

### Impact (per database)
| | kunstwerkvak (3) | pseudovak (4) | 3/4 met varianten (alleen daar kan 60 optreden) | 3/4 met opgeslagen keuze | sporen van 60 |
|---|---|---|---|---|---|
| Bergermeer | 186 | 25 | 211 (alleen standaardprofielen) | 98 + 12 = 110, laatste op 2025-01-22 | geen |
| Oudorp | 58 | 7 | 0 | 0 | kan niet optreden |
| GGA | 692 | 160 | 1 (pseudovak 1615501, handmatig profiel `m_1615501_1.05_2`) | 0 | 1 hydrovak |

- **Bergermeer.** Alle keuzes zijn van vóór de overslag (mei 2025), dus punt 60 kan daar niet
  zijn opgetreden. Het omgekeerde staat er wel: 110 kunstwerk- en pseudovakken hebben een
  standaardprofiel als keuze.
  - Die keuzes kwamen uit het doortrekken van de oude code. Van de standaardprofielen die
    bovenstrooms in een doortrekactie zijn gekozen, liggen er 13 op 3/4 (12 × `soort_vak` 3, 1 × 4).
  - Hun profiel telt niet mee in het verhang, maar staat wel in de DAMO-export en op de kaart.
  - Of die keuzes moeten blijven, is een beslissing voor de opdrachtgever. Ze vallen niet onder
    punt 60.
- **GGA.** Hydrovak 1615501 (OAF-A-16272, pseudovak) heeft een handmatig profiel zonder
  opgeslagen keuze. Dat is vrijwel zeker punt 60: de gebruiker maakte een profiel aan, dat werd
  aangevinkt, en het is nooit opgeslagen.
  - Bovenstrooms zijn geen sporen van een doorgetrokken diepte (1,05 m) te vinden.
  - De buren 340923 en 1615495 hebben diepte 0,70, gekozen op 2026-01-26.
- **Niet te bepalen.** Of gebruikers in GGA vanaf een kunstwerkvak bovenstrooms hebben
  doorgetrokken, valt niet uit de database af te leiden: het startvak wordt niet opgeslagen. Wel
  hebben alleen kunstwerk- en pseudovakken met varianten een vinkje om aan te klikken, en dat is
  in GGA er maar één.

### Query voor de klant
`q60.sql` (overzicht) en `q60b.sql` (handmatig profiel bij 3/4 zonder keuze):
```sql
SELECT ho.id, ho.code, k.soort_vak, v.id AS handmatig_profiel, g.variant_id AS opgeslagen_keuze
FROM varianten v
JOIN kenmerken k ON k.hydro_id = v.hydro_id
JOIN hydroobject ho ON ho.id = v.hydro_id
LEFT JOIN geselecteerd g ON g.hydro_id = v.hydro_id
WHERE k.soort_vak IN (3, 4) AND v.id LIKE 'm\_%' ESCAPE '\'
  AND (g.variant_id IS NULL OR g.variant_id <> v.id);
```
Voor de 110 keuzes bij kunstwerk- en pseudovakken (Bergermeer):
```sql
SELECT g.hydro_id, k.soort_vak, g.variant_id, g.selected_on
FROM geselecteerd g JOIN kenmerken k ON k.hydro_id = g.hydro_id
WHERE k.soort_vak IN (3, 4);
```

### Advies
- **GGA: ja**, alleen hydrovak 1615501: beslissen of dat pseudovak een profiel hoort te hebben.
- **Bergermeer: nee** voor punt 60. Wel een beslissing over de 110 oude keuzes bij 3 en 4.
- **Oudorp: nee.**

---

## Punt 140: standaardprofiel doortrekken geeft bovenstrooms geen standaardprofiel

### Nu
- Bovenstrooms zoekt `loop_tree` op totale diepte (marge 0,000001) en begroeiingsvariant
  (`gui/views/legger_network_tree.py:321-339`). Er wordt niet naar `standaard_profiel_code`
  gekeken en de query heeft geen `ORDER BY`. Daarna wordt de eerste rij genomen.
- In de praktijk is dat de rij met het laagste rowid. Het plan is `SEARCH varianten USING INDEX
  ix_varianten_hydro_id`. Berekende varianten worden vóór de standaardprofielen ingevoegd.
- Gemeten over alle combinaties van hydrovak, diepte en begroeiing waar zowel een berekende als
  een standaardvariant bestaat:

  | Database | Combinaties | Hydrovakken | Standaardvariant eerst |
  |---|---|---|---|
  | Bergermeer | 30.591 | 1.513 | 0 |
  | Oudorp | 4.621 | 230 | 0 |
  | GGA | 110.680 | 5.315 | 2 |
  | testset | 597 | 53 | 0 |

  Een standaardprofiel wordt bovenstrooms dus alleen gekozen waar géén berekende variant van
  dezelfde diepte is.
- Tests (`test_140_standaardprofiel_doortrekken`, strategie "bovenstrooms tot waarde"):

  | Gekozen bij | Bovenstrooms gekozen | Standaardprofiel met dezelfde code bovenstrooms? |
  |---|---|---|
  | 1526239: `…_stand_A1v` (1,0 m) | `86074_0.85-3`, `86076_0.85-3`, `1700938_0.85-3` | nee: A1v ontbreekt daar (talud 2 valt af door het voorkeurstalud 1,5) |
  | 86074: `…_stand_R1v` (0,4 m, vol) | `86076_0.25-3`, `1700938_0.25-3` | ja: `OAF-Q-74373_stand_R1v` en `OAF-A-18235_stand_R1v`, met dezelfde diepte én begroeiing |
  | 86074: `…_stand_T1h` (0,5 m, half) | `86076_0.35-3`, `1700938_0.35-3` (begroeiing vol) | ja: `…_stand_T1h` |

- Met filter "standaard" gaat de begroeiingsvariant van het gekozen standaardprofiel ook bij
  "alle bovenstroomse hydrovakken" niet mee. De filterwaarde is een tekst, dus regel 304 neemt
  niets over. Bovenstrooms komt dan de eigen begroeiingsvariant van het hydrovak (T1h half →
  `_0.35-3` vol).
- Verder waargenomen, zoals al vastgelegd:
  - het filter "kwart" toont ook het gekozen profiel; dat staat zo in de docstring van
    `update_available_variants`, bewust ("plus de gekozen variant");
  - zonder variant met dezelfde diepte stopt het doortrekken in die tak (stap 5). Er komt dan
    niets fout in de database, het blijft leeg of oud.

### Bedoeld
De opdrachtgever noteerde: "standaard profiel heeft de voorkeur". Dat is nog niet als regel
vastgelegd. Drie mogelijke regels:

1. Bovenstrooms het standaardprofiel met **dezelfde profielcode**. Is dat er niet, dan
   terugvallen op 2 of 3.
2. Bovenstrooms bij gelijke diepte en begroeiing **een standaardprofiel vóór een berekende
   variant**.
3. Als er geen standaardprofiel past: **stoppen** in die tak (zoals nu bij "geen variant") of
   terugvallen op de berekende variant (zoals nu).

De testset laat zien dat regel 1 en regel 2 verschillen:

- bij R1v vinden beide hetzelfde standaardprofiel;
- bij T1h vindt alleen regel 1 iets, omdat de diepte gelijk is maar de begroeiing (zie hierboven)
  niet;
- bij A1v vindt geen van beide iets.

Een standaardprofiel is aan een debietklasse gekoppeld. Met dezelfde code bovenstrooms hoort
het dus bij het debiet van het gekozen hydrovak, niet bij dat van het bovenstroomse. Dat is
inhoudelijk een andere keuze dan "dezelfde diepte".

**De regel kiest de opdrachtgever.**

### Fout?
Geen programmeerfout, wel twee zwakke plekken:

- de keuze tussen gelijke varianten hangt af van de invoegvolgorde (geen `ORDER BY`);
- de begroeiingsvariant van het gekozen profiel gaat bij filter "standaard" niet mee.

Het gedrag past niet bij de wens van de opdrachtgever.

### Herstelvoorstel (schets, niet toegepast)
```diff
--- gui/views/legger_network_tree.py  (loop_tree)
     def loop_tree(self, node, depth=None, ..., traject_nodes=None,
+                  standaard_code=None):
 ...
             if variant_id is not None:
                 profile_variant = self.session.query(Varianten).filter(Varianten.id == variant_id)
                 if (begroeiingsvariant is None or begroeiingsvariant == "all") and profile_variant.count():
                     begroeiingsvariant = profile_variant[0].begroeiingsvariant_id
+                if profile_variant.count():
+                    standaard_code = profile_variant[0].standaard_profiel_code
             else:
-                if (...all_upstream...):
+                profile_variant = None
+                if standaard_code is not None:       # regel 1: zelfde profielcode
+                    profile_variant = self.session.query(Varianten).filter(
+                        Varianten.hydro_id == node.hydrovak.get("hydro_id"),
+                        Varianten.standaard_profiel_code == standaard_code)
+                    if profile_variant.count() == 0:
+                        profile_variant = None       # terugvallen (of: return, als regel 3 'stoppen' is)
+                if profile_variant is None and (...all_upstream...):
                     ... (bestaande zoektocht op diepte)
+                profile_variant = profile_variant.order_by(
+                    Varianten.standaard_profiel_code.is_(None),   # regel 2: standaard eerst
+                    Varianten.id)                                  # vaste volgorde
 ...
             hydrovakken = self.loop_tree(young, ..., traject_nodes=traject_nodes,
+                                         standaard_code=standaard_code)
```
- Leg het gekozen gedrag vast in `tests/test_doortrekken.py`. De case "standaard" in
  `test_begroeiingsfilter_met_doortrekken` verandert dan; dat gaat via overleg.
- Daarnaast kan de begroeiingsvariant bij filter "standaard" of "opgegeven" overgenomen worden
  van het gekozen profiel. Vervang `begroeiingsvariant == "all"` door
  `isinstance(begroeiingsvariant, str)`.

### Impact (per database)
De doortrekacties zijn gereconstrueerd uit `selected_on`: keuzes uit het leggerscherm die binnen
1 seconde op elkaar volgen vormen één actie, en de eerste keuze is het startvak. De uitkomst is
gelijk bij een venster van 0,3 en van 3 seconden.

| Database | Acties met >1 hydrovak | Acties die met een standaardprofiel beginnen | Waarvan doorgetrokken | Bovenstrooms een berekende variant van dezelfde diepte (situatie 140) |
|---|---|---|---|---|
| Bergermeer | 43 | 214 | 14 | **2 hydrovakken**: 350727 (`350727_0.25-3` na `OAF-Q-111993_stand_R1v`) en 595211 (`595211_0.25-3` na `OAF-JF-787_stand_R1v`); bij beide bestaat `…_stand_R1v` met dezelfde diepte en begroeiing |
| Oudorp | 0 | 0 | 0 | 0 (alleen automatisch ingevuld) |
| GGA | 16 | 804 | 0 | 0 |

- In Bergermeer kregen bij de doorgetrokken standaardacties nog 13 bovenstroomse hydrovakken een
  standaardprofiel. Dat waren allemaal kunstwerk- of pseudovakken met alleen standaardprofielen
  (zie punt 60).
- In GGA zijn de 804 standaardprofielen per hydrovak gekozen, niet doorgetrokken.
- **Beperking.** Alleen de laatste keuze per hydrovak staat in de database. Keuzes die later zijn
  overschreven, tellen niet mee, en een actie die langer duurt dan 1 seconde per stap zou worden
  gemist. De twee gevonden gevallen zijn niet fout volgens de huidige code. Ze wijken alleen af
  van de nieuwe wens.

### Query voor de klant
`q140.sql`:
```sql
WITH k AS (
    SELECT g.hydro_id, g.variant_id, g.selected_on, julianday(g.selected_on) AS jd,
           v.diepte, v.begroeiingsvariant_id AS bv, v.standaard_profiel_code AS code
    FROM geselecteerd g JOIN varianten v ON v.id = g.variant_id
    WHERE g.selected_on LIKE '%.%'
),
start AS (
    SELECT a.* FROM k a
    WHERE a.code IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM k b WHERE b.jd < a.jd AND a.jd - b.jd <= 1.0 / 86400)
)
SELECT s.hydro_id AS start_hydro_id, s.variant_id AS start_standaardprofiel, s.selected_on,
       k.hydro_id, k.variant_id AS gekozen,
       (SELECT v.id FROM varianten v WHERE v.hydro_id = k.hydro_id AND v.standaard_profiel_code = s.code) AS standaard_zelfde_code,
       (SELECT v.id FROM varianten v WHERE v.hydro_id = k.hydro_id AND v.standaard_profiel_code IS NOT NULL
          AND abs(v.diepte - k.diepte) < 1e-6 AND v.begroeiingsvariant_id = k.bv LIMIT 1) AS standaard_zelfde_diepte
FROM start s
JOIN k ON k.jd > s.jd AND k.jd - s.jd <= 1.0 / 86400
      AND k.code IS NULL AND k.variant_id NOT LIKE 'm\_%' ESCAPE '\'
      AND abs(k.diepte - s.diepte) < 1e-6
ORDER BY s.selected_on;
```
Uitkomst: Bergermeer 2 rijen, Oudorp en GGA 0.

### Advies
**Nee**, geen brede hercontrole. Eerst de gewenste regel vastleggen (1, 2 of 3). Daarna in
Bergermeer de twee hydrovakken 350727 en 595211 nalopen. GGA en Oudorp hoeven niet opnieuw.

---

## Docstringpunten

### `loop_tree`: `.like(int)` en het leegmaken van `traject_nodes`
- **Nu.**
  - `Varianten.begroeiingsvariant_id.like(begroeiingsvariant_int)` geeft
    `begroeiingsvariant_id LIKE 2`. Een geheel getal bevat geen `%` of `_`, dus dat werkt als
    gelijkheid. `test_like_gelijk_aan_is` laat voor id 1, 2 en 3 hetzelfde aantal rijen zien als
    `=`.
  - `traject_nodes.pop(0)` leegt de lijst `traject` van `data_changed_variant`. Die lijst wordt
    daarna niet meer gebruikt (`gui/views/legger_network_variants.py:416-447`, 495-516).
- **Bedoeld:** `==`, en de lijst van de aanroeper ongemoeid laten.
- **Fout?** Nee, geen effect op de uitkomst. Alleen onderhoud.
- **Herstelvoorstel:** `Varianten.begroeiingsvariant_id == begroeiingsvariant_int` en
  `traject_nodes = list(traject_nodes)` bij binnenkomst. Dit hoort bij #46 (geen effect).
- **Impact:** 0 in alle drie de databases.
- **Query voor de klant:** niet nodig.
- **Advies:** nee.

### `find_endpoint_traject_without_legger_profile`: `end_point` wordt overschreven
- **Nu.** `test_volgend_eindpunt`: startpunt 1526239, met de keuzes van 86074, 1700938 en 86076
  gewist.
  - "Volgend eindpunt" kiest 339524. Dat ligt voorbij 86076, het meest bovenstroomse hydrovak
    zonder keuze, en heeft zelf al een keuze.
  - Het traject naar het eindpunt is 339524, 86076, 1700938, 1700939, 86074, 86075, 1526239.
- **Bedoeld (vermoedelijk):** het eindpunt op het laatste hydrovak zonder keuze (86076). Dan
  zijn alle hydrovakken op het traject in te vullen of kunstwerkvakken.
- **Fout?** Ja, klein.
  - Met "gekozen traject tot waarde" geen effect: het doortrekken stopt bij de eerste bestaande
    keuze.
  - Met "**gekozen traject tot eind**" wordt de bestaande keuze voorbij het missende hydrovak
    (hier 339524) overschreven. De gebruiker ziet het eindpunt wel in de boom.
- **Herstelvoorstel:**
  ```diff
  -            for child in childs:
  -                none_values, end_point = loop(child)
  -                if none_values:
  -                    return True, end_point
  +            for child in childs:
  +                none_values, child_end = loop(child)
  +                if none_values:
  +                    return True, child_end
  ```
  `end_point` blijft dan `node`.
- **Impact:** niet te bepalen uit de database. Welk eindpunt en welke strategie zijn gebruikt,
  wordt niet opgeslagen. Het zou zichtbaar zijn als een overschreven keuze in een doortrekactie
  met "tot eind", maar dat is niet te onderscheiden van een bewuste keuze.
- **Query voor de klant:** geen bruikbare.
- **Advies:** nee voor hercontrole; wel herstellen.

### `_apply_history`: wisselen van boom mislukt na bevestiging
- **Nu.** Mislukt `_switch_to_context`, dan worden de wijzigingen toch in de database gezet. De
  hydrovakken tellen dan als "buiten de getoonde boom", met een melding
  (`gui/views/legger_network_undo.py:288-336`).
- **Bedoeld:** de stap doorvoeren zoals vastgelegd. Dat gebeurt: de database krijgt precies de
  oude of nieuwe keuzes uit de stap. Alleen de boom laat ze niet zien.
- **Fout?** Geen effect op de uitkomst. Hooguit verwarrend in beeld. Aan de code vastgesteld,
  niet met een test nagespeeld.
- **Herstelvoorstel:** bij `switched is False` na bevestiging afbreken met een melding, of laten
  zoals het is. Dit hoort bij #46.
- **Impact:** 0.
- **Query voor de klant:** niet nodig.
- **Advies:** nee.

### `save_remarks`: `hydrovak["id"]` in plaats van `"hydro_id"`
- **Nu.** In `test_save_remarks_id_gelijk_aan_hydro_id` zijn `id` en `hydro_id` bij alle 40
  items van de boom gelijk. `hydro_id` is in de boom gekoppeld aan attribuut `id`
  (`gui/qt_models/legger_tree_fields.py:241`).
- **Fout?** Nee. Het gaat bovendien om opmerkingen, en die tellen volgens de indeling niet mee
  voor de uitkomst.
- **Herstelvoorstel:** `hydrovak.get("hydro_id")` voor de eenheid (#46).
- **Impact:** 0.
- **Query voor de klant:** niet nodig.
- **Advies:** nee.

---

## Punten 92, 102 en 105 (al hersteld in PR #38)
Al gemeten in de tabel "Herstelde punten" van `docs/plannen/bevindingen.md`:

- **92** (doortrekken na een wissel van het categoriefilter): niet te bepalen uit de database.
- **102** (handmatig talud bij opnieuw opslaan): niet opgetreden. Er is één paar in GGA, beide
  met talud 1,5 en niet gekozen.
- **105** (rekenvenster op de vorige database): niet te bepalen uit de database.

Geen nieuwe metingen gedaan.

---

## Samenvatting
- **60 is een fout in de bediening.**
  - Bij een kunstwerk- of pseudovak staat het vinkje aan zonder opgeslagen keuze, en de diepte
    wordt wel bovenstrooms doorgetrokken, zonder de begroeiingsvariant.
  - Aangetoond met tests op de testset en op Bergermeer (2217).
  - Opgetreden: 1 hydrovak in GGA (pseudovak 1615501, handmatig profiel niet opgeslagen).
    Bergermeer niet: alle keuzes zijn van vóór de overslag. Oudorp kan niet.
  - Bergermeer heeft wel 110 oude keuzes bij kunstwerk- en pseudovakken. Over het houden daarvan
    beslist de opdrachtgever.
- **140 is geen programmeerfout, maar past niet bij de wens "standaardprofiel heeft de voorkeur".**
  - Bij gelijke diepte wint in de praktijk altijd de berekende variant (invoegvolgorde, geen
    `ORDER BY`).
  - Te kiezen regel: zelfde profielcode, of standaardprofiel eerst bij gelijke diepte, met een
    terugval.
  - Situatie 140 in uitgevoerde gebieden: Bergermeer 2 hydrovakken (350727 en 595211), GGA 0,
    Oudorp 0.
- **Docstringpunten.**
  - Alleen het eindpunt van "Volgend eindpunt" ligt soms te ver. Dat kan met "gekozen traject tot
    eind" een bestaande keuze overschrijven, maar is niet terug te vinden in de database.
  - `.like`, `traject_nodes`, `_apply_history` en `save_remarks` hebben geen effect op de uitkomst.
- **Opnieuw controleren:** GGA 1615501, en in Bergermeer 350727 en 595211 nadat de regel voor 140
  is gekozen. De rest niet.
