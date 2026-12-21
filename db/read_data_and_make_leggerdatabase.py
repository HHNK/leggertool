# coding: utf-8
# todo:
#  X DuikerSifonHevel
#  X objectid vullen --> verwijderd
#  X verwijderen imp tabellen
#  X oplossing verzinnen voor geo_alchemy fix
#  - grondsoort? --> voorlopig niet
#  X geometry colom vastzetten (op 'geometry')
#  - logging van ogr2ogr terugsluizen naar logging
#  - melding of proces gelukt is en verwijzen naar logging indien mislukt
"""Een nieuwe leggerdatabase aanmaken en vullen uit een export van DAMO (bestandsgeodatabase)."""

import datetime
import logging
import os
import os.path
import subprocess
import sys

from sqlalchemy.sql import text

from legger.core.link_duikers_to_hydrovakken import link_duikers_to_hydrovakken
from legger.db.legger_database import LeggerDatabase

log = logging.getLogger(__name__)


class ImportMisluktError(RuntimeError):
    """De import uit DAMO is gestopt omdat brontabellen ontbreken; de tekst is bedoeld voor de gebruiker."""


class CreateLeggerSpatialite(object):
    """Maakt een leggerdatabase (SpatiaLite) uit een export van DAMO in een bestandsgeodatabase.

    De export hoort gelijk te zijn aan wat naar de datachecker en modelbouwer van N&S gaat, aangevuld
    met de debieten voor afvoer en aanvoer en de peilen. De stappen staan in ``full_import_ogr2ogr``:
    lege database aanmaken, de brontabellen met ``ogr2ogr`` kopiëren naar tabellen ``imp_<naam>``, de
    leggertabellen vullen met SQL, de ``imp``-tabellen verwijderen en de standaardinstellingen
    toevoegen.

    Parameters
    ----------
    filepath_DAMO : str
        Pad van de bestandsgeodatabase (``.gdb``) met de export van DAMO.
    database_path : str
        Pad van de leggerdatabase die wordt aangemaakt.

    Notes
    -----
    Het pad naar ``ogr2ogr.exe`` wordt afgeleid van de map van de Python-interpreter en gaat uit van
    Windows.
    """

    def __init__(self, filepath_DAMO, database_path):
        self.filepath_DAMO = filepath_DAMO
        self.database_path = database_path

        self.ogr_exe = os.path.abspath(os.path.join(sys.executable, os.pardir, os.pardir, "bin", "ogr2ogr.exe"))

        self.tables = [
            "DuikerSifonHevel",
            "Waterdeel",
            "HydroObject",
            "GW_PRO",
            "GW_PRW",
            "GW_PBP",
            "IWS_GEO_BESCHR_PROFIELPUNTEN",
            "Debieten_3Di_HR",
            "Peilen",
        ]
        # tabellen oude methode peilgebieden: 'PeilafwijkingGebied', 'PeilgebiedPraktijk',

        self.db = LeggerDatabase(self.database_path)

    def full_import_ogr2ogr(self):
        """Voer de hele import uit: database aanmaken, brondata laden, tabellen vullen en opruimen.

        Returns
        -------
        list of str
            Namen van de brontabellen waarvoor ``ogr2ogr`` een foutcode gaf, terwijl de tabel wel is
            aangemaakt. Leeg als alles is ingelezen.

        Raises
        ------
        ImportMisluktError
            Als een brontabel na het kopiëren ontbreekt. De nieuwe database is dan weer verwijderd.
        """
        # Volgende activiteiten:
        # stap 1: aanmaken lege sqlite met de juiste tabellen en de juiste kolommen in tabellen lukt niet in mijn testomgeving.
        self.create_spatialite()

        # Stap 2: Laad data uit DAMO in spatialite
        mislukte_tabellen = self.dump_gdb_to_spatialite()

        ontbrekend = self.ontbrekende_brontabellen()
        if ontbrekend:
            self.verwijder_database()
            raise ImportMisluktError(
                "Aanmaken van de leggerdatabase is gestopt: deze tabellen zijn niet ingelezen uit de "
                "DAMO-export: {0}. Controleer of ze in '{1}' staan en of ogr2ogr is gevonden ({2}); "
                "de uitvoer van ogr2ogr staat in het log. Er is geen leggerdatabase aangemaakt.".format(
                    ", ".join(ontbrekend), self.filepath_DAMO, self.ogr_exe
                )
            )

        # Stap 3: vul tabellen met queries
        self.vul_queries()

        # Stap 4: verwijder onnodige tabellen
        self.delete_imported_tables()

        # Stap 5: add default settings to tabellen
        self.add_default_settings()

        return mislukte_tabellen

    def create_spatialite(self, delete_existing=True):
        """Maak een lege leggerdatabase aan.

        Parameters
        ----------
        delete_existing : bool, optional
            Als ``True`` wordt een bestaand bestand eerst verwijderd.

        Raises
        ------
        Exception
            Als het bestand al bestaat en ``delete_existing`` ``False`` is.
        """
        # Step 1: make empty legger database

        if os.path.exists(self.database_path):
            if delete_existing:
                os.remove(self.database_path)
            else:
                raise Exception("spatialite {0} already exist".format(self.database_path))

        # Make new database
        self.db.create_db()

    def ontbrekende_brontabellen(self):
        """Geef de brontabellen waarvan de tabel ``imp_<naam>`` niet in de leggerdatabase staat.

        Returns
        -------
        list of str
            Namen uit ``self.tables``, in die volgorde; leeg als alle tabellen er zijn.
        """
        session = self.db.get_session()
        aanwezig = {
            row[0].lower() for row in session.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'"))
        }
        session.close()
        return [table for table in self.tables if "imp_{0}".format(table.lower()) not in aanwezig]

    def verwijder_database(self):
        """Verwijder het bestand van de leggerdatabase, na een import die niet af te maken is.

        Notes
        -----
        Lukt het verwijderen niet (bijvoorbeeld omdat het bestand nog in gebruik is), dan wordt dat
        alleen gelogd.
        """
        self.db.engine.dispose()
        try:
            os.remove(self.database_path)
        except OSError:
            log.warning("onvolledige leggerdatabase %s kon niet worden verwijderd", self.database_path)

    def dump_gdb_to_spatialite(self):
        """Kopieer de brontabellen met ``ogr2ogr`` naar tabellen ``imp_<naam>`` in de leggerdatabase.

        Returns
        -------
        list of str
            Namen van de brontabellen waarvoor ``ogr2ogr`` een foutcode gaf.

        Notes
        -----
        Een foutcode van ``ogr2ogr`` wordt gelogd, met de foutuitvoer van ``ogr2ogr``; het kopiëren
        gaat door met de volgende tabel.
        """
        mislukte_tabellen = []

        nr_tables = len(self.tables)
        for i, table in enumerate(self.tables):
            log.info("--- copy {0}/{1} table {2} ---".format(i + 1, nr_tables, table))

            # "-overwrite"
            cmd = (
                '"{ogr_exe}" -a_srs EPSG:28992 -f SQLite -dsco SPATIALITE=YES -append '
                "-lco GEOMETRY_NAME=geometry -nln {dest_table}"
                ' "{spatialite_path}" "{gdb_path}" {source_table}'.format(
                    ogr_exe=self.ogr_exe,
                    gdb_path=self.filepath_DAMO,
                    source_table=table,  # ' '.join(tables),
                    dest_table="imp_{0}".format(table),
                    spatialite_path=self.database_path,
                )
            )
            log.info(cmd)
            print(cmd)

            # de uitvoer wordt uitgelezen: een volle pipe laat ogr2ogr anders wachten
            result = subprocess.run(cmd, shell=True, capture_output=True, text=True, errors="replace")
            ret = result.returncode

            if ret != 0:
                msg = "ogr2ogr return code was '{ret}' unequal to 0 for table '{table}'".format(ret=ret, table=table)
                mislukte_tabellen.append(table)
                log.error(msg)
                log.error("uitvoer van ogr2ogr voor tabel '%s': %s", table, (result.stderr or result.stdout).strip())

        return mislukte_tabellen

    def vul_queries(self):
        """Vul de leggertabellen uit de geïmporteerde ``imp``-tabellen.

        Vult profielpunten, profielen, kenmerken, hydrovakken, waterdelen, peilen en duikers, en maakt de
        tabel ``debiet_3di``. Koppelt daarna de 3Di-debieten aan de hydrovakken op basis van punten langs
        het hydrovak (uitkomst in ``debiet_score_matched`` en ``score``; per hydrovak de 3Di-lijn met
        de hoogste score, bij gelijke score die met het grootste debiet), zet het debiet van het hydrovak
        en neemt diepte en bodemhoogte over uit de gemeten profielen. Als laatste worden de punten
        verwijderd van profielen waarvan een meting minder dan vier punten heeft.

        Notes
        -----
        ``debiet_3di`` en ``debiet`` van het hydrovak worden gevuld met ``debiet_fme * richting_fme`` en
        niet met het debiet uit de tabel ``debiet_3di``.
        """
        # vullen profielpunten
        session = self.db.get_session()
        session.execute(
            text("""
        INSERT INTO profielpunten  (pbp_id, prw_id, pbpident, osmomsch, iws_volgnr, iws_hoogte, afstand, pro_pro_id, geometry)
        SELECT pbp_id, prw_id, pbpident, osmomsch, iws_volgnr, iws_hoogte, iws_afstand, pro_pro_id, CastToXY(ipp.geometry)
        FROM imp_gw_pbp pbp, imp_iws_geo_beschr_profielpunten ipp, imp_gw_prw prw
        WHERE pbp.pbp_id = ipp.pbp_pbp_id AND pbp.prw_prw_id = prw.prw_id
        """)
        )

        # vullen profielen
        session.execute(
            text("""
        INSERT INTO profielen  (proident, bron_profiel, pro_id, hydro_id)
        SELECT proident, pro.osmomsch, pro_id, ho.hydroobject_id as hydroobject_id
        FROM imp_gw_pro pro
        LEFT JOIN imp_hydroobject ho ON st_intersects(pro.geometry, ho.geometry)
        -- where betrouwbaar =1 -- hierdoor geen profielen, iets gewijzigd in de export
        """)
        )

        # vullen kenmerken
        session.execute(
            text("""
        INSERT INTO kenmerken(
            id,
            diepte,
            bodemhoogte,
            breedte,
            lengte,
            taludvoorkeur,
            steilste_talud,
            grondsoort,
            soort_vak,
            hydro_id)
        SELECT
            hydroobject_id as id,
            diepte as diepte,
            bodemhoogtenap as bodemhoogte,
            breedte as waterbreedte,
            ST_Length(geometry) as lengte,
            taludvoorkeur as talud_voorkeur,
            min(ws_talud_links, ws_talud_rechts) as steilste_talud,
            CASE WHEN grondsoort IS NULL THEN 'Onbekend' ELSE grondsoort END as grondsoort,
            ws_soort_vak,
            hydroobject_id as hydro_id
          FROM imp_hydroobject
        """)
        )

        session.execute(
            text("""
        INSERT INTO hydroobject  (
            id,
            code,
            categorieoppwaterlichaam,
            streefpeil,
            zomerpeil,
            debiet_inlaat,
            debiet_opgelegd,
            debiet_fme,
            richting_fme,
            eindpunt_geselecteerd,
            geometry)
        SELECT
            hydroobject_id as id,
            code,
            categorieoppwaterlichaam,
            winterpeil as streefpeil,
            zomerpeil,
            CASE WHEN debiet_aanvoer IS NULL THEN 0 ELSE debiet_aanvoer END AS debiet_inlaat,
            debiet_opgelegd_m3s,
            debiet_afvoer_prof,
            richting,
            CASE WHEN eindpunt = 1 THEN TRUE ELSE FALSE END,
            geometry
        FROM imp_hydroobject
        """)
        )

        session.execute(
            text("""
                 SELECT CreateSpatialIndex('hydroobject', 'geometry');
                 """)
        )

        # vullen waterdeel =
        session.execute(
            text("""
        INSERT INTO waterdeel  (id, shape_length, shape_area, geometry)
        SELECT ogc_fid as id, shape_length, shape_area, geometry
        FROM imp_waterdeel
        """)
        )

        # vullen peilen =
        session.execute(
            text("""
        INSERT INTO peilen  (id, code, peil_wsa, winterpeil, zomerpeil, geometry)
        SELECT ogc_fid as id, code, peil_wsa, winterpeil, zomerpeil, geometry
        FROM imp_peilen
        """)
        )

        # duikersifonhevel
        session.execute(
            text("""
         INSERT INTO duikersifonhevel(
             id,
             code,
             categorie,
             lengte,
             hoogteopening,
             breedteopening,
             hoogtebinnenonderkantbene,
             hoogtebinnenonderkantbov,
             vormkoker,
             debiet,
             geometry)
         SELECT
             ogc_fid,
             code,
             ws_categorie,
             lengte,
             hoogteopening,
             breedteopening,
             hoogtebinnenonderkantbene,
             hoogtebinnenonderkantbov,
             vormkoker,
             '0',
             geometry
         FROM imp_duikersifonhevel
         """)
        )

        # debiet 3di
        session.execute(
            text("""
         CREATE TABLE debiet_3di AS
         SELECT
             fid as id,
             CASE WHEN richting > 0 THEN q_abs ELSE -1 * q_abs END as debiet,
             geometry
         FROM imp_Debieten_3Di_HR;
         """)
        )

        session.execute(
            text("""
                 SELECT RecoverGeometryColumn( 'debiet_3di' , 'geometry' , 28992 , 'MULTILINESTRING' );
                 """)
        )

        session.execute(
            text("""
                 SELECT CreateSpatialIndex('debiet_3di', 'geometry');
                 """)
        )

        session.execute(
            text("""
                WITH
                    cnt as (SELECT 1 x union select x+1 from cnt where x<24)
                    , pnt as (
                            SELECT h.id, cnt.x / 25.0 as fraction, Line_Interpolate_Point(h.geometry, cnt.x / 25.0) as geom, ST_LENGTH(h.geometry) as length
                            FROM hydroobject h, cnt
                                            --WHERE h.id = 165183  -- FOR DEBUGGING
                    ), pnt_buf as (
                            SELECT p.*, ST_Expand(p.geom, MIN(1, length/ 11 )) as geom_buffer from pnt p)
                    ,link as (
                            SELECT
                                p.id as h_id,
                                d.id as d_id,
                                p.fraction, 1 - st_distance(p.geom, d.geometry) as score,
                                abs(d.debiet) as flow
                            FROM pnt_buf p, debiet_3di d
                            WHERE st_intersects(p.geom_buffer, d.geometry)
                                AND d.ROWID IN (SELECT ROWID
                                                FROM SpatialIndex
                                                WHERE f_table_name = 'debiet_3di' AND search_frame = p.geom_buffer)),
                    score as (SELECT h_id, d_id, sum(score) as score, max(flow) as flow, count(*) as cnt
                            FROM link
                            GROUP BY h_id, d_id
                            ORDER BY h_id, 3 DESC, 4 DESC),
                    linked as (SELECT h_id, d_id, score, flow, cnt
                            FROM (SELECT score.*,
                                         row_number() OVER (PARTITION BY h_id ORDER BY score DESC, flow DESC, d_id) as nr
                                  FROM score
                                  WHERE cnt >= 2)
                            WHERE nr = 1),
                    matched as (SELECT
                                    h.id as hydro_id,
                                    CASE WHEN Line_Locate_Point(h.geometry, st_startpoint(d.geometry)) <= Line_Locate_Point(h.geometry, st_endpoint(d.geometry))
                                        THEN d.debiet
                                        ELSE -1 * d.debiet
                                    END as debiet_3di,
                                    round (l.score / 45.0 * 100.0, 2) as score
                                FROM linked l, hydroobject h, debiet_3di d
                                WHERE l.h_id = h.id and l.d_id = d.id)

                    UPDATE hydroobject
                    SET
                        debiet_score_matched = (
                            SELECT m.debiet_3di FROM matched m
                                --, hydroobject -- FOR DEBUGGING
                                WHERE m.hydro_id = id
                                    ),
                        score = (SELECT m.score FROM matched m WHERE m.hydro_id = id)
                        """)
        )

        session.execute(
            text("""
            UPDATE hydroobject
            SET debiet_3di = debiet_fme * richting_fme
            """)
        )

        session.execute(
            text("""
            UPDATE hydroobject
            SET debiet = debiet_3di
                        """)
        )

        session.execute(
            text("""
            WITH
                max_diepte as (Select pr.hydro_id as hydro_id, min(pp.iws_hoogte) as bodemhoogte, ho.streefpeil - min(pp.iws_hoogte)  as diepte, 'meting' as bron
                from profielpunten pp, profielen pr, hydroobject ho
                where pp.pro_pro_id = pr.pro_id AND ho.id = pr.hydro_id AND pp.osmomsch='Z1'
                group by pr.hydro_id)

            UPDATE kenmerken
            SET (bodemhoogte, diepte, bron_diepte) = (SELECT bodemhoogte, diepte, bron FROM max_diepte WHERE kenmerken.hydro_id = max_diepte.hydro_id)
            WHERE kenmerken.hydro_id in (SELECT hydro_id FROM max_diepte)
            """)
        )

        session.commit()

        # profielpunten met te weinig punten er uit
        session = self.db.get_session()
        session.execute(
            text("""
            WITH cnt AS (
                SELECT count(*) as count, prw_id, pro_pro_id
                FROM profielpunten
                GROUP BY prw_id, pro_pro_id
                ORDER BY count(*)
                )
            DELETE FROM profielpunten WHERE profielpunten.pro_pro_id IN (
                SELECT cnt.pro_pro_id from cnt WHERE count < 4
                )
                             """)
        )
        session.commit()

    def delete_imported_tables(self):
        """Verwijder de ``imp``-tabellen met hun ruimtelijke index en verklein het bestand met ``VACUUM``."""
        session = self.db.get_session()
        for table in self.tables:
            session.execute(text("DROP TABLE IF EXISTS imp_{0} ;".format(table.lower())))
            session.execute(text("DROP TABLE IF EXISTS idx_imp_{0}_geometry;".format(table.lower())))
            session.execute(text("DROP TABLE IF EXISTS idx_imp_{0}_geometry_node;".format(table.lower())))
            session.execute(text("DROP TABLE IF EXISTS idx_imp_{0}_geometry_parent;".format(table.lower())))
            session.execute(text("DROP TABLE IF EXISTS idx_imp_{0}_geometry_rowid;".format(table.lower())))
            session.execute(text("DELETE FROM geometry_columns WHERE f_table_name = 'imp_{0}';".format(table.lower())))

        session.commit()
        # make space available by reducing filesize
        session.execute(text("VACUUM"))
        session.commit()

    def add_default_settings(self):
        """Voeg de standaardrijen toe aan de tabellen ``begroeiingsvariant`` en ``categorie``."""
        session = self.db.get_session()

        session.execute(
            text(
                """
                    INSERT INTO begroeiingsvariant(id, naam, is_default, friction_manning, friction_begroeiing, begroeiingsdeel)
                    VALUES
                        (3, 'vol', 1, 34, 65, 0.9),
                        (2, 'half', 0, 34, 30, 0.5),
                        (1, 'kwart', 0, 34, 30, 0.25)
                    """
            )
        )

        session.execute(
            text(
                "INSERT INTO categorie(categorie, naam, variant_diepte_min, variant_diepte_max, default_talud) VALUES "
                "(1, 'primair', 0.2, 3, 1.5),"
                "(2, 'secundair', 0.15, 2.5, 1.5),"
                "(3, 'tertaire', 0.15, 1, 1.5),"
                "(4, 'overig', 0.15, 1, 1.5)"
            )
        )
        session.commit()


def main():
    """Maak een testdatabase uit ``tests/data/DAMO.gdb`` en koppel de duikers aan de hydrovakken."""
    test_data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir, "tests", "data"))

    database_path = os.path.join(
        test_data_dir, "test_{0}.sqlite".format(str(datetime.datetime.today().strftime("%Y%m%d")))
    )

    filepath_DAMO = os.path.join(test_data_dir, "DAMO.gdb")  # 'Hoekje_leggertool_database.gdb')

    legger_class = CreateLeggerSpatialite(filepath_DAMO, database_path)

    legger_class.full_import_ogr2ogr()

    link_duikers_to_hydrovakken(database_path)


if __name__ == "__main__":
    main()
