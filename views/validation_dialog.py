from qgis.PyQt.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from legger.utils.validate_database import format_report


class ValidationDialog(QDialog):
    """Venster met het rapport van de controle van de leggerdatabase."""

    def __init__(self, findings, parent=None):
        """Maak het venster.

        Parameters
        ----------
        findings : list of dict
            Bevindingen van ``legger.utils.validate_database.run_validation``.
        parent : QWidget, optional
            Bovenliggend venster.
        """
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
