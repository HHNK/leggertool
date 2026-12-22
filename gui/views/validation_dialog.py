"""Venster met het rapport van de controle van de leggerdatabase."""

from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from legger.core.validate_database import format_report


class ValidationDialog(QDialog):
    """Venster met het rapport van de controle van de leggerdatabase.

    Toont de bevindingen als opgemaakte tekst, met een knop om het venster te sluiten.

    Parameters
    ----------
    findings : list of dict
        Bevindingen van ``legger.core.validate_database.run_validation``.
    parent : QWidget, optional
        Bovenliggend venster.

    Attributes
    ----------
    report : QTextBrowser
        Tekstvak met het rapport.
    """

    def __init__(self, findings, parent=None):
        super(ValidationDialog, self).__init__(parent)
        self.setWindowTitle("Controle leggerdatabase")
        self.resize(640, 480)

        layout = QVBoxLayout(self)
        self.report = QTextBrowser(self)
        self.report.setHtml(format_report(findings))
        layout.addWidget(self.report)

        buttons = QDialogButtonBox(QDialogButtonBox.Close, self)
        buttons.rejected.connect(self.close)
        layout.addWidget(buttons)
