"""Berekening van de totale opstuwing (``tot_verhang``) per hydrovak over het netwerk."""

import logging
import os
import sys

try:
    from legger.db.legger_database import load_spatialite
except ImportError:
    sys.path.append(os.path.join(os.path.dirname(__file__), os.path.pardir, os.path.pardir))

from legger.core.link_duikers_to_hydrovakken import link_duikers_to_hydrovakken
from legger.core.network import Network
from legger.db.legger_database import load_spatialite

log = logging.getLogger(__name__)


def calc_and_set_tot_verhang(network, line, tot_verhang, target_level, category=None):
    """Bereken de totale opstuwing van een hydrovak en ga verder met de bovenstroomse hydrovakken.

    De opstuwing wordt opgeteld vanaf het benedenstroomse eind. Per hydrovak komt erbij:
    ``lengte [m] * verhang [cm/km] / 100000`` (in m), plus 0,01 m per duiker in het hydrovak.
    Pseudovakken (``soort_vak`` 4), kunstwerkvakken (``soort_vak`` 3) en hydrovakken zonder verhang
    tellen niet mee met hun lengte, wel met hun duikers. Heeft het hydrovak een ander streefpeil
    dan het benedenstroomse hydrovak, dan begint de optelling opnieuw bij 0.

    Parameters
    ----------
    network : Network
        Netwerk van hydrovakken; wordt alleen doorgegeven.
    line : Line
        Hydrovak in het netwerk waarvoor de opstuwing wordt bepaald. De uitkomst komt in
        ``line.tot_verhang``.
    tot_verhang : float or None
        Totale opstuwing [m] tot aan dit hydrovak.
    target_level : float or None
        Streefpeil van het benedenstroomse hydrovak.
    category : int, optional
        Wordt niet gebruikt.

    Notes
    -----
    Heeft het hydrovak al een totale opstuwing die kleiner dan of gelijk aan de nieuwe waarde is,
    dan blijft die staan en stopt de berekening voor deze tak. Bij meerdere routes blijft zo de
    kleinste waarde over.

    De bovenstroomse hydrovakken worden bepaald met de debieten uit de database (``DEBIET_DB``).
    De functie roept zichzelf aan voor elk bovenstrooms hydrovak.
    """
    line_target_level = line.target_level
    if target_level != line_target_level:
        tot_verhang = 0

    if tot_verhang is None:
        tot_verhang = None
    elif line.soort_vak == 4:  # pseudovak - geen verhang
        tot_verhang = tot_verhang
    elif line.soort_vak == 3:  # kunstwerkvak
        tot_verhang = tot_verhang
    elif line.verhang is None:
        tot_verhang = tot_verhang
    else:
        verhang = line.length * line.verhang / 100000
        tot_verhang = tot_verhang + verhang

    if line.duiker_count:
        # add 1 cm opstuwing voor elke duiker
        tot_verhang = tot_verhang + line.duiker_count * 0.01

    if line.tot_verhang is not None:
        # todo: add check for primary, only look at primary lines
        if line.tot_verhang <= tot_verhang:
            # we already have a lower value for all upstream nodes, so break this iteration
            return
    line.tot_verhang = tot_verhang

    upstream_node = line.inflow_node(modus=line.DEBIET_DB)
    for line_upstream in upstream_node.inflow(modus=line.DEBIET_DB):
        calc_and_set_tot_verhang(network, line_upstream, tot_verhang, line_target_level)


def calc_gradient_for_network(network: Network):
    """Bereken de totale opstuwing voor alle hydrovakken in een netwerk.

    Vanaf elk startpunt van het netwerk (``network.graph.get_startnodes``) wordt de opstuwing
    stroomopwaarts opgeteld, te beginnen bij 0. De uitkomst komt in ``tot_verhang`` van de
    hydrovakken in het netwerk.

    Parameters
    ----------
    network : Network
        Netwerk van hydrovakken.
    """
    # todo: first primary lines, then secondary and tertaire lines??
    for start_node in network.graph.get_startnodes():
        for start_line in start_node.inflow(modus=start_node.DEBIET_DB):
            calc_and_set_tot_verhang(network, start_line, 0, start_line.target_level)


def calc_gradient(path_legger_db):
    """Bereken de totale opstuwing per hydrovak en sla die op in de tabel ``geselecteerd``.

    Eerst worden de duikers aan de hydrovakken gekoppeld (``link_duikers_to_hydrovakken``). Daarna
    wordt het netwerk opgebouwd, de opstuwing berekend en ``geselecteerd.tot_verhang`` bijgewerkt
    voor de hydrovakken met een uitkomst.

    Parameters
    ----------
    path_legger_db : str
        Pad naar de leggerdatabase.

    Notes
    -----
    Vooraf krijgt ``tot_verhang`` in alle rijen de tekst ``'NULL'``, niet de lege waarde NULL.
    """
    # step 1: get network
    link_duikers_to_hydrovakken(path_legger_db)

    con_legger = load_spatialite(path_legger_db)

    network = Network(path_legger_db)

    calc_gradient_for_network(network)
    con_legger.execute("UPDATE geselecteerd SET tot_verhang='NULL'")

    con_legger.executemany(
        """
        UPDATE geselecteerd SET
            tot_verhang=?
        WHERE 
            hydro_id=?      
    """,
        [(line.tot_verhang, line.id) for line in network.graph.lines if line.tot_verhang is not None],
    )

    log.info("Save gradient (update) to database ")
    con_legger.commit()


if __name__ == "__main__":
    calc_gradient(r"/Users/bastiaanroos/Documents/testdata/leggertool/Westerkogge.sqlite")
