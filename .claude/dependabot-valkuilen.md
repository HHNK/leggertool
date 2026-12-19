# Valkuilen bij Dependabot-PR's

Wat in deze repo anders loopt dan je zou verwachten. Vervang een regel die niet meer klopt;
vul niet aan.

| Wat | Regel | Waarom |
|---|---|---|
| GitHub Actions | Minor en patch komen gegroepeerd in één PR. Sha en versiecommentaar horen samen te wijzigen; controleer dat in de diff. | Alle actions staan op een volledige commit-sha |
| Majors van actions | Genegeerd; een major gaat met de hand via een eigen ticket. | `.github/dependabot.yml`, blok `ignore` |
| `prefix-dev/setup-pixi` | Na een bump de Windows-run met de hand starten (Actions, workflow `ci`, optie "ook op Windows draaien"). | De Windows-run draait niet vanzelf op een PR |
| `pixi-version` in de workflows | Staat vast op een versie en wordt niet door Dependabot bijgewerkt; met de hand ophogen in `ci.yml` en `security-scan.yml` tegelijk. | Geen action-versie maar een invoerwaarde |

## Niet gedekt door Dependabot

- **pixi en pypi** (`pixi.toml`, `pixi.lock`): bijwerken is handwerk met `pixi update`.
  Vondsten komen uit de workflow `security-scan`; afhandelen volgens de skill `beveiliging`.
- **`libabseil` voor Windows** staat bewust vast in `pixi.toml` (QGIS 3.44.14 laadt anders
  niet). Niet losmaken zonder de Windows-run te draaien.
- **QGIS zelf**: de versie in `pixi.toml` volgt de versie die de gebruikers hebben, niet de
  nieuwste.
