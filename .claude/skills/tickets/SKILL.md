---
name: tickets
description: Gebruik bij het schrijven van een GitHub-ticket voor de leggertool, bij het koppelen van een ticket aan een PR, of als je onderweg iets vindt dat buiten de opdracht valt.
---

# Tickets

Tickets staan in `HHNK/leggertool`. Er is geen projectbord en er zijn geen statussen: een
ticket is open of gesloten.

## Opbouw

Titel: kort en feitelijk, wat er aan de hand is of wat er moet komen. Tekst met kopjes en
opsommingen, zonder ik-vorm:

```markdown
## Aanleiding
Wat er misgaat of ontbreekt, en voor wie. Bij een fout: wat je deed, wat je zag en wat je verwachtte.

## Voorstel
Wat er moet veranderen. Noem bestanden als `pad/bestand.py` met functienaam.

## Afbakening
Wat er uitdrukkelijk niet bij hoort.

## Klaar als
- controleerbare punten, waaronder de test die het gedrag vastlegt
```

Laat een kopje weg als er niets onder staat. Noem geen `@naam` tenzij die persoon een
melding moet krijgen.

## Koppelen aan een PR

- In de PR-tekst: `Closes #nr` (of `Refs #nr` als de PR het ticket niet afrondt).
- In de commit: het ticketnummer tussen haakjes aan het eind, bijvoorbeeld
  `leggerdiepte als stippellijn in de dwarsdoorsnede (#34)`.

## Onderweg gevonden: label `follow-up`

Vind je tijdens het werk een fout of verbeterpunt dat buiten de opdracht valt, los het dan
niet stilzwijgend op. Maak een ticket met het label `follow-up` en noem in de tekst waar je
het tegenkwam (PR of ticket).

```bash
gh issue create --repo HHNK/leggertool --label follow-up --title "..." --body-file ticket.md
```

Bestaat het label nog niet: `gh label create follow-up --repo HHNK/leggertool --description "onderweg gevonden, later oppakken"`.

Een ticket aanmaken is zichtbaar voor anderen: leg de tekst eerst voor als er niet
uitdrukkelijk om het aanmaken is gevraagd.
