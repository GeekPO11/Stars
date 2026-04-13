"""
Moon phase tracker and void-of-course calculator.

Void-of-course (VOC): Moon makes no more major aspects to any planet
before it changes signs. During VOC, new beginnings tend to go nowhere.
"""
import swisseph as swe
from typing import Optional

from .config import ASPECTS, CALC_FLAGS, PLANETS
from .ephemeris import get_moon_phase_raw, get_planet_position, jd_to_datetime
from .aspects import angular_difference
from .models import MoonPhase, PlanetPosition

MOON_ID = 1
_SCAN_STEP_MIN = 10          # minutes between scan steps for ingress detection
_VOC_SCAN_STEP_MIN = 30      # minutes between steps when scanning for last aspect
_BISECT_PRECISION_SEC = 60   # bisect ingress to within 1 minute


def _moon_sign_index(jd: float) -> int:
    pos = get_planet_position(jd, MOON_ID)
    return int(pos.longitude / 30) % 12


def find_next_sign_ingress_jd(start_jd: float) -> float:
    """
    Scan forward until Moon crosses a sign boundary.
    Returns the JD of that crossing (bisected to ~1-minute precision).
    Moon moves ~0.5°/hr so a 10-min step safely catches all ingresses.
    """
    step = _SCAN_STEP_MIN / (24 * 60)
    orig_sign = _moon_sign_index(start_jd)
    jd = start_jd + step
    while True:
        if _moon_sign_index(jd) != orig_sign:
            return _bisect_sign_change(jd - step, jd, orig_sign)
        jd += step


def _bisect_sign_change(jd_before: float, jd_after: float, orig_sign: int) -> float:
    precision = _BISECT_PRECISION_SEC / (24 * 3600)
    while (jd_after - jd_before) > precision:
        mid = (jd_before + jd_after) / 2
        if _moon_sign_index(mid) == orig_sign:
            jd_before = mid
        else:
            jd_after = mid
    return jd_after


def find_last_moon_aspect_before_ingress(
    start_jd: float,
    ingress_jd: float,
) -> Optional[float]:
    """
    Scan the window [start_jd, ingress_jd] in 30-minute steps.
    Find the latest time when Moon is within 0.5° orb of any major aspect
    to any of the main planets. That JD is the VOC start.
    Returns None if Moon is already VOC (no aspects found).
    """
    step = _VOC_SCAN_STEP_MIN / (24 * 60)
    planet_ids = [pid for pid in PLANETS.values() if pid != MOON_ID]
    last_aspect_jd: Optional[float] = None

    jd = ingress_jd - step
    while jd >= start_jd:
        moon = get_planet_position(jd, MOON_ID)
        for pid in planet_ids:
            other = get_planet_position(jd, pid)
            diff = angular_difference(moon.longitude, other.longitude)
            for asp_name, (ideal_angle, _) in ASPECTS.items():
                if abs(diff - ideal_angle) < 0.5:
                    if last_aspect_jd is None or jd > last_aspect_jd:
                        last_aspect_jd = jd
        jd -= step

    return last_aspect_jd


def _find_next_phase_event(start_jd: float, current_angle: float):
    """
    Scan forward to find when the Moon-Sun phase angle next hits a
    major phase boundary (0, 90, 180, 270 degrees).
    Returns (target_jd, phase_name, days_away).
    """
    phase_targets = [
        (0,   "New Moon"),
        (90,  "First Quarter"),
        (180, "Full Moon"),
        (270, "Last Quarter"),
    ]
    for target_angle, name in phase_targets:
        # Angles increase as Moon moves ahead of Sun; wrap at 360
        if target_angle > current_angle:
            target_jd = _bisect_phase_angle(start_jd, target_angle)
            return target_jd, name, target_jd - start_jd

    # All targets are below current_angle → next New Moon (next cycle)
    target_jd = _bisect_phase_angle(start_jd, 360)  # scan for 0° next cycle
    return target_jd, "New Moon", target_jd - start_jd


def _get_phase_angle(jd: float) -> float:
    """Moon-Sun elongation (0-360°): 0=New, 90=First Q, 180=Full, 270=Last Q."""
    sun_lon  = swe.calc_ut(jd, swe.SUN,  CALC_FLAGS)[0][0]
    moon_lon = swe.calc_ut(jd, swe.MOON, CALC_FLAGS)[0][0]
    return (moon_lon - sun_lon) % 360.0


def _bisect_phase_angle(start_jd: float, target_angle: float) -> float:
    """
    Scan forward until Moon-Sun elongation crosses target_angle (0-360°).
    Handles the 360→0 wrap for the New Moon boundary.
    """
    effective_target = target_angle % 360
    step = 0.5  # 0.5-day coarse scan
    jd = start_jd + step
    prev_angle = _get_phase_angle(start_jd)

    for _ in range(120):  # max 60 days search window
        angle = _get_phase_angle(jd)
        crossed = False
        if effective_target < 10:
            # New Moon: detect wrap from ~355° to ~5°
            crossed = prev_angle > 350 and angle < 10
        else:
            crossed = prev_angle < effective_target <= angle
        if crossed:
            lo, hi = jd - step, jd
            for _ in range(30):
                mid = (lo + hi) / 2
                mid_angle = _get_phase_angle(mid)
                if effective_target < 10:
                    # Wrap detection: if mid_angle > 180 we're still before wrap
                    if mid_angle > 180:
                        lo = mid
                    else:
                        hi = mid
                else:
                    if mid_angle < effective_target:
                        lo = mid
                    else:
                        hi = mid
            return (lo + hi) / 2
        prev_angle = angle
        jd += step

    return start_jd + 29.5  # fallback


def compute_full_moon_phase(jd: float) -> MoonPhase:
    """
    Build a complete MoonPhase including:
    - illumination and phase name (from swe_pheno_ut)
    - next phase event (New/First/Full/Last Quarter)
    - void-of-course window
    """
    base = get_moon_phase_raw(jd)

    # Next phase event
    next_jd, next_name, days_away = _find_next_phase_event(jd, base.phase_angle)
    base.next_phase_jd = next_jd
    base.next_phase_name = next_name
    base.days_to_next_phase = round(days_away, 2)

    # Void-of-course
    ingress_jd = find_next_sign_ingress_jd(jd)
    voc_jd = find_last_moon_aspect_before_ingress(jd, ingress_jd)

    if voc_jd is not None and jd >= voc_jd:
        base.is_void_of_course = True
        base.voc_starts_jd = voc_jd
        base.voc_starts_utc = jd_to_datetime(voc_jd).strftime("%b %d %H:%M UTC")
    else:
        base.is_void_of_course = False
        base.voc_starts_jd = voc_jd
        base.voc_starts_utc = (
            jd_to_datetime(voc_jd).strftime("%b %d %H:%M UTC") if voc_jd else None
        )

    base.voc_ends_jd = ingress_jd
    base.voc_ends_utc = jd_to_datetime(ingress_jd).strftime("%b %d %H:%M UTC")

    return base
