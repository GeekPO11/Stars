"""
Assembles the DailySnapshot from all calculated data.
"""
from datetime import datetime, timezone
from typing import Optional

from .aspects import find_aspects
from .config import PLANETS
from .ephemeris import (
    datetime_to_jd,
    get_next_eclipse,
    get_planet_position,
    get_houses,
    init_swe,
    jd_to_datetime,
)
from .moon_tracker import compute_full_moon_phase
from .models import DailySnapshot, UserProfile


def build_daily_snapshot(
    target_dt: datetime,
    profile: Optional[UserProfile] = None,
    ephe_path: Optional[str] = None,
) -> DailySnapshot:
    """
    Build a complete DailySnapshot for the given UTC datetime.
    If profile is provided, uses observer location for houses and rise/set.
    """
    if ephe_path:
        init_swe(ephe_path)

    jd = datetime_to_jd(target_dt)
    planet_ids = list(PLANETS.values())

    # Houses (requires observer location)
    houses = None
    house_cusps = None
    if profile and not profile.time_uncertain:
        try:
            houses = get_houses(jd, profile.observer_lat, profile.observer_lon, profile.house_system)
            house_cusps = houses.house_cusps
        except Exception:
            pass

    # Planet positions
    positions = [get_planet_position(jd, pid, house_cusps) for pid in planet_ids]

    # Current aspects
    aspects = find_aspects(positions)

    # Moon phase + void-of-course
    moon_phase = compute_full_moon_phase(jd)

    # Retrograde planets
    retro = [p.planet_name for p in positions if p.is_retrograde]

    # Sign ingresses today (scan the target day in 1-hour steps)
    ingresses_today = _find_ingresses_in_day(target_dt, planet_ids)

    # Next eclipses
    solar_ecl = get_next_eclipse(jd, solar=True)
    lunar_ecl = get_next_eclipse(jd, solar=False)

    return DailySnapshot(
        date_utc=target_dt.strftime("%Y-%m-%d %H:%M UTC"),
        julian_day=jd,
        planets=positions,
        aspects=aspects,
        moon_phase=moon_phase,
        houses=houses,
        retrograde_planets=retro,
        ingresses_today=ingresses_today,
        next_solar_eclipse=solar_ecl,
        next_lunar_eclipse=lunar_ecl,
    )


def _find_ingresses_in_day(target_dt: datetime, planet_ids: list) -> list:
    """Scan every hour of the target day for planet sign changes."""
    day_start = target_dt.replace(hour=0, minute=0, second=0, microsecond=0)
    ingresses = []
    prev_signs: dict = {}

    for h in range(25):  # 0..24 gives the full day + next midnight
        dt = day_start.replace(hour=0) if h == 0 else day_start
        from datetime import timedelta
        dt = day_start + timedelta(hours=h)
        jd = datetime_to_jd(dt)
        for pid in planet_ids:
            p = get_planet_position(jd, pid)
            if pid in prev_signs and prev_signs[pid] != p.sign:
                ingresses.append(
                    f"{p.planet_name} enters {p.sign} at {dt.strftime('%H:%M')} UTC"
                )
            prev_signs[pid] = p.sign

    return ingresses
