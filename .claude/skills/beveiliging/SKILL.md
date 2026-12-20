---
name: beveiliging
description: Gebruik als de workflow security-scan faalt of een issue opent, bij een Dependabot-PR, bij het bijwerken van een pakket in pixi.toml, of bij het accepteren van een CVE in .grype.yaml.
---

# Beveiliging van afhankelijkheden

Twee bronnen:

- **Dependabot** werkt alleen de GitHub Actions bij (wekelijks, minor en patch in één PR,
  majors genegeerd). Valkuilen: `.claude/dependabot-valkuilen.md`.
- **security-scan** (`.github/workflows/security-scan.yml`) scant met Grype de pixi-omgeving
  `plugin`: de pakketten die de plugin meebrengt in `external/`. Wekelijks, bij een PR die
  `pixi.toml`, `pixi.lock`, `.grype.yaml`, `tools/dev/controleer_grype.py` of de workflow
  zelf wijzigt, en handmatig. De scan faalt op High of
  Critical met een beschikbare fix; de wekelijkse run zet het rapport in één issue.

## Een vondst afhandelen

1. Lees het rapport (issue of de samenvatting van de run): pakket, versie, CVE, versie met de fix.
2. Werk het pakket bij:

   ```bash
   pixi update <pakket>     # past pixi.lock aan binnen de grenzen van pixi.toml
   ```

   Ligt de fix buiten de grens in `pixi.toml` (`feature.plugin.pypi-dependencies`), verruim
   die dan bewust en lees de release-notes van het pakket.
3. Vul `external/` opnieuw en test:

   ```bash
   pixi run external
   pixi run test
   ```

4. PR met `pixi.toml` en `pixi.lock`; de scan draait op die PR vanzelf. Start ook de
   Windows-run van `ci` (de lock verschilt per platform).
5. Een nieuwe versie van een meegeleverd pakket bereikt de gebruikers pas met een release.

## Een CVE accepteren

Alleen als er geen fix te installeren is of de kwetsbaarheid de plugin aantoonbaar niet
raakt. Accepteren doet de opdrachtgever, niet de ontwikkelaar of een agent.

Voeg een regel toe aan `.grype.yaml` volgens het voorbeeld bovenaan dat bestand: CVE,
pakket, reden, naam van wie accepteert, datum en een vervaldatum van ten hoogste 90 dagen.
Controleer met:

```bash
python3 tools/dev/controleer_grype.py .grype.yaml
```

Een regel zonder alle velden, met een te lange looptijd of met een verstreken vervaldatum
laat de scan falen. Na de vervaldatum: opnieuw beoordelen en opnieuw accepteren met nieuwe
data, of de regel weghalen.

## Een Dependabot-PR

- Controleer in de diff dat de commit-sha en het versiecommentaar samen zijn gewijzigd.
- De CI op de PR moet groen zijn; start bij `prefix-dev/setup-pixi` ook de Windows-run.
- Mergen gebeurt door de opdrachtgever of op uitdrukkelijke opdracht.
