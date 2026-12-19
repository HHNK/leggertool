"""Hulpmiddelen voor tests op volledige leggerdatabases.

De volledige bestanden zijn te groot voor git. Een ontwikkelaar zet ze zelf in
``tests/data_lokaal/``; staat er niets, dan wordt er niets getest. Deze tests draaien met
``pixi run test-volledig`` en horen niet bij de gewone ``pixi run test``.

Per database en per label (standaard de korte sha van de commit) komt er een bestand
``tests/data_lokaal/uitkomst/<database>/<label>.json`` met per stap van de rekenketen de
rekentijd en per tabel het aantal rijen en een controlesom. Twee labels naast elkaar leggen
kan met ``tools/dev/vergelijk_volledig.py``.
"""

import datetime
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from legger.tests.testset_opbouw import (
    UITVOERTABELLEN,
    load_spatialite,
    normaliseer,
    open_database,
    stappen,
    tabel_als_regels,
)

DATA_LOKAAL = Path(__file__).parent / "data_lokaal"
UITKOMST = DATA_LOKAAL / "uitkomst"


def volledige_bestanden():
    """Geef de leggerdatabases in ``tests/data_lokaal/``.

    Returns
    -------
    list of pathlib.Path
        De bestanden ``*.sqlite``, gesorteerd op naam.
    """
    return sorted(DATA_LOKAAL.glob("*.sqlite"))


def label():
    """Geef het label waaronder de uitkomst wordt opgeslagen.

    Returns
    -------
    str
        De waarde van ``LEGGER_VOLLEDIG_LABEL``, anders de korte sha van de commit.
    """
    if os.environ.get("LEGGER_VOLLEDIG_LABEL"):
        return os.environ["LEGGER_VOLLEDIG_LABEL"]
    result = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=Path(__file__).parent, capture_output=True, text=True
    )
    return result.stdout.strip() or "onbekend"


def samenvatting(path, vandaag):
    """Vat de inhoud van de tabellen en views samen.

    Parameters
    ----------
    path : str
        Pad van de database.
    vandaag : datetime.date
        Datum waarop de keten is uitgevoerd; die datum en de tijdstippen van die dag tellen
        niet mee in de controlesom.

    Returns
    -------
    dict
        Per tabel of view het aantal rijen en een controlesom (sha256 over de rijen met
        getallen afgerond op 10 significante cijfers); een tabel die niet bestaat ontbreekt.
    """
    result = {}
    con = load_spatialite(path)
    for table, order_by in UITVOERTABELLEN.items():
        inhoud = tabel_als_regels(con, table, order_by, vandaag)
        if inhoud is None:
            continue
        kolommen, regels = inhoud
        som = hashlib.sha256(kolommen.encode("utf-8"))
        for regel in regels:
            som.update(regel.encode("utf-8"))
        result[table] = {"rijen": len(regels), "controlesom": som.hexdigest()[:16]}
    con.close()
    return result


def voer_keten_uit_met_tijden(path):
    """Voer de rekenketen uit op een volledige database en meet de tijd per stap.

    Parameters
    ----------
    path : str
        Pad van een werkkopie van de database; de keten schrijft erin.

    Returns
    -------
    list of dict
        Per stap de naam, de rekentijd in seconden en de samenvatting van de tabellen na de
        stap. De eerste regel is het openen van de database (kolommen en views bijwerken).
        Geeft een stap een fout, dan staat die onder ``fout`` en stopt de keten.
    """
    vandaag = datetime.date.today()
    result = []
    for stap, functie in [("00_openen", open_database)] + stappen():
        regel = {"stap": stap}
        start = time.perf_counter()
        try:
            uitkomst = functie(path)
        except Exception as e:  # noqa: BLE001 - elke fout hoort in het verslag
            regel["fout"] = f"{type(e).__name__}: {e}"
        regel["seconden"] = round(time.perf_counter() - start, 2)
        if "fout" not in regel and stap == "07_damo_export":
            tekst = json.dumps(normaliseer(uitkomst, vandaag), ensure_ascii=False)
            regel["export"] = {
                "rijen": len(uitkomst) - 1,
                "controlesom": hashlib.sha256(tekst.encode("utf-8")).hexdigest()[:16],
            }
        regel["tabellen"] = samenvatting(path, vandaag)
        result.append(regel)
        if "fout" in regel:
            break
    return result


def schrijf_uitkomst(database, stappen_met_tijden):
    """Schrijf de uitkomst van een run naar ``tests/data_lokaal/uitkomst/``.

    Parameters
    ----------
    database : pathlib.Path
        De volledige database waarop de keten is uitgevoerd.
    stappen_met_tijden : list of dict
        Uitkomst van :func:`voer_keten_uit_met_tijden`.

    Returns
    -------
    pathlib.Path
        Het geschreven bestand.
    """
    path = UITKOMST / database.stem / f"{label()}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    inhoud = {
        "database": database.name,
        "label": label(),
        "tijdstip": datetime.datetime.now().isoformat(timespec="seconds"),
        "stappen": stappen_met_tijden,
    }
    path.write_text(json.dumps(inhoud, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
