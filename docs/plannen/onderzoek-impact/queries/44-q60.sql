-- Punt 60: kunstwerk- (3) en pseudovakken (4) met varianten en/of een opgeslagen keuze
SELECT k.soort_vak,
       COUNT(*) AS hydrovakken,
       SUM(EXISTS (SELECT 1 FROM varianten v WHERE v.hydro_id = k.hydro_id)) AS met_varianten,
       SUM(EXISTS (SELECT 1 FROM varianten v WHERE v.hydro_id = k.hydro_id AND v.id LIKE 'm\_%' ESCAPE '\')) AS met_handmatig_profiel,
       SUM(g.hydro_id IS NOT NULL) AS met_keuze,
       MAX(g.selected_on) AS laatste_keuze
FROM kenmerken k
LEFT JOIN geselecteerd g ON g.hydro_id = k.hydro_id
WHERE k.soort_vak IN (3, 4)
GROUP BY k.soort_vak;
