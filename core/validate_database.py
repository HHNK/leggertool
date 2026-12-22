"""Controle van de leggerdatabase: nagaan of alle data goed klaarstaat.

Ontbrekende peilen worden waar mogelijk aangevuld vanuit de aanliggende
hydrovakken. Dat wordt vastgelegd in de kolom ``hydroobject.waarschuwing``.
"""

import logging
import sqlite3

from legger.db.spatialite import load_spatialite

log = logging.getLogger(__name__)

# afstand [m] waarbinnen hydrovakken als aansluitend worden gezien
CONNECT_TOLERANCE = 0.05

LEVEL_FIELDS = ("streefpeil", "zomerpeil")
WARNING_ASSUMED = "{0} aangenomen op basis van aanliggende hydrovakken"

TITLE_NO_TARGET_LEVEL = "Hydrovakken zonder streefpeil, niet af te leiden uit aanliggende hydrovakken"
TITLE_SUMMER_BELOW_TARGET = "Hydrovakken met een zomerpeil lager dan het streefpeil"
TITLE_DUPLICATE_CODE = "Hydrovakken met een dubbele of lege code"

ERROR = "fout"
WARNING = "waarschuwing"
INFO = "info"


def derive_levels(levels, neighbours):
    """Leid ontbrekende peilen af uit de aanliggende hydrovakken.

    Hydrovakken zonder peil die op elkaar aansluiten vormen samen een groep.
    Grenst zo'n groep aan hydrovakken met precies één peil, dan krijgt de hele
    groep dat peil. Grenst de groep aan meerdere peilen (een peilgrens) of aan
    geen enkel peil, dan blijft de groep leeg.

    Parameters
    ----------
    levels : dict
        Peil per hydrovak-id; None als het peil ontbreekt.
    neighbours : dict
        Per hydrovak-id zonder peil de ids van de aansluitende hydrovakken.

    Returns
    -------
    derived : dict
        Afgeleid peil per hydrovak-id.
    undetermined : set
        Ids waarvoor geen eenduidig peil te bepalen is.
    """
    missing = set(hydro_id for hydro_id, level in levels.items() if level is None)
    derived = {}
    undetermined = set()
    done = set()

    for start in sorted(missing):
        if start in done:
            continue

        # groep van aaneengesloten hydrovakken zonder peil
        group = set()
        found_levels = set()
        todo = [start]
        while todo:
            hydro_id = todo.pop()
            if hydro_id in group:
                continue
            group.add(hydro_id)
            for neighbour in neighbours.get(hydro_id, []):
                if neighbour in missing:
                    todo.append(neighbour)
                elif levels.get(neighbour) is not None:
                    found_levels.add(round(levels[neighbour], 3))
        done.update(group)

        if len(found_levels) == 1:
            level = found_levels.pop()
            for hydro_id in group:
                derived[hydro_id] = level
        else:
            undetermined.update(group)

    return derived, undetermined


def ensure_warning_column(con):
    """Voeg de kolom ``hydroobject.waarschuwing`` toe als die ontbreekt.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase.
    """
    columns = [row[1] for row in con.execute("PRAGMA table_info(hydroobject)")]
    if "waarschuwing" not in columns:
        con.execute("ALTER TABLE hydroobject ADD COLUMN waarschuwing VARCHAR")
        con.commit()


def has_spatial_index(con):
    """Ga na of de geometrie van ``hydroobject`` een ruimtelijke index heeft.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase, met spatialite geladen.

    Returns
    -------
    bool
        True als ``geometry_columns`` voor ``hydroobject`` een ingeschakelde ruimtelijke index
        meldt. False als die er niet is of als ``geometry_columns`` niet te lezen is.
    """
    try:
        row = con.execute(
            "SELECT max(spatial_index_enabled) FROM geometry_columns WHERE lower(f_table_name) = 'hydroobject'"
        ).fetchone()
    except sqlite3.OperationalError:
        return False
    return bool(row and row[0] == 1)


def get_neighbours(con, hydro_ids):
    """Zoek de hydrovakken die aansluiten op de opgegeven hydrovakken.

    Met een ruimtelijke index op ``hydroobject`` wordt eerst op de index gezocht. Zonder index
    geeft die zoekvraag geen fout maar een lege uitkomst; dan wordt de afstand tot alle
    hydrovakken berekend (trager, zelfde uitkomst).

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase, met spatialite geladen.
    hydro_ids : iterable of int
        Ids van de hydrovakken waarvoor de buren gezocht worden.

    Returns
    -------
    dict
        Per hydrovak-id een lijst met ids van aansluitende hydrovakken.
    """
    with_index = """
        SELECT b.id FROM hydroobject a, hydroobject b
        WHERE a.id = ? AND b.id <> a.id
          AND b.ROWID IN (
            SELECT ROWID FROM SpatialIndex
            WHERE f_table_name = 'hydroobject'
              AND search_frame = ST_Buffer(a.geometry, 1.0))
          AND ST_Distance(a.geometry, b.geometry) < ?
    """
    without_index = """
        SELECT b.id FROM hydroobject a, hydroobject b
        WHERE a.id = ? AND b.id <> a.id
          AND ST_Distance(a.geometry, b.geometry) < ?
    """
    neighbours = {}
    hydro_ids = list(hydro_ids)
    use_index = bool(hydro_ids) and has_spatial_index(con)
    if hydro_ids and not use_index:
        log.info("geen ruimtelijke index op hydroobject; aansluitende hydrovakken worden zonder index gezocht")
    for hydro_id in hydro_ids:
        rows = None
        if use_index:
            try:
                rows = con.execute(with_index, (hydro_id, CONNECT_TOLERANCE)).fetchall()
            except sqlite3.OperationalError:
                # geen ruimtelijke index beschikbaar
                use_index = False
        if rows is None:
            rows = con.execute(without_index, (hydro_id, CONNECT_TOLERANCE)).fetchall()
        neighbours[hydro_id] = [row[0] for row in rows]
    return neighbours


def fill_missing_levels(con):
    """Vul ontbrekende streef- en zomerpeilen aan vanuit aanliggende hydrovakken.

    Aangevulde peilen worden opgeslagen in ``hydroobject`` en gemarkeerd in de
    kolom ``waarschuwing``.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase, met spatialite geladen.

    Returns
    -------
    dict
        Per peilveld een dict met ``derived`` (dict id -> peil) en
        ``undetermined`` (set van ids).
    """
    ensure_warning_column(con)

    result = {}
    assumed = {}  # hydro_id -> lijst van aangenomen velden
    neighbours = {}

    for field in LEVEL_FIELDS:
        levels = dict(con.execute("SELECT id, {0} FROM hydroobject".format(field)))
        missing = [hydro_id for hydro_id, level in levels.items() if level is None]
        new_ids = [hydro_id for hydro_id in missing if hydro_id not in neighbours]
        neighbours.update(get_neighbours(con, new_ids))

        derived, undetermined = derive_levels(levels, neighbours)
        result[field] = {"derived": derived, "undetermined": undetermined}

        for hydro_id, level in derived.items():
            con.execute(
                "UPDATE hydroobject SET {0} = ? WHERE id = ?".format(field),
                (level, hydro_id),
            )
            assumed.setdefault(hydro_id, []).append(field)

    for hydro_id, fields in assumed.items():
        message = WARNING_ASSUMED.format(" en ".join(fields))
        current = con.execute("SELECT waarschuwing FROM hydroobject WHERE id = ?", (hydro_id,)).fetchone()[0]
        if current and message in current:
            # de melding staat er al; de bestaande tekst blijft zoals hij is
            continue
        if current:
            message = current + "; " + message
        con.execute(
            "UPDATE hydroobject SET waarschuwing = ? WHERE id = ?",
            (message, hydro_id),
        )

    con.commit()
    return result


def _finding(level, title, rows, hint=None):
    """Maak een bevinding voor het controlerapport.

    Parameters
    ----------
    level : str
        Zwaarte: ``ERROR``, ``WARNING`` of ``INFO``.
    title : str
        Omschrijving van de bevinding.
    rows : list of tuple
        Rijen uit de database; de eerste kolom is de code van het hydrovak.
    hint : str, optional
        Wat de gebruiker ermee kan doen.

    Returns
    -------
    dict
        Bevinding met ``level``, ``title``, ``count``, ``codes`` en ``hint``.
    """
    return {
        "level": level,
        "title": title,
        "count": len(rows),
        "codes": [str(row[0]) for row in rows],
        "hint": hint,
    }


def validate_database(con, fill=True):
    """Ga na of de data in de leggerdatabase goed klaarstaat.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de leggerdatabase, met spatialite geladen.
    fill : bool, optional
        Vul ontbrekende peilen aan vanuit aanliggende hydrovakken.

    Returns
    -------
    list of dict
        Bevindingen, zie ``_finding``. Een lege lijst betekent: niets gevonden.

    Notes
    -----
    De controle schrijft in de database: de kolom ``hydroobject.waarschuwing`` wordt toegevoegd
    als die ontbreekt (met een commit), ook bij ``fill=False``. Met ``fill=True`` worden daarnaast
    de afgeleide peilen en de waarschuwing opgeslagen (``fill_missing_levels``).
    """
    ensure_warning_column(con)
    if fill:
        fill_missing_levels(con)

    findings = []
    not_pseudo = """
        FROM hydroobject h LEFT JOIN kenmerken k ON k.hydro_id = h.id
        WHERE COALESCE(k.soort_vak, 0) NOT IN (3, 4)
    """

    checks = [
        (
            ERROR,
            TITLE_NO_TARGET_LEVEL,
            "SELECT code FROM hydroobject WHERE streefpeil IS NULL ORDER BY code",
            "Vul het streefpeil aan in de invoer. De totale opstuwing en de export "
            "kloppen niet voor deze hydrovakken.",
        ),
        (
            WARNING,
            "Hydrovakken met een aangenomen peil (zie kolom 'waarschuwing')",
            "SELECT code FROM hydroobject WHERE waarschuwing LIKE '%aangenomen%' ORDER BY code",
            "Controleer of het aangenomen peil klopt en vul het aan in de invoer.",
        ),
        (
            WARNING,
            "Hydrovakken zonder zomerpeil",
            "SELECT code FROM hydroobject WHERE zomerpeil IS NULL AND streefpeil IS NOT NULL ORDER BY code",
            "Voor de inlaat wordt gerekend met hetzelfde peil als voor de afvoer.",
        ),
        (
            WARNING,
            TITLE_SUMMER_BELOW_TARGET,
            "SELECT h.code {0} AND h.zomerpeil < h.streefpeil ORDER BY h.code".format(not_pseudo),
            "De inlaat wordt hier met een kleinere waterdiepte doorgerekend dan de afvoer (de diepte "
            "plus zomerpeil min streefpeil). Is die diepte kleiner dan 0,05 m, dan krijgen de berekende "
            "varianten bij inlaat het verhang 999 en de opmerking dat de inlaat niet aan de norm voldoet. "
            "Bij de standaardprofielen is het verhang bij inlaat dan niet betrouwbaar en valt het profiel "
            "af bij het automatisch invullen. Controleer de peilen in de invoer.",
        ),
        (
            WARNING,
            "Hydrovakken zonder debiet",
            "SELECT h.code {0} AND h.debiet IS NULL ORDER BY h.code".format(not_pseudo),
            "Voor deze hydrovakken worden geen profielvarianten berekend.",
        ),
        (
            WARNING,
            TITLE_DUPLICATE_CODE,
            "SELECT coalesce(nullif(h.code, ''), '(leeg, id ' || h.id || ')') "
            "FROM hydroobject h JOIN kenmerken k ON k.hydro_id = h.id WHERE k.soort_vak IS NULL "
            "AND (h.code IS NULL OR h.code = '' OR h.code IN (SELECT h2.code FROM hydroobject h2 "
            "JOIN kenmerken k2 ON k2.hydro_id = h2.id WHERE k2.soort_vak IS NULL "
            "GROUP BY h2.code HAVING count(*) > 1)) ORDER BY h.code, h.id",
            "De code bepaalt het id van de standaardprofielen. Bij een dubbele of lege code krijgt "
            "alleen het eerste hydrovak standaardprofielen; de andere worden overgeslagen. Geef elk "
            "hydrovak een eigen code in de invoer.",
        ),
        (
            WARNING,
            "Hydrovakken zonder kenmerken (grondsoort, breedte, diepte)",
            "SELECT h.code FROM hydroobject h LEFT JOIN kenmerken k "
            "ON k.hydro_id = h.id WHERE k.id IS NULL ORDER BY h.code",
            "Deze hydrovakken ontbreken in de kaartlagen en de export.",
        ),
        (
            INFO,
            "Hydrovakken zonder waterbreedte",
            "SELECT h.code {0} AND k.id IS NOT NULL AND k.breedte IS NULL ORDER BY h.code".format(not_pseudo),
            "De overbreedte kan voor deze hydrovakken niet worden bepaald.",
        ),
        (
            INFO,
            "Hydrovakken zonder profielvarianten",
            "SELECT h.code {0} AND NOT EXISTS "
            "(SELECT 1 FROM varianten v WHERE v.hydro_id = h.id) "
            "ORDER BY h.code".format(not_pseudo),
            "Bereken de profielvarianten (stap 3 en 4) of voeg een aangepast profiel toe.",
        ),
    ]

    for level, title, sql, hint in checks:
        try:
            rows = con.execute(sql).fetchall()
        except sqlite3.OperationalError as e:
            log.warning("controle '%s' niet uitgevoerd: %s", title, e)
            continue
        if rows:
            findings.append(_finding(level, title, rows, hint))

    return findings


def run_validation(path_legger_db, fill=True):
    """Open de leggerdatabase op een pad, vul ontbrekende peilen aan en voer de controle uit.

    Parameters
    ----------
    path_legger_db : str
        Pad naar de leggerdatabase.
    fill : bool, optional
        Vul ontbrekende peilen aan vanuit aanliggende hydrovakken.

    Returns
    -------
    list of dict
        Bevindingen, zie ``validate_database``.
    """
    con = load_spatialite(path_legger_db)
    try:
        return validate_database(con, fill=fill)
    finally:
        con.close()


def summarize(findings):
    """Vat de bevindingen samen in één regel.

    Parameters
    ----------
    findings : list of dict
        Bevindingen van ``validate_database``.

    Returns
    -------
    str
        Samenvatting, bijvoorbeeld voor de meldingenbalk.
    """
    if not findings:
        return "geen bijzonderheden gevonden"
    return (
        "; ".join(
            "{0}: {1}".format(finding["title"], finding["count"]) for finding in findings if finding["level"] != INFO
        )
        or "alleen aandachtspunten ter informatie"
    )


def format_report(findings, max_codes=25):
    """Maak een leesbaar rapport (HTML) van de bevindingen.

    Parameters
    ----------
    findings : list of dict
        Bevindingen van ``validate_database``.
    max_codes : int, optional
        Maximaal aantal hydrovak-codes dat per bevinding wordt getoond.

    Returns
    -------
    str
        Rapport als HTML.
    """
    if not findings:
        return "<p>Geen bijzonderheden gevonden: de data staat goed klaar.</p>"

    colors = {ERROR: "#c00000", WARNING: "#b06000", INFO: "#404040"}
    parts = []
    for finding in findings:
        codes = finding["codes"][:max_codes]
        more = finding["count"] - len(codes)
        parts.append(
            "<p><b style='color:{color}'>{level}</b>: {title} "
            "(<b>{count}</b>)<br/>{hint}<br/><small>{codes}{more}</small></p>".format(
                color=colors[finding["level"]],
                level=finding["level"].capitalize(),
                title=finding["title"],
                count=finding["count"],
                hint=finding["hint"] or "",
                codes=", ".join(codes),
                more=" en nog {0}".format(more) if more > 0 else "",
            )
        )
    return "\n".join(parts)
