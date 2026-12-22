---
name: pre-pr-check
description: Gebruik vóór een push of `gh pr create` in de leggertool, of als een CI-check op een PR rood is en je wilt weten met welk lokaal commando je die nabootst.
---

# Lokale controle vóór de PR

Een push op een PR start de CI. Push daarom pas als lokaal groen is wat de CI ook eist, en
niet bij elke commit.

## Gebruik

```bash
pixi run style-check   # opmaak en volgorde van imports
pixi run lint          # ruff
pixi run test          # tests op de kleine testset
git status --short     # alles wat mee moet, staat in een commit
```

Alle drie groen en geen losse wijzigingen: dan mag de push. Is er nog geen PR, open hem dan
direct na de push.

## CI-check en lokaal commando

| Workflow | Stap | Lokaal |
|---|---|---|
| `ci.yml`, job Linux | opmaak en volgorde van imports | `pixi run style-check` |
| `ci.yml`, job Linux | lint | `pixi run lint` |
| `ci.yml`, job Linux | tests | `pixi run test` |
| `ci.yml`, job Windows (alleen handmatig) | tests | geen lokaal equivalent op de Mac; start de run met `gh workflow run ci.yml --ref <branch> -f windows=true` |
| `security-scan.yml` | controle van `.grype.yaml` | `python3 tools/dev/controleer_grype.py .grype.yaml` |
| `security-scan.yml` | Grype op de omgeving `plugin` | alleen in CI; draait bij een wijziging van `pixi.toml`, `pixi.lock`, `.grype.yaml`, `tools/dev/controleer_grype.py` of de workflow zelf |

Wijzigt een workflow, werk deze tabel dan in dezelfde PR bij.

## Als iets rood is

- **Opmaak of imports**: `pixi run style` herstelt het; commit het resultaat apart als het
  veel bestanden raakt.
- **Lint in een bestaand bestand**: de fouten van vóór december 2026 staan per bestand in
  `ruff.toml` onder `per-file-ignores`. Nieuwe code moet schoon zijn; voeg geen uitzondering
  toe om een nieuwe fout te verbergen.
- **Test wijkt af van de referentie**: zie de skill `tests-lokaal`. Niet bijwerken zonder overleg.
- **`tests/test_lagen.py`**: `core` importeert Qt, QGIS of `gui`, of een bestand in `gui` is
  te groot geworden. Verplaats de code naar de juiste laag of splits het bestand.
- **Windows faalt met "DLL load failed"**: `pixi run python tools/dev/diagnose_qgis_import.py`
  draait in de CI vanzelf na een fout en noemt de bibliotheek die niet past.

## Wanneer ook Windows

Start de Windows-run bij wijzigingen aan paden, bestandsnamen, `pixi.toml` of `pixi.lock`,
en vóór een release. De gebruikers werken op Windows.
