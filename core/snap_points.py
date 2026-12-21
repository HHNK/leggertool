"""Begin- en eindpunten van hydrovakken die vlak bij elkaar liggen op elkaar leggen."""


def snap_points(db_cursor):
    """Leg begin- en eindpunten van hydrovakken die dicht bij elkaar liggen op hetzelfde punt.

    Van alle hydrovakken worden het begin- en eindpunt genomen. Punten die minder dan 0,5 m van
    elkaar liggen worden gekoppeld; elk punt krijgt de plek van het gekoppelde punt met de kleinste
    sleutel. De sleutel is vast (het kleinste hydrovak-id, en het beginpunt vóór het eindpunt), zodat
    de uitkomst elke keer dezelfde is. Daarna worden het begin- en eindpunt van de geometrie in
    ``hydroobject`` vervangen. De hulptabellen ``nodes``, ``nodes_join``, ``nodes_new`` en ``nodes_xy``
    worden weer verwijderd en de database wordt opgeschoond met ``vacuum``.

    Het snappen werkt niet door in een keten: liggen A en B binnen 0,5 m en B en C ook, maar A en C
    niet, dan komt C op de oude plek van B en ligt C daarna nog los van A en B. Nog een keer snappen
    legt C er dan bij. Daarom wordt na het snappen geteld hoeveel eindpunten nog binnen 0,5 m van een
    ander eindpunt liggen zonder ermee samen te vallen.

    Parameters
    ----------
    db_cursor : sqlite3.Cursor
        Cursor op de leggerdatabase, met spatialite geladen.

    Returns
    -------
    int
        Aantal begin- en eindpunten dat na het snappen nog dichter dan 0,5 m bij een ander begin- of
        eindpunt ligt zonder ermee samen te vallen. Is dit meer dan 0, dan helpt het om nog een keer
        te snappen.
    """
    db_cursor.executescript("""
    -- maak alle begin en eindpunten; de sleutel (kolom uuid) is vast: het beginpunt van een
    -- hydrovak krijgt id * 2, het eindpunt id * 2 + 1
        DROP TABLE IF EXISTS nodes
        ;

        CREATE TABLE nodes AS
        SELECT ST_Startpoint(GEOMETRY) AS geometry, id, 'start' as type, id * 2 as uuid
        FROM hydroobject
        UNION ALL
        SELECT ST_Endpoint(GEOMETRY) AS geometry, id, 'end' as type, id * 2 + 1 as uuid
        FROM hydroobject
        ;

        -- registreer de geometry (alleen bij debuggen)
        --SELECT RecoverGeometryColumn( 'nodes' , 'geometry' , 28992 , 'POINT' );

        -- koppel begin en eindpunten die binnen 50 cm van elkaar liggen
        DROP TABLE IF EXISTS nodes_join
        ;

        CREATE TABLE nodes_join AS
        SELECT a.*, b.uuid as target
        FROM nodes as a
        LEFT JOIN nodes as b
        ON ST_Distance(a.geometry,b.geometry) < 0.5
        ORDER BY b.uuid
        ;

        -- registreer de geometry (alleen bij debuggen)
        --SELECT RecoverGeometryColumn( 'nodes_join' , 'geometry' , 28992 , 'POINT' );

        -- maak nieuwe begin en eindpunten, het punt met de kleinste sleutel vervangt de ander(e)
        DROP TABLE IF EXISTS nodes_new
        ;

        CREATE TABLE nodes_new AS
        WITH aggre AS (
        SELECT DISTINCT uuid, MIN(target) as replace, geometry
        FROM nodes_join
        GROUP BY uuid, geometry
        )
        SELECT a.replace, a.uuid, b.geometry as newgeom
        FROM aggre as a
        LEFT JOIN nodes as b
        ON a.replace = b.uuid
        ;

        -- registreer de geometry (alleen bij debuggen)
        --SELECT RecoverGeometryColumn( 'nodes_new' , 'newgeom' , 28992 , 'POINT' )

        -- update de begin en eindpunten
        UPDATE nodes
        set geometry = (
        SELECT newgeom
        FROM nodes_new
        WHERE uuid = nodes.uuid
        )
        WHERE EXISTS (SELECT newgeom
        FROM nodes_new
        WHERE uuid = nodes.uuid
        )
        ;

        -- vervang de begin en eindpunten in de hydroobjecten
        UPDATE hydroobject
        SET geometry = SetStartPoint(geometry,
        (SELECT geometry
        FROM nodes
        WHERE id = hydroobject.id
        AND type = 'start'
        ))
        WHERE EXISTS (SELECT geometry
        FROM nodes
        WHERE id = hydroobject.id
        AND type = 'start'
        )
        ;
        UPDATE hydroobject
        SET geometry = SetEndPoint(geometry,
        (SELECT geometry
        FROM nodes
        WHERE id = hydroobject.id
        AND type = 'end'
        ))
        WHERE EXISTS (SELECT geometry
        FROM nodes
        WHERE id = hydroobject.id
        AND type = 'end'
        )
        ;

    """)

    # eindpunten die na het snappen nog dichter dan 0,5 m bij een ander eindpunt liggen zonder ermee
    # samen te vallen; dat gebeurt bij een keten van punten, zie de docstring. De hulptabel met een
    # index op x houdt het zoeken naar punten in de buurt snel.
    db_cursor.executescript("""
        DROP TABLE IF EXISTS nodes_xy
        ;
        CREATE TABLE nodes_xy AS
        SELECT uuid, ST_X(geometry) AS x, ST_Y(geometry) AS y FROM nodes
        ;
        CREATE INDEX nodes_xy_x ON nodes_xy (x)
        ;
    """)
    (not_snapped,) = db_cursor.execute("""
        SELECT count(*) FROM nodes_xy a
        WHERE EXISTS (
            SELECT 1 FROM nodes_xy b
            WHERE b.x BETWEEN a.x - 0.5 AND a.x + 0.5 AND b.y BETWEEN a.y - 0.5 AND a.y + 0.5
            AND (b.x <> a.x OR b.y <> a.y)
            AND ST_Distance(MakePoint(a.x, a.y), MakePoint(b.x, b.y)) < 0.5
        )
    """).fetchone()

    db_cursor.executescript("""
        -- ruim de rommel op
        DROP TABLE IF EXISTS nodes
        ;
        DROP TABLE IF EXISTS nodes_join
        ;
        DROP TABLE IF EXISTS nodes_new
        ;
        DROP TABLE IF EXISTS nodes_xy
        ;
    """)
    db_cursor.execute("vacuum")

    return not_snapped
