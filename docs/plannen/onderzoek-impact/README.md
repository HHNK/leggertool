# Onderzoek naar de impact van gevonden fouten (#47)

Uitkomst van het onderzoek uit epic #47, per thema in #40 tot en met #45. De code is in dit
onderzoek niet gewijzigd. Elk punt is nagegaan op kopieën van de volledige databases van
Bergermeer, Oudorp en Geestmerambacht: de huidige code naast een herstelde kopie, met de
verschillen geteld in hydrovakken. De uitwerking per punt, met de SQL-query voor de klant en een
schets van het herstel, staat in de bestanden per thema; losse queries staan in `queries/`.

Stand: 22 december 2026, code van PR #38.

## Belangrijkste conclusie

In geen van de drie gebieden hoeft op grond van de duidelijke fouten een gekozen profiel te
worden aangepast. Wat wél verschilt na herstel, zit in debiet en richting van losse lijnen, in
`tot_verhang` (alleen gebruikt in de kaartlaag "Totale opstuwing") en in een handvol hydrovakken
om met de hand na te lopen. Twee punten veranderen wél gekozen profielen, maar zijn een keuze en
geen duidelijke fout: de drempel in het herverdelen van debieten (#40) en de taludvoorkeur bij
automatisch invullen (#43). Daarover beslist de opdrachtgever eerst.

Kanttekening: de geleverde databases van Bergermeer en Geestmerambacht wijken al af van een
herberekening met de huidige code (418 en 2672 hydrovakken). Ze zijn met een oudere versie of
andere instellingen doorgerekend. De cijfers hieronder gelden voor een herberekening.

## Per thema

| Thema | Punt | Fout? | Gekozen profiel anders (B/O/G) | Overig effect | Opnieuw doen? |
|---|---|---|---|---|---|
| #40 netwerk | 11/116 lijnnummer -1 | ja | 0/0/0 | debiet anders op 9/6/13 hydrovakken; G: primaire lijn, 39 hydrovakken krijgen `tot_verhang` | herstellen; doorrekenen als de lijn op een hoofdtak ligt |
| #40 | 63 debiet precies 0 | ja | 0/0/0 | 10/2/54 hydrovakken op debiet 0; `tot_verhang` op 10/1/30 | herstellen; doorrekenen waar `debiet = 0` |
| #40 | 66 waarschuwing weg | ja | – | niet opgetreden | herstellen |
| #40 | 75 debiet 0 uit import | ja | 0/0/0 | `tot_verhang` op 5/4/0 | herstellen |
| #40 | 68 snappen in een keten | beperking | – | niet meetbaar (al gesnapt) | nee |
| #40 | drempel `re_distribute_flow` | waarschijnlijk | 5/0/23 | debiet dichter bij 3Di in G, verder af in B | **vraag** |
| #40 | fase 3 en extra eindpunten | dode code | 0 | – | opruimen |
| #41 verhang | 65 omgekeerde lijn in keten | ja | 0 | O: 1 hydrovak (0,00002 → 0,135 m) | herstellen; testset-referentie wijzigt |
| #41 | 67 recursie | nee in praktijk | 0 | langste route 67/55/162 | herschrijven zonder recursie |
| #41 | `tot_verhang = 'NULL'` | ja | 0 | tekst `'NULL'` in een deel van de rijen | herstellen; één `UPDATE` |
| #42 varianten | geen variant na 1000 stappen | ja | 0 | 1 combinatie in B, 35 in G (9 hydrovakken), oude rijen blijven staan | herstellen, melden |
| #42 | vaste waarde bij B = 0 | ja | 0 | niet bereikt; negatief verhang bij kleine B | herstellen |
| #42 | breedte afronden | keuze | 0 (A/B), 3 (D) | – | **vraag** |
| #43 standaardprofielen | 78 taludvoorkeur | keuze | 0 bestaand; bij opnieuw invullen 249/80/2328 anders | – | **vraag** |
| #43 | 71, grondsoort, `variant_id` | ja | 0 | niet opgetreden | herstellen |
| #43 | `prioriteit` ongebruikt | keuze | – | 6 hydrovakken in G (Veen) | **vraag** |
| #44 aanwijzen | 60 aanvinken bij kunstwerk-/pseudovak | ja | G: 1 hydrovak | diepte wordt wel doorgetrokken; B: 110 oude keuzes op kunstwerk-/pseudovakken | herstellen; G 1615501 nalopen |
| #44 | 140 doortrekken standaardprofiel | keuze | B: 2 hydrovakken | bij gelijke diepte wint de berekende variant | **vraag** |
| #44 | volgend eindpunt | ja | niet te bepalen | kan een keuze overschrijven | herstellen |
| #45 profiel in profiel | 138 dubbele rijen | ja (uitlezen) | 0 | 18/9/0 hydrovakken dubbel in de view; 4 kleuren in B | herstellen; **vraag** welke fit |
| #45 | 136 diepte uit weggegooid profiel | ja | 0 | geldt alleen nieuwe imports | herstellen; testuitkomst wijzigt |
| #45 | docstringpunten | ja | 0 | niet opgetreden | herstellen |

B = Bergermeer, O = Oudorp, G = Geestmerambacht. De punten die in PR #38 al waren hersteld (64, 69,
70, 73, 74, 76, 77, 79, 80, 92, 102, 105) zijn opnieuw bevestigd en staan alleen in de bestanden
per thema.

## Wat in uitgevoerde gebieden opnieuw moet of moet worden nagelopen

Voor de drie onderzochte gebieden:

- **Bergermeer:** hydrovakken 350727 en 595211 nalopen zodra de regel voor punt 140 vastligt.
  Beslissen of de 110 oude keuzes op kunstwerk- en pseudovakken blijven (ze staan in de
  DAMO-export).
- **Geestmerambacht:** pseudovak 1615501 nalopen (handmatig profiel dat nooit als keuze is
  opgeslagen). De lege tabel `profielen` uitzoeken (geen gemeten diepte, geen profiel in profiel).
- **Oudorp:** niets.
- **Alle drie:** "verhang berekenen" is in de geleverde databases nooit opgeslagen
  (`tot_verhang` leeg); er hoeft dus niets te worden hersteld voor #41.

Voor gebieden van de klant, op de eigen database:

1. `SELECT count(*) FROM hydroobject WHERE debiet = 0` (punt 63). Rijen: na het herstel debieten
   herverdelen en verhang opnieuw berekenen.
2. De query bij punt 11 in `40-netwerk-en-debietverdeling.md`: ligt de laatste lijn op een
   hoofdtak, dan opnieuw doorrekenen.
3. `queries/44-q60.sql` en `queries/44-q140.sql` (punten 60 en 140): de genoemde hydrovakken met de
   hand nalopen.
4. `queries/43-query_klasse.sql` voor gebieden die na 6 november 2025 automatisch zijn ingevuld
   (taludvoorkeur): na het besluit over punt 78 alleen de getroffen hydrovakken opnieuw.
5. `SELECT count(*) FROM geselecteerd WHERE tot_verhang = 'NULL'`: zo ja, de `UPDATE` uit
   `41-verhang.md` draaien.

Let op: opnieuw "standaardprofielen invullen" overschrijft elke bestaande keuze waarvoor een
standaardprofiel wordt gevonden, ook een handmatige (zo beschreven in
`docs/berekeningen/automatisch-invullen.md`). Met de huidige code zou dat in Bergermeer 702 en in
Geestmerambacht 1677 niet-standaard keuzes overschrijven. Niet opnieuw invullen zolang punt 78 open
staat.

## Vragen aan de opdrachtgever

1. **Drempel in het herverdelen van debieten (#40).** De code bedoelde waarschijnlijk 3 → 2 → 1
   (zo werkte het vóór commit `6b7b079`), maar komt nu nooit op 1. Herstel verandert 5 gekozen
   profielen in Bergermeer en 23 in Geestmerambacht. Herstellen, en zo ja die gebieden opnieuw?
2. **Taludvoorkeur bij automatisch invullen (#43, punt 78).** Het filter kan een veel te groot
   profiel (A1v) of geen profiel geven. Voorstel: de voorkeur alleen laten kiezen binnen de
   debietklasse. Opties en gevolgen staan in `43-standaardprofielen.md`.
3. **Kolom `prioriteit` (#43).** Moet die meetellen bij de keuze? Raakt 6 hydrovakken in
   Geestmerambacht.
4. **Doortrekken van een standaardprofiel (#44, punt 140).** Bovenstrooms dezelfde profielcode
   zoeken, of bij gelijke diepte eerst het standaardprofiel? En wat als er geen standaardprofiel
   past?
5. **Oude keuzes op kunstwerk- en pseudovakken (#44, punt 60).** Laten staan of weghalen?
6. **Welke fit tonen bij meerdere gemeten profielen (#45, punt 138).** Bijvoorbeeld de laagste.
7. **Afronden van de breedte (#42).** Advies: niet afronden of op 8 cijfers (geen gekozen profiel
   anders).
8. **Bron van de formule voor de natte omtrek (#42).** Er staat nergens een bron bij.
9. **`tot_verhang` met handmatige eindpunten (#41).** Een flink deel van de hydrovakken krijgt dan
   geen `tot_verhang`. Is dat zo bedoeld?

## Stand van de herstellen (22 december 2026)

In deze branch hersteld, elk met een test die vóór het herstel faalde; geen bestaande test of
referentie gewijzigd:

- #40: waarschuwing ook met "stroomrichting aanpasbaar" (66); lijn met debiet 0 tegen de boom in
  wordt omgedraaid (75); de dode fase "extra eindpunten" in `force_direction` is weg.
- #41: `tot_verhang` leeg in plaats van de tekst `'NULL'`; route stroomopwaarts zonder recursie (67).
- #42: melding bij geen variant na 1000 stappen, verouderde rij weg.
- #43: keuze per hydrovak-id bij dubbele of lege code (71), met waarschuwing in de datacontrole;
  grondsoort zonder onderscheid in hoofdletters; geen keuze zonder `variant_id`.
- #44: aanvinken bij kunstwerk- of pseudovak geeft een melding en trekt niets door (60); volgend
  eindpunt niet voorbij het laatste hydrovak zonder keuze.
- #45: de twee docstringpunten in `profile_match_a`; elke rij in `profielfiguren` een eigen object
  in het model (138, zonder keuze welke fit wordt getoond).

Effect op de drie databases (rekenketen met de code vóór en na de herstellen, rij voor rij
vergeleken): geen gekozen profiel anders; `debiet` verschuift op 43/52/64 hydrovakken met hooguit
0,00007 m³/s (punt 75); daardoor wijkt het verhang van varianten in 33/34/57 hydrovakken af met
hooguit 0,25 cm/km (meestal 0,01); `tot_verhang` anders op 5/4/0 hydrovakken; de tekst `'NULL'`
verdwijnt uit 113/0/179 rijen; in Geestmerambacht zijn 8 verouderde varianten verwijderd.

Niet meegenomen:

- Categorie 1 vast in fase 3 van `force_direction` vervangen door `primary_forced_category`: voor
  de boom in het hoofdvenster is alleen gemeten dat het niets verandert, niet bewezen. Staat op
  branch `herstel-40` (commit `07c667f`).
- De stabiele vorm van de formule bij B = 0 (#42): verandert in de referentie van de kleine testset
  standaardprofielen en `tot_verhang` op ruisniveau (bijv. 4,388e-10 naar 4,390e-10); wacht op
  akkoord.

Onderweg gezien, nog open: de knop "Handmatig profiel" staat bij kunstwerk- en pseudovakken aan;
`get_gradient_norm` haalt geen witruimte van de grondsoort af; `CreateLeggerSpatialite` en
`maaktabellen` maken `profielfiguren` met en zonder primaire sleutel; een verwijderde variant kan
een rij in `profielfiguren` achterlaten; de testset crasht af en toe (Mac en Windows-CI) bij het
opruimen van de kaartlagen tussen twee tests.

## Herstellen die een vastgelegde uitkomst wijzigen

Deze herstellen gaan pas na akkoord, elk in een eigen commit:

- punt 11: `tests/test_gradient_graph.py::TestHerverdelingHuidigGedrag` (twee tests);
- punt 63: `tests/test_herverdelen_naar_rato.py::test_twee_lijnen_achter_een_zijtak_krijgen_nul`;
- punt 65: de referentie van de kleine testset (`06_verhang_berekenen`, 30 van 53 rijen 1 tot 4 cm
  hoger);
- punt 136: `tests/test_import_vullen.py`.

De overige herstellen veranderen geen vastgelegde uitkomst.

## Voorgestelde nieuwe tickets

- Opnieuw "standaardprofielen invullen" overschrijft handmatige keuzes (alleen hydrovakken zonder
  keuze invullen, of vragen om bevestiging).
- Lege tabel `profielen` in Geestmerambacht bij 60.266 profielpunten.
- In Bergermeer missen 1.344 varianten (7 gekozen) hun regel in `profielfiguren`; de plek in
  profiel in profiel komt een halve stap te ver naar rechts en verschuift in 4 paren door een exacte
  vergelijking van oppervlakken.
