"""Undo/redo-stapel voor profielkeuzes, los van Qt en de database."""


class UndoStack(object):
    """Stapel met ongedaan te maken stappen.

    Een stap bestaat uit een lijst wijzigingen en een vrije context (bijvoorbeeld
    in welk gebied de stap is gezet). Een wijziging is een dict met de sleutels
    ``hydro_id``, ``old`` en ``new``; ``old`` en ``new`` zijn dicts met
    ``variant_id`` en ``selected_on``.

    De wijzer verschuift pas na ``commit_undo`` of ``commit_redo``. Zo blijft de
    stapel kloppen als het doorvoeren van een stap mislukt.
    """

    def __init__(self):
        self._steps = []
        self._position = 0

    @staticmethod
    def _is_real_change(change):
        """Bepaal of een wijziging de gekozen variant verandert.

        Parameters
        ----------
        change : dict
            Wijziging met de sleutels ``old`` en ``new``.

        Returns
        -------
        bool
            True als de variant voor en na de wijziging verschilt.
        """
        return change["old"]["variant_id"] != change["new"]["variant_id"]

    def push(self, changes, context=None):
        """Voeg een stap toe en gooi de redo-stappen weg.

        Wijzigingen waarbij de variant gelijk blijft worden overgeslagen. Blijft
        er niets over, dan wordt er geen stap toegevoegd en blijft redo intact.

        Parameters
        ----------
        changes : list of dict
            Wijzigingen van deze stap.
        context : dict, optional
            Vrije informatie over waar de stap is gezet.

        Returns
        -------
        bool
            True als er een stap is toegevoegd.
        """
        real_changes = [c for c in changes if self._is_real_change(c)]
        if not real_changes:
            return False

        self._steps = self._steps[: self._position]
        self._steps.append({"changes": real_changes, "context": context or {}})
        self._position = len(self._steps)
        return True

    @property
    def undo_count(self):
        """int: aantal stappen dat ongedaan gemaakt kan worden."""
        return self._position

    @property
    def redo_count(self):
        """int: aantal stappen dat opnieuw uitgevoerd kan worden."""
        return len(self._steps) - self._position

    def peek_undo(self):
        """Geef de stap die bij undo aan de beurt is, zonder de wijzer te verzetten.

        Returns
        -------
        dict or None
            De stap, of None als er niets ongedaan te maken is.
        """
        if self._position == 0:
            return None
        return self._steps[self._position - 1]

    def peek_redo(self):
        """Geef de stap die bij redo aan de beurt is, zonder de wijzer te verzetten.

        Returns
        -------
        dict or None
            De stap, of None als er niets opnieuw uit te voeren is.
        """
        if self._position >= len(self._steps):
            return None
        return self._steps[self._position]

    def commit_undo(self):
        """Verzet de wijzer nadat een undo is doorgevoerd."""
        if self._position > 0:
            self._position -= 1

    def commit_redo(self):
        """Verzet de wijzer nadat een redo is doorgevoerd."""
        if self._position < len(self._steps):
            self._position += 1

    def clear(self):
        """Maak de stapel leeg."""
        self._steps = []
        self._position = 0
