"""Opbouw van de kleine testdatabase en het uitvoeren van de rekenketen daarop.

De testset staat als tekst in ``tests/testset/invoer/`` (zie ``tools/dev/maak_testset.py``).
De database wordt opgebouwd met de aanmaakcode van de plugin: ``LeggerDatabase.create_db``
voor de tabellen, ``CreateLeggerSpatialite.add_default_settings`` voor de standaardwaarden
en dezelfde aanroepen als bij het openen van een database voor de kolommen en de views.
De rekenstappen zijn de functies achter de knoppen van het venster "Bereken de mogelijke
leggerprofiel varianten", in de volgorde van dat venster.
"""

import datetime
import itertools
import json
import re
from collections import Counter
from pathlib import Path

from qgis.core import NULL, QgsVectorLayer, QgsWkbTypes

from legger.core.automatic_fill_legger import automatic_fill_legger
from legger.core.calc_gradient import calc_gradient
from legger.core.redirect_flows_to_main_branches import redirect_flows
from legger.core.theoretical_profiles import create_variants
from legger.core.validate_database import run_validation
from legger.db.export_to_demo_gpkg import write_view_to_geopackage
from legger.db.legger_database import LeggerDatabase
from legger.db.legger_views import (
    create_legger_view_export_damo,
    create_legger_views,
    update_handmatige_varianten_oude_versie,
)
from legger.db.read_data_and_make_leggerdatabase import CreateLeggerSpatialite
from legger.db.spatialite import load_spatialite

TESTSET = Path(__file__).parent / "testset"
INVOER = TESTSET / "invoer"
REFERENTIE = TESTSET / "referentie"

SRID = 28992

# volgorde van inlezen: tabellen waar andere naar verwijzen eerst
INVOERTABELLEN = ("hydroobject", "kenmerken", "varianten", "geselecteerd", "waterdeel", "duikersifonhevel")

# kolommen die in de volledige database van Geestmerambacht staan, maar niet in een database
# die de plugin nu aanmaakt; ze worden bij het inlezen overgeslagen (zie bevindingen, punt 13)
KOLOMMEN_NIET_IN_MODEL = {
    "geselecteerd": {"hydro_verhang"},
}

# tabellen en views waarvan de inhoud na elke stap wordt vergeleken, met de sortering
UITVOERTABELLEN = {
    "hydroobject": "id",
    "kenmerken": "hydro_id",
    "varianten": "id",
    "geselecteerd": "hydro_id",
    "duikersifonhevel": "id",
    "graph_nodes": "id",
    "graph_lines": "hydro_id",
    "hydroobjects_kenmerken": "id",
    "hydroobjects_selected_legger": "id",
    "hydroobj_sel_export_damo": "code",
}

# aantal significante cijfers waarop getallen worden vergeleken; ruim binnen de precisie van
# de berekening, maar ongevoelig voor verschillen in de laatste bits tussen platforms
SIGNIFICANTE_CIJFERS = 10

TIJDSTIP = re.compile(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}(\.\d+)?")


def lees_invoer(table):
    """Lees de rijen van een invoertabel van de testset.

    Parameters
    ----------
    table : str
        Tabelnaam; het bestand is ``tests/testset/invoer/<table>.jsonl``.

    Returns
    -------
    list of dict
        De rijen, met de geometrie als WKT onder de sleutel ``geometry_wkt``.
    """
    with open(INVOER / f"{table}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def bouw_testdatabase(path):
    """Bouw de testdatabase op uit de tekstbestanden van de testset.

    Parameters
    ----------
    path : str or pathlib.Path
        Pad van de nieuwe database; een bestaand bestand wordt overschreven.

    Returns
    -------
    str
        Pad van de database.
    """
    path = str(path)
    creator = CreateLeggerSpatialite("", path)
    creator.create_spatialite()
    creator.add_default_settings()

    con = load_spatialite(path)
    for table in INVOERTABELLEN:
        skip = KOLOMMEN_NIET_IN_MODEL.get(table, set())
        for row in lees_invoer(table):
            row = {name: value for name, value in row.items() if name not in skip}
            wkt = row.pop("geometry_wkt", None)
            names = [f'"{name}"' for name in row]
            values = ["?"] * len(row)
            params = list(row.values())
            if wkt is not None:
                names.append("geometry")
                values.append(f"GeomFromText(?, {SRID})")
                params.append(wkt)
            con.execute(f'INSERT INTO "{table}" ({", ".join(names)}) VALUES ({", ".join(values)})', params)
    con.commit()
    con.close()

    open_database(path)
    return path


def open_database(path):
    """Doe wat de plugin doet bij het openen van een database: kolommen en views bijwerken.

    Parameters
    ----------
    path : str
        Pad van de database.
    """
    LeggerDatabase(path).create_and_check_fields()
    con = load_spatialite(path)
    create_legger_views(con)
    create_legger_view_export_damo(con)
    update_handmatige_varianten_oude_versie(con)
    con.close()


def stappen():
    """Geef de rekenstappen van de keten, in de volgorde van het venster.

    Returns
    -------
    list of tuple of (str, callable)
        Per stap een naam (ook de naam van de map met referentie-uitkomsten) en een functie
        die het pad van de database krijgt en eventueel iets teruggeeft om vast te leggen.
    """
    return [
        ("01_debieten_herverdelen", lambda path: redirect_flows(path, change_flow_direction=True)),
        ("02_varianten_berekenen", create_variants),
        ("03_standaardprofielen_toevoegen", lambda path: automatic_fill_legger(path, add_only=True)),
        ("04_data_controleren", run_validation),
        ("05_standaardprofielen_invullen", lambda path: automatic_fill_legger(path, fill_where_possible=True)),
        ("06_verhang_berekenen", calc_gradient),
        ("07_damo_export", damo_export),
    ]


_EXPORTNUMMER = itertools.count(1)


def damo_export(path):
    """Schrijf de DAMO-export naar een GeoPackage naast de database en lees het terug.

    Elke aanroep schrijft naar een eigen bestand. De OGR-provider van QGIS houdt een gelezen
    GeoPackage open, en op Windows kan een open bestand niet worden overschreven.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.

    Returns
    -------
    list
        Eerst de velden van de laag als ``[naam, type, lengte, precisie]``, dan per object de
        waarden en de geometrie als WKT op millimeters, gesorteerd op code.
    """
    output_path = str(Path(path).with_name(f"{Path(path).stem}_{next(_EXPORTNUMMER)}.gpkg"))
    write_view_to_geopackage(path, output_path)

    layer = QgsVectorLayer(output_path, "export", "ogr")
    velden = [[f.name(), f.typeName(), f.length(), f.precision()] for f in layer.fields()]
    rows = []
    for feature in layer.getFeatures():
        values = [None if value == NULL else value for value in feature.attributes()]
        rows.append(values + [feature.geometry().asWkt(3)])
    code = layer.fields().indexFromName("CODE")
    return [
        {"geometrie": QgsWkbTypes.displayString(layer.wkbType()), "crs": layer.crs().authid(), "velden": velden}
    ] + sorted(rows, key=lambda row: row[code])


def afronden(value):
    """Rond een getal af op het aantal significante cijfers van de vergelijking.

    Parameters
    ----------
    value : object
        Waarde uit de database of uit een uitkomst.

    Returns
    -------
    object
        Het afgeronde getal, of de waarde zelf als het geen kommagetal is.
    """
    if isinstance(value, float):
        # + 0.0 maakt van -0.0 een gewone nul; het teken van nul verschilt per platform
        return float(f"{value:.{SIGNIFICANTE_CIJFERS}g}") + 0.0
    return value


def normaliseer(value, vandaag):
    """Maak een waarde vergelijkbaar: getallen afgerond, datum van vandaag en tijdstippen vervangen.

    Parameters
    ----------
    value : object
        Waarde uit de database of uit een uitkomst.
    vandaag : datetime.date
        Datum waarop de keten is uitgevoerd.

    Returns
    -------
    object
        De genormaliseerde waarde.
    """
    if isinstance(value, str):
        value = value.replace(vandaag.strftime("%d-%m-%Y"), "<vandaag>")
        # SQLite schrijft `datetime('now')` in UTC; rond middernacht is dat een andere dag dan lokaal
        if vandaag.isoformat() in value or datetime.datetime.now(datetime.timezone.utc).date().isoformat() in value:
            value = TIJDSTIP.sub("<nu>", value)
        return value
    if isinstance(value, bytes):
        return f"<{len(value)} bytes>"
    if isinstance(value, dict):
        return {key: normaliseer(item, vandaag) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [normaliseer(item, vandaag) for item in value]
    return afronden(value)


def tabel_als_regels(con, table, order_by, vandaag):
    """Geef de inhoud van een tabel of view als regels tekst, één rij per regel.

    Parameters
    ----------
    con : sqlite3.Connection
        Verbinding met de database.
    table : str
        Naam van de tabel of view.
    order_by : str
        Kolom voor de sortering.
    vandaag : datetime.date
        Datum waarop de keten is uitgevoerd.

    Returns
    -------
    tuple of (str, list of str) or None
        De kolomnamen en de rijen, elk als JSON-lijst; None als de tabel niet bestaat. In
        een tabel staat de geometrie als WKT op millimeters; in een view alleen het type en
        de lengte, omdat de geometrie daar een kopie is van die in de tabel.
    """
    names = [row[1] for row in con.execute(f'PRAGMA table_info("{table}")')]
    if not names:
        return None
    is_view = con.execute("SELECT type FROM sqlite_master WHERE name = ?", (table,)).fetchone()[0] == "view"
    if is_view:
        geometry = 'GeometryType("{0}") || \' \' || round(ST_Length("{0}"), 3) AS "{0}"'
    else:
        geometry = 'AsText(SnapToGrid("{0}", 0.001)) AS "{0}"'
    select = ", ".join(geometry.format(name) if name.lower() == "geometry" else f'"{name}"' for name in names)
    rows = con.execute(f'SELECT {select} FROM "{table}" ORDER BY "{order_by}"').fetchall()
    return json.dumps(names), [json.dumps(normaliseer(row, vandaag), ensure_ascii=False) for row in rows]


def als_tekst(rows, vandaag):
    """Zet een lijst met rijen om naar tekst, één rij per regel.

    Parameters
    ----------
    rows : list
        De rijen.
    vandaag : datetime.date
        Datum waarop de keten is uitgevoerd.

    Returns
    -------
    str
        De rijen als JSON-regels.
    """
    return "".join(json.dumps(normaliseer(row, vandaag), ensure_ascii=False) + "\n" for row in rows)


def verschil_in_regels(oud, nieuw):
    """Geef welke regels zijn vervallen en welke erbij zijn gekomen, met behoud van aantallen.

    Een regel die vaker voorkomt telt per keer: staat een rij eerst één keer en daarna twee
    keer in een tabel, dan is er één regel bijgekomen.

    Parameters
    ----------
    oud : list of str
        De regels vóór de stap.
    nieuw : list of str
        De regels na de stap.

    Returns
    -------
    tuple of (list of str, list of str)
        De vervallen regels in de volgorde van ``oud`` en de nieuwe regels in de volgorde van
        ``nieuw``. Van een regel die vaker voorkomt staan de eerste exemplaren in de uitkomst.
    """

    def meer_in(regels, andere):
        over = Counter(regels) - Counter(andere)
        gevonden = []
        for regel in regels:
            if over[regel] > 0:
                over[regel] -= 1
                gevonden.append(regel)
        return gevonden

    return meer_in(oud, nieuw), meer_in(nieuw, oud)


def voer_keten_uit(path):
    """Voer de rekenketen uit en leg na elke stap vast wat er is veranderd.

    Parameters
    ----------
    path : str
        Pad van de testdatabase.

    Returns
    -------
    dict
        Per bestandsnaam binnen ``tests/testset/referentie/`` de inhoud als tekst. Na de
        opbouw en na elke stap staat er een bestand voor elke tabel of view waarvan de
        inhoud door die stap is veranderd: de kolomnamen, dan de vervallen rijen (``-``) en
        de nieuwe of gewijzigde rijen (``+``). Geeft de stap zelf iets terug, dan staat dat
        in ``uitkomst.jsonl``.
    """
    vandaag = datetime.date.today()
    uitkomsten = {}
    vorige = {}

    def leg_vast(stap):
        con = load_spatialite(path)
        for table, order_by in UITVOERTABELLEN.items():
            inhoud = tabel_als_regels(con, table, order_by, vandaag)
            if inhoud is None:
                continue
            kolommen, regels = inhoud
            oud = vorige.get(table, [])
            vervallen, nieuw = verschil_in_regels(oud, regels)
            if vervallen or nieuw:
                uitkomsten[f"{stap}/{table}.jsonl"] = "".join(
                    [kolommen + "\n"] + [f"- {regel}\n" for regel in vervallen] + [f"+ {regel}\n" for regel in nieuw]
                )
            vorige[table] = regels
        con.close()

    leg_vast("00_opbouw")
    for stap, functie in stappen():
        resultaat = functie(path)
        if resultaat is not None:
            uitkomsten[f"{stap}/uitkomst.jsonl"] = als_tekst(resultaat, vandaag)
        leg_vast(stap)
    return uitkomsten
