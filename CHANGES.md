# Changelog leggertool

Per versie staat hier wat er voor de gebruiker is veranderd. Het versienummer staat in
`metadata.txt` en is zichtbaar in de titel van het venster voor het kiezen van de
leggerdatabase. Nieuwe wijzigingen komen bovenaan, onder de versie waarin ze uitkomen.

## 2.3.0 (21 december 2026)

Deze versie is vooral een opgeschoonde en geteste versie van 2.2.0. De rekenuitkomsten zijn
op drie volledige polders gelijk gebleven, met de uitzonderingen die hieronder bij Opgelost
staan. Het onderzoek naar punten die mogelijk wel invloed hebben op het aanwijzen loopt via
#47.

### Nieuw
- Ook het lengteprofiel heeft een stippellijn op de leggerdiepte van het gekozen profiel.
- De datacontrole waarschuwt als het zomerpeil onder het streefpeil ligt.
- Bij het aanmaken van een leggerdatabase volgt een waarschuwing als brontabellen niet zijn
  ingelezen; ontbreekt een brontabel helemaal, dan stopt de import met een melding.
- Wijkt een bestaande leggerdatabase af van de verwachte tabellen en kolommen, dan staat dat
  na "kies leggerdatabase" als waarschuwing in de berichtenbalk.
- Het rekenvenster toont de waarschuwingen van het herverdelen van de debieten.
- "Punten snappen" meldt punten die na het snappen nog bijna samenvallen.

### Gewijzigd
- De losse vensters (leggerdatabase kiezen, rekenscherm, aangepast profiel, kijkprofiel)
  blijven vóór QGIS staan. Het venster "Aangepast profiel" blijft niet meer vóór andere
  programma's staan.
- De knoppen van de leggertool staan uit zolang er geen leggerdatabase is gekozen. Open
  vensters gaan mee als een andere leggerdatabase wordt gekozen.
- "Punten snappen" geeft bij herhaling dezelfde uitkomst.
- Een duiker die bij twee hydrovakken past, hoort altijd bij het dichtstbijzijnde.
- Standaardprofielen worden ook toegevoegd en ingevuld voor een hydrovak zonder debiet; daar
  geldt de kleinste debietklasse.
- De knop "zet begroeiing" wijzigt geen laag die al in bewerking staat.
- Wisselen van het categoriefilter laat het gekozen hydrovak los.
- De knop "Bewerk profiel" staat alleen aan als het hydrovak een gekozen profiel heeft, ook
  na wissen en undo.
- Het kijkprofiel toont de opgeslagen reden en hoort bij het hydrovak waarvoor het is
  geopend.
- "Controleer data" in het rekenscherm opent één rapportvenster in plaats van een nieuw
  venster bij elke klik.
- Teksten in de schermen verbeterd, onder meer "Sluiten" in plaats van "Cancel".

### Opgelost
- De overbreedte uit "profiel in profiel" was met de huidige QGIS altijd 0. Die waarde staat
  alleen in de kaartlaag "gekozen overbreedte totaal"; de keuze van het profiel, het verhang
  en de export gebruiken hem niet. Draai "profiel in profiel" opnieuw voor de juiste waarden.
- De kolom `waarschuwing` staat nu ook echt in de DAMO-export naar GeoPackage.
- "Profiel in profiel" gaf een fout bij een gemeten profiel zonder punten van soort `Z1`, of
  bij een filter op één profiel.
- Een handmatig profiel met een eigen talud kreeg na "Bewerk profiel" het standaardtalud.
- Het verhang van een handmatig profiel zonder overdiepte werd bij elke opening opnieuw
  berekend.
- Een open rekenscherm rekende na het kiezen van een andere leggerdatabase door op de vorige.
- Ontbrekende peilen werden niet afgeleid in een database zonder ruimtelijke index.
- Precies 0,05 m waterdiepte bij inlaat gold ten onrechte als te weinig.
- Het eerste hydrovak van een gebied was niet te kiezen via de kaart of het zoekveld.
- Het gekleurde traject op de kaart miste het hydrovak direct onder een splitsing met drie of
  meer aftakkingen.
- Een kruisje op coördinaat (0, 0) op de kaart is verdwenen.
- De knop "zet begroeiing" gaf bij elke keuze een fout.
- De DAMO-export meldde "Export gelukt." ook na annuleren of een mislukte export.
- Annuleren van de bestandsdialoog bij het kiezen of aanmaken van een leggerdatabase gaf een
  fout.
- Er kunnen niet meer meerdere kijkprofielvensters tegelijk open staan.
- QGIS kon bij het opstarten blijven hangen door een koppeling met een debugger; die
  koppeling is verwijderd.
- Diverse foutmeldingen bij het sluiten van vensters, bij een verborgen begroeiingsvariant en
  bij stappen in het rekenscherm.

## 2.2.0 (17 december 2026)

### Nieuw
- Een ontbrekend streefpeil of zomerpeil wordt afgeleid uit de aanliggende hydrovakken, als
  die samen precies één peil hebben. Het hydrovak krijgt een melding in de nieuwe kolom
  `waarschuwing`, die ook in de DAMO-export staat (#26).
- Knop "Controleer data en vul ontbrekende peilen aan" in het scherm "Bereken de
  profielvarianten van de polder", met een rapport van wat er in de data ontbreekt (#26).
- Een aangepast profiel is op te slaan als de inlaat niet aan de norm voldoet of het
  afvoerdebiet ontbreekt; er staat dan een rode waarschuwing en het verhang blijft leeg
  (#35, #26).
- Stippellijn op de leggerdiepte van het gekozen profiel in de dwarsdoorsnede; het gekozen
  profiel is donkerder en dikker getekend en ligt bovenop (#34).
- Het versienummer staat in de titel van het venster voor het kiezen van de leggerdatabase.
- De plugin vraagt minimaal QGIS 3.34.

### Gewijzigd
- De knoppenbalk van het leggerscherm loopt door op een volgende rij als het venster te smal
  is. Met de onderdelen los kan het leggerscherm smaller, zodat het naast of achter de grafieken
  en de varianten past in plaats van eroverheen te tekenen.
- Undo, redo en wissen van de profielkeuze zijn herzien. Hoort een stap bij een ander gebied
  of een ander categoriefilter, dan vraagt de tool of daarheen geschakeld moet worden.
- De dieptereeks van de profielvarianten loopt tot en met de maximale diepte. Bij opnieuw
  berekenen kan er per hydrovak één diepere variant bijkomen.
- Bij het bewerken van een aangepast profiel komt "Marge onderhoud" uit het opgeslagen
  profiel in plaats van uit de standaardtabel.

### Opgelost
- De tool liep vast bij een hydrovak zonder streefpeil (#26).
- Wissen gevolgd door undo herstelde de keuze niet in de database.
- De rijkleur in de hydrovakkentabel werd niet bijgewerkt na undo, redo en wissen.
- Opmerkingen bij een aangepast profiel kwamen bij andere hydrovakken terecht.
- De hydraulische waterbreedte en bodembreedte van een aangepast profiel werden verkeerd
  opgeslagen, waardoor `geselecteerde_overbreedte` en `WS_BODEMBREEDTE` in de export niet
  klopten. Eerder aangemaakte aangepaste profielen houden hun oude waarden.
- Informatieve meldingen in de meldingenbalk gaven een fout.

## Tussen 2.1 en 2.2.0 (2020 tot en met 2026)

In deze periode zijn geen versies uitgebracht. De belangrijkste wijzigingen, op hoofdlijnen:

- Geschikt voor QGIS 3.44 en SQLAlchemy 2; de afhankelijkheid van het 3Di-pakket is vervallen.
- Debieten herverdelen naar primaire watergangen, met de keuze of de stroomrichting mag
  wijzigen, en het gebruik van het debiet uit FME.
- Inlaat: inlaatdebiet, zomerpeil en een eigen toets op het verhang bij inlaat.
- Standaardprofielen en automatisch invullen van de legger, met taludvoorkeur op basis van
  grondsoort.
- Aangepast profiel invoeren en bewerken, met een aanpasbare onderhoudsdiepte.
- Pseudovakken en kunstwerkvakken.
- Begroeiingsvarianten kiezen en doortrekken.
- Hydrovak zoeken en selecteren op de kaart, losse vensters voor grafieken en varianten.
- Export van de legger voor DAMO.
- Undo-knop en wis-knop voor de profielkeuze.

## 2.1 (juli 2020)

- Berekening van het totale verhang per gebied.

## 2.0 (mei 2019)

- Geschikt voor QGIS 3.
