"""Zet de inhoud van een venster om naar tekst, zodat die met een referentie te vergelijken is.

Per onderdeel van het venster komt er een regel met het type, de naam en de inhoud: teksten
van labels en knoppen, de keuzes van een keuzelijst, de rijen van tabellen en bomen en de
lijnen in grafieken. De indeling op het scherm (posities, lettertypen) zit er bewust niet in;
daarvoor zijn de schermafbeeldingen.
"""

import json

import pyqtgraph as pg
from qgis.PyQt import QtWidgets
from qgis.PyQt.QtCore import QAbstractTableModel, QModelIndex, Qt

SIGNIFICANTE_CIJFERS = 8
MAX_PUNTEN = 60


def afronden(value):
    """Rond kommagetallen af, ook binnen lijsten.

    Parameters
    ----------
    value : object
        Getal, lijst of andere waarde.

    Returns
    -------
    object
        Dezelfde waarde met kommagetallen op 8 significante cijfers.
    """
    if isinstance(value, float):
        # + 0.0 maakt van -0.0 een gewone nul; het teken van nul verschilt per platform
        return float(f"{value:.{SIGNIFICANTE_CIJFERS}g}") + 0.0
    if isinstance(value, (list, tuple)):
        return [afronden(item) for item in value]
    if hasattr(value, "tolist"):
        return afronden(value.tolist())
    return value


def als_json(value):
    """Geef een waarde als compacte JSON-tekst.

    Parameters
    ----------
    value : object
        Waarde uit een model of grafiek.

    Returns
    -------
    str
        JSON-tekst; onbekende typen als tekst.
    """
    return json.dumps(afronden(value), ensure_ascii=False, default=str)


def toestand(widget):
    """Geef de toestand van een onderdeel die afwijkt van de standaard.

    Parameters
    ----------
    widget : QWidget
        Het onderdeel.

    Returns
    -------
    str
        Tekst als `` [uit]`` of `` [verborgen]``, of een lege tekst.
    """
    flags = []
    if not widget.isEnabled():
        flags.append("uit")
    if widget.isHidden():
        flags.append("verborgen")
    return f" [{', '.join(flags)}]" if flags else ""


def cel(model, index):
    """Geef de inhoud van een cel: de getoonde tekst en eventueel het vinkje.

    Parameters
    ----------
    model : QAbstractItemModel
        Het model van de tabel of boom.
    index : QModelIndex
        De cel.

    Returns
    -------
    object
        De getoonde waarde, of ``[waarde, "aan"/"uit"/"deels"]`` als de cel een vinkje heeft.
    """
    value = model.data(index, Qt.DisplayRole)
    check = model.data(index, Qt.CheckStateRole)
    if check is None:
        return value
    state = {Qt.Checked: "aan", Qt.Unchecked: "uit", Qt.PartiallyChecked: "deels"}.get(check, str(check))
    return [value, state]


def model_regels(view, indent):
    """Geef de kolomkoppen en de rijen van een tabel of boom.

    Parameters
    ----------
    view : QAbstractItemView
        De tabel of boom.
    indent : str
        Inspringing van de regels.

    Returns
    -------
    list of str
        Eén regel met de koppen en één regel per rij; rijen van een boom springen per niveau in.
    """
    model = view.model()
    if model is None:
        return [f"{indent}(geen model)"]
    columns = model.columnCount(QModelIndex())
    header = [model.headerData(nr, Qt.Horizontal, Qt.DisplayRole) for nr in range(columns)]
    lines = [f"{indent}koppen {als_json(header)}"]

    def rows(parent, depth):
        for row in range(model.rowCount(parent)):
            values = [cel(model, model.index(row, nr, parent)) for nr in range(columns)]
            lines.append(f"{indent}{'  ' * depth}rij {als_json(values)}")
            first = model.index(row, 0, parent)
            if is_boom and model.hasChildren(first):
                rows(first, depth + 1)

    is_boom = not isinstance(model, QAbstractTableModel)
    rows(QModelIndex(), 0)
    return lines


def pen_tekst(pen):
    """Beschrijf een lijnstijl.

    Parameters
    ----------
    pen : QPen or None
        De pen van een lijn in een grafiek.

    Returns
    -------
    str
        Kleur, dikte en stijl van de lijn.
    """
    if pen is None:
        return "geen pen"
    pen = pg.mkPen(pen)
    style = {Qt.SolidLine: "doorgetrokken", Qt.DashLine: "gestreept", Qt.DotLine: "gestippeld", Qt.NoPen: "geen"}
    return f"kleur {pen.color().name()} dikte {afronden(pen.widthF())} {style.get(pen.style(), int(pen.style()))}"


def grafiek_regels(plot, indent):
    """Geef de assen en de lijnen van een grafiek.

    Parameters
    ----------
    plot : pyqtgraph.PlotWidget
        De grafiek.
    indent : str
        Inspringing van de regels.

    Returns
    -------
    list of str
        De titel, de astitels en per lijn de naam, stijl, volgorde (z) en punten.
    """
    item = plot.getPlotItem()
    lines = [f"{indent}titel {als_json(item.titleLabel.text)}"]
    for name in ("left", "bottom"):
        lines.append(f"{indent}as {name} {als_json(item.getAxis(name).labelText)}")
    for nr, data_item in enumerate(item.listDataItems()):
        x, y = data_item.getData()
        points = [] if x is None else [list(point) for point in zip(afronden(x), afronden(y))]
        if len(points) > MAX_PUNTEN:
            points = points[:MAX_PUNTEN] + [f"... {len(points)} punten"]
        zichtbaar = "" if data_item.isVisible() else " [verborgen]"
        lines.append(
            f"{indent}lijn {nr} {als_json(data_item.name())}{zichtbaar} {pen_tekst(data_item.opts.get('pen'))} "
            f"z {afronden(data_item.zValue())} punten {als_json(points)}"
        )
    return lines


def widget_regels(widget, indent=""):
    """Geef de inhoud van een onderdeel en alles daarbinnen als regels tekst.

    Parameters
    ----------
    widget : QWidget
        Het onderdeel.
    indent : str, optional
        Inspringing van de regels.

    Returns
    -------
    list of str
        De regels, in de volgorde waarin de onderdelen zijn aangemaakt.
    """
    name = widget.objectName()
    kop = (
        f"{indent}{type(widget).__name__}{' ' + name if name and not name.startswith('qt_') else ''}{toestand(widget)}"
    )
    lines = []
    kinderen = True

    if isinstance(widget, pg.PlotWidget):
        lines = [kop] + grafiek_regels(widget, indent + "  ")
        kinderen = False
    elif isinstance(widget, QtWidgets.QAbstractItemView):
        lines = [kop] + model_regels(widget, indent + "  ")
        kinderen = False
    elif isinstance(widget, QtWidgets.QComboBox):
        items = [widget.itemText(nr) for nr in range(widget.count())]
        if len(items) > 12:
            items = items[:12] + [f"... {len(items)} keuzes"]
        lines = [f"{kop} gekozen {als_json(widget.currentText())} keuzes {als_json(items)}"]
        kinderen = False
    elif isinstance(widget, QtWidgets.QAbstractButton):
        aan = f" {'aan' if widget.isChecked() else 'uit'}" if widget.isCheckable() else ""
        lines = [f"{kop} {als_json(widget.text())}{aan}"]
    elif isinstance(widget, QtWidgets.QLabel):
        lines = [f"{kop} {als_json(widget.text())}"]
    elif isinstance(widget, QtWidgets.QLineEdit):
        lines = [f"{kop} {als_json(widget.text())}"]
        kinderen = False
    elif isinstance(widget, (QtWidgets.QTextEdit, QtWidgets.QPlainTextEdit)):
        lines = [f"{kop} {als_json(widget.toPlainText())}"]
        kinderen = False
    elif isinstance(widget, QtWidgets.QAbstractSpinBox):
        lines = [f"{kop} {als_json(widget.text())}"]
        kinderen = False
    elif isinstance(widget, QtWidgets.QGroupBox):
        lines = [f"{kop} {als_json(widget.title())}"]
    elif isinstance(widget, QtWidgets.QTabWidget):
        tabs = [widget.tabText(nr) for nr in range(widget.count())]
        lines = [f"{kop} gekozen {als_json(widget.tabText(widget.currentIndex()))} tabs {als_json(tabs)}"]
    elif isinstance(widget, (QtWidgets.QDockWidget, QtWidgets.QDialog)) or widget.isWindow():
        lines = [f"{kop} titel {als_json(widget.windowTitle())}"]
    elif isinstance(widget, (QtWidgets.QScrollBar, QtWidgets.QHeaderView, QtWidgets.QTabBar)):
        return []

    if kinderen:
        child_lines = []
        for child in widget.children():
            if isinstance(child, QtWidgets.QWidget) and not child.isWindow():
                child_lines += widget_regels(child, indent + "  ")
        # onderdelen zonder eigen inhoud en zonder inhoud daarbinnen laten we weg
        if not lines and not child_lines:
            return []
        lines = (lines or [kop]) + child_lines
    return lines


def scherm_als_tekst(widget):
    """Geef de inhoud van een venster als tekst.

    Parameters
    ----------
    widget : QWidget
        Het venster.

    Returns
    -------
    str
        Eén regel per onderdeel.
    """
    return "\n".join(widget_regels(widget)) + "\n"
