"""Doorvoeren van de profielkeuze van een hydrovak in de tabel ``geselecteerd``."""

from legger.sql_models.legger import GeselecteerdeProfielen


def set_selected_variant(session, hydro_id, variant_id, selected_on=None):
    """Zet, wijzig of verwijder de gekozen variant van een hydrovak.

    De rij in ``geselecteerd`` wordt aangemaakt als die nog niet bestaat,
    gewijzigd als die er al is, en verwijderd als ``variant_id`` None is. De
    sessie wordt niet gecommit; dat doet de aanroeper.

    Parameters
    ----------
    session : sqlalchemy.orm.Session
        Sessie op de leggerdatabase.
    hydro_id : int
        Id van het hydrovak.
    variant_id : str or None
        Id van de te kiezen variant, of None om de keuze te wissen.
    selected_on : datetime.datetime, optional
        Tijdstip van de keuze.

    Returns
    -------
    dict
        De vorige keuze, met de sleutels ``variant_id`` en ``selected_on``
        (beide None als er geen keuze was).
    """
    selected = (
        session.query(GeselecteerdeProfielen)
        .filter(GeselecteerdeProfielen.hydro_id == hydro_id)
        .first()
    )

    old = {
        "variant_id": selected.variant_id if selected else None,
        "selected_on": selected.selected_on if selected else None,
    }

    if variant_id is None:
        if selected:
            session.delete(selected)
    elif selected:
        selected.variant_id = variant_id
        selected.selected_on = selected_on
    else:
        session.add(
            GeselecteerdeProfielen(
                hydro_id=hydro_id,
                variant_id=variant_id,
                selected_on=selected_on,
            )
        )

    return old
