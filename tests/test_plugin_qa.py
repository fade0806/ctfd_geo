"""Loads the real plugin against an in-memory database and checks QA plus abuse cases."""
import os
import sys
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

try:
    from flask import Flask
    from flask_sqlalchemy import SQLAlchemy
except ImportError:  # pragma: no cover
    Flask = None


def _load_plugin():
    models = types.ModuleType("CTFd.models")
    plugins = types.ModuleType("CTFd.plugins")
    challenges = types.ModuleType("CTFd.plugins.challenges")
    migrations = types.ModuleType("CTFd.plugins.migrations")
    utils = types.ModuleType("CTFd.utils")
    user_mod = types.ModuleType("CTFd.utils.user")
    decorators = types.ModuleType("CTFd.utils.decorators")
    modes = types.ModuleType("CTFd.utils.modes")
    exceptions = types.ModuleType("CTFd.exceptions")
    exc_ch = types.ModuleType("CTFd.exceptions.challenges")
    sys.modules.setdefault("CTFd", types.ModuleType("CTFd"))

    app = Flask("ctfd_geo_qa")
    app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite://"
    app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
    db = SQLAlchemy(app)

    class Challenges(db.Model):
        __tablename__ = "challenges"
        id = db.Column(db.Integer, primary_key=True)
        name = db.Column(db.String(80))
        value = db.Column(db.Integer, default=0)
        description = db.Column(db.Text)
        attribution = db.Column(db.Text)
        connection_info = db.Column(db.Text)
        next_id = db.Column(db.Integer)
        category = db.Column(db.String(80))
        state = db.Column(db.String(80), default="visible")
        max_attempts = db.Column(db.Integer, default=0)
        type = db.Column(db.String(80))
        function = db.Column(db.String(32), default="static")

    class Solves(db.Model):
        __tablename__ = "solves"
        id = db.Column(db.Integer, primary_key=True)
        user_id = db.Column(db.Integer)
        team_id = db.Column(db.Integer)
        challenge_id = db.Column(db.Integer)
        ip = db.Column(db.String(80))
        provided = db.Column(db.Text)

    models.db = db
    models.Challenges = Challenges
    models.Solves = Solves
    models.Fails = Solves

    class ChallengeResponse:
        def __init__(self, status, message):
            self.status = status
            self.message = message

    class BaseChallenge:
        @classmethod
        def read(cls, challenge):
            return {
                "id": challenge.id,
                "name": challenge.name,
                "value": challenge.value,
                "description": challenge.description,
                "type": challenge.type,
            }

    class ChallengeCreateException(Exception):
        pass

    challenges.CHALLENGE_CLASSES = {}
    challenges.BaseChallenge = BaseChallenge
    challenges.ChallengeResponse = ChallengeResponse
    for name in (
        "register_plugin_assets_directory",
        "register_plugin_script",
        "register_plugin_stylesheet",
        "register_admin_plugin_stylesheet",
        "register_admin_plugin_script",
    ):
        setattr(plugins, name, lambda *args, **kwargs: None)
    migrations.upgrade = lambda *args, **kwargs: None
    user_mod.get_ip = lambda request: "127.0.0.1"
    decorators.authed_only = lambda func: func
    modes.get_model = lambda: None
    exc_ch.ChallengeCreateException = ChallengeCreateException

    for module_name, module in {
        "CTFd.models": models,
        "CTFd.plugins": plugins,
        "CTFd.plugins.challenges": challenges,
        "CTFd.plugins.migrations": migrations,
        "CTFd.utils": utils,
        "CTFd.utils.user": user_mod,
        "CTFd.utils.decorators": decorators,
        "CTFd.utils.modes": modes,
        "CTFd.exceptions": exceptions,
        "CTFd.exceptions.challenges": exc_ch,
    }.items():
        sys.modules[module_name] = module

    sys.path.insert(0, os.path.dirname(ROOT))
    sys.modules.pop(os.path.basename(ROOT), None)
    plugin = __import__(os.path.basename(ROOT))
    return app, db, plugin, ChallengeCreateException


@unittest.skipUnless(Flask, "Flask is not installed")
class PluginQATests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app, cls.db, cls.plugin, cls.CreateError = _load_plugin()
        cls.Geo = cls.plugin.GeoChallenge
        cls.Type = cls.plugin.GeoChallengeType
        cls.plugin.decay.get_solve_count = lambda challenge: 1

    def setUp(self):
        self.ctx = self.app.app_context()
        self.ctx.push()
        self.db.drop_all()
        self.db.create_all()

    def tearDown(self):
        self.db.session.remove()
        self.ctx.pop()

    def _json(self, payload):
        class Request:
            form = None

            def get_json(self, silent=False):
                return payload

        return Request()

    def test_static_and_dynamic_create_grade_and_hide_the_answer(self):
        static = self.Geo(
            name="pin",
            value="100",
            scoring_mode="static",
            allow_manual_coords="false",
            latitude="48.8566",
            longitude="2.3522",
            tolerance_radius="50",
            type="geo",
            category="osint",
        )
        self.assertFalse(static.allow_manual_coords)
        self.assertEqual(static.function, "static")
        self.db.session.add(static)
        self.db.session.commit()

        public = self.Type.read(static)
        self.assertNotIn("latitude", public)
        self.assertNotIn("longitude", public)
        self.assertNotIn("polygon", public)
        self.assertFalse(public["allow_manual_coords"])
        self.assertEqual(public["scoring_mode"], "static")

        hit = self.Type.attempt(static, self._json({"latitude": 48.8566, "longitude": 2.3522}))
        miss = self.Type.attempt(static, self._json({"latitude": 10, "longitude": 10}))
        junk = self.Type.attempt(static, self._json({"latitude": "nan", "longitude": "<script>"}))
        self.assertEqual(hit.status, "correct")
        self.assertEqual(miss.status, "incorrect")
        self.assertEqual(junk.status, "incorrect")

        dynamic = self.Geo(
            name="fade",
            scoring_mode="dynamic",
            allow_manual_coords="true",
            initial=500,
            minimum=100,
            decay=50,
            function="linear",
            latitude=0,
            longitude=0,
            tolerance_radius=10,
            type="geo",
        )
        self.assertEqual(dynamic.value, 500)
        self.assertEqual(dynamic.function, "linear")
        self.db.session.add(dynamic)
        self.db.session.commit()
        exposed = self.Type.read(dynamic)
        self.assertEqual(exposed["initial"], 500)
        self.assertNotIn("polygon", exposed)

    def test_rejects_bad_dynamic_values_and_hostile_polygons(self):
        with self.assertRaises(self.CreateError):
            self.Geo(name="bad", scoring_mode="dynamic", latitude=0, longitude=0, type="geo")
        with self.assertRaises(self.CreateError):
            self.Geo(
                name="bad",
                scoring_mode="dynamic",
                initial=10,
                minimum=50,
                decay=1,
                latitude=0,
                longitude=0,
                type="geo",
            )
        with self.assertRaises(self.CreateError):
            self.Geo(
                name="bad",
                value=100,
                latitude=0,
                longitude=0,
                tolerance_radius=-5,
                type="geo",
            )
        hostile = '[[0,0],[0,1],[1,1],[1,0],"<script>alert(1)</script>"]'
        with self.assertRaises(self.CreateError):
            self.Geo(name="bad", value=100, latitude=0, longitude=0, polygon=hostile, type="geo")

        safe = self.Geo(
            name="zone",
            value=25,
            latitude=0,
            longitude=0,
            polygon=[[0, 0], [0, 1], [1, 1], [1, 0]],
            type="geo",
        )
        self.assertNotIn("<", safe.polygon)
        self.assertTrue(
            self.Type.attempt(safe, self._json({"latitude": 0.5, "longitude": 0.5})).status
            == "correct"
        )
        # A corrupt polygon already in the database must not take the request down.
        safe.polygon = "<script>"
        self.assertEqual(
            self.Type.attempt(safe, self._json({"latitude": 0.5, "longitude": 0.5})).status,
            "incorrect",
        )

    def test_update_ignores_mass_assignment(self):
        row = self.Geo(
            name="pin",
            value=100,
            scoring_mode="static",
            allow_manual_coords="true",
            latitude=1,
            longitude=2,
            tolerance_radius=10,
            type="geo",
        )
        self.db.session.add(row)
        self.db.session.commit()
        original_id = row.id
        with self.assertRaises(self.CreateError):
            self.Type.update(row, self._json({
                "name": "should-not-stick",
                "polygon": "<script>alert(1)</script>",
            }))
        self.assertEqual(row.name, "pin")
        updated = self.Type.update(row, self._json({
            "id": 999,
            "type": "standard",
            "__class__": "owned",
            "query": "drop",
            "name": "renamed",
            "value": "40",
            "allow_manual_coords": "false",
            "latitude": "1",
            "longitude": "2",
        }))
        self.assertEqual(updated.id, original_id)
        self.assertEqual(updated.type, "geo")
        self.assertEqual(updated.name, "renamed")
        self.assertEqual(updated.value, 40)
        self.assertFalse(updated.allow_manual_coords)
        self.assertIsNone(getattr(updated, "query", None) if False else updated.__dict__.get("query"))

    def test_switching_to_dynamic_recalculates_and_blocks_a_bad_decay(self):
        row = self.Geo(name="pin", value=100, latitude=1, longitude=2, tolerance_radius=10, type="geo")
        self.db.session.add(row)
        self.db.session.commit()
        with self.assertRaises(self.CreateError):
            self.Type.update(row, self._json({
                "scoring_mode": "dynamic",
                "initial": 100,
                "minimum": 10,
                "decay": 0,
            }))
        updated = self.Type.update(row, self._json({
            "scoring_mode": "dynamic",
            "initial": 400,
            "minimum": 50,
            "decay": 25,
            "function": "linear",
            "latitude": 1,
            "longitude": 2,
        }))
        self.assertEqual(updated.scoring_mode, "dynamic")
        self.assertEqual(updated.value, 400)
        self.assertEqual(updated.function, "linear")


if __name__ == "__main__":
    unittest.main()
