"""Theoretische profielen zo goed mogelijk binnen de gemeten profielen plaatsen.

Per gemeten profiel en per profielvariant van het hydrovak wordt bepaald hoe goed de variant in
het gemeten profiel past. De uitkomsten komen in de tabel ``profielfiguren``.
"""

import logging

import shapely
import shapely.affinity
import shapely.geometry
from shapely.errors import TopologicalError

logger = logging.getLogger(__name__)


def sql_tekst(value):
    """Maak een waarde geschikt om tussen enkele aanhalingstekens in een SQL-tekst te zetten.

    Parameters
    ----------
    value : object
        Waarde die als tekst in het statement komt.

    Returns
    -------
    str
        De waarde als tekst, met elk enkel aanhalingsteken verdubbeld.
    """
    return str(value).replace("'", "''")


def haal_meetprofielen1(cur, profielsoort="Z1", filter_profiel_id=None):
    """Haal de punten van de gemeten profielen op, met hun projectie op een rechte lijn.

    Alleen profielen van hydrovakken met een streefpeil. Het eerste en het laatste punt van elk
    profiel worden opgehoogd tot 1000 m boven het hoogste van de eigen hoogte en het streefpeil,
    zodat het profiel aan beide kanten boven het peil uitkomt. Daarna worden de punten
    geprojecteerd op de rechte lijn tussen het eerste en het laatste punt.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de leggerdatabase.
    profielsoort : str, optional
        Code van de puntsoort (``osmomsch``) die wordt opgehaald; ``"Z1"`` is de vaste bodem.
    filter_profiel_id : int, optional
        Beperk tot één profiel.

    Returns
    -------
    dict
        Per id van een gemeten profiel een dict met ``hydroid`` (id van het hydrovak), ``peil``
        (streefpeil), ``proident``, ``orig`` (per punt ``[x, y, hoogte, hydro_id]``) en, als het
        profiel punten heeft, ``proj`` (per punt ``[afstand, x, y, hoogte, hydro_id]`` op de
        rechte lijn).

    Notes
    -----
    ``filter_profiel_id`` filtert op de kolom ``profielen.id``, niet op ``pro_id``.
    """
    prof = {}

    q = (
        "select profielen.pro_id, profielen.proident, hydroobject.id, hydroobject.streefpeil from profielen inner join hydroobject "
        "on (profielen.hydro_id=hydroobject.id) WHERE hydroobject.streefpeil IS NOT NULL "
    )
    if filter_profiel_id is not None:
        q += " AND profielen.id = %d" % filter_profiel_id

    q_punten = """select pl.pro_id, pp.iws_volgnr, X(pp.GEOMETRY), Y(pp.GEOMETRY), pp.iws_hoogte, pl.hydro_id
           from profielen as pl inner join profielpunten as pp on (pl.pro_id = pp.pro_pro_id)
           where pl.pro_id = %d and pp.osmomsch = '%s'
           order by pp.iws_volgnr"""
    cur.execute(q)

    for proid, proident, hydro_id, streefpeil in list(cur.fetchall()):
        prof[proid] = {}  # Er kunnen meerdere gemeten profielen per hydrovak zijn.
        prof[proid]["hydroid"] = hydro_id
        prof[proid]["peil"] = streefpeil
        prof[proid]["proident"] = proident
        prof[proid]["orig"] = []

        cur.execute(q_punten % (proid, sql_tekst(profielsoort)))
        for r in cur.fetchall():
            prof[proid]["orig"].append([r[2], r[3], r[4], r[5]])

        if len(prof[proid]["orig"]) > 0:
            # eerste en laatste punt 1000 meter hoger
            prof[proid]["orig"][0][2] = max(prof[proid]["orig"][0][2], streefpeil) + 1000.0
            prof[proid]["orig"][-1][2] = max(prof[proid]["orig"][-1][2], streefpeil) + 1000.0

            # Verrijk profielen met de projectie op een rechte lijn
            # prof verrijkt met de key "proj" met daarin een list van lists van afstand-geprojecteerd,
            # x-geprojecteerd, y-geprojecteerd en diepte
            lijn = shapely.geometry.LineString(
                [
                    (prof[proid]["orig"][0][0], prof[proid]["orig"][0][1]),
                    (prof[proid]["orig"][-1][0], prof[proid]["orig"][-1][1]),
                ]
            )
            prof[proid]["proj"] = []
            for p in prof[proid]["orig"]:
                afstand = lijn.project(shapely.geometry.Point((p[0], p[1])))
                pr = lijn.interpolate(afstand)
                prof[proid]["proj"].append([afstand, pr.x, pr.y, p[2], p[3]])

    return prof


def interpoleerafstand(l, r, p):
    """Interpoleer de afstand tussen twee profielpunten bij een gegeven hoogte.

    Parameters
    ----------
    l : list
        Linker punt als ``[afstand, x, y, z]``.
    r : list
        Rechter punt als ``[afstand, x, y, z]``.
    p : float
        Hoogte tussen ``l[3]`` en ``r[3]`` in.

    Returns
    -------
    tuple of float
        De afstand waarop de hoogte ``p`` wordt bereikt, en ``p`` zelf.
    """
    factor = (p - l[3]) / (r[3] - l[3])
    return l[0] + factor * (r[0] - l[0]), p


def mkmogelijktheoprofiel(talud, waterdiepte, bodembreedte, peil):
    """Maak een polygoon van het theoretisch profiel.

    Parameters
    ----------
    talud : float
        Talud (1:x).
    waterdiepte : float
        Waterdiepte [m].
    bodembreedte : float
        Bodembreedte [m].
    peil : float
        Hoogte van de waterspiegel [m].

    Returns
    -------
    shapely.geometry.Polygon
        Trapezium met de linkerbovenhoek op afstand 0 en de bovenkant op het peil.
    """
    return shapely.geometry.Polygon(
        [
            (0, peil),
            (talud * waterdiepte, peil - waterdiepte),
            (talud * waterdiepte + bodembreedte, peil - waterdiepte),
            (talud * waterdiepte + bodembreedte + talud * waterdiepte, peil),
        ]
    )


def mkrechthoekondertheoprofiel(rhlb, rhrb):
    """Maak een polygoon van een rechthoek onder de bodem van het theoretisch profiel.

    Parameters
    ----------
    rhlb : tuple of float
        Linkerbovenhoek ``(afstand, hoogte)``: het linker eind van de bodem van het profiel.
    rhrb : tuple of float
        Rechterbovenhoek ``(afstand, hoogte)``: het rechter eind van de bodem van het profiel.

    Returns
    -------
    shapely.geometry.Polygon
        Rechthoek die vanaf de bodem 1000 m naar beneden loopt.
    """
    return shapely.geometry.Polygon([rhlb, (rhlb[0], rhlb[1] - 1000.0), (rhrb[0], rhrb[1] - 1000.0), rhrb])


def grootste(xy):
    """Zoek het breedste deel van een gemeten profiel dat uit meerdere delen bestaat.

    Parameters
    ----------
    xy : dict
        Per volgnummer een lijst punten ``(afstand, hoogte)`` van een deel onder het peil.

    Returns
    -------
    int
        Volgnummer van het deel met de grootste breedte; alleen delen met meer dan twee punten
        tellen mee. 0 als geen enkel deel breder is dan 0.
    """
    index = 0
    m = 0
    for i in xy:
        if len(xy[i]) > 2:
            if (xy[i][-1][0] - xy[i][0][0]) > m:
                index = i
                m = xy[i][-1][0] - xy[i][0][0]
    return index


def mkgemprof(axyzlist, peil):
    """Maak een polygoon van het deel van het gemeten profiel dat onder het peil ligt.

    De punten worden van links naar rechts doorlopen. Waar het profiel het peil kruist, wordt het
    snijpunt geïnterpoleerd. Ligt het profiel op meerdere plekken onder het peil, dan wordt het
    breedste deel genomen (``grootste``).

    Parameters
    ----------
    axyzlist : list of list
        Punten van het gemeten profiel als ``[afstand, x, y, z, ...]``. Er wordt van uitgegaan dat
        het eerste punt boven het peil ligt.
    peil : float
        Hoogte van de waterspiegel [m].

    Returns
    -------
    shapely.geometry.Polygon
        Natte doorsnede van het gemeten profiel, met afstand en hoogte als coördinaten.

    Notes
    -----
    Het doorsnijden is zelf uitgeschreven omdat ``split`` pas vanaf shapely 1.6 bestaat.
    """
    xy = {}
    tel = 0
    xy[tel] = []
    links = axyzlist[0]
    positie = "b"
    for c in axyzlist[1:]:
        if positie == "b":
            if c[3] < peil:
                xy[tel].append(interpoleerafstand(links, c, peil))
                xy[tel].append((c[0], c[3]))
                positie = "o"
            elif c[3] == peil:
                xy[tel].append((c[0], c[3]))
                positie = "o"
        else:
            if c[3] > peil:
                xy[tel].append(interpoleerafstand(links, c, peil))
                positie = "b"
                tel += 1
                xy[tel] = []
            elif c[3] == peil:
                xy[tel].append((c[0], c[3]))
                positie = "b"
                tel += 1
                xy[tel] = []
            else:
                xy[tel].append((c[0], c[3]))
        links = c
    if tel > 0:
        tel = grootste(xy)
    return shapely.geometry.Polygon(xy[tel])


def overbreedte_uit_delen(delen, xlinks, xrechts):
    """Bepaal de overbreedte links en rechts uit de lijnstukken op de meetdiepte.

    De lijnstukken zijn wat er van het gemeten profiel op de meetdiepte over is nadat het
    theoretisch profiel eruit is gehaald. Bij twee lijnstukken is de overbreedte links de lengte
    van het eerste en rechts die van het tweede, als het eerste aan de linkerwand begint en het
    tweede aan de rechterwand eindigt. Bij drie lijnstukken (het middelste is dan een
    afrondingsrest) geldt hetzelfde voor het eerste en het laatste stuk. In alle andere gevallen
    zijn beide 0.

    Parameters
    ----------
    delen : list of shapely.geometry.LineString
        De lijnstukken op de meetdiepte, van links naar rechts.
    xlinks : float
        Afstand van de linkerwand van het gemeten profiel op de meetdiepte [m].
    xrechts : float
        Afstand van de rechterwand van het gemeten profiel op de meetdiepte [m].

    Returns
    -------
    linksover : float
        Overbreedte links [m]; 0 als die niet te bepalen is.
    rechtsover : float
        Overbreedte rechts [m]; 0 als die niet te bepalen is.

    Raises
    ------
    IndexError
        Als een lijnstuk geen twee punten heeft.
    """
    # twee stukken: links en rechts van het theoretisch profiel; een derde stuk kan alleen een
    # afrondingsrest zijn en telt niet mee
    if len(delen) in (2, 3) and delen[0].coords[0][0] == xlinks and delen[-1].coords[1][0] == xrechts:
        return delen[0].length, delen[-1].length
    return 0.0, 0.0


def prof_in_prof(profgem, proftheo, aantstap=100, delta=0.001, obdiepte=0.001, debug=0):
    """Zoek de plek waar het theoretisch profiel het best in het gemeten profiel past.

    Het theoretisch profiel wordt in stappen over het gemeten profiel geschoven, van links zonder
    overlap tot rechts zonder overlap. Per stap wordt het oppervlak van de overlap bepaald.

    Is de overlap ergens gelijk aan het oppervlak van het theoretisch profiel, dan past het profiel
    volledig. De beste plek is dan het midden van het traject waarover het volledig past. Past het
    nergens volledig, dan is de beste plek die met de grootste overlap; is die overlap over een
    traject even groot, dan het midden van dat traject.

    Parameters
    ----------
    profgem : shapely.geometry.Polygon
        Gemeten profiel.
    proftheo : shapely.geometry.Polygon
        Theoretisch profiel.
    aantstap : int, optional
        Aantal stappen waarin het theoretisch profiel wordt verschoven.
    delta : float, optional
        Verschil waarbinnen twee oppervlakken als gelijk gelden.
    obdiepte : float, optional
        Diepte onder de bovenkant van het gemeten profiel waarop de overbreedte wordt bepaald [m].
    debug : int, optional
        Wordt niet gebruikt.

    Returns
    -------
    fit : float
        Deel van het oppervlak van het theoretisch profiel dat binnen het gemeten profiel past.
    optimaal : float
        Beste verschuiving van het theoretisch profiel, als afstand in de coördinaten van het
        gemeten profiel.
    fractie : float
        Deel van het gemeten profiel dat niet door het theoretisch profiel wordt bedekt.
    overdiepte : float
        Gemiddelde diepte van het gemeten profiel onder de bodem van het theoretisch profiel [m].
    linksover : float
        Overbreedte links: afstand tussen gemeten en theoretisch profiel op ``obdiepte`` [m].
    rechtsover : float
        Overbreedte rechts, op dezelfde manier bepaald [m].

    Notes
    -----
    Geeft de berekening van de doorsnede een ``TopologicalError``, dan zijn alle zes waarden -99.
    Kan de overbreedte niet worden bepaald, dan blijven ``linksover`` en ``rechtsover`` 0.

    Ook een traject dat op de eerste stap begint, krijgt het midden van dat traject als plek.
    """
    waterbreedte_gemeten = profgem.bounds[2] - profgem.bounds[0]
    waterbreedte_theo = proftheo.bounds[2] - proftheo.bounds[0]
    rhlb = proftheo.exterior.coords[1]  # de linkerbovenhoek resp rechterbovenhoek van een rechthoek onder
    rhrb = proftheo.exterior.coords[2]  # het rechte stuk van het theoretisch profiel (tbv overdiepte)
    oblijn = shapely.geometry.LineString(
        [
            (0, profgem.bounds[3] - obdiepte),
            (waterbreedte_gemeten + 2 * waterbreedte_theo, profgem.bounds[3] - obdiepte),
        ]
    )
    if not oblijn.is_valid:
        logger.error("oblijn not valid. geom is: %s", oblijn.wkt)

    if not profgem.is_valid:
        logger.error("profgem not valid. geom is: %s", profgem.wkt)

    try:
        clijn = profgem.intersection(oblijn)  # oblijn tbv overbreedte, clijn controle lijnstuk tbv overbreedte
    except TopologicalError as e:
        logger.error(e)
        return -99, -99, -99, -99, -99, -99

    gemprof = shapely.affinity.translate(profgem, -profgem.bounds[0], 0.0, 0.0)  # op nul meter laten beginnen
    profzoek = shapely.affinity.translate(proftheo, -waterbreedte_theo, 0.0, 0.0)  # verschuif naar nul overlap
    stap = (waterbreedte_gemeten + waterbreedte_theo + waterbreedte_theo) / aantstap
    zoekopp = profzoek.area  # het oppervlak van het theoretisch profiel
    maxopp = -9.9  # het maximale oppervlak van de intersectie
    traject = ""  # in traject komt per stap een 0 of 1 (1 indien maxopp == zoekopp)
    optimaal = -waterbreedte_theo  # dit is de start van het theoretisch profiel, overlap is nul!
    fit = 0  # de verhouding maxopp / zoekopp (een goodness of fit)
    for _ in range(aantstap):
        profzoek = shapely.affinity.translate(profzoek, stap, 0.0, 0.0)
        inter = gemprof.intersection(profzoek)
        if abs(zoekopp - inter.area) < delta:  # opp intersectie == zoekopp dus past profzoek volledig in gemprof
            optimaal = profzoek.bounds[0]
            maxopp = inter.area
            traject += "1"
        else:
            if inter.area == maxopp:
                traject += "2"
            elif inter.area > maxopp:  # opp intersectie groter dan voorgaand oppervlak
                optimaal = profzoek.bounds[0]
                maxopp = inter.area
                traject = traject.replace("2", "0")  # evt oud traject met kleiner oppervlak weghalen
                traject += "2"
            else:
                traject += "0"
    fit = maxopp / zoekopp  # de best fit
    fractie = (gemprof.area - maxopp) / gemprof.area  # de overblijvende fractie oppervlak van het gemetenprofiel

    if "1" in traject:  # er zijn 1 tekens in traject, ook als het traject op de eerste stap begint
        traject = traject.replace("2", "0")  # evt oud traject met kleiner oppervlak weghalen
        zoek = max(traject.split("0"))  # in zoek komt de eerste langste reeks 1 tekens in traject
        astap = traject.find(zoek) + len(zoek) / 2.0 + 1
        optimaal = astap * stap
        optimaal -= waterbreedte_theo  # corrigeer voor de verschuiving van het theoretisch profiel
    elif "2" in traject:  # er zijn trajecten met een kleiner oppervlak
        zoek = max(traject.split("0"))  # in zoek komt de eerste langste reeks 2 tekens in traject
        astap = traject.find(zoek) + len(zoek) / 2.0 + 1
        optimaal = astap * stap
        optimaal -= waterbreedte_theo  # corrigeer voor de verschuiving van het theoretisch profiel
    optimaal += profgem.bounds[0]  # corrigeer voor de verschuiving van het gemeten profiel
    roth = shapely.affinity.translate(mkrechthoekondertheoprofiel(rhlb, rhrb), optimaal, 0.0, 0.0)
    poloth = profgem.intersection(roth)
    overdiepte = poloth.area / (rhrb[0] - rhlb[0])  # oppervlak gedeeld door breedte geeft diepte

    linksover = 0.0
    rechtsover = 0.0
    restbak = profgem.difference(shapely.affinity.translate(proftheo, optimaal, 0.0, 0.0))
    hlijn = restbak.intersection(oblijn)  # restbak is restant gemeten profiel min theor. profiel
    if obdiepte < (profgem.bounds[3] - profgem.bounds[1]):  # de obdiepte is hoger dan de bodem van het gemetenprofiel
        try:
            xlinks = clijn.coords[0][0]
            xrechts = clijn.coords[1][0]

            # de delen van hlijn; een enkele LineString (geen ``geoms``) heeft geen delen. ``geoms`` werkt
            # in shapely 1.x en 2.x; ``len()`` en een index op een multigeometrie alleen in 1.x
            delen = list(getattr(hlijn, "geoms", ()))
            try:
                linksover, rechtsover = overbreedte_uit_delen(delen, xlinks, xrechts)
            except Exception as e:
                # een deel van hlijn is geen lijnstuk met twee punten
                logger.warning("overbreedte niet bepaald, doorsnede op de meetdiepte is %s: %r", hlijn.wkt, e)
        except Exception:
            # clijn is geen LineString
            pass
    return fit, optimaal, fractie, overdiepte, linksover, rechtsover


def maaktabellen(cur):
    """Maak de tabel ``profielfiguren`` opnieuw aan.

    ``profielfiguren`` is een platte tabel met alles wat nodig is om gemeten en theoretische
    profielen te tekenen: de doorsnede als tekst, het peil en voor theoretische profielen de maten,
    de fit, de overdiepte en de overbreedte. Een bestaande tabel en de bijbehorende indexen worden
    eerst verwijderd; daarna wordt de database opgeschoond met ``vacuum``.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de leggerdatabase.

    Notes
    -----
    De tabel ``hyob_voorkeurpeil`` en de extra kolommen in ``hydroobject`` en ``profielpunten`` uit
    de oorspronkelijke toelichting worden niet meer aangemaakt.
    """
    cur.execute("drop table if exists profielfiguren")
    cur.execute("drop index if exists profielfiguren0")
    cur.execute("drop index if exists profielfiguren1")
    cur.execute(
        "create table profielfiguren(id_hydro integer, profid varchar(16), type_prof char(1), coord text, "
        "peil float, t_talud float, t_waterdiepte float, t_bodembreedte float, t_fit float, t_afst float, "
        "g_rest float, t_overdiepte float, t_overbreedte_l float, t_overbreedte_r float)"
    )
    cur.execute("vacuum")


def doe_profinprof(
    cur0, cur1, aantalstappen=200, precisie=0.0001, codevastebodem="Z1", obdiepte=0.001, debug=0, profiel_id=None
):
    """Pas alle profielvarianten in de gemeten profielen en vul de tabel ``profielfiguren``.

    Per gemeten profiel wordt de natte doorsnede onder het streefpeil bepaald en opgeslagen (type
    ``m``). Voor elke variant van het hydrovak wordt het theoretisch profiel gemaakt, met
    ``prof_in_prof`` op de beste plek gelegd en opgeslagen met fit, overdiepte en overbreedte (type
    ``t``). Aan het eind worden de indexen op ``profielfiguren`` aangemaakt.

    Parameters
    ----------
    cur0 : sqlite3.Cursor
        Cursor op de leggerdatabase, voor het lezen en voor de indexen.
    cur1 : sqlite3.Cursor
        Cursor op de leggerdatabase, voor het schrijven naar ``profielfiguren``.
    aantalstappen : int, optional
        Aantal stappen waarin een theoretisch profiel over het gemeten profiel wordt geschoven.
    precisie : float, optional
        Verschil waarbinnen twee oppervlakken als gelijk gelden.
    codevastebodem : str, optional
        Code van de puntsoort van de vaste bodem.
    obdiepte : float, optional
        Diepte onder het peil waarop de overbreedte wordt bepaald [m].
    debug : int, optional
        Wordt doorgegeven aan ``prof_in_prof`` en daar niet gebruikt.
    profiel_id : int, optional
        Beperk tot één gemeten profiel, zie de opmerking bij ``haal_meetprofielen1``.

    Returns
    -------
    str
        Altijd ``"klaar"``.

    Notes
    -----
    Een gemeten profiel zonder punten van de gevraagde soort of met een lege doorsnede wordt
    overgeslagen, met een regel in het log. Een fout bij één variant wordt gelogd; daarna gaat de
    verwerking verder met de volgende variant van hetzelfde profiel. Een fout bij het gemeten
    profiel zelf wordt gelogd; daarna gaat de verwerking verder met het volgende profiel. Er wordt
    niet gecommit; dat doet de aanroeper.
    """
    gemetenprofielen = haal_meetprofielen1(cur0, codevastebodem, profiel_id)

    # alleen theoretische profielen die liggen in hydro-objecten waar ook gemeten profielen zijn ophalen
    q = """select id, talud, diepte, bodembreedte from varianten where hydro_id='%s'"""
    qm = """insert into profielfiguren (id_hydro, profid, type_prof, coord, peil) values (%d, '%s', 'm', '%s', %f)"""
    qt = """insert into profielfiguren (id_hydro, profid, type_prof, coord, peil, t_talud, t_waterdiepte, t_bodembreedte,
            t_fit, t_afst, g_rest, t_overdiepte, t_overbreedte_l, t_overbreedte_r) values
            (%d, '%s', 't', '%s', %f, %f, %f, %f, %f, %f, %f, %f, %f, %f)"""
    for profielid, profiel in gemetenprofielen.items():
        if "proj" not in profiel:
            logger.warning(
                "Profiel %s (%i) heeft geen punten van soort %s; profiel overgeslagen",
                profiel["proident"],
                profielid,
                codevastebodem,
            )
            continue
        try:
            # mkgemprof aanroepen met list van lists met afstand, x, y, z (geprojecteerd); en het peil;
            # levert een shapely polygoon
            gemprofshapely = mkgemprof(profiel["proj"], profiel["peil"])

            if gemprofshapely.is_empty:
                logger.warning(
                    "Profiel %s (%i) geeft een lege profiel geometry terug. skip profiel",
                    profiel["proident"],
                    profielid,
                )
                continue

            h = qm % (profiel["hydroid"], sql_tekst(profiel["proident"]), gemprofshapely.wkt, profiel["peil"])
            cur1.execute(h)
            cur0.execute(q % profiel["hydroid"])
            for variant_id, talud, diepte, bodembreedte in cur0.fetchall():
                try:
                    # mkmogelijkprofiel aanroepen met talud, waterdiepte, bodembreedte en peil, levert een shapely polygon
                    theoprofshapely = mkmogelijktheoprofiel(talud, diepte, bodembreedte, profiel["peil"])
                    # prof_in_prof aanroepen met gemetenprofiel, theoretisch profiel aantal stappen en aanvaardbaar verschil
                    #  (profielen bestaan uit shapely polygons)
                    fit, afstand, fractie, overdiepte, overlinks, overrechts = prof_in_prof(
                        gemprofshapely, theoprofshapely, aantalstappen, precisie, obdiepte, debug
                    )

                    cur1.execute(
                        qt
                        % (
                            profiel["hydroid"],
                            sql_tekst(variant_id),
                            shapely.affinity.translate(theoprofshapely, afstand, 0.0, 0.0).wkt,
                            profiel["peil"],
                            talud,
                            diepte,
                            bodembreedte,
                            fit,
                            afstand,
                            fractie,
                            overdiepte,
                            overlinks,
                            overrechts,
                        )
                    )
                except Exception as e:
                    logger.error(
                        "Fout in verwerken variant %s bij profiel %s (%i), hydrovak_id %s",
                        variant_id,
                        profiel["proident"],
                        profielid,
                        profiel["hydroid"],
                    )
                    logger.exception(e)
        except Exception as e:
            logger.error(
                "Fout in verwerken profiel %s (%i), hydrovak_id %s", profiel["proident"], profielid, profiel["hydroid"]
            )
            logger.exception(e)

    cur0.execute("CREATE INDEX IF NOT EXISTS profielfiguren0 on profielfiguren(id_hydro)")
    cur0.execute("CREATE INDEX IF NOT EXISTS profielfiguren1 on profielfiguren(profid)")

    return "klaar"
