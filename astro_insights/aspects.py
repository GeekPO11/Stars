"""
Aspect detection engine.
Handles the shortest-arc problem, applying/separating determination,
and orb adjustments for minor bodies.
"""
from .config import ASPECTS, MINOR_PLANET_IDS, MINOR_ORB_FACTOR
from .models import Aspect, PlanetPosition


def angular_difference(lon1: float, lon2: float) -> float:
    """Shortest arc between two ecliptic longitudes. Returns [0, 180]."""
    diff = abs(lon1 - lon2) % 360
    if diff > 180:
        diff = 360 - diff
    return diff


def signed_arc(lon1: float, lon2: float) -> float:
    """
    Signed arc from lon1 to lon2 in [-180, 180].
    Positive means lon2 is ahead of lon1 (counterclockwise).
    """
    diff = (lon2 - lon1) % 360
    if diff > 180:
        diff -= 360
    return diff


def is_applying(p1: PlanetPosition, p2: PlanetPosition, exact_angle: float) -> bool:
    """
    An aspect is applying when the planets are moving toward exact.
    Logic: the current arc minus the ideal angle gives the residual.
    The rate of change of that residual is (speed2 - speed1).
    Applying when residual and rate have opposite signs (residual shrinking).
    """
    arc = signed_arc(p1.longitude, p2.longitude)
    residual = arc - exact_angle
    rate = p2.longitude_speed - p1.longitude_speed
    return (residual * rate) < 0


def _orb_limit(p1_id: int, p2_id: int, aspect_name: str) -> float:
    base_orb = ASPECTS[aspect_name][1]
    if p1_id in MINOR_PLANET_IDS or p2_id in MINOR_PLANET_IDS:
        return base_orb * MINOR_ORB_FACTOR
    return base_orb


def find_aspects(positions: list) -> list:
    """
    Find all aspects between a list of PlanetPosition objects.
    Returns list of Aspect sorted by tightest orb first.
    """
    result = []
    n = len(positions)
    for i in range(n):
        for j in range(i + 1, n):
            p1, p2 = positions[i], positions[j]
            diff = angular_difference(p1.longitude, p2.longitude)
            for asp_name, (ideal_angle, _) in ASPECTS.items():
                orb = _orb_limit(p1.planet_id, p2.planet_id, asp_name)
                actual_orb = abs(diff - ideal_angle)
                if actual_orb <= orb:
                    applying = is_applying(p1, p2, ideal_angle)
                    strength = (
                        "Exact" if actual_orb < 1 else
                        "Close" if actual_orb < 3 else
                        "Wide"
                    )
                    result.append(Aspect(
                        planet1_name=p1.planet_name,
                        planet2_name=p2.planet_name,
                        planet1_lon=p1.longitude,
                        planet2_lon=p2.longitude,
                        aspect_type=asp_name,
                        exact_angle=ideal_angle,
                        actual_orb=round(actual_orb, 3),
                        applying=applying,
                        strength=strength,
                    ))
    result.sort(key=lambda a: a.actual_orb)
    return result


def aspects_to_natal(transiting: list, natal: list) -> list:
    """
    Find aspects between transiting planets and natal planet positions.
    Natal planets are treated as fixed points (speed=0 for applying logic).
    Returns list of Aspect with planet names prefixed "T." and "N.".
    """
    result = []
    for tp in transiting:
        for np_ in natal:
            diff = angular_difference(tp.longitude, np_.longitude)
            for asp_name, (ideal_angle, _) in ASPECTS.items():
                orb = _orb_limit(tp.planet_id, np_.planet_id, asp_name)
                actual_orb = abs(diff - ideal_angle)
                if actual_orb <= orb:
                    # Applying: transiting planet moving toward natal point.
                    # rate = d(arc)/dt = natal_speed - transit_speed = 0 - tp.speed
                    # Applying when residual * rate < 0  →  residual * (-tp.speed) < 0
                    #  →  (residual * tp.longitude_speed) > 0
                    arc = signed_arc(tp.longitude, np_.longitude)
                    residual = arc - ideal_angle
                    applying = (residual * tp.longitude_speed) > 0
                    strength = (
                        "Exact" if actual_orb < 1 else
                        "Close" if actual_orb < 3 else
                        "Wide"
                    )
                    result.append(Aspect(
                        planet1_name=f"T.{tp.planet_name}",
                        planet2_name=f"N.{np_.planet_name}",
                        planet1_lon=tp.longitude,
                        planet2_lon=np_.longitude,
                        aspect_type=asp_name,
                        exact_angle=ideal_angle,
                        actual_orb=round(actual_orb, 3),
                        applying=applying,
                        strength=strength,
                    ))
    result.sort(key=lambda a: a.actual_orb)
    return result
