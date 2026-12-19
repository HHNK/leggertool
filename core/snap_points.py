"""Begin- en eindpunten van hydrovakken die vlak bij elkaar liggen op elkaar leggen."""


def snap_points(db_cursor):
    """Leg begin- en eindpunten van hydrovakken die dicht bij elkaar liggen op hetzelfde punt.

    Van alle hydrovakken worden het begin- en eindpunt genomen. Punten die minder dan 0,5 m van
    elkaar liggen worden gekoppeld; elk punt krijgt de plek van het gekoppelde punt met de kleinste
    sleutel. De sleutel is vast (het kleinste hydrovak-id, en het beginpunt vóór het eindpunt), zodat
    de uitkomst elke keer dezelfde is. Daarna worden het begin- en
    eindpunt van de geometrie in ``hydroobject`` vervangen. De hulptabellen ``nodes``,
    ``nodes_join`` en ``nodes_new`` worden weer verwijderd en de database wordt opgeschoond met
    ``vacuum``.

    Parameters
    ----------
    db_cursor : sqlite3.Cursor
        Cursor op de leggerdatabase, met spatialite geladen.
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

        -- maak nieuwe bgin en eindpunten, het punt met de kleinste sleutel vervangt de ander(e)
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

        -- vervang de bein en eindpunten in de hydroobjecten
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

        -- ruim de rommel op
        DROP TABLE IF EXISTS nodes
        ;
        DROP TABLE IF EXISTS nodes_join
        ;
        DROP TABLE IF EXISTS nodes_new
        ;
    """)
    db_cursor.execute("vacuum")

    return
