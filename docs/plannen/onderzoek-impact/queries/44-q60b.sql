-- Punt 60: handmatig profiel bij een kunstwerk- of pseudovak dat niet als keuze is opgeslagen
SELECT ho.id, ho.code, k.soort_vak, v.id AS handmatig_profiel, g.variant_id AS opgeslagen_keuze
FROM varianten v
JOIN kenmerken k ON k.hydro_id = v.hydro_id
JOIN hydroobject ho ON ho.id = v.hydro_id
LEFT JOIN geselecteerd g ON g.hydro_id = v.hydro_id
WHERE k.soort_vak IN (3, 4) AND v.id LIKE 'm\_%' ESCAPE '\'
  AND (g.variant_id IS NULL OR g.variant_id <> v.id);
