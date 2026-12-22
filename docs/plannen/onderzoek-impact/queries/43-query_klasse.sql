WITH klasse(grond, letter, debiet) AS (
  VALUES ('overig','R',0.001666667),('overig','T',0.008333333),('overig','A',0.016666667),
         ('overig','B',0.041666667),('overig','C',0.066666667),('overig','D',0.083333333),
         ('overig','E',0.125),('overig','H',0.166666667),
         ('Veen','R',0.001666667),('Veen','S',0.004166667),('Veen','T',0.008333333),
         ('Veen','A',0.016666667),('Veen','B',0.041666667),('Veen','C',0.066666667),
         ('Veen','D',0.083333333),('Veen','E',0.125),('Veen','H',0.166666667)
),
hv AS (
  SELECT ho.id, ho.code, k.taludvoorkeur,
         CASE WHEN k.grondsoort = 'Veen' THEN 'Veen' ELSE 'overig' END AS grond,
         max(abs(coalesce(ho.debiet, 0)), abs(coalesce(ho.debiet_inlaat, 0))) AS q,
         v.standaard_profiel_code AS gekozen
  FROM hydroobject ho
  JOIN kenmerken k ON k.hydro_id = ho.id AND k.soort_vak IS NULL
  JOIN geselecteerd g ON g.hydro_id = ho.id
  JOIN varianten v ON v.id = g.variant_id AND v.standaard_profiel_code IS NOT NULL
)
SELECT hv.code, hv.taludvoorkeur, round(hv.q, 4) AS debiet_voor_keuze,
       (SELECT k.letter FROM klasse k WHERE k.grond = hv.grond AND k.debiet >= hv.q ORDER BY k.debiet LIMIT 1) AS klasse_volgens_debiet,
       hv.gekozen
FROM hv
JOIN klasse kg ON kg.grond = hv.grond AND kg.letter = substr(hv.gekozen, 1, 1)
WHERE kg.debiet > (SELECT min(k.debiet) FROM klasse k WHERE k.grond = hv.grond AND k.debiet >= hv.q)
ORDER BY hv.code;
