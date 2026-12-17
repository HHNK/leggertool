#   profile_matcha.py
#   onderdeel van leggertool
#   plaatst theoretische profielen zo goed mogelijk binnen gemeten profielen

#   variant a) database structuur 20180129

"""Theoretische profielen zo goed mogelijk binnen de gemeten profielen plaatsen.

Per gemeten profiel en per profielvariant van het hydrovak wordt bepaald hoe goed de variant in
het gemeten profiel past. De uitkomsten komen in de tabel ``profielfiguren``.
"""

import logging
import os

import matplotlib

matplotlib.use("AGG")

import sqlite3

import matplotlib.pyplot as plt
import shapely
import shapely.geometry

# from descartes import PolygonPatch
from matplotlib.pyplot import savefig
from shapely.errors import TopologicalError

try:
    from legger.db.legger_database import load_spatialite
except ImportError:
    from db.legger_database import load_spatialite

logger = logging.getLogger(__name__)


def mk_pro_x_hy_kompas(cur, straal=0.5, aantalstappen=90, srid=28992):
    """Maak per gemeten profiel het snijpunt met het hydrovak en de kompasrichting ter plekke.

    De uitkomst komt in de tabel ``pro_x_hy_kompas``, die opnieuw wordt aangemaakt. Op de loodlijn
    op het hydrovak ter plekke van het snijpunt kunnen later het gemeten profiel en de theoretische
    profielen worden geprojecteerd.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de database met gemeten profielen (tabel ``pro``) en hydrovakken.
    straal : float, optional
        Straal [m] van het cirkeltje rond het snijpunt van gemeten profiel en hydrovak.
    aantalstappen : int, optional
        Aantal lijnstukken waaruit het cirkeltje wordt opgebouwd.
    srid : int, optional
        Nummer van het coördinatenstelsel; 28992 is de Rijksdriehoeksmeting.

    Notes
    -----
    Het snijpunt wordt bepaald met de spatialite-functie ``Intersection(profiellijn, hydroobject)``.
    De kompasrichting wordt bepaald met ``Azimuth(punt1, punt2)``, waarbij ``punt1`` en ``punt2``
    de snijpunten zijn van de profiellijn met het cirkeltje ``Buffer(snijpunt, straal, aantalstappen)``.

    Wordt nergens in de plugin aangeroepen.
    """
    cur.execute("drop table if exists pro_x_hy_kompas")
    cur.execute(
        "create table pro_x_hy_kompas (pro_id bigint primary key, ovk_ovk_id bigint, kompas float,"
        "CONSTRAINT fk_pro  FOREIGN KEY (pro_id) REFERENCES pro(pro_id), "
        "CONSTRAINT fk_hy  FOREIGN KEY (ovk_ovk_id) REFERENCES hydroobject(id)) "
    )
    cur.execute('select DiscardGeometryColumn("pro_x_hy_kompas","geometry")')
    cur.execute('select AddGeometryColumn("pro_x_hy_kompas", "geometry", %d, "POINT")' % srid)
    cur.execute(
        "insert into pro_x_hy_kompas (pro_id, ovk_ovk_id, geometry, kompas)"
        " select pro_id, ovk_ovk_id, Intersection(pro.GEOMETRY, hydroobject.GEOMETRY),"
        "Azimuth("
        "PointN(Intersection(pro.GEOMETRY,Buffer(Intersection(pro.GEOMETRY, hydroobject.GEOMETRY),%f,%d)),1), "
        "PointN(Intersection(pro.GEOMETRY,Buffer(Intersection(pro.GEOMETRY, hydroobject.GEOMETRY),%f,%d)),2)) "
        "from pro inner join hydroobject on "
        "(pro.ovk_ovk_id=hydroobject.id)" % (straal, aantalstappen, straal, aantalstappen)
    )
    return


def peilperprofiel(cur, peilcriterium="min", debug=0):
    """Haal per gemeten profiel het heersende peil op.

    Het peil is de laagste of hoogste waterhoogte uit de tabel ``streefpeil`` van het peilgebied
    waarin het hydrovak volgens de administratieve koppeling ligt. Daarnaast wordt per hydrovak het
    peil toegevoegd aan de tabel ``hyob_voorkeurpeil``.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de database met gemeten profielen, hydrovakken en peilen.
    peilcriterium : str, optional
        ``"min"`` of ``"max"``: kies de laagste of de hoogste waterhoogte. Een andere waarde wordt
        gelezen als ``"min"``.
    debug : int, optional
        Wordt niet gebruikt.

    Returns
    -------
    dict
        Per id van een gemeten profiel een tuple van het id van het hydrovak en het peil.

    Notes
    -----
    Er wordt alleen op de administratieve koppeling gezocht, niet ruimtelijk. In het testgebied
    Geestmerambacht gaf dat 43 profielen zonder waterhoogte; steekproeven wezen erop dat dat vooral
    profielen zijn die met een buffer rond het gebied zijn geselecteerd.

    Volgens de oorspronkelijke toelichting niet meer nodig; wordt nergens in de plugin aangeroepen.
    """
    if peilcriterium != "min" and peilcriterium != "max":
        peilcriterium = "min"
        # logger.debug("PEILCRITERIUM AANGEPAST NAAR %s", peilcriterium)

    q = (
        """select pro.pro_id, pro.ovk_ovk_id, %s(streefpeil.waterhoogte) from 
            pro left outer join hydroobject on (pro.ovk_ovk_id = hydroobject.id) 
            left outer join peilgebiedpraktijk on (hydroobject.ws_in_peilgebied = peilgebiedpraktijk.code) 
            left outer join streefpeil on (peilgebiedpraktijk.id=streefpeil.peilgebiedpraktijkid)
        group by pro.pro_id, pro.ovk_ovk_id
        """
        % peilcriterium
    )
    prof = {}
    for r in cur.execute(q):
        prof[r[0]] = (r[1], r[2])
    q = (
        """insert into hyob_voorkeurpeil select hydroobject.id, %s(streefpeil.waterhoogte) from 
            hydroobject left outer join peilgebiedpraktijk on (hydroobject.ws_in_peilgebied = peilgebiedpraktijk.code) 
            left outer join streefpeil on (peilgebiedpraktijk.id=streefpeil.peilgebiedpraktijkid)
        group by hydroobject.id"""
        % peilcriterium
    )
    cur.execute(q)
    # logger.debug("aantal gemeten profielen in een hydro_object met een peil: %d ", len(prof))

    return prof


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
    Met ``filter_profiel_id`` krijgt de query een tweede ``WHERE`` (er staat er al een voor het
    streefpeil), wat geen geldige SQL is.
    """
    prof = {}

    q = (
        "select profielen.pro_id, profielen.proident, hydroobject.id, hydroobject.streefpeil from profielen inner join hydroobject "
        "on (profielen.hydro_id=hydroobject.id) WHERE hydroobject.streefpeil IS NOT NULL "
    )
    if filter_profiel_id is not None:
        q += " WHERE profielen.id = %d" % filter_profiel_id

    q_punten = """select pl.pro_id, pp.iws_volgnr, X(pp.GEOMETRY), Y(pp.GEOMETRY), pp.iws_hoogte, pl.hydro_id
           from profielen as pl inner join profielpunten as pp on (pl.pro_id = pp.pro_pro_id)
           where pl.pro_id = %d and pp.osmomsch = "%s" 
           order by pp.iws_volgnr"""
    cur.execute(q)

    for proid, proident, hydro_id, streefpeil in list(cur.fetchall()):
        prof[proid] = {}  # Er kunnen meerdere gemeten profielen per hydrovak zijn.
        prof[proid]["hydroid"] = hydro_id
        prof[proid]["peil"] = streefpeil
        prof[proid]["proident"] = proident
        prof[proid]["orig"] = []

        cur.execute(q_punten % (proid, profielsoort))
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


def verrijkgemprof(cur, prof):
    """Schrijf de geprojecteerde afstanden van de profielpunten naar de tabel ``profielpunten``.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de leggerdatabase.
    prof : dict
        Gemeten profielen met de sleutel ``proj``, zoals ``haal_meetprofielen1`` ze teruggeeft.

    Notes
    -----
    Het vijfde element van een punt wordt gebruikt als ``OGC_FID`` van het profielpunt, maar
    ``haal_meetprofielen1`` zet daar het id van het hydrovak. Wordt nergens in de plugin aangeroepen.
    """
    q = "update profielpunten set afstand = %f where OGC_FID= %d"
    for proid in prof:
        for p in prof[proid]["proj"]:
            if p[4] != 0:
                cur.execute(q % (p[0], p[4]))
    return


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

    Of er een traject is, wordt getest met ``traject.find(...) > 0``; een traject dat op de eerste
    stap begint wordt daarmee niet gezien.
    """
    waterbreedte_gemeten = profgem.bounds[2] - profgem.bounds[0]
    waterbreedte_theo = proftheo.bounds[2] - proftheo.bounds[0]
    waterdiepte_theo = proftheo.bounds[3] - proftheo.bounds[1]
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
    # logger.debug("wb_gem: %.2f, wb_theo: %.2f; stap: %.2f, zoekopp: %.3f",
    #          waterbreedte_gemeten, waterbreedte_theo, stap, zoekopp)
    for i in range(aantstap):
        profzoek = shapely.affinity.translate(profzoek, stap, 0.0, 0.0)
        inter = gemprof.intersection(profzoek)
        if abs(zoekopp - inter.area) < delta:  # opp intersectie == zoekopp dus past profzoek volledig in gemprof
            optimaal = profzoek.bounds[0]
            maxopp = inter.area
            traject += "1"
            # logger.debug('Volledig: optimaal: %f; maxopp: %f', optimaal, maxopp)
        else:
            if inter.area == maxopp:
                traject += "2"
            elif inter.area > maxopp:  # opp intersectie groter dan voorgaand oppervlak
                optimaal = profzoek.bounds[0]
                maxopp = inter.area
                traject = traject.replace("2", "0")  # evt oud traject met kleiner oppervlak weghalen
                traject += "2"
                # logger.debug('Niet vol: optimaal: %f; maxopp: %f', optimaal, maxopp)
            else:
                traject += "0"
    fit = maxopp / zoekopp  # de best fit
    fractie = (gemprof.area - maxopp) / gemprof.area  # de overblijvende fractie oppervlak van het gemetenprofiel
    # logger.debug('Na loop: Fit: %.3f; optimaal: %f', fit, optimaal)
    # logger.debug(traject)

    if traject.find("1") > 0:  # er zijn 1 tekens in traject
        traject = traject.replace("2", "0")  # evt oud traject met kleiner oppervlak weghalen
        zoek = max(traject.split("0"))  # in zoek komt de eerste langste reeks 1 tekens in traject
        astap = traject.find(zoek) + len(zoek) / 2.0 + 1
        optimaal = astap * stap
        optimaal -= waterbreedte_theo  # corrigeer voor de verschuiving van het theoretisch profiel
    elif traject.find("2") > 0:  # er zijn trajecten met een kleiner oppervlak
        zoek = max(traject.split("0"))  # in zoek komt de eerste langste reeks 1 tekens in traject
        astap = traject.find(zoek) + len(zoek) / 2.0 + 1
        optimaal = astap * stap
        optimaal -= waterbreedte_theo  # corrigeer voor de verschuiving van het theoretisch profiel
    optimaal += profgem.bounds[0]  # corrigeer voor de verschuiving van het gemeten profiel
    # logger.debug("optimaal: %f", optimaal)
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

            try:
                if len(hlijn) == 2:  # is hlijn een MultiLineString van twee LineStrings
                    if (hlijn[0].coords[0][0] == xlinks) and (hlijn[1].coords[1][0] == xrechts):
                        linksover = hlijn[0].length
                        rechtsover = hlijn[1].length
                elif len(hlijn) == 3:  # is hlijn een MultiLineString van drie LineStrings
                    # logger.debug("hlijn 3 stuks, xl, xr, hl", xlinks, xrechts, hlijn)
                    if (hlijn[0].coords[1][0] == xlinks) and (hlijn[2].coords[1][0] == xrechts):
                        linksover = hlijn[1].length
                        rechtsover = hlijn[2].length
            except:
                # logger.info("hlijn is geen MultiLineString")
                pass
        except:
            # logger.info("clijn is geen LineString")
            pass
    return fit, optimaal, fractie, overdiepte, linksover, rechtsover


def altertable(cur, tabelnaam, veldnaam, veldtype):
    """Voeg een kolom toe aan een tabel als die nog niet bestaat.

    Parameters
    ----------
    cur : sqlite3.Cursor
        Cursor op de database.
    tabelnaam : str
        Naam van de tabel.
    veldnaam : str
        Naam van de kolom.
    veldtype : str
        Type van de kolom, bijvoorbeeld ``float``, ``integer`` of ``double``.

    Notes
    -----
    Wordt nergens in de plugin aangeroepen.
    """
    gevonden = 0
    for r in cur.execute('pragma table_info("%s")' % tabelnaam):
        if r[1] == veldnaam:
            gevonden = 1
    if not gevonden:
        cur.execute('alter table "%s" add column "%s" "%s"' % (tabelnaam, veldnaam, veldtype))
    return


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
    de oorspronkelijke toelichting worden niet meer aangemaakt; die regels staan uit.
    """
    # altertable(cur, "hydroobject", "voorkeurpeil", "float")
    # altertable(cur, "profielpunten", "afstand", "float")

    # cur.execute('drop table if exists hyob_voorkeurpeil')
    # cur.execute('create table hyob_voorkeurpeil (id integer primary key, voorkeurpeil float)')
    cur.execute("drop table if exists profielfiguren")
    cur.execute("drop index if exists profielfiguren0")
    cur.execute("drop index if exists profielfiguren1")
    cur.execute(
        "create table profielfiguren(id_hydro integer, profid varchar(16), type_prof char(1), coord text, "
        "peil float, t_talud float, t_waterdiepte float, t_bodembreedte float, t_fit float, t_afst float, "
        "g_rest float, t_overdiepte float, t_overbreedte_l float, t_overbreedte_r float)"
    )
    cur.execute("vacuum")
    return


def controlefig(
    gemprof,
    theoprof,
    afstand,
    fit,
    fractie,
    overdiepte,
    overlinks,
    overrechts,
    hydroid,
    profid,
    talud,
    diepte,
    breedte,
    peil,
):
    """Sla een controlefiguur op van een theoretisch profiel in een gemeten profiel.

    De figuur komt in de map ``cf`` (relatief aan de werkmap), met de ids en maten in de bestandsnaam.

    Parameters
    ----------
    gemprof : shapely.geometry.Polygon
        Gemeten profiel.
    theoprof : shapely.geometry.Polygon
        Theoretisch profiel, nog niet verschoven.
    afstand : float
        Verschuiving van het theoretisch profiel.
    fit : float
        Deel van het theoretisch profiel dat binnen het gemeten profiel past.
    fractie : float
        Deel van het gemeten profiel dat niet wordt bedekt.
    overdiepte : float
        Overdiepte [m].
    overlinks : float
        Overbreedte links [m].
    overrechts : float
        Overbreedte rechts [m].
    hydroid : int
        Id van het hydrovak.
    profid : int
        Id van het gemeten profiel.
    talud : float
        Talud (1:x) van het theoretisch profiel.
    diepte : float
        Waterdiepte van het theoretisch profiel [m].
    breedte : float
        Bodembreedte van het theoretisch profiel [m].
    peil : float
        Hoogte van de waterspiegel [m].

    Notes
    -----
    Gebruikt ``PolygonPatch``, waarvan de import bovenaan de module uitstaat; een aanroep geeft dus
    een ``NameError``. Wordt nergens in de plugin aangeroepen.
    """
    fnm = "cf/%d_%d_%d_%.2f_%.2f" % (profid, hydroid, talud, diepte, breedte)
    fnm = fnm.replace(".", ",")
    txt1 = "Hydroid: %d, profid: %d, peil: %.2f; Talud: %d; Waterdiepte: %.2f; Bodembreedte: %2f." % (
        hydroid,
        profid,
        peil,
        talud,
        diepte,
        breedte,
    )
    txt2 = "Fit: %.2f; Fractie %.2f, Overdiepte %.3f; Overbreedte links: %.1f; Overbreedte rechts: %.1f." % (
        fit,
        fractie,
        overdiepte,
        overlinks,
        overrechts,
    )
    blue = "#6699cc"
    orange = "#cc9933"
    fig, ax = plt.subplots()
    fig.text(0.95, 0.15, txt1, fontsize=7, color="black", ha="right", va="bottom", alpha=0.9)
    fig.text(0.95, 0.10, txt2, fontsize=7, color="black", ha="right", va="bottom", alpha=0.9)
    p2 = PolygonPatch(gemprof, fc=blue, ec=blue, alpha=0.5)
    ax.add_patch(p2)
    p1 = PolygonPatch(shapely.affinity.translate(theoprof, afstand, 0.0, 0.0), fc=orange, ec=orange, alpha=0.5)
    ax.add_patch(p1)
    ax.axis("scaled")
    savefig(fnm, dpi=200)
    plt.close()
    return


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
    Een gemeten profiel met een lege doorsnede wordt overgeslagen. Een fout bij het verwerken van
    een profiel wordt gelogd; daarna gaat de verwerking verder met het volgende profiel. Er wordt
    niet gecommit; dat doet de aanroeper.
    """
    gemetenprofielen = haal_meetprofielen1(cur0, codevastebodem, profiel_id)

    # alleen theoretische profielen die liggen in hydro-objecten waar ook gemeten profielen zijn ophalen
    q = """select id, id, talud, diepte, bodembreedte from varianten where hydro_id='%s'"""
    qm = """insert into profielfiguren (id_hydro, profid, type_prof, coord, peil) values (%d, "%s", "m", "%s", %f)"""
    qt = """insert into profielfiguren (id_hydro, profid, type_prof, coord, peil, t_talud, t_waterdiepte, t_bodembreedte, 
            t_fit, t_afst, g_rest, t_overdiepte, t_overbreedte_l, t_overbreedte_r) values 
            (%d, "%s", "t", "%s", %f, %f, %f, %f, %f, %f, %f, %f, %f, %f)"""
    for profielid, profiel in gemetenprofielen.items():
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

            h = qm % (profiel["hydroid"], profiel["proident"], gemprofshapely.wkt, profiel["peil"])
            # logger.debug(h)
            cur1.execute(h)
            cur0.execute(q % profiel["hydroid"])
            for theo_data in cur0.fetchall():
                # mkmogelijkprofiel aanroepen met talud, waterdiepte, bodembreedte en peil, levert een shapely polygon
                theoprofshapely = mkmogelijktheoprofiel(theo_data[2], theo_data[3], theo_data[4], profiel["peil"])
                # prof_in_prof aanroepen met gemetenprofiel, theoretisch profiel aantal stappen en aanvaardbaar verschil
                #  (profielen bestaan uit shapely polygons)
                fit, afstand, fractie, overdiepte, overlinks, overrechts = prof_in_prof(
                    gemprofshapely, theoprofshapely, aantalstappen, precisie, obdiepte, debug
                )

                cur1.execute(
                    qt
                    % (
                        profiel["hydroid"],
                        theo_data[1],
                        shapely.affinity.translate(theoprofshapely, afstand, 0.0, 0.0).wkt,
                        profiel["peil"],
                        theo_data[2],
                        theo_data[3],
                        theo_data[4],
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
                "Fout in verwerken profiel %s (%i), hydrovak_id %s", profiel["proident"], profielid, profiel["hydroid"]
            )
            logger.exception(e)

    cur0.execute("CREATE INDEX IF NOT EXISTS profielfiguren0 on profielfiguren(id_hydro)")
    cur0.execute("CREATE INDEX IF NOT EXISTS profielfiguren1 on profielfiguren(profid)")
    # cur0.execute('vacuum')
    resultaat = "klaar"

    return resultaat


if __name__ == "__main__":
    import sys

    os.environ["PROJ_LIB"] = "/Applications/QGIS-LTR.app/Contents/Resources/proj"
    os.environ["GDAL_DATA"] = "/Applications/QGIS-LTR.app/Contents/Resources/gdal"
    sys.path.append("/Users/bastiaanroos/Library/Application Support/QGIS/QGIS3/profiles/default/python/plugins")

    conn = load_spatialite("//Users/bastiaanroos/Documents/testdata/leggertool/legger_hub_update_bastiaan2.sqlite")
    cur0 = conn.cursor()
    cur1 = conn.cursor()
    #
    resultaat = doe_profinprof(cur0, cur1, debug=True)
    print(resultaat)
    a = 1
