WITH l AS (
    SELECT g.hydro_id, g.startnode_id AS s, g.endnode_id AS e, h.debiet_3di AS q3, h.debiet AS qd
    FROM graph_lines g
    JOIN hydroobject h ON h.id = g.hydro_id
    JOIN kenmerken k ON k.hydro_id = h.id
),
knopen AS (SELECT s AS n FROM l UNION SELECT e FROM l),
bron_3di AS (SELECT CASE WHEN q3 IS NULL OR q3 >= 0 THEN s ELSE e END AS n FROM l),
bron_db AS (SELECT CASE WHEN qd IS NULL OR qd >= 0 THEN s ELSE e END AS n FROM l),
start_3di AS (SELECT n FROM knopen WHERE n NOT IN (SELECT n FROM bron_3di)),
start_db AS (SELECT n FROM knopen WHERE n NOT IN (SELECT n FROM bron_db))
SELECT * FROM (
    SELECT
        n AS knoop,
        (SELECT group_concat(hydro_id) FROM l
          WHERE (e = n AND (qd IS NULL OR qd >= 0)) OR (s = n AND qd < 0)) AS hydrovakken_ten_onrechte_op_0
    FROM start_3di
    WHERE n NOT IN (SELECT n FROM start_db)
      -- met handmatige eindpunten gebruikt de berekening alleen die; dan speelt dit niet
      AND (SELECT count(*) FROM hydroobject WHERE eindpunt_geselecteerd) = 0
)
WHERE hydrovakken_ten_onrechte_op_0 IS NOT NULL;
