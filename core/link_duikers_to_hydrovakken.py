"""Koppelen van duikers, sifons en hevels aan het hydrovak waarin ze liggen."""

from legger.db.spatialite import load_spatialite


def link_duikers_to_hydrovakken(path_legger_db):
    """Koppel duikers aan hydrovakken en tel het aantal duikers per hydrovak.

    Een duiker (tabel ``duikersifonhevel``) wordt gekoppeld aan een hydrovak als de geometrieën
    elkaar snijden en zowel het begin- als het eindpunt van de duiker binnen 0,2 m van het hydrovak
    ligt. Het id van het hydrovak komt in ``duikersifonhevel.hydro_id`` en het aantal gekoppelde
    duikers in ``hydroobject.duiker_count``. Beide kolommen worden toegevoegd als ze ontbreken.

    Parameters
    ----------
    path_legger_db : str
        Pad naar de leggerdatabase.

    Notes
    -----
    Een eerder gezette ``hydro_id`` van een duiker die nu aan geen enkel hydrovak voldoet, wordt
    niet leeggemaakt. De verbinding met de database wordt niet gesloten.
    """
    # voeg eerst de kolommen toe als ze ontbreken
    conn = load_spatialite(path_legger_db)
    cur = conn.cursor()

    # Check if the column exists
    cur.execute("PRAGMA table_info(duikersifonhevel)")
    columns = [column[1] for column in cur.fetchall()]

    # If the column does not exist, add it
    if "hydro_id" not in columns:
        cur.execute("ALTER TABLE duikersifonhevel ADD COLUMN hydro_id INTEGER")
        conn.commit()

    # Check if the column exists
    cur.execute("PRAGMA table_info(hydroobject)")
    columns = [column[1] for column in cur.fetchall()]

    # If the column does not exist, add it
    if "duiker_count" not in columns:
        cur.execute("ALTER TABLE hydroobject ADD COLUMN duiker_count INTEGER;")
        conn.commit()

    cur.executescript("""
    UPDATE duikersifonhevel
    SET hydro_id = subquery.hydroobject_id
    FROM (
        SELECT d.id AS duikersifonhevel_id, h.id AS hydroobject_id
        FROM hydroobject h, duikersifonhevel d
        WHERE ST_INTERSECTS(h.geometry, d.geometry) AND  PtDistWithin(h.geometry, ST_StartPoint(d.geometry), 0.2) AND PtDistWithin(h.geometry, ST_EndPoint(d.geometry), 0.2)
    ) AS subquery
    WHERE duikersifonhevel.id = subquery.duikersifonhevel_id;
    """)

    conn.commit()
    conn.execute("""
    -- Update de waarden
    UPDATE hydroobject
    SET duiker_count = (
        SELECT COUNT(dsh.id)
        FROM duikersifonhevel dsh
        WHERE dsh.hydro_id = hydroobject.id
    );
    """)

    conn.commit()
