"""SQL van de views in de leggerdatabase en een correctie van handmatige profielvarianten."""

import logging
import sqlite3

from legger.core.theoretical_profiles import calc_pitlo_griffioen

log = logging.getLogger(__name__)


def create_legger_views(conn: sqlite3.Connection):
    """Maak de views ``hydroobjects_kenmerken`` en ``hydroobjects_selected_legger`` opnieuw aan.

    Voor ``hydroobjects_kenmerken`` worden ook de regels in ``views_geometry_columns`` opnieuw gezet
    (voor de kolommen ``geometry`` en ``line``) en worden de laagstatistieken van ``hydroobject`` en
    van de view bijgewerkt. ``hydroobjects_selected_legger`` wordt niet in
    ``views_geometry_columns`` geregistreerd.

    ``hydroobjects_kenmerken`` combineert per hydrovak de gegevens van het hydrovak, de kenmerken, het
    bereik van diepte en waterbreedte over de profielvarianten en de gekozen profielvariant. De
    debieten staan er als absolute waarde in; bij een negatief ``debiet_aangepast`` is de geometrie
    omgedraaid. De view heeft twee geometriekolommen: de lijn zelf en een rechte lijn van begin naar
    eind. ``hydroobjects_selected_legger`` geeft per hydrovak de gekozen profielvariant met de
    uitkomsten van de inpassing in het gemeten profiel.

    Parameters
    ----------
    conn : sqlite3.Connection
        Verbinding met de leggerdatabase, met SpatiaLite geladen.
    """
    conn.executescript(
        """
            DROP VIEW IF EXISTS hydroobjects_kenmerken;

            CREATE VIEW hydroobjects_kenmerken AS
            SELECT
                h.id,
                h.code,
                h.categorieoppwaterlichaam,
                h.streefpeil,
                h.zomerpeil,
                ABS(debiet) as debiet,
                ABS(debiet_inlaat) as debiet_inlaat,
                ABS(debiet_3di) as debiet_3di,
                ABS(debiet_aangepast) as debiet_aangepast,
                ABS(h.debiet_opgelegd) as debiet_opgelegd,
                h.eindpunt_geselecteerd,
                diepte,
                breedte,
                grondsoort,
                taludvoorkeur,
                begroeiingsvariant_id,
                min_diepte,
                max_diepte,
                min_breedte,
                max_breedte,
                CASE WHEN k.soort_vak = 4 THEN 0 ELSE ST_LENGTH("GEOMETRY") END as lengte,
                geselecteerd_diepte,
                geselecteerd_breedte,
                geselecteerde_variant,
                geselecteerde_begroeiingsvariant,
                geselecteerd_verhang,
                geselecteerd_verhang_inlaat,
                geselecteerd_afvoer_leidend,
                k.soort_vak,
                h.duiker_count,
                h.opmerkingen,
                h.waarschuwing,
                h.kijkp_breedte,
                h.kijkp_diepte,
                h.kijkp_talud,
                h.kijkp_reden,
                CASE
                  WHEN h.debiet_aangepast >= 0 THEN "GEOMETRY"
                  WHEN h.debiet_aangepast THEN ST_REVERSE("GEOMETRY")
                    ELSE "GEOMETRY"
                END AS "GEOMETRY",
                CASE
                  WHEN h.debiet_aangepast >= 0 THEN MakeLine(StartPoint("GEOMETRY"), EndPoint("GEOMETRY"))
                  WHEN h.debiet_aangepast THEN MakeLine(EndPoint("GEOMETRY"), StartPoint("GEOMETRY"))
                    ELSE MakeLine(StartPoint("GEOMETRY"), EndPoint("GEOMETRY"))
                END AS line,
                CASE WHEN h.debiet_aangepast >= 0 or h.debiet_aangepast is null  THEN 1
                    ELSE 3
                END AS direction,
                CASE WHEN h.debiet_aangepast >= 0 or h.debiet_aangepast is null THEN CAST(0 AS BIT)
                    ELSE CAST(1 AS BIT)
                END AS reversed
            FROM hydroobject h
            JOIN kenmerken k ON h.id = k.hydro_id
            LEFT OUTER JOIN (
                SELECT
                hydro_id,
                min(diepte) AS min_diepte,
                max(diepte) AS max_diepte,
                min(waterbreedte) AS min_breedte,
                max(waterbreedte) AS max_breedte
                FROM varianten
                GROUP BY hydro_id) AS mm
                ON mm.hydro_id = h.id
            LEFT OUTER JOIN (
                SELECT
                g.hydro_id,
                v.diepte as geselecteerd_diepte,
                v.waterbreedte as geselecteerd_breedte,
                v.id as geselecteerde_variant,
                v.begroeiingsvariant_id as geselecteerde_begroeiingsvariant,
                v.verhang as geselecteerd_verhang,
                v.verhang_inlaat as geselecteerd_verhang_inlaat,
                v.afvoer_leidend as geselecteerd_afvoer_leidend
                FROM geselecteerd g, varianten v
                WHERE g.variant_id = v.id) as sel
                ON sel.hydro_id = h.id;

        DELETE FROM views_geometry_columns WHERE view_name = 'hydroobjects_kenmerken';
        INSERT INTO views_geometry_columns(view_name, view_geometry, view_rowid, f_table_name, f_geometry_column, read_only)
            VALUES ('hydroobjects_kenmerken', 'line', 'id', 'hydroobject', 'geometry', 1);
        INSERT INTO views_geometry_columns(view_name, view_geometry, view_rowid, f_table_name, f_geometry_column, read_only)
            VALUES ('hydroobjects_kenmerken', 'geometry', 'id', 'hydroobject', 'geometry', 1);

        SELECT InvalidateLayerStatistics('hydroobject');
        SELECT UpdateLayerStatistics('hydroobject');
        SELECT InvalidateLayerStatistics('hydroobjects_kenmerken');
        SELECT UpdateLayerStatistics('hydroobjects_kenmerken');

        """
    )

    conn.commit()

    # view met alle uitkomsten van de legger, met de scores van de inpassing in het gemeten profiel
    conn.executescript(
        """
            DROP VIEW IF EXISTS hydroobjects_selected_legger;

            CREATE VIEW hydroobjects_selected_legger AS
            SELECT
                h.id,
                h.code,
                h.categorieoppwaterlichaam,
                k.soort_vak,
                h.streefpeil,
                h.zomerpeil,
                h.debiet,
                h.debiet_inlaat,
                h.debiet_3di,
                h.debiet_aangepast,
                k.diepte,
                k.breedte,
                k.grondsoort,
                k.taludvoorkeur,
                h.kijkp_breedte,
                h.kijkp_diepte,
                h.kijkp_talud,
                h.kijkp_reden,
                h.opmerkingen,
                h.waarschuwing,
                CASE WHEN k.soort_vak = 4 THEN 0 ELSE ST_LENGTH(h.geometry) END as lengte,
                h.geometry,
                s.selected_on as geselecteerd_op,
                s.tot_verhang as totaal_verhang,
                --s.opmerkingen as selectie_opmerking,
                v.diepte as geselecteerde_diepte,
                v.waterbreedte as geselecteerd_waterbreedte,
                v.bodembreedte as geselecteerde_bodembreedte,
                v.talud as geselecteerd_talud,
                v.hydraulische_diepte  as geselecteerde_hydraulische_diepte ,
                v.hydraulische_waterbreedte as geselecteerd_hydraulische_waterbreedte,
                v.hydraulische_bodembreedte as geselecteerde_hydraulische_bodembreedte,
                v.verhang as verhang,
                v.verhang_inlaat as verhang_inlaat,
                v.opmerkingen as profiel_opmerking,
                v.begroeiingsvariant_id as geselecteerde_begroeiingsvariant,
                p.t_fit as fit_score,
                p.t_afst as offset,
                p.t_overdiepte as overdiepte,
                p.t_overbreedte_l as overbreedte_links,
                p.t_overbreedte_r as overbreedte_rechts
            FROM hydroobject h
            JOIN kenmerken k ON h.id = k.hydro_id
            LEFT OUTER JOIN geselecteerd s ON h.id = s.hydro_id
            LEFT OUTER JOIN varianten v ON s.variant_id = v.id
            LEFT OUTER JOIN profielfiguren p ON v.id = p.profid;
        """
    )


def create_legger_view_export_damo(conn: sqlite3.Connection):
    """Maak de view ``hydroobj_sel_export_damo`` opnieuw aan, met de kolommen voor de DAMO-export.

    De view leest uit ``hydroobjects_selected_legger``, rondt de waarden af en zet de
    begroeiingsvariant om naar een percentage (1 wordt 25, 2 wordt 50, 3 wordt 100).

    Parameters
    ----------
    conn : sqlite3.Connection
        Verbinding met de leggerdatabase, met SpatiaLite geladen.
    """
    conn.executescript("""
    DROP VIEW IF EXISTS hydroobj_sel_export_damo;
    CREATE VIEW hydroobj_sel_export_damo AS
    WITH
        begr_variant_to_nr AS (
          SELECT 1 AS id, 25 AS nr
          UNION ALL
          SELECT 2 AS id, 50 AS nr
          UNION ALL
          SELECT 3 AS id, 100 AS nr)
    SELECT DISTINCT
        code as CODE,
        categorieoppwaterlichaam AS CATEGORIE,
        grondsoort,
        soort_vak,
        CAST(round(streefpeil, 2)  AS DOUBLE) AS streefpeil,
        CAST(round(zomerpeil, 2)  AS DOUBLE) AS zomerpeil,
        CAST(round(breedte, 2)  AS DOUBLE) AS waterbreedte_BGT,
        CAST(round(debiet_inlaat, 6) AS DOUBLE) AS WS_AANVOERDEBIET,
        CAST(round(debiet, 6)  AS DOUBLE) AS WS_AFVOERDEBIET,
        CAST(round(geselecteerde_hydraulische_bodembreedte, 2)  AS DOUBLE) AS WS_BODEMBREEDTE,
        CAST(round(geselecteerde_hydraulische_diepte, 2)  AS DOUBLE) AS geselecteerde_hydraulische_diepte,
        CAST(round(geselecteerd_hydraulische_waterbreedte , 2)  AS DOUBLE) AS geselecteerde_hydraulische_waterbreedte,
        CAST(round(breedte, 2) - round(geselecteerd_hydraulische_waterbreedte , 2) AS DOUBLE) AS geselecteerde_overbreedte,
        geselecteerd_talud AS WS_TALUD_LINKS,
        geselecteerd_talud AS WS_TALUD_RECHTS,
        CAST(begr_variant_to_nr.nr AS INTEGER) AS WS_MAX_BEGROEIING,
        CAST(round(verhang, 2)  AS DOUBLE) AS afvoerverhang,
        CAST(round(verhang_inlaat, 2)  AS DOUBLE) AS inlaatverhang,
        CAST(round(streefpeil - geselecteerde_hydraulische_diepte, 2)  AS DOUBLE) AS WS_BODEMHOOGTE,
        CAST(NULL AS DOUBLE) AS WS_DIEPTE_DROGE_BEDDING,
        opmerkingen,
        waarschuwing,
        CAST(round(geselecteerde_bodembreedte, 2)  AS DOUBLE) AS geselecteerde_bodembreedte_onderhoud,
        CAST(round(geselecteerde_diepte, 2)  AS DOUBLE) AS geselecteerde_diepte_onderhoud,
        geometry
    FROM
        hydroobjects_selected_legger hsel_leg
    LEFT JOIN begr_variant_to_nr ON begr_variant_to_nr.id = hsel_leg.geselecteerde_begroeiingsvariant
    """)
    conn.commit()


def update_handmatige_varianten_oude_versie(conn: sqlite3.Connection):
    """Werk de hydraulische maten en het verhang van handmatige profielvarianten bij.

    De functie is bedoeld voor varianten uit een oudere versie van de database, maar loopt bij elke
    opening van een database en kijkt alleen naar de voorwaarden hieronder, niet naar de versie.

    Bij handmatige varianten (id begint met ``m_``) waarvan de hydraulische bodembreedte gelijk is
    aan de bodembreedte, wordt de hydraulische bodembreedte opnieuw afgeleid uit waterbreedte,
    hydraulische diepte en talud en wordt het verhang leeggemaakt. Daarna wordt voor alle handmatige
    varianten zonder verhang het verhang bij afvoer en bij inlaat opnieuw berekend met
    ``calc_pitlo_griffioen``. Een variant met een lege of onbekende begroeiingsvariant of een lege
    hydraulische maat (talud, bodembreedte of diepte) wordt daarbij overgeslagen, met een waarschuwing
    in het log; het verhang blijft dan leeg.

    Parameters
    ----------
    conn : sqlite3.Connection
        Verbinding met de leggerdatabase, met SpatiaLite geladen.

    Notes
    -----
    Zet ``row_factory`` van de verbinding op ``sqlite3.Row``; dat blijft daarna zo staan.
    Een nieuwe handmatige variant zonder overdiepte heeft ook een hydraulische bodembreedte die
    gelijk is aan de bodembreedte. Het verhang daarvan wordt dus bij elke opening opnieuw berekend,
    met het debiet en de ruwheden van dat moment. ``afvoer_leidend`` en het totale verhang in
    ``geselecteerd`` worden niet bijgewerkt.
    Het patroon ``LIKE 'm_%'`` pakt elk id dat met ``m`` begint, omdat ``_`` in ``LIKE`` voor één
    willekeurig teken staat.
    """
    conn.executescript(
        """
            UPDATE varianten
            SET hydraulische_bodembreedte = sub.hydraulische_bodembreedte,
                hydraulische_waterbreedte = sub.waterbreedte,
                verhang = NULL,
                verhang_inlaat = NULL
            FROM (
                SELECT
                    id,
                    waterbreedte - 2 * hydraulische_diepte * talud as hydraulische_bodembreedte,
                    waterbreedte
                FROM varianten
                WHERE id LIKE 'm_%' AND hydraulische_bodembreedte = bodembreedte
                ) sub
            WHERE varianten.id = sub.id
        """
    )
    conn.commit()

    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute(
        "Select  id, naam, friction_manning, friction_begroeiing, begroeiingsdeel "
        "from begroeiingsvariant ORDER BY begroeiingsdeel"
    )
    begroeiingsvariants = {bv["id"]: bv for bv in cursor.fetchall()}

    cursor.execute(
        "SELECT var.id, h.debiet, h.debiet_inlaat, COALESCE((h.zomerpeil - h.streefpeil), 0) as peil_diff_inlaat, "
        "var.hydraulische_talud, var.hydraulische_bodembreedte, "
        "var.waterbreedte, var.hydraulische_diepte ,var.begroeiingsvariant_id "
        "FROM varianten var "
        "INNER JOIN hydroobject h ON h.id = var.hydro_id "
        "WHERE var.id LIKE 'm_%' AND (var.verhang IS NULL AND var.verhang_inlaat IS NULL)"
    )

    for variant in cursor.fetchall():
        # bereken het verhang opnieuw voor de varianten zonder verhang en zonder verhang bij inlaat
        variant_id = variant["id"]
        debiet = variant["debiet"]
        debiet_inlaat = variant["debiet_inlaat"]
        peil_diff_inlaat = variant["peil_diff_inlaat"]
        hydraulische_talud = variant["hydraulische_talud"]
        hydraulische_bodembreedte = variant["hydraulische_bodembreedte"]
        hydraulische_diepte = variant["hydraulische_diepte"]
        begroeiingsvariant_id = variant["begroeiingsvariant_id"]

        if begroeiingsvariant_id not in begroeiingsvariants or None in (
            hydraulische_talud,
            hydraulische_bodembreedte,
            hydraulische_diepte,
        ):
            # een onvolledige variant mag het openen van de database niet afbreken
            log.warning(
                "Handmatige variant %s overgeslagen bij het herberekenen van het verhang: "
                "begroeiingsvariant %s onbekend of hydraulische maat leeg",
                variant_id,
                begroeiingsvariant_id,
            )
            continue

        friction_manning = begroeiingsvariants[begroeiingsvariant_id]["friction_manning"]
        friction_begroeiing = begroeiingsvariants[begroeiingsvariant_id]["friction_begroeiing"]
        begroeiingsdeel = begroeiingsvariants[begroeiingsvariant_id]["begroeiingsdeel"]

        verhang = calc_pitlo_griffioen(
            flow=debiet,
            ditch_bottom_width=hydraulische_bodembreedte,
            water_depth=hydraulische_diepte,
            slope=hydraulische_talud,
            friction_manning=friction_manning,
            friction_begroeiing=friction_begroeiing,
            begroeiingsdeel=begroeiingsdeel,
        )
        verhang_inlaat = calc_pitlo_griffioen(
            flow=debiet_inlaat,
            ditch_bottom_width=hydraulische_bodembreedte,
            water_depth=hydraulische_diepte + peil_diff_inlaat,
            slope=hydraulische_talud,
            friction_manning=friction_manning,
            friction_begroeiing=friction_begroeiing,
            begroeiingsdeel=begroeiingsdeel,
        )

        cursor.execute(
            """
            UPDATE varianten
            SET verhang = ?, verhang_inlaat = ?
            WHERE id = ?
            """,
            (verhang, verhang_inlaat, variant_id),
        )

    conn.commit()
