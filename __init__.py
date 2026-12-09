# Thanks to https://github.com/MBAY-Clement for identifying several bugs
# and suggesting improvements via PR review.
# Unified from the static geo type and the feat/dynamic-geo scoring type.

from flask import Blueprint
from CTFd.models import Challenges, Solves, Fails, db
from CTFd.plugins import register_plugin_assets_directory, register_plugin_script, register_plugin_stylesheet, register_admin_plugin_stylesheet, register_admin_plugin_script
from CTFd.plugins.challenges import CHALLENGE_CLASSES, BaseChallenge, ChallengeResponse
from CTFd.utils.user import get_ip
from CTFd.utils.decorators import authed_only
from CTFd.plugins.migrations import upgrade
import json

from sqlalchemy import true as sql_true

from CTFd.exceptions.challenges import ChallengeCreateException

from .decay import DECAY_FUNCTIONS, logarithmic
from .logic import is_correct, parse_bool, parse_scoring_mode, point_in_polygon, haversine_meters


class GeoChallenge(Challenges):
    """One geo challenge. Scoring is static or dynamic, chosen per challenge."""

    __tablename__ = "geo_challenge"
    __mapper_args__ = {"polymorphic_identity": "geo"}
    id = db.Column(
        db.Integer, db.ForeignKey("challenges.id", ondelete="CASCADE"), primary_key=True
    )
    latitude = db.Column(db.Numeric(12, 10), server_default="0")
    longitude = db.Column(db.Numeric(13, 10), server_default="0")
    tolerance_radius = db.Column(db.Numeric(10, 2), server_default="10")
    # JSON array of [lat, lng]. When set, grading uses point-in-polygon.
    polygon = db.Column(db.Text)
    # Players may type latitude/longitude. Search and map click always work.
    allow_manual_coords = db.Column(db.Boolean, nullable=False, default=True, server_default=sql_true())
    # "static" keeps value fixed. "dynamic" decays value like CTFd's dynamic type.
    scoring_mode = db.Column(db.String(16), nullable=False, default="static", server_default="static")
    # Prefixed: CTFd >= 3.8 also has initial/minimum/decay/function on `challenges`.
    dynamic_initial = db.Column(db.Integer, default=0)
    dynamic_minimum = db.Column(db.Integer, default=0)
    dynamic_decay = db.Column(db.Integer, default=0)
    dynamic_function = db.Column(db.String(32), default="logarithmic")

    @property
    def initial(self):
        return self.dynamic_initial

    @initial.setter
    def initial(self, initial_value):
        if initial_value in (None, ""):
            self.dynamic_initial = 0
        else:
            self.dynamic_initial = int(float(initial_value))

    @property
    def minimum(self):
        return self.dynamic_minimum

    @minimum.setter
    def minimum(self, minimum_value):
        if minimum_value in (None, ""):
            self.dynamic_minimum = 0
        else:
            self.dynamic_minimum = int(float(minimum_value))

    @property
    def decay(self):
        return self.dynamic_decay

    @decay.setter
    def decay(self, decay_value):
        if decay_value in (None, ""):
            self.dynamic_decay = 0
        else:
            self.dynamic_decay = int(float(decay_value))

    @property
    def function(self):
        # Returning a real decay name makes CTFd >= 3.8 treat the row as dynamic.
        # Static challenges must not, or core will decay a fixed value.
        if (self.scoring_mode or "static") != "dynamic":
            return "static"
        if self.dynamic_function in DECAY_FUNCTIONS:
            return self.dynamic_function
        return "logarithmic"

    @function.setter
    def function(self, function_value):
        if function_value in DECAY_FUNCTIONS:
            self.dynamic_function = function_value

    def __init__(self, *args, **kwargs):
        kwargs.pop("geo_mode", None)
        for key in list(kwargs):
            if "leaflet" in key.lower() or "layer" in key.lower():
                kwargs.pop(key, None)

        kwargs["allow_manual_coords"] = parse_bool(
            kwargs.get("allow_manual_coords", True), default=True
        )
        scoring_mode = parse_scoring_mode(kwargs.get("scoring_mode", "static"))
        kwargs["scoring_mode"] = scoring_mode

        initial = kwargs.pop("initial", None)
        minimum = kwargs.pop("minimum", None)
        decay = kwargs.pop("decay", None)
        function = kwargs.pop("function", None)

        if scoring_mode == "dynamic":
            parsed = {}
            for name, raw in (("initial", initial), ("minimum", minimum), ("decay", decay)):
                if raw in (None, ""):
                    raise ChallengeCreateException(f"Missing {name} value for challenge")
                try:
                    parsed[name] = int(float(raw))
                except (ValueError, TypeError):
                    raise ChallengeCreateException(f"Invalid input for '{name}'")
            kwargs["dynamic_initial"] = parsed["initial"]
            kwargs["dynamic_minimum"] = parsed["minimum"]
            kwargs["dynamic_decay"] = parsed["decay"]
            kwargs["dynamic_function"] = function if function in DECAY_FUNCTIONS else "logarithmic"
            kwargs["value"] = parsed["initial"]
        else:
            for column, raw in (
                ("dynamic_initial", initial),
                ("dynamic_minimum", minimum),
                ("dynamic_decay", decay),
            ):
                if raw not in (None, ""):
                    try:
                        kwargs[column] = int(float(raw))
                    except (ValueError, TypeError):
                        pass
            if function in DECAY_FUNCTIONS:
                kwargs["dynamic_function"] = function

        if kwargs.get("latitude") in (None, ""):
            kwargs["latitude"] = 0
        if kwargs.get("longitude") in (None, ""):
            kwargs["longitude"] = 0
        if kwargs.get("tolerance_radius") in (None, ""):
            kwargs["tolerance_radius"] = 10
        if not kwargs.get("polygon"):
            kwargs["polygon"] = None

        super().__init__(**kwargs)


class GeoChallengeType(BaseChallenge):
    id = "geo"
    name = "geo"
    templates = {
        "create": "/plugins/ctfd_geo/assets/create.html",
        "update": "/plugins/ctfd_geo/assets/update.html",
        "view": "/plugins/ctfd_geo/assets/view.html",
    }
    scripts = {
        "create": "/plugins/ctfd_geo/assets/create.js",
        "update": "/plugins/ctfd_geo/assets/update.js",
        "view": "/plugins/ctfd_geo/assets/view.js",
    }
    route = "/plugins/ctfd_geo/assets/"
    blueprint = Blueprint(
        "ctfd_geo",
        __name__,
        template_folder="templates",
        static_folder="assets",
    )
    challenge_model = GeoChallenge

    @classmethod
    def read(cls, challenge):
        data = super().read(challenge)
        data["tolerance_radius"] = float(challenge.tolerance_radius or 10)
        # Never send the polygon geometry itself. It is the answer.
        data["polygon_mode"] = bool(challenge.polygon)
        data["allow_manual_coords"] = bool(challenge.allow_manual_coords)
        data["scoring_mode"] = challenge.scoring_mode or "static"
        data.pop("latitude", None)
        data.pop("longitude", None)
        data.pop("polygon", None)
        if data["scoring_mode"] == "dynamic":
            data.update(
                {
                    "initial": challenge.initial,
                    "decay": challenge.decay,
                    "minimum": challenge.minimum,
                    "function": challenge.dynamic_function or "logarithmic",
                }
            )
        return data

    @staticmethod
    def point_in_polygon(lat, lon, vertices):
        return point_in_polygon(lat, lon, vertices)

    @classmethod
    def calculate_distance(cls, lat1, lon1, lat2, lon2):
        return haversine_meters(lat1, lon1, lat2, lon2)

    @classmethod
    def attempt(cls, challenge, request):
        data = request.form or request.get_json()

        try:
            user_lat = float(data.get("latitude"))
            user_lon = float(data.get("longitude"))
        except (ValueError, TypeError):
            return ChallengeResponse(
                status="incorrect",
                message="Invalid coordinates submitted"
            )

        if not (-90 <= user_lat <= 90) or not (-180 <= user_lon <= 180):
            return ChallengeResponse(
                status="incorrect",
                message="Invalid coordinates submitted"
            )

        if is_correct(
            user_lat,
            user_lon,
            challenge.latitude,
            challenge.longitude,
            challenge.tolerance_radius or 0,
            challenge.polygon,
        ):
            return ChallengeResponse(
                status="correct",
                message="Correct! You found the location!"
            )

        return ChallengeResponse(
            status="incorrect",
            message="Incorrect location. Try again!"
        )

    @classmethod
    def format_submission(cls, submission_value):
        try:
            if submission_value.startswith("lat:") and ",lon:" in submission_value:
                parts = submission_value.split(",lon:")
                lat_part = parts[0].replace("lat:", "")
                lon_part = parts[1]
                try:
                    lat = float(lat_part)
                    lon = float(lon_part)
                    return f"📍 Latitude: {lat:.6f}, Longitude: {lon:.6f}"
                except ValueError:
                    return f"📍 {submission_value}"
            return f"📍 {submission_value}"
        except Exception:
            return submission_value

    @classmethod
    def _coords_from_request(cls, request):
        data = request.form or request.get_json()
        try:
            lat = float(data.get("latitude", 0))
            lon = float(data.get("longitude", 0))
        except (ValueError, TypeError):
            lat = 0.0
            lon = 0.0
        return lat, lon

    @classmethod
    def solve(cls, user, team, challenge, request):
        lat, lon = cls._coords_from_request(request)
        solve = Solves(
            user_id=user.id,
            team_id=team.id if team else None,
            challenge_id=challenge.id,
            ip=get_ip(request),
            provided=f"lat:{lat},lon:{lon}"
        )
        db.session.add(solve)
        db.session.commit()
        if (challenge.scoring_mode or "static") == "dynamic":
            cls.calculate_value(challenge)

    @classmethod
    def fail(cls, user, team, challenge, request):
        lat, lon = cls._coords_from_request(request)
        fail = Fails(
            user_id=user.id,
            team_id=team.id if team else None,
            challenge_id=challenge.id,
            ip=get_ip(request),
            provided=f"lat:{lat},lon:{lon}"
        )
        db.session.add(fail)
        db.session.commit()

    @classmethod
    def calculate_value(cls, challenge):
        f = DECAY_FUNCTIONS.get(challenge.dynamic_function or challenge.function, logarithmic)
        challenge.value = f(challenge)
        db.session.commit()
        return challenge

    @classmethod
    def update(cls, challenge, request):
        data = dict(request.form or request.get_json() or {})
        data.pop("geo_mode", None)
        for key in list(data):
            if "leaflet" in key.lower() or "layer" in key.lower():
                data.pop(key, None)

        if "allow_manual_coords" in data:
            data["allow_manual_coords"] = parse_bool(data["allow_manual_coords"], default=True)
        if "scoring_mode" in data:
            data["scoring_mode"] = parse_scoring_mode(data["scoring_mode"])

        scoring_mode = data.get("scoring_mode", challenge.scoring_mode or "static")

        for attr in ("initial", "minimum", "decay", "value"):
            if attr in data and data[attr] not in (None, ""):
                try:
                    data[attr] = float(data[attr])
                except (ValueError, TypeError):
                    raise ChallengeCreateException(f"Invalid input for '{attr}'")

        if scoring_mode == "dynamic":
            # The displayed current value is not editable. Recalculate after save.
            data.pop("value", None)
            for attr in ("initial", "minimum", "decay"):
                if data.get(attr) in (None, ""):
                    raise ChallengeCreateException(f"Missing {attr} value for challenge")
            if data.get("function") not in DECAY_FUNCTIONS:
                data["function"] = challenge.dynamic_function or "logarithmic"
        else:
            if data.get("value") in (None, ""):
                data.pop("value", None)
            data.pop("function", None)

        for attr, value in data.items():
            setattr(challenge, attr, value)

        if (challenge.scoring_mode or "static") == "dynamic":
            if challenge.dynamic_function not in DECAY_FUNCTIONS:
                challenge.dynamic_function = "logarithmic"
            return cls.calculate_value(challenge)

        db.session.commit()
        return challenge


def load(app):
    upgrade(plugin_name="ctfd_geo")
    app.db.create_all()

    @app.route("/plugins/ctfd_geo/api/format-submission", methods=["POST"])
    @authed_only
    def format_geo_submission():
        try:
            from flask import request, jsonify

            data = request.get_json()
            if not data or "submission" not in data:
                return jsonify({"success": False, "error": "No submission provided"}), 400

            formatted = GeoChallengeType.format_submission(data["submission"])
            return jsonify({"success": True, "formatted": formatted})
        except Exception as e:
            return jsonify({"success": False, "error": str(e)}), 500

    register_plugin_stylesheet("/plugins/ctfd_geo/assets/leaflet/leaflet.css")
    register_plugin_script("/plugins/ctfd_geo/assets/leaflet/leaflet.js")
    register_admin_plugin_stylesheet("/plugins/ctfd_geo/assets/leaflet/leaflet.css")
    register_admin_plugin_script("/plugins/ctfd_geo/assets/leaflet/leaflet.js")

    register_plugin_stylesheet("/plugins/ctfd_geo/assets/geocoder/Control.Geocoder.css")
    register_plugin_script("/plugins/ctfd_geo/assets/geocoder/Control.Geocoder.js")
    register_admin_plugin_stylesheet("/plugins/ctfd_geo/assets/geocoder/Control.Geocoder.css")
    register_admin_plugin_script("/plugins/ctfd_geo/assets/geocoder/Control.Geocoder.js")

    register_admin_plugin_stylesheet("/plugins/ctfd_geo/assets/draw/leaflet.draw.css")
    register_admin_plugin_script("/plugins/ctfd_geo/assets/draw/leaflet.draw.js")

    register_plugin_script("/plugins/ctfd_geo/assets/view.js")

    @app.route("/plugins/ctfd_geo/geo_link.js")
    def geo_link_script():
        return """
        document.addEventListener('DOMContentLoaded', function() {
            function processElement(el) {
                if (el.hasAttribute('data-processed')) return;
                var text = el.innerText || '';
                var match = text.match(/^lat:([\\-\\d.]+),lon:([\\-\\d.]+)$/);
                if (match) {
                    var lat = match[1];
                    var lon = match[2];
                    var url = 'https://www.openstreetmap.org/?mlat=' + lat + '&mlon=' + lon + '&zoom=15';
                    var originalText = el.innerHTML;
                    el.innerHTML = '<a href="' + url + '" target="_blank">' + originalText + '</a>';
                    el.setAttribute('data-processed', 'true');
                }
            }

            document.querySelectorAll('pre, td').forEach(processElement);

            var observer = new MutationObserver(function(mutations) {
                mutations.forEach(function(mutation) {
                    mutation.addedNodes.forEach(function(node) {
                        if (node.nodeType !== 1) return;
                        if (node.matches && node.matches('pre, td')) {
                            processElement(node);
                        }
                        if (node.querySelectorAll) {
                            node.querySelectorAll('pre, td').forEach(processElement);
                        }
                    });
                });
            });
            observer.observe(document.body, { childList: true, subtree: true });
        });
        """, 200, {"Content-Type": "application/javascript"}

    register_plugin_script("/plugins/ctfd_geo/geo_link.js")
    register_admin_plugin_script("/plugins/ctfd_geo/geo_link.js")
    register_plugin_script("/plugins/ctfd_geo/assets/i18n.js")

    register_plugin_assets_directory(
        app, base_path="/plugins/ctfd_geo/assets/"
    )

    app.register_blueprint(GeoChallengeType.blueprint)
    CHALLENGE_CLASSES["geo"] = GeoChallengeType
