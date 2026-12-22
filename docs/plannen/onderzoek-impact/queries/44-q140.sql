-- Punt 140: berekende variant gekozen binnen 1 seconde na een standaardprofiel van dezelfde diepte
-- (= in dezelfde doortrekactie), terwijl er bij dat hydrovak een standaardprofiel bestaat met
-- dezelfde code (of dezelfde diepte en begroeiing). Alleen keuzes uit het leggerscherm (met microseconden).
WITH k AS (
    SELECT g.hydro_id, g.variant_id, g.selected_on, julianday(g.selected_on) AS jd,
           v.diepte, v.begroeiingsvariant_id AS bv, v.standaard_profiel_code AS code
    FROM geselecteerd g JOIN varianten v ON v.id = g.variant_id
    WHERE g.selected_on LIKE '%.%'
),
start AS (  -- eerste keuze van een actie: geen andere keuze in de seconde ervoor
    SELECT a.* FROM k a
    WHERE a.code IS NOT NULL
      AND NOT EXISTS (SELECT 1 FROM k b WHERE b.jd < a.jd AND a.jd - b.jd <= 1.0 / 86400)
)
SELECT s.hydro_id AS start_hydro_id, s.variant_id AS start_standaardprofiel, s.selected_on,
       k.hydro_id, k.variant_id AS gekozen,
       (SELECT v.id FROM varianten v WHERE v.hydro_id = k.hydro_id AND v.standaard_profiel_code = s.code) AS standaard_zelfde_code,
       (SELECT v.id FROM varianten v WHERE v.hydro_id = k.hydro_id AND v.standaard_profiel_code IS NOT NULL
          AND abs(v.diepte - k.diepte) < 1e-6 AND v.begroeiingsvariant_id = k.bv LIMIT 1) AS standaard_zelfde_diepte
FROM start s
JOIN k ON k.jd > s.jd AND k.jd - s.jd <= 1.0 / 86400
      AND k.code IS NULL AND k.variant_id NOT LIKE 'm\_%' ESCAPE '\'
      AND abs(k.diepte - s.diepte) < 1e-6
ORDER BY s.selected_on;
