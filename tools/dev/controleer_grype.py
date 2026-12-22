"""Controleer de lijst met geaccepteerde CVE's in ``.grype.yaml``.

Elke regel onder ``ignore`` moet de velden ``vulnerability``, ``package.name``, ``reden``,
``geaccepteerd-door``, ``datum`` en ``vervalt`` hebben. ``vervalt`` ligt ten hoogste 90 dagen
na ``datum`` en mag niet verstreken zijn. Het script leest alleen de vaste vorm uit het
voorbeeld in ``.grype.yaml`` en heeft geen pakketten buiten de standaardbibliotheek nodig.

Gebruik::

    python3 tools/dev/controleer_grype.py .grype.yaml
"""

import datetime
import re
import sys
from pathlib import Path

VERPLICHT = ("vulnerability", "package.name", "reden", "geaccepteerd-door", "datum", "vervalt")
MAX_DAGEN = 90


def lees_regels(tekst):
    """Lees de regels onder ``ignore`` uit de tekst van ``.grype.yaml``.

    Parameters
    ----------
    tekst : str
        Inhoud van het bestand.

    Returns
    -------
    list of dict
        Per geaccepteerde CVE de gevonden velden; ``package.name`` staat onder die sleutel.

    Raises
    ------
    ValueError
        Als het bestand een vorm heeft die het script niet kent.
    """
    regels = [regel.rstrip() for regel in tekst.splitlines()]
    regels = [regel for regel in regels if regel.strip() and not regel.lstrip().startswith("#")]
    if regels == ["ignore: []"]:
        return []
    if not regels or regels[0] != "ignore:":
        raise ValueError("het bestand moet beginnen met `ignore:` (of `ignore: []` voor een lege lijst)")

    items, huidig, laatste, in_package = [], None, None, False
    for regel in regels[1:]:
        nieuw = re.match(r"^  - ([\w.-]+):\s*(.*)$", regel)
        veld = re.match(r"^    ([\w.-]+):\s*(.*)$", regel)
        onder_package = re.match(r"^      (name):\s*(.+)$", regel)
        if nieuw:
            huidig = {}
            items.append(huidig)
            sleutel, waarde = nieuw.groups()
        elif huidig is None:
            raise ValueError(f"onverwachte regel: {regel!r}")
        elif in_package and onder_package:
            huidig["package.name"] = onder_package.group(2).strip()
            continue
        elif veld:
            sleutel, waarde = veld.groups()
        elif laatste is not None and regel.startswith("      "):
            # vervolgregel van een tekst met `>-`
            huidig[laatste] = (huidig[laatste] + " " + regel.strip()).strip()
            continue
        else:
            raise ValueError(f"onverwachte regel: {regel!r}")

        in_package = sleutel == "package"
        if in_package:
            laatste = None
            continue
        if sleutel not in VERPLICHT:
            raise ValueError(f"onbekende sleutel `{sleutel}`")
        huidig[sleutel] = "" if waarde in (">-", ">", "|", "|-") else waarde.strip().strip("\"'")
        laatste = sleutel
    return items


def controleer(items, vandaag):
    """Controleer de velden en de data van de geaccepteerde CVE's.

    Parameters
    ----------
    items : list of dict
        Uitkomst van :func:`lees_regels`.
    vandaag : datetime.date
        Datum waartegen de vervaldatum wordt gelegd.

    Returns
    -------
    list of str
        Eén melding per fout; leeg als de lijst in orde is.
    """
    fouten = []
    for nummer, item in enumerate(items, start=1):
        naam = item.get("vulnerability") or f"regel {nummer}"
        ontbreekt = [veld for veld in VERPLICHT if not item.get(veld)]
        if ontbreekt:
            fouten.append(f"{naam}: ontbrekende velden: {', '.join(ontbreekt)}")
            continue
        try:
            datum = datetime.date.fromisoformat(item["datum"])
            vervalt = datetime.date.fromisoformat(item["vervalt"])
        except ValueError:
            fouten.append(f"{naam}: `datum` en `vervalt` moeten de vorm jjjj-mm-dd hebben")
            continue
        if vervalt < datum:
            fouten.append(f"{naam}: `vervalt` ligt voor `datum`")
        elif (vervalt - datum).days > MAX_DAGEN:
            fouten.append(f"{naam}: `vervalt` ligt meer dan {MAX_DAGEN} dagen na `datum`")
        if vervalt < vandaag:
            fouten.append(f"{naam}: de acceptatie is verlopen op {vervalt.isoformat()}")
    return fouten


def main(argv, vandaag=None):
    """Controleer het bestand uit de opdrachtregel en druk de meldingen af.

    Parameters
    ----------
    argv : list of str
        Argumenten zonder de naam van het script; het eerste is het pad naar ``.grype.yaml``.
    vandaag : datetime.date, optional
        Datum waartegen de vervaldatum wordt gelegd; standaard de datum van vandaag.

    Returns
    -------
    int
        0 als de lijst in orde is, anders 1.
    """
    path = Path(argv[0] if argv else ".grype.yaml")
    try:
        items = lees_regels(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        print(f"{path}: {error}")
        return 1
    fouten = controleer(items, vandaag or datetime.date.today())
    for fout in fouten:
        print(f"{path}: {fout}")
    if not fouten:
        print(f"{path}: {len(items)} geaccepteerde CVE's, in orde")
    return 1 if fouten else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
