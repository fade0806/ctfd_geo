"""Pure scoring, validation, and grading helpers. No CTFd imports."""
import json
import math
import re

MAX_SCORE = 1_000_000
MAX_TOLERANCE_METERS = 20_000_000
MAX_POLYGON_VERTICES = 200
MAX_POLYGON_CHARS = 50_000
_SUBMISSION_RE = re.compile(r"^lat:(-?\d+(?:\.\d+)?),lon:(-?\d+(?:\.\d+)?)$")


def parse_bool(value, default=True):
    """Form values arrive as strings. The string "false" must not become True."""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return default
        return value != 0
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def parse_scoring_mode(value):
    mode = str(value or "static").strip().lower()
    if mode in ("static", "dynamic"):
        return mode
    return "static"


def finite_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def validate_lat_lon(lat, lon):
    lat = finite_float(lat)
    lon = finite_float(lon)
    if lat is None or lon is None:
        return None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None
    return lat, lon


def validate_tolerance(value):
    number = finite_float(value)
    if number is None or number < 0 or number > MAX_TOLERANCE_METERS:
        return None
    return number


def validate_score(value, minimum=0):
    number = finite_float(value)
    if number is None:
        return None
    integer = int(round(number))
    if abs(number - integer) > 1e-6:
        return None
    if integer < minimum or integer > MAX_SCORE:
        return None
    return integer


def normalize_polygon(raw):
    """Return a canonical JSON string, or None when no polygon was sent.

    Raises ValueError on malformed input. The stored value is rebuilt from
    checked numbers, so a payload cannot smuggle HTML or extra keys.
    """
    if raw in (None, "", "null"):
        return None
    if isinstance(raw, str):
        if len(raw) > MAX_POLYGON_CHARS:
            raise ValueError("Polygon is too large")
        try:
            raw = json.loads(raw)
        except (ValueError, TypeError):
            raise ValueError("Polygon is not valid JSON")
    if not isinstance(raw, list):
        raise ValueError("Polygon must be a list of points")
    if len(raw) < 3:
        raise ValueError("Polygon needs at least 3 points")
    if len(raw) > MAX_POLYGON_VERTICES:
        raise ValueError("Polygon has too many points")
    cleaned = []
    for point in raw:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("Polygon point is invalid")
        coords = validate_lat_lon(point[0], point[1])
        if coords is None:
            raise ValueError("Polygon point is out of range")
        cleaned.append([coords[0], coords[1]])
    return json.dumps(cleaned, separators=(",", ":"))


def haversine_meters(lat1, lon1, lat2, lon2):
    """Distance between two WGS84 points in meters."""
    radius = 6371e3
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    )
    return radius * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def point_in_polygon(lat, lon, vertices):
    """Ray-casting test. `vertices` is a list of [lat, lng] pairs."""
    try:
        lat = finite_float(lat)
        lon = finite_float(lon)
        if lat is None or lon is None or not vertices:
            return False
        n = len(vertices)
        if n < 3 or n > MAX_POLYGON_VERTICES:
            return False
        inside = False
        j = n - 1
        for i in range(n):
            yi = finite_float(vertices[i][0])
            xi = finite_float(vertices[i][1])
            yj = finite_float(vertices[j][0])
            xj = finite_float(vertices[j][1])
            if None in (yi, xi, yj, xj):
                return False
            if ((yi > lat) != (yj > lat)) and (
                lon < (xj - xi) * (lat - yi) / (yj - yi) + xi
            ):
                inside = not inside
            j = i
        return inside
    except (TypeError, ValueError, IndexError, ZeroDivisionError, OverflowError):
        return False


def linear_value(initial, decay, minimum, solve_count):
    """CTFd linear decay. The first solve is worth the full initial value."""
    if solve_count:
        solve_count -= 1
    value = math.ceil(initial - (decay * solve_count))
    if value < minimum:
        return minimum
    return value


def logarithmic_value(initial, decay, minimum, solve_count):
    """CTFd logarithmic decay. A decay of 0 is treated as 1."""
    if solve_count:
        solve_count -= 1
    if not decay:
        decay = 1
    value = math.ceil(
        ((minimum - initial) / (decay ** 2)) * (solve_count ** 2) + initial
    )
    if value < minimum:
        return minimum
    return value


def is_correct(user_lat, user_lon, latitude, longitude, tolerance_radius, polygon):
    """True when the guess is inside the polygon, or within the tolerance radius."""
    try:
        guess = validate_lat_lon(user_lat, user_lon)
        if guess is None:
            return False
        if polygon:
            if isinstance(polygon, str):
                if len(polygon) > MAX_POLYGON_CHARS:
                    return False
                try:
                    vertices = json.loads(polygon)
                except (ValueError, TypeError):
                    return False
            else:
                vertices = polygon
            return point_in_polygon(guess[0], guess[1], vertices)

        target = validate_lat_lon(latitude, longitude)
        tolerance = validate_tolerance(tolerance_radius)
        if target is None or tolerance is None:
            return False
        distance = haversine_meters(target[0], target[1], guess[0], guess[1])
        return distance <= tolerance
    except (TypeError, ValueError, OverflowError):
        return False


def format_coordinate_submission(submission_value):
    """Render a stored lat,lon submission. Never echoes the raw input."""
    if not isinstance(submission_value, str) or len(submission_value) > 80:
        return "Invalid submission"
    match = _SUBMISSION_RE.match(submission_value.strip())
    if not match:
        return "Invalid submission"
    coords = validate_lat_lon(match.group(1), match.group(2))
    if coords is None:
        return "Invalid submission"
    return f"Latitude: {coords[0]:.6f}, Longitude: {coords[1]:.6f}"


def submission_text(lat, lon):
    coords = validate_lat_lon(lat, lon)
    if coords is None:
        return "lat:0.000000,lon:0.000000"
    return f"lat:{coords[0]:.6f},lon:{coords[1]:.6f}"
