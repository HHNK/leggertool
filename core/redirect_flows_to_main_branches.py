"""Herverdelen van de debieten over het netwerk van hydrovakken."""

import logging

from legger.core.network import Network

log = logging.getLogger(__name__)


def _waarschuwing(left_overs, left_overs_eerste_poging=(), tip_stroomrichting=True):
    """Stel de waarschuwing samen voor een herverdeling die niet helemaal is gelukt.

    Parameters
    ----------
    left_overs : list of Node
        Knopen die na de (laatste) herverdeling nog niet zijn afgehandeld. De ids van hun
        inkomende en uitgaande lijnen komen in de tekst als "in ieder geval".
    left_overs_eerste_poging : list of Node, optional
        Knopen die bij de eerste poging over bleven. Alleen gebruikt als ``left_overs`` leeg is;
        hun lijnen komen in de tekst als "mogelijk".
    tip_stroomrichting : bool, optional
        Noem de optie 'stroomrichting aanpasbaar' als mogelijke oplossing. Zinloos als die
        optie al aan stond.

    Returns
    -------
    str
        De tekst voor de gebruiker.
    """
    msg = (
        "Herverdeling is niet geheel gelukt, omdat voor een deel geen oplossing is gevonden. "
        "Deze hydrovakken hebben een debiet=null. Oorzaken kunnen zijn dat er (geïsoleerde)"
        "circulaire delen aanwezig zijn, de eindpunten zijn verbonden met hydrovakken zonder debiet "
        "of verkeerde richting, of te veel ontbrekende 3di debieten in een deel. "
    )
    if tip_stroomrichting:
        msg += "Eventueel kan het draaien van deze taak met 'stroomrichting aanpasbaar' een oplossing geven. "
    if len(left_overs):
        objs = []
        for n in left_overs:
            objs = objs + [*n.incoming()] + [*n.outgoing()]
        objs = set([str(l.id) for l in objs])

        msg += "Delen zonder oplossing omvatten in ieder geval de volgende hydroobjecten: {}".format(", ".join(objs))
    elif len(left_overs_eerste_poging):
        objs = []
        for n in left_overs_eerste_poging:
            objs = objs + [*n.incoming()] + [*n.outgoing()]
        objs = set([str(l.id) for l in objs])

        msg += "Delen zonder oplossing omvatten mogelijk de volgende hydroobjecten: {}".format(", ".join(objs))
    return msg


def redirect_flows(path_legger_db, change_flow_direction=True):
    """Herverdeel de debieten over het netwerk en sla de uitkomst op in de database.

    Het netwerk wordt opgebouwd (``Network.build_graph_tables``), de debieten worden herverdeeld
    (``Network.re_distribute_flow``) en de uitkomst wordt opgeslagen (``Network.save_network_values``).

    Parameters
    ----------
    path_legger_db : str
        Pad naar de leggerdatabase.
    change_flow_direction : bool, optional
        Bij True wordt eerst de stroomrichting van alle hydrovakken geforceerd
        (``Network.force_direction``) en daarna herverdeeld. Bij False wordt eerst herverdeeld met de
        bestaande stroomrichtingen. Lukt dat niet, dan wordt alleen voor hydrovakken zonder debiet
        de richting geforceerd en wordt het nog een keer geprobeerd.

    Returns
    -------
    str or None
        Een waarschuwing voor de gebruiker als de herverdeling niet is gelukt, met de ids van de
        hydrovakken rond de delen zonder oplossing. Bij ``change_flow_direction=True`` alleen als
        er knopen over zijn gebleven (geen waarschuwing als er geen beginknopen waren); bij
        ``change_flow_direction=False`` als ook de tweede poging niet is gelukt. Anders None. De
        uitkomst wordt ook bij een waarschuwing opgeslagen.
    """
    waarschuwing = None
    network = Network(path_legger_db)
    network.build_graph_tables()
    if change_flow_direction:
        network.force_direction()
        success, left_overs = network.re_distribute_flow()
        if not success and len(left_overs):
            waarschuwing = _waarschuwing(left_overs, tip_stroomrichting=False)
            log.warning(waarschuwing)
    else:
        success, left_overs1 = network.re_distribute_flow(attempt=1)
        if not success:
            log.info("distribute_flow attempt 1 failed, try again with flow direction of undefined direction forced")
            network.force_direction(only_without_flow=True)
            success, left_overs = network.re_distribute_flow(attempt=2)
            if not success:
                waarschuwing = _waarschuwing(left_overs, left_overs1)
                log.warning(waarschuwing)

    network.save_network_values()
    log.info("Save redirecting flow result (update) to database ")

    return waarschuwing
