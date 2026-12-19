"""Vergelijk twee runs van de rekenketen op volledige leggerdatabases.

Gebruik: ``python tools/dev/vergelijk_volledig.py <label_a> <label_b>``. De labels zijn de
bestandsnamen (zonder ``.json``) in ``tests/data_lokaal/uitkomst/<database>/``, standaard de
korte sha van de commit waarop ``pixi run test-volledig`` is gedraaid. Zonder argumenten
toont het script welke labels er per database zijn.
"""

import json
import sys
from pathlib import Path

UITKOMST = Path(__file__).resolve().parents[2] / "tests" / "data_lokaal" / "uitkomst"


def lees(database, label):
    """Lees de uitkomst van één run.

    Parameters
    ----------
    database : pathlib.Path
        Map van de database binnen ``tests/data_lokaal/uitkomst/``.
    label : str
        Label van de run.

    Returns
    -------
    dict or None
        Per stap de regel uit het bestand; None als het bestand er niet is.
    """
    path = database / f"{label}.json"
    if not path.exists():
        return None
    return {stap["stap"]: stap for stap in json.loads(path.read_text(encoding="utf-8"))["stappen"]}


def verschillen(stap_a, stap_b):
    """Geef de onderdelen waarvan de uitkomst na een stap verschilt.

    Parameters
    ----------
    stap_a, stap_b : dict
        De regels van dezelfde stap uit twee runs.

    Returns
    -------
    list of str
        Namen van tabellen en views (en ``export``) met een ander aantal rijen of een andere
        controlesom, en ``fout`` als de foutmelding verschilt.
    """
    result = []
    tabellen_a = {**stap_a["tabellen"], "export": stap_a.get("export")}
    tabellen_b = {**stap_b["tabellen"], "export": stap_b.get("export")}
    for table in sorted(set(tabellen_a) | set(tabellen_b)):
        if tabellen_a.get(table) != tabellen_b.get(table):
            result.append(table)
    if stap_a.get("fout") != stap_b.get("fout"):
        result.append("fout")
    return result


def vergelijk(label_a, label_b):
    """Druk per database en per stap de rekentijden en de verschillen in uitkomst af.

    Parameters
    ----------
    label_a, label_b : str
        Labels van de twee runs.

    Returns
    -------
    int
        Aantal stappen waarvan de uitkomst verschilt.
    """
    aantal = 0
    for database in sorted(path for path in UITKOMST.iterdir() if path.is_dir()):
        run_a, run_b = lees(database, label_a), lees(database, label_b)
        if run_a is None or run_b is None:
            print(f"{database.name}: niet voor beide labels een uitkomst\n")
            continue
        print(database.name)
        print(f"  {'stap':<34}{label_a:>12}{label_b:>12}{'factor':>8}  uitkomst")
        for stap in run_a:
            if stap not in run_b:
                continue
            a, b = run_a[stap]["seconden"], run_b[stap]["seconden"]
            factor = f"{b / a:.2f}" if a >= 0.5 else ""
            anders = verschillen(run_a[stap], run_b[stap])
            aantal += bool(anders)
            print(
                f"  {stap:<34}{a:>10.2f} s{b:>10.2f} s{factor:>8}  {'ANDERS: ' + ', '.join(anders) if anders else 'gelijk'}"
            )
        totaal_a = sum(stap["seconden"] for stap in run_a.values())
        totaal_b = sum(stap["seconden"] for stap in run_b.values())
        print(f"  {'totaal':<34}{totaal_a:>10.2f} s{totaal_b:>10.2f} s{totaal_b / totaal_a:>8.2f}\n")
    return aantal


def toon_labels():
    """Druk per database de beschikbare labels af."""
    if not UITKOMST.exists():
        print(f"nog geen uitkomsten in {UITKOMST}; draai eerst `pixi run test-volledig`")
        return
    for database in sorted(path for path in UITKOMST.iterdir() if path.is_dir()):
        print(f"{database.name}: {', '.join(sorted(path.stem for path in database.glob('*.json')))}")


def main(argv):
    """Voer het script uit.

    Parameters
    ----------
    argv : list of str
        De argumenten zonder de naam van het script: geen, of twee labels.

    Returns
    -------
    int
        0 als de uitkomsten gelijk zijn (of bij alleen tonen), 1 bij een verschil, 2 bij een
        verkeerd aantal argumenten.
    """
    if not argv:
        toon_labels()
        return 0
    if len(argv) != 2:
        print(__doc__)
        return 2
    return 1 if vergelijk(*argv) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
