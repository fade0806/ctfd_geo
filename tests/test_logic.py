import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logic import (  # noqa: E402
    haversine_meters,
    is_correct,
    linear_value,
    logarithmic_value,
    parse_bool,
    parse_scoring_mode,
    point_in_polygon,
)


SQUARE = [[0, 0], [0, 1], [1, 1], [1, 0]]


class ParseTests(unittest.TestCase):
    def test_bool_strings(self):
        self.assertTrue(parse_bool("true"))
        self.assertTrue(parse_bool("on"))
        self.assertTrue(parse_bool("1"))
        self.assertFalse(parse_bool("false"))
        self.assertFalse(parse_bool("off"))
        self.assertFalse(parse_bool("0"))
        self.assertFalse(parse_bool("no"))

    def test_bool_native_and_default(self):
        self.assertTrue(parse_bool(True))
        self.assertFalse(parse_bool(False))
        self.assertFalse(parse_bool(0))
        self.assertTrue(parse_bool(1))
        self.assertTrue(parse_bool(None))
        self.assertTrue(parse_bool(""))
        self.assertFalse(parse_bool(None, default=False))

    def test_scoring_mode(self):
        self.assertEqual(parse_scoring_mode("static"), "static")
        self.assertEqual(parse_scoring_mode("DYNAMIC"), "dynamic")
        self.assertEqual(parse_scoring_mode(None), "static")
        self.assertEqual(parse_scoring_mode("nope"), "static")


class GradeTests(unittest.TestCase):
    def test_same_point_is_zero_meters(self):
        self.assertAlmostEqual(haversine_meters(48.8, 2.3, 48.8, 2.3), 0.0, places=6)

    def test_one_degree_of_longitude_at_equator(self):
        distance = haversine_meters(0, 0, 0, 1)
        self.assertGreater(distance, 111_000)
        self.assertLess(distance, 111_400)

    def test_radius_accepts_the_target_and_rejects_a_far_point(self):
        self.assertTrue(is_correct(40.0, -74.0, 40.0, -74.0, 25, None))
        self.assertFalse(is_correct(41.0, -74.0, 40.0, -74.0, 25, None))

    def test_polygon_inside_and_outside(self):
        self.assertTrue(point_in_polygon(0.5, 0.5, SQUARE))
        self.assertFalse(point_in_polygon(2, 2, SQUARE))
        self.assertTrue(is_correct(0.5, 0.5, 0, 0, 10, SQUARE))
        self.assertFalse(is_correct(2, 2, 0, 0, 10, SQUARE))
        self.assertFalse(is_correct(0.5, 0.5, 0, 0, 10, "not-json"))

    def test_polygon_beats_the_radius(self):
        # A far guess is still correct when it sits inside the polygon.
        self.assertTrue(is_correct(0.5, 0.5, 80, 80, 1, SQUARE))


class DecayTests(unittest.TestCase):
    def test_linear_first_solve_keeps_initial_then_floors_at_minimum(self):
        self.assertEqual(linear_value(500, 50, 100, 0), 500)
        self.assertEqual(linear_value(500, 50, 100, 1), 500)
        self.assertEqual(linear_value(500, 50, 100, 2), 450)
        self.assertEqual(linear_value(500, 50, 100, 20), 100)

    def test_logarithmic_reaches_minimum_at_the_decay_count(self):
        self.assertEqual(logarithmic_value(100, 3, 10, 0), 100)
        self.assertEqual(logarithmic_value(100, 3, 10, 1), 100)
        self.assertEqual(logarithmic_value(100, 3, 10, 2), 90)
        self.assertEqual(logarithmic_value(100, 3, 10, 4), 10)
        self.assertEqual(logarithmic_value(100, 0, 10, 4), logarithmic_value(100, 1, 10, 4))


if __name__ == "__main__":
    unittest.main()
