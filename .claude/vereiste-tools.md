# Vereiste tools

Loop de tabel af bij een nieuwe machine: draai per tool het controlecommando en installeer
wat ontbreekt of te oud is. Houd de tabel bij als een tool of versie wijzigt.

| Tool | Controle | Minimaal | Installeren |
|---|---|---|---|
| git | `git --version` | 2.40 | macOS: `brew install git`; Windows: git-scm.com |
| pixi | `pixi --version` | 0.85 | macOS: `brew install pixi`; Windows: `winget install prefix-dev.pixi` |
| GitHub CLI | `gh --version` | 2.60 | `brew install gh` of `winget install GitHub.cli`, daarna `gh auth login` |
| QGIS 3.44 (optioneel) | menu Help, Over | 3.44 | alleen nodig om de plugin met de hand te proberen; de tests gebruiken de QGIS uit pixi |

## Daarna

1. `pixi install` in de map van de plugin: haalt QGIS 3.44, pytest, ruff en pre-commit op.
2. `pixi run postinstall`: zet de pre-commit-hooks.
3. `pixi run test`: moet zonder fouten doorlopen.
4. Wie de plugin in een eigen QGIS wil laden: `pixi run external --python <pad naar de python van QGIS>`
   (zie `docs/installatie.md`).
