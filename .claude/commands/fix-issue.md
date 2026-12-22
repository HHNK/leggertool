---
description: Zoek een GitHub-ticket uit en los het op
argument-hint: [ticketnummer]
---

Bekijk ticket #$ARGUMENTS in deze repo.

!`gh issue view $ARGUMENTS`

Werk volgens `AGENTS.md`:

1. Begrijp de melding en zoek de oorzaak in de code; raad niet.
2. Schrijf eerst een test die de fout laat zien (op de kleine testset waar dat kan).
3. Los de oorzaak op op een eigen branch. Wijzigt daardoor een referentie-uitkomst, leg dan
   het verschil voor in plaats van de referentie zelf bij te werken.
4. Draai de skill `pre-pr-check` en meld wat er is gewijzigd en getest. Committen, pushen en
   een PR openen alleen als daarom is gevraagd.
5. Wat je onderweg vindt en buiten het ticket valt: een ticket met het label `follow-up`.
