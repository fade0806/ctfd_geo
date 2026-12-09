"""Pure scoring and grading helpers. No CTFd imports, so they can be tested alone."""
import json
import math


def parse_bool(value, default=True):
    """Form values arrive as strings. The string "false" must not become True."""
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def parse_scoring_mode(value):
    mode = str(value or "static").strip().lower()
    if mode in ("static", "dynamic"):
        return mode
    return "static"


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
    inside = False
    n = len(vertices) if vertices else 0
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        yi, xi = vertices[i][0], vertices[i][1]
        yj, xj = vertices[j][0], vertices[j][1]
        if ((yi > lat) != (yj > lat)) and (
            lon < (xj - xi) * (lat - yi) / (yj - yi) + xi
        ):
            inside = not inside
        j = i
    return inside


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
    if polygon:
        if isinstance(polygon, str):
            try:
                vertices = json.loads(polygon)
            except (ValueError, TypeError):
                return False
        else:
            vertices = polygon
        return point_in_polygon(user_lat, user_lon, vertices)

    distance = haversine_meters(
        float(latitude), float(longitude), float(user_lat), float(user_lon)
    )
    return distance <= float(tolerance_radius)
