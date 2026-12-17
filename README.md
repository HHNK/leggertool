# Leggertool

QGIS-plugin van HHNK voor het toekennen van leggerprofielen aan watergangen (hydrovakken),
op basis van debieten uit 3Di en het verhang dat daarbij hoort. De plugin heet in QGIS
`legger` en is bedoeld voor QGIS 3.44.

## Documentatie

| Onderwerp | Waar |
|---|---|
| Installeren en `external/` vullen | [docs/installatie.md](docs/installatie.md) |
| Ontwikkelen: omgeving, structuur, tests, richtlijnen, CI, release | [docs/ontwikkelen.md](docs/ontwikkelen.md) |
| Berekeningen en verwerkingen per onderdeel | [docs/berekeningen/](docs/berekeningen/README.md) |
| Modellen en kaartlagen van het hoofdvenster | [docs/models.md](docs/models.md) |
| Wijzigingen per versie | [CHANGES.md](CHANGES.md) |
| Werkwijze, ook voor agents | [AGENTS.md](AGENTS.md) |

## Snel beginnen

Installeer [pixi](https://pixi.sh) en draai vanuit de map van de plugin:

    pixi install            # eenmalig, haalt QGIS en de tools op
    pixi run test           # de tests
    pixi run style-check    # opmaak en volgorde van imports
    pixi run lint           # lintcontrole
    pixi run external       # vult external/ met de pakketten die de plugin meebrengt

Een losse QGIS-installatie is voor de tests niet nodig.
