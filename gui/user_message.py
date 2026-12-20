"""Meldingen aan de gebruiker in de meldingenbalk van QGIS."""

try:
    from qgis.utils import iface
except Exception:
    iface = None


def messagebar_message(title, msg, level=None, duration=0, prevent_duplicates=True):
    """Toon een melding in de meldingenbalk, net boven de kaart.

    Zonder ``iface`` (buiten QGIS) gebeurt er niets.

    Parameters
    ----------
    title : str
        Titel van de melding; staat vet aan het begin.
    msg : str
        De melding.
    level : int, optional
        Niveau: 0 is info, 1 waarschuwing, 2 kritiek, 3 gelukt. Zonder opgave 0.
    duration : int, optional
        Hoe lang de melding blijft staan, in seconden; bij 0 blijft ze staan tot de gebruiker
        haar sluit.
    prevent_duplicates : bool, optional
        Bij ``True`` wordt de melding niet getoond als de melding die nu in de balk staat
        dezelfde titel heeft.
    """
    if not level:
        # QgsMessageBar.INFO bestaat niet meer in QGIS 3; 0 is het niveau 'info'
        level = 0

    if iface is not None:
        if (
            prevent_duplicates
            and iface.messageBar().currentItem() is not None
            and hasattr(iface.messageBar().currentItem(), "title")
            and iface.messageBar().currentItem().title() == title
        ):
            return

        iface.messageBar().pushMessage(title, msg, level, duration)
