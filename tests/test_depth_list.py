import unittest
from decimal import Decimal

from legger.utils.theoretical_profiles import get_depth_list


class TestGetDepthList(unittest.TestCase):
    def test_steps_change_at_one_and_two_meter(self):
        depths = [float(d) for d in get_depth_list(0.8, 2.6)]

        self.assertEqual(
            depths,
            [0.8, 0.85, 0.9, 0.95, 1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9]
            + [2.0, 2.2, 2.4, 2.6],
        )

    def test_values_are_exact(self):
        depths = get_depth_list(0.3, 0.5)

        self.assertEqual(
            depths,
            [
                Decimal("0.3"),
                Decimal("0.35"),
                Decimal("0.40"),
                Decimal("0.45"),
                Decimal("0.50"),
            ],
        )

    def test_inexact_decimal_input_is_normalised(self):
        # Decimal(0.3) is 0.29999999999999998..., zoals DEFAULT_MINIMAL_WATER_DEPTH
        depths = get_depth_list(Decimal(0.3), Decimal(0.4))

        self.assertEqual(depths, [Decimal("0.3"), Decimal("0.35"), Decimal("0.40")])

    def test_end_depth_is_included(self):
        self.assertEqual(float(get_depth_list(0.3, 3)[-1]), 3.0)
        self.assertEqual(float(get_depth_list(0.3, 1.0)[-1]), 1.0)
        self.assertEqual(float(get_depth_list(0.3, 8)[-1]), 8.0)

    def test_end_depth_between_steps(self):
        self.assertEqual(float(get_depth_list(0.3, 2.5)[-1]), 2.4)

    def test_start_on_step_boundary(self):
        self.assertEqual(
            [float(d) for d in get_depth_list(1.0, 1.3)], [1.0, 1.1, 1.2, 1.3]
        )

    def test_start_above_end_gives_empty_list(self):
        self.assertEqual(get_depth_list(2.0, 1.0), [])


if __name__ == "__main__":
    unittest.main()
