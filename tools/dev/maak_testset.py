"""Haal de kleine testset uit een volledige leggerdatabase.

De testset bestaat uit drie gekoppelde peilvakken uit Geestmerambacht. Per tabel komt er
een tekstbestand in ``tests/testset/invoer/`` met één rij per regel (JSON), geometrie als
WKT. De tests bouwen daar zelf een database van op; er komt geen spatialite-bestand in git.

De database moet de tabel ``graph_lines`` bevatten; die ontstaat bij het opbouwen van het netwerk
in de plugin.

Gebruik (alleen nodig als de testset opnieuw moet worden samengesteld)::

    pixi run python tools/dev/maak_testset.py pad/naar/legger_gga_20250716.sqlite

Na het opnieuw samenstellen horen de referentie-uitkomsten te worden bijgewerkt en
beoordeeld (``pixi run referentie-bijwerken``).
"""

import argparse
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVOER = ROOT / "tests" / "testset" / "invoer"

# één hydrovak per peilvak; het peilvak is de aaneengesloten groep hydrovakken met
# hetzelfde streefpeil waar dit hydrovak in ligt
STARTVAKKEN = {
    "OAF-Q-74348": "peil -1,45: 13 hydrovakken, het middelste peilvak",
    "OAF-OH-2271": "peil -1,20: 41 hydrovakken, met de drie primaire hydrovakken",
    "OAF-Q-73666": "peil -1,90: 10 hydrovakken",
}

# tabellen die bij een hydrovak horen, met de kolom die naar het hydrovak verwijst
TABELLEN_PER_HYDROVAK = {
    "hydroobject": "id",
    "kenmerken": "hydro_id",
    "geselecteerd": "hydro_id",
}

# objecten die binnen deze afstand (m) van een hydrovak van de testset liggen
TABELLEN_OP_AFSTAND = {
    "waterdeel": 0.5,
    "duikersifonhevel": 10,
}


def peilvakken(rows):
    """Verdeel hydrovakken in peilvakken: aaneengesloten groepen met hetzelfde streefpeil.

    Parameters
    ----------
    rows : list of tuple
        Per hydrovak ``(hydro_id, startnode_id, endnode_id, streefpeil)``.

    Returns
    -------
    dict
        Per hydro_id de lijst met hydro_id's van het peilvak waar het in ligt.
    """
    parent = {}

    def find(key):
        """Geef de vertegenwoordiger van de groep waar ``key`` in zit en verkort het pad daarheen.

        Parameters
        ----------
        key : tuple
            Paar van knoop-id en streefpeil.

        Returns
        -------
        tuple
            De sleutel die de groep vertegenwoordigt; een nog onbekende sleutel is zijn eigen groep.
        """
        while parent.setdefault(key, key) != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    for _, start, end, level in rows:
        parent[find((start, level))] = find((end, level))

    groups = collections.defaultdict(list)
    for hydro_id, start, _, level in rows:
        groups[find((start, level))].append(hydro_id)
    return {hydro_id: group for group in groups.values() for hydro_id in group}


def kolommen(cursor, table):
    """Geef de kolomnamen van een tabel en de naam van de geometriekolom.

    Parameters
    ----------
    cursor : sqlite3.Cursor
        Cursor op de database.
    table : str
        Tabelnaam.

    Returns
    -------
    tuple of (list of str, str or None)
        Kolomnamen zonder de geometriekolom, en de naam van de geometriekolom.
    """
    names = [row[1] for row in cursor.execute(f'PRAGMA table_info("{table}")')]
    geometry = next((name for name in names if name.lower() == "geometry"), None)
    return [name for name in names if name != geometry], geometry


def schrijf_tabel(cursor, table, where, order_by):
    """Schrijf de geselecteerde rijen van een tabel naar ``tests/testset/invoer/``.

    Parameters
    ----------
    cursor : sqlite3.Cursor
        Cursor op de volledige database.
    table : str
        Tabelnaam.
    where : str
        Voorwaarde voor de selectie (SQL).
    order_by : str
        Kolom voor de sortering.

    Returns
    -------
    int
        Aantal geschreven rijen.
    """
    names, geometry = kolommen(cursor, table)
    select = ", ".join(f'"{name}"' for name in names)
    if geometry:
        select += f', AsText("{geometry}")'
        names = names + ["geometry_wkt"]
    rows = cursor.execute(f'SELECT {select} FROM "{table}" WHERE {where} ORDER BY "{order_by}"').fetchall()
    with open(INVOER / f"{table}.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(dict(zip(names, row)), ensure_ascii=False) + "\n")
    return len(rows)


def main(argv=None):
    """Stel de testset samen uit de opgegeven volledige database.

    Parameters
    ----------
    argv : list of str, optional
        Argumenten van de opdrachtregel; standaard ``sys.argv``.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("database", help="volledige leggerdatabase van Geestmerambacht (spatialite)")
    args = parser.parse_args(argv)

    sys.path.insert(0, str(ROOT.parent))
    from legger.db.legger_database import load_spatialite

    con = load_spatialite(args.database)
    cursor = con.cursor()
    rows = cursor.execute(
        "SELECT gl.hydro_id, gl.startnode_id, gl.endnode_id, ho.streefpeil "
        "FROM graph_lines gl JOIN hydroobject ho ON ho.id = gl.hydro_id"
    ).fetchall()
    groups = peilvakken(rows)

    hydro_ids = []
    for code in STARTVAKKEN:
        (hydro_id,) = cursor.execute("SELECT id FROM hydroobject WHERE code = ?", (code,)).fetchone()
        hydro_ids += groups[hydro_id]
    id_list = ", ".join(str(hydro_id) for hydro_id in sorted(hydro_ids))

    INVOER.mkdir(parents=True, exist_ok=True)
    for table, column in TABELLEN_PER_HYDROVAK.items():
        print(table, schrijf_tabel(cursor, table, f'"{column}" IN ({id_list})', column))

    # alleen de met de hand aangemaakte varianten zijn invoer; de rest wordt berekend
    where = f"hydro_id IN ({id_list}) AND opmerkingen = 'handmatig aangemaakt'"
    print("varianten", schrijf_tabel(cursor, "varianten", where, "id"))

    cursor.execute(f"CREATE TEMP TABLE testset AS SELECT geometry FROM hydroobject WHERE id IN ({id_list})")
    for table, distance in TABELLEN_OP_AFSTAND.items():
        where = (
            f"rowid IN (SELECT t.rowid FROM {table} t, testset s "
            f"WHERE MbrIntersects(t.geometry, ST_Buffer(s.geometry, {distance})) "
            f"AND ST_Distance(t.geometry, s.geometry) <= {distance})"
        )
        print(table, schrijf_tabel(cursor, table, where, "id"))
    con.close()


if __name__ == "__main__":
    main()
