import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from logic import (  # noqa: E402
    format_coordinate_submission,
    is_correct,
    normalize_polygon,
    submission_text,
    validate_lat_lon,
    validate_score,
    validate_tolerance,
)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SQUARE = [[0, 0], [0, 1], [1, 1], [1, 0]]


class InputValidationTests(unittest.TestCase):
    def test_rejects_non_finite_and_out_of_range_coordinates(self):
        self.assertIsNone(validate_lat_lon("nan", 0))
        self.assertIsNone(validate_lat_lon("inf", 0))
        self.assertIsNone(validate_lat_lon(91, 0))
        self.assertIsNone(validate_lat_lon(0, 181))
        self.assertIsNone(validate_lat_lon("1; DROP TABLE solves", 0))
        self.assertEqual(validate_lat_lon("-12.5", "44"), (-12.5, 44.0))

    def test_tolerance_and_score_bounds(self):
        self.assertIsNone(validate_tolerance(-1))
        self.assertIsNone(validate_tolerance("nan"))
        self.assertIsNone(validate_tolerance(10**12))
        self.assertEqual(validate_tolerance("25"), 25.0)
        self.assertIsNone(validate_score(-5))
        self.assertIsNone(validate_score(1_000_001))
        self.assertIsNone(validate_score("10;drop"))
        self.assertEqual(validate_score("0", minimum=1), None)
        self.assertEqual(validate_score("100"), 100)

    def test_polygon_is_rebuilt_from_numbers_only(self):
        raw = '[[0,0],[0,1],[1,1,"<script>alert(1)</script>"],[1,0]]'
        with self.assertRaises(ValueError):
            normalize_polygon(raw)
        cleaned = normalize_polygon(SQUARE)
        self.assertNotIn("script", cleaned)
        self.assertNotIn("<", cleaned)
        self.assertTrue(cleaned.startswith("[["))

    def test_polygon_limits(self):
        with self.assertRaises(ValueError):
            normalize_polygon("not-json")
        with self.assertRaises(ValueError):
            normalize_polygon([[0, 0], [0, 1]])
        with self.assertRaises(ValueError):
            normalize_polygon([[0, 0]] * 201)
        with self.assertRaises(ValueError):
            normalize_polygon("[" + ("[0,0]," * 50000) + "[0,1],[1,1]]")
        with self.assertRaises(ValueError):
            normalize_polygon([[0, 0], [0, 1], [200, 1]])


class GradingSafetyTests(unittest.TestCase):
    def test_bad_payloads_do_not_raise_and_do_not_solve(self):
        cases = [
            ("nan", "0", 0, 0, 10, None),
            (0.5, 0.5, 0, 0, 10, "<script>"),
            (0.5, 0.5, 0, 0, 10, "[[[]]]" * 100),
            (0.5, 0.5, 0, 0, -5, None),
            (0.5, 0.5, "nan", "nan", 10, None),
            (0.5, 0.5, 0, 0, 10, {"html": "<script>"}),
        ]
        for args in cases:
            self.assertFalse(is_correct(*args))

    def test_valid_answers_still_solve(self):
        polygon = normalize_polygon(SQUARE)
        self.assertTrue(is_correct(0.5, 0.5, 9, 9, 1, polygon))
        self.assertTrue(is_correct(1, 1, 1, 1, 0, None))
        self.assertFalse(is_correct(1.1, 1, 1, 1, 0, None))

    def test_submission_formatter_does_not_reflect_markup(self):
        attack = '<script>alert(1)</script>'
        self.assertEqual(format_coordinate_submission(attack), "Invalid submission")
        self.assertEqual(format_coordinate_submission("lat:1,lon:2" + attack), "Invalid submission")
        self.assertNotIn("<", format_coordinate_submission("lat:12.500000,lon:44.000000"))
        stored = submission_text("12.5</script>", "1")
        self.assertEqual(stored, "lat:0.000000,lon:0.000000")
        stored_ok = submission_text(12.5, 44)
        self.assertEqual(format_coordinate_submission(stored_ok), "Latitude: 12.500000, Longitude: 44.000000")


class SourceSafetyTests(unittest.TestCase):
    def test_map_link_script_does_not_write_html(self):
        with open(os.path.join(ROOT, "__init__.py"), encoding="utf-8") as handle:
            source = handle.read()
        self.assertNotIn("el.innerHTML", source)
        self.assertIn("textContent", source)
        self.assertIn("noopener", source)
        self.assertNotIn('error": str(e)', source)
        self.assertIn("names.discard(\"id\")", source)
        self.assertIn("names.discard(\"type\")", source)


if __name__ == "__main__":
    unittest.main()
