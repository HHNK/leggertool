"""Indeling die widgets naast elkaar zet en naar een volgende rij laat doorlopen als de breedte op is."""

from qgis.PyQt.QtCore import QPoint, QRect, QSize, Qt
from qgis.PyQt.QtWidgets import QLayout, QSizePolicy


class FlowLayout(QLayout):
    """Indeling die widgets van links naar rechts zet en afbreekt naar een nieuwe rij.

    Naar het voorbeeld "Flow Layout" van Qt. De minimale breedte is die van het breedste widget, zodat
    een venster met deze indeling smaller kan worden dan alle widgets naast elkaar; de hoogte volgt
    uit de breedte (``heightForWidth``).

    Parameters
    ----------
    parent : QWidget, optional
        Widget waarop de indeling wordt gezet.
    spacing : int, optional
        Ruimte tussen de widgets in pixels; bij -1 de standaardruimte van de stijl.
    """

    def __init__(self, parent=None, spacing=-1):
        super().__init__(parent)
        self._items = []
        self.setSpacing(spacing)

    def __del__(self):
        """Ruim de items van de indeling op."""
        while self.count():
            self.takeAt(0)

    def addItem(self, item):
        """Voeg een item toe aan het eind van de indeling.

        Parameters
        ----------
        item : QLayoutItem
            Het toe te voegen item.
        """
        self._items.append(item)

    def count(self):
        """Geef het aantal items.

        Returns
        -------
        int
            Aantal items in de indeling.
        """
        return len(self._items)

    def itemAt(self, index):
        """Geef het item op een positie.

        Parameters
        ----------
        index : int
            Positie van het item.

        Returns
        -------
        QLayoutItem or None
            Het item, of None buiten het bereik.
        """
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index):
        """Haal het item op een positie uit de indeling.

        Parameters
        ----------
        index : int
            Positie van het item.

        Returns
        -------
        QLayoutItem or None
            Het verwijderde item, of None buiten het bereik.
        """
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):
        """Geef aan dat de indeling niet uitzet buiten haar voorkeursmaat.

        Returns
        -------
        Qt.Orientations
            Geen richting.
        """
        return Qt.Orientations(0)

    def hasHeightForWidth(self):
        """Geef aan dat de hoogte afhangt van de beschikbare breedte.

        Returns
        -------
        bool
            Altijd True.
        """
        return True

    def heightForWidth(self, width):
        """Geef de hoogte die nodig is bij een gegeven breedte.

        Parameters
        ----------
        width : int
            Beschikbare breedte in pixels.

        Returns
        -------
        int
            Benodigde hoogte in pixels.
        """
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect):
        """Zet de widgets binnen de gegeven rechthoek.

        Parameters
        ----------
        rect : QRect
            Ruimte voor de indeling.
        """
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self):
        """Geef de voorkeursmaat: alle widgets op één rij.

        Returns
        -------
        QSize
            Breedte van alle widgets naast elkaar en de hoogte van de hoogste.
        """
        spacing = self._spacing()
        width = 0
        height = 0
        for item in self._items:
            hint = item.sizeHint()
            width += hint.width() + spacing
            height = max(height, hint.height())
        margins = self.contentsMargins()
        return QSize(
            max(width - spacing, 0) + margins.left() + margins.right(), height + margins.top() + margins.bottom()
        )

    def minimumSize(self):
        """Geef de minimale maat: die van het grootste item.

        Returns
        -------
        QSize
            De grootste minimale breedte en hoogte van de items, plus de marges.
        """
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        return size + QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _spacing(self):
        """Geef de ruimte tussen de widgets.

        Returns
        -------
        int
            De ingestelde ruimte, of de horizontale ruimte van de stijl als die -1 is.
        """
        spacing = self.spacing()
        if spacing >= 0:
            return spacing
        parent = self.parentWidget()
        if parent is None:
            return 6
        return parent.style().layoutSpacing(QSizePolicy.PushButton, QSizePolicy.PushButton, Qt.Horizontal)

    def _do_layout(self, rect, test_only):
        """Verdeel de items over rijen binnen de breedte van ``rect``.

        Een rij wordt gevuld zolang de items op hun minimale breedte passen. De ruimte die in de rij
        overblijft, gaat naar de items die breder willen (tot hun voorkeursbreedte), naar verhouding
        van hoeveel ze breder willen. Zo staan alle items op één rij zolang dat met wat inkrimpen kan,
        net als in een ``QHBoxLayout``. Items op dezelfde rij staan verticaal gecentreerd. Verborgen
        widgets tellen niet mee.

        Parameters
        ----------
        rect : QRect
            Beschikbare ruimte.
        test_only : bool
            Bij True alleen de hoogte uitrekenen, zonder de widgets te verplaatsen.

        Returns
        -------
        int
            Hoogte die de rijen samen innemen, inclusief de marges.
        """
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        spacing = self._spacing()

        rows = []
        row = []
        used = 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            minimum = min(item.minimumSize().width(), item.sizeHint().width())
            needed = minimum if not row else used + spacing + minimum
            if row and needed > area.width():
                rows.append(row)
                row = []
                needed = minimum
            row.append(item)
            used = needed
        if row:
            rows.append(row)

        y = area.y()
        for row in rows:
            hints = [item.sizeHint() for item in row]
            minimums = [min(item.minimumSize().width(), hint.width()) for item, hint in zip(row, hints)]
            wanted = [hint.width() - minimum for hint, minimum in zip(hints, minimums)]
            free = area.width() - sum(minimums) - spacing * (len(row) - 1)
            extra_total = sum(wanted)
            if extra_total <= free or extra_total == 0:
                # past alles op voorkeursbreedte, of kan niets krimpen (een vaste knop breder dan de balk)
                widths = [hint.width() for hint in hints]
            else:
                widths = [minimum + max(free, 0) * want // extra_total for minimum, want in zip(minimums, wanted)]
            row_height = max(hint.height() for hint in hints)
            x = area.x()
            for item, hint, width in zip(row, hints, widths):
                if not test_only:
                    offset = (row_height - hint.height()) // 2
                    item.setGeometry(QRect(QPoint(x, y + offset), QSize(width, hint.height())))
                x += width + spacing
            y += row_height + spacing
        if rows:
            y -= spacing
        return y - rect.y() + margins.bottom()
