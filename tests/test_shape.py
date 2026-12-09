import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as handle:
        return handle.read()


class PluginShapeTests(unittest.TestCase):
    def test_one_challenge_type(self):
        source = read("__init__.py")
        self.assertIn('CHALLENGE_CLASSES["geo"] = GeoChallengeType', source)
        self.assertNotIn("geo_dynamic", source)
        self.assertNotIn("GeoDynamicChallenge", source)
        self.assertIn("scoring_mode", source)
        self.assertIn("allow_manual_coords", source)

    def test_search_stays_and_manual_entry_can_hide(self):
        view = read("assets/view.js")
        self.assertIn("L.Control.geocoder", view)
        self.assertIn("allow_manual_coords", view)
        self.assertIn('$("#manual-coords").hide()', view)
        self.assertIn("markgeocode", view)

    def test_admin_form_has_both_controls(self):
        create = read("assets/create.html")
        partial = read("assets/partials/location_create.html")
        self.assertIn('name="scoring_mode"', create)
        self.assertIn('value="static"', create)
        self.assertIn('value="dynamic"', create)
        self.assertIn('name="allow_manual_coords"', partial)
        self.assertIn("search still work", partial)


if __name__ == "__main__":
    unittest.main()
