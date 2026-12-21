"""Tests voor de breedte van het leggerscherm: de knoppenbalk breekt af en losse onderdelen maken het smaller.

Aanleiding: met de onderdelen los en het leggerscherm achter de grafieken gedockt, tekende het
leggerscherm over het paneel "Varianten" heen, omdat het niet smaller kon dan alle knoppen op één
rij plus de vaste breedte van de boom (reactie van Wouter op PR #37).
"""

from qgis.PyQt.QtCore import QRect
from qgis.PyQt.QtWidgets import QLineEdit, QPushButton, QWidget

from legger.gui.views.flow_layout import FlowLayout
from legger.gui.views.legger_network_controls import (
    MIN_WIDTH_APART,
    SPLITTER_MIN_WIDTH_TOGETHER,
    TREE_MIN_WIDTH_TOGETHER,
)


def _knoppen(aantal, breedte=100):
    """Maak een widget met een ``FlowLayout`` en een aantal knoppen van vaste breedte.

    Parameters
    ----------
    aantal : int
        Aantal knoppen.
    breedte : int, optional
        Breedte van elke knop in pixels.

    Returns
    -------
    tuple of (QWidget, FlowLayout, list of QPushButton)
        Het widget, de indeling en de knoppen.
    """
    widget = QWidget()
    layout = FlowLayout(widget, spacing=10)
    layout.setContentsMargins(0, 0, 0, 0)
    knoppen = []
    for i in range(aantal):
        knop = QPushButton(f"knop {i}")
        knop.setFixedSize(breedte, 20)
        layout.addWidget(knop)
        knoppen.append(knop)
    return widget, layout, knoppen


def test_flowlayout_breekt_af_naar_volgende_rij(qgis_app):
    """Bij te weinig breedte gaan de knoppen naar een volgende rij en blijven ze binnen de breedte."""
    widget, layout, knoppen = _knoppen(5)

    assert layout.sizeHint().width() == 5 * 100 + 4 * 10
    assert layout.minimumSize().width() == 100
    assert layout.heightForWidth(540) == 20
    assert layout.heightForWidth(250) == 3 * 20 + 2 * 10

    layout.setGeometry(QRect(0, 0, 250, layout.heightForWidth(250)))
    posities = [(k.geometry().x(), k.geometry().y()) for k in knoppen]
    assert posities == [(0, 0), (110, 0), (0, 30), (110, 30), (0, 60)]
    assert all(k.geometry().right() < 250 for k in knoppen)


def test_flowlayout_slaat_verborgen_widgets_over(qgis_app):
    """Een verborgen widget neemt geen plek in de rij in."""
    widget, layout, knoppen = _knoppen(3)
    knoppen[1].hide()

    layout.setGeometry(QRect(0, 0, 400, 20))

    assert knoppen[2].geometry().x() == 110


def test_flowlayout_smaller_dan_een_vaste_knop(qgis_app):
    """Een knop die niet kan krimpen houdt zijn breedte als de balk smaller is; geen deling door nul."""
    widget, layout, knoppen = _knoppen(2)

    layout.setGeometry(QRect(0, 0, 50, 50))

    assert [k.geometry().width() for k in knoppen] == [100, 100]
    assert [k.geometry().y() for k in knoppen] == [0, 30]


def _minimale_breedte(hoofdvenster):
    """Geef de minimale breedte van de inhoud van het leggerscherm na het bijwerken van de indeling.

    Parameters
    ----------
    hoofdvenster : LeggerWidget
        Het leggerscherm.

    Returns
    -------
    int
        Minimale breedte van de inhoud in pixels.
    """
    inhoud = hoofdvenster.dock_widget_content
    inhoud.layout().activate()
    return inhoud.minimumSizeHint().width()


def test_leggerscherm_wordt_smal_met_losse_onderdelen(hoofdvenster):
    """Met de onderdelen los kan het leggerscherm veel smaller dan met alles bij elkaar."""
    assert hoofdvenster.hydrovak_graphSplitter.minimumWidth() == SPLITTER_MIN_WIDTH_TOGETHER
    assert hoofdvenster.tree_table_tab.minimumWidth() == TREE_MIN_WIDTH_TOGETHER
    # bij elkaar bepalen de boom met grafieken en de varianten (600 px) de breedte
    assert _minimale_breedte(hoofdvenster) >= SPLITTER_MIN_WIDTH_TOGETHER + 600

    hoofdvenster.toggle_dockable(True)
    assert hoofdvenster.hydrovak_graphSplitter.minimumWidth() == MIN_WIDTH_APART
    assert hoofdvenster.tree_table_tab.minimumWidth() == MIN_WIDTH_APART
    # de knoppenbalk breekt af en dwingt de breedte niet meer af; vóór de aanpassing was dit ruim 1650 px
    assert _minimale_breedte(hoofdvenster) < 400

    hoofdvenster.toggle_dockable(False)
    assert hoofdvenster.hydrovak_graphSplitter.minimumWidth() == SPLITTER_MIN_WIDTH_TOGETHER
    assert hoofdvenster.tree_table_tab.minimumWidth() == TREE_MIN_WIDTH_TOGETHER


def test_grafieken_terug_na_sluiten_deelvenster_zet_breedte_terug(hoofdvenster):
    """Sluit de gebruiker het deelvenster met de grafieken, dan geldt weer de breedte voor bij elkaar."""
    hoofdvenster.toggle_dockable(True)

    hoofdvenster.graphDockWidget.close()

    assert hoofdvenster.hydrovak_graphSplitter.minimumWidth() == SPLITTER_MIN_WIDTH_TOGETHER
    hoofdvenster.toggle_dockable(False)


def test_flowlayout_krimpt_in_voordat_het_afbreekt(qgis_app):
    """Een item dat smaller kan, krimpt eerst in; pas als ook dat niet past gaat de rij naar onder."""
    widget = QWidget()
    layout = FlowLayout(widget, spacing=10)
    layout.setContentsMargins(0, 0, 0, 0)
    knop = QPushButton("knop")
    knop.setFixedSize(100, 20)
    veld = QLineEdit()
    veld.setMinimumWidth(50)
    veld.setFixedHeight(20)
    layout.addWidget(knop)
    layout.addWidget(veld)
    voorkeur = veld.sizeHint().width()
    assert voorkeur > 100

    # past op voorkeursbreedte: beide op hun voorkeur
    layout.setGeometry(QRect(0, 0, 110 + voorkeur, 20))
    assert veld.geometry().width() == voorkeur
    # krap: het veld krimpt in en blijft op dezelfde rij
    assert layout.heightForWidth(170) == 20
    layout.setGeometry(QRect(0, 0, 170, 20))
    assert (veld.geometry().x(), veld.geometry().y(), veld.geometry().width()) == (110, 0, 60)
    # te krap, ook ingekrompen: het veld gaat naar de volgende rij
    assert layout.heightForWidth(150) == 50
