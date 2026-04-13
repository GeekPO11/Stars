"""
14-day forecast engine.
Scans forward in 6-hour steps to detect:
  - Aspect perfections (exact aspects between transiting planets)
  - Transit-to-natal aspect perfections
  - Sign ingresses
  - Retrograde / direct stations
"""
from typing import Optional

from .config import ASPECTS, PLANETS
from .aspects import angular_difference
from .ephemeris import get_planet_position, jd_to_datetime
from .models import FourteenDayForecast, PlanetPosition, TransitEvent

FORECAST_DAYS = 14
SCAN_STEP_HOURS = 6          # 4 samples per day
PERFECTION_ORB = 0.5         # degrees: aspect counted as "exact" when orb < this


def build_fourteen_day_forecast(
    start_jd: float,
    natal_planets: Optional[list] = None,
) -> FourteenDayForecast:
    """
    Scan 14 days from start_jd at 6-hour intervals.
    Returns FourteenDayForecast with events, ingresses, and stations.
    """
    planet_ids = list(PLANETS.values())
    events: list[TransitEvent] = []
    ingresses = []
    retro_stations = []
    direct_stations = []

    step = SCAN_STEP_HOURS / 24.0
    n_steps = int(FORECAST_DAYS / step)

    prev_state: dict = {}

    for i in range(n_steps):
        jd = start_jd + i * step
        positions = {pid: get_planet_position(jd, pid) for pid in planet_ids}

        for pid in planet_ids:
            p = positions[pid]
            sign_key  = f"sign_{pid}"
            retro_key = f"retro_{pid}"

            # Ingress detection
            if sign_key in prev_state and prev_state[sign_key] != p.sign:
                ingresses.append({
                    "planet":     p.planet_name,
                    "from_sign":  prev_state[sign_key],
                    "to_sign":    p.sign,
                    "date_utc":   jd_to_datetime(jd).strftime("%Y-%m-%d %H:%M UTC"),
                    "days_away":  int(jd - start_jd),
                })

            # Station detection
            if retro_key in prev_state:
                was_retro = prev_state[retro_key]
                if was_retro and not p.is_retrograde:
                    direct_stations.append({
                        "planet":    p.planet_name,
                        "longitude": round(p.longitude, 2),
                        "sign":      p.sign,
                        "date_utc":  jd_to_datetime(jd).strftime("%Y-%m-%d %H:%M UTC"),
                        "days_away": int(jd - start_jd),
                    })
                elif not was_retro and p.is_retrograde:
                    retro_stations.append({
                        "planet":    p.planet_name,
                        "longitude": round(p.longitude, 2),
                        "sign":      p.sign,
                        "date_utc":  jd_to_datetime(jd).strftime("%Y-%m-%d %H:%M UTC"),
                        "days_away": int(jd - start_jd),
                    })

            prev_state[sign_key]  = p.sign
            prev_state[retro_key] = p.is_retrograde

        # Transit-to-transit aspect perfections
        pos_list = list(positions.values())
        for ii in range(len(pos_list)):
            for jj in range(ii + 1, len(pos_list)):
                _check_perfection(
                    jd, pos_list[ii], pos_list[jj],
                    prev_state, events, start_jd,
                    label1="T.", label2="T.",
                )

        # Transit-to-natal aspect perfections
        if natal_planets:
            for tp in pos_list:
                for np_ in natal_planets:
                    _check_perfection(
                        jd, tp, np_,
                        prev_state, events, start_jd,
                        label1="T.", label2="N.",
                    )

    start_dt = jd_to_datetime(start_jd)
    end_dt   = jd_to_datetime(start_jd + FORECAST_DAYS)

    # Deduplicate: keep only the tightest-orb event per (p1, p2, aspect) pair
    events = _deduplicate_events(events)

    return FourteenDayForecast(
        start_date=start_dt.strftime("%Y-%m-%d"),
        end_date=end_dt.strftime("%Y-%m-%d"),
        events=events,
        ingresses=ingresses,
        station_retrogrades=retro_stations,
        station_directs=direct_stations,
    )


def _deduplicate_events(events: list) -> list:
    """
    For each unique (transiting_planet, natal_planet, aspect_type) combination,
    keep only the event with the smallest orb. Prevents duplicates when an
    aspect stays within the perfection threshold for multiple scan steps.
    """
    best: dict = {}
    for ev in events:
        key = (ev.transiting_planet, ev.natal_planet_or_point, ev.aspect_type)
        if key not in best or ev.orb_at_date < best[key].orb_at_date:
            best[key] = ev
    return sorted(best.values(), key=lambda e: e.transit_jd)


def _check_perfection(
    jd: float,
    p1: PlanetPosition,
    p2: PlanetPosition,
    prev_state: dict,
    events: list,
    start_jd: float,
    label1: str,
    label2: str,
) -> None:
    """
    Track per-pair orb across steps. When orb was decreasing and now
    increases (local minimum < PERFECTION_ORB), record as exact aspect.
    """
    diff = angular_difference(p1.longitude, p2.longitude)
    for asp_name, (ideal_angle, max_orb) in ASPECTS.items():
        orb = abs(diff - ideal_angle)
        if orb > max_orb:
            continue
        key = f"orb_{label1}{p1.planet_id}_{label2}{p2.planet_id}_{asp_name}"
        if key in prev_state:
            prev_orb = prev_state[key]
            if prev_orb < orb and prev_orb < PERFECTION_ORB:
                events.append(TransitEvent(
                    transit_date_utc=jd_to_datetime(jd).strftime("%Y-%m-%d %H:%M UTC"),
                    transit_jd=jd,
                    transiting_planet=f"{label1}{p1.planet_name}",
                    natal_planet_or_point=f"{label2}{p2.planet_name}",
                    aspect_type=asp_name,
                    orb_at_date=round(prev_orb, 3),
                    is_exact=(prev_orb < PERFECTION_ORB),
                    days_from_today=int(jd - start_jd),
                ))
        prev_state[key] = orb
