import unittest

from legger.utils.undo_stack import UndoStack


def change(hydro_id, old, new):
    """Maak een wijziging voor de undo-stapel.

    Parameters
    ----------
    hydro_id : int
        Id van het hydrovak.
    old : str or None
        Variant voor de wijziging.
    new : str or None
        Variant na de wijziging.

    Returns
    -------
    dict
        Wijziging in het formaat van de undo-stapel.
    """
    return {
        "hydro_id": hydro_id,
        "old": {"variant_id": old, "selected_on": None},
        "new": {"variant_id": new, "selected_on": None},
    }


class TestUndoStack(unittest.TestCase):
    def test_empty_stack(self):
        stack = UndoStack()

        self.assertEqual(stack.undo_count, 0)
        self.assertEqual(stack.redo_count, 0)
        self.assertIsNone(stack.peek_undo())
        self.assertIsNone(stack.peek_redo())

    def test_push_and_undo_redo(self):
        stack = UndoStack()
        self.assertTrue(stack.push([change(1, None, "a")]))
        self.assertTrue(stack.push([change(1, "a", "b")]))

        self.assertEqual(stack.undo_count, 2)
        self.assertEqual(stack.peek_undo()["changes"][0]["new"]["variant_id"], "b")

        stack.commit_undo()
        self.assertEqual(stack.undo_count, 1)
        self.assertEqual(stack.redo_count, 1)
        self.assertEqual(stack.peek_undo()["changes"][0]["new"]["variant_id"], "a")
        self.assertEqual(stack.peek_redo()["changes"][0]["new"]["variant_id"], "b")

        stack.commit_redo()
        self.assertEqual(stack.undo_count, 2)
        self.assertEqual(stack.redo_count, 0)

    def test_peek_does_not_move_pointer(self):
        stack = UndoStack()
        stack.push([change(1, None, "a")])

        stack.peek_undo()
        stack.peek_undo()

        self.assertEqual(stack.undo_count, 1)

    def test_push_drops_redo_steps(self):
        stack = UndoStack()
        stack.push([change(1, None, "a")])
        stack.push([change(1, "a", "b")])
        stack.commit_undo()

        stack.push([change(1, "a", "c")])

        self.assertEqual(stack.undo_count, 2)
        self.assertEqual(stack.redo_count, 0)
        self.assertEqual(stack.peek_undo()["changes"][0]["new"]["variant_id"], "c")

    def test_empty_step_is_refused(self):
        stack = UndoStack()

        self.assertFalse(stack.push([]))
        self.assertEqual(stack.undo_count, 0)

    def test_step_without_difference_is_refused_and_keeps_redo(self):
        stack = UndoStack()
        stack.push([change(1, None, "a")])
        stack.commit_undo()

        self.assertFalse(stack.push([change(2, "x", "x"), change(3, None, None)]))

        self.assertEqual(stack.redo_count, 1)

    def test_unchanged_hydrovakken_are_left_out_of_step(self):
        stack = UndoStack()

        stack.push([change(1, "a", "a"), change(2, "a", "b")])

        self.assertEqual([c["hydro_id"] for c in stack.peek_undo()["changes"]], [2])

    def test_context_is_kept(self):
        stack = UndoStack()

        stack.push([change(1, None, "a")], context={"area_line_nr": 12, "category": 4})

        self.assertEqual(
            stack.peek_undo()["context"], {"area_line_nr": 12, "category": 4}
        )

    def test_commit_on_empty_stack_is_harmless(self):
        stack = UndoStack()

        stack.commit_undo()
        stack.commit_redo()

        self.assertEqual(stack.undo_count, 0)
        self.assertEqual(stack.redo_count, 0)

    def test_clear(self):
        stack = UndoStack()
        stack.push([change(1, None, "a")])

        stack.clear()

        self.assertEqual(stack.undo_count, 0)
        self.assertIsNone(stack.peek_undo())


if __name__ == "__main__":
    unittest.main()
