"""Het bijwerken van een oudere database bij het openen: ontbrekende kolommen en tabellen.

De testdatabase wordt met de huidige modellen aangemaakt en heeft daardoor alle kolommen. Hier
wordt een oudere database nagebootst door kolommen en een tabel weg te halen, waarna
``LeggerDatabase.create_and_check_fields`` ze weer moet toevoegen (bevindingen, punt 120).
"""

import pytest

from legger.db.legger_database import LeggerDatabase
from legger.db.spatialite import load_spatialite
from legger.tests.testset_opbouw import open_database

# kolommen zonder index en zonder verwijzing, verdeeld over drie tabellen
WEGGELATEN = (
    ("hydroobject", "kijkp_reden", "VARCHAR(30)"),
    ("kenmerken", "new_category", "INTEGER"),
    ("varianten", "standaard_profiel_code", "VARCHAR"),
)


def kolommen(con, table):
    """Geef de kolommen van een tabel met hun type.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de database.
    table : str
        Naam van de tabel.

    Returns
    -------
    dict
        Per kolomnaam het type zoals het in de database staat.
    """
    return {row[1]: row[2] for row in con.execute(f'PRAGMA table_info("{table}")')}


@pytest.fixture
def oudere_database(testdatabase):
    """Pad van een testdatabase waaruit de kolommen van ``WEGGELATEN`` zijn verwijderd.

    De views op deze tabellen gaan eerst weg, omdat SQLite een kolom waar een view naar verwijst
    niet laat verwijderen; het openen van de database maakt ze opnieuw aan.
    """
    con = load_spatialite(testdatabase)
    views = [
        name
        for name, sql in con.execute("SELECT name, sql FROM sqlite_master WHERE type = 'view'")
        if any(table in sql for table, _, _ in WEGGELATEN)
    ]
    assert views
    for view in views:
        con.execute(f'DROP VIEW "{view}"')
    for table, column, _ in WEGGELATEN:
        con.execute(f'ALTER TABLE "{table}" DROP COLUMN "{column}"')
    con.commit()
    for table, column, _ in WEGGELATEN:
        assert column not in kolommen(con, table)
    con.close()
    return testdatabase


def test_ontbrekende_kolommen_worden_toegevoegd(oudere_database):
    con = load_spatialite(oudere_database)
    aantal_vooraf = con.execute("SELECT count(*) FROM hydroobject").fetchone()[0]
    con.close()

    LeggerDatabase(oudere_database).create_and_check_fields()

    con = load_spatialite(oudere_database)
    for table, column, kolomtype in WEGGELATEN:
        assert kolommen(con, table).get(column) == kolomtype, f"{table}.{column}"
    # de bestaande rijen blijven staan en hebben in de nieuwe kolom geen waarde
    assert con.execute("SELECT count(*) FROM hydroobject").fetchone()[0] == aantal_vooraf == 64
    assert con.execute("SELECT count(*) FROM hydroobject WHERE kijkp_reden IS NOT NULL").fetchone()[0] == 0
    con.close()


def test_oudere_database_is_na_openen_weer_volledig(oudere_database, lege_testdatabase):
    open_database(oudere_database)

    con = load_spatialite(oudere_database)
    referentie = load_spatialite(lege_testdatabase)
    for table, _, _ in WEGGELATEN:
        assert set(kolommen(con, table)) == set(kolommen(referentie, table))
    namen = "SELECT name FROM sqlite_master WHERE type = 'view' ORDER BY name"
    assert con.execute(namen).fetchall() == referentie.execute(namen).fetchall()
    # de views lezen de toegevoegde kolommen zonder fout
    assert con.execute("SELECT count(*) FROM hydroobjects_kenmerken").fetchone()[0] == 64
    con.close()
    referentie.close()


def test_ontbrekende_tabel_wordt_aangemaakt(testdatabase):
    con = load_spatialite(testdatabase)
    con.execute("DROP TABLE profielfiguren")
    con.commit()
    con.close()

    LeggerDatabase(testdatabase).create_and_check_fields()

    con = load_spatialite(testdatabase)
    assert "t_overbreedte_r" in kolommen(con, "profielfiguren")
    con.close()
