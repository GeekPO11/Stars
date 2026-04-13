"""
All Swiss Ephemeris (swe_*) calls are isolated here.
No business logic — only raw astronomical calculations.
"""
import swisseph as swe
from datetime import datetime, timezone
from typing import Optional

from .config import CALC_FLAGS, EPHE_PATH, PLANET_NAMES, SIGNS
from .models import Eclipse, HouseSystem, MoonPhase, PlanetPosition


def init_swe(ephe_path: str = EPHE_PATH) -> None:
    swe.set_ephe_path(ephe_path)


def datetime_to_jd(dt: datetime) -> float:
    """Convert a UTC datetime to Julian Day Number."""
    hour_decimal = dt.hour + dt.minute / 60.0 + dt.second / 3600.0
    return swe.julday(dt.year, dt.month, dt.day, hour_decimal, swe.GREG_CAL)


def jd_to_datetime(jd: float) -> datetime:
    """Convert Julian Day Number to a UTC datetime."""
    y, mo, d, h = swe.revjul(jd, swe.GREG_CAL)
    hour = int(h)
    minute = int((h - hour) * 60)
    second = int(((h - hour) * 60 - minute) * 60)
    second = max(0, min(59, second))
    return datetime(y, mo, d, hour, minute, second, tzinfo=timezone.utc)


def get_planet_position(
    jd: float,
    planet_id: int,
    house_cusps: Optional[list] = None,
) -> PlanetPosition:
    """
    Calculate ecliptic position + speed for a planet at the given Julian Day.
    house_cusps: list of 12 floats (degrees) for house assignment; None = skip.
    """
    xx, ret = swe.calc_ut(jd, planet_id, CALC_FLAGS)
    lon = xx[0]
    sign_index = int(lon / 30) % 12
    sign_name = SIGNS[sign_index]
    sign_deg = lon % 30
    decan = int(sign_deg / 10) + 1
    is_retro = xx[3] < 0
    house = _find_house(lon, house_cusps) if house_cusps else None

    return PlanetPosition(
        planet_id=planet_id,
        planet_name=PLANET_NAMES.get(planet_id, f"Body{planet_id}"),
        longitude=lon,
        latitude=xx[1],
        distance_au=xx[2],
        longitude_speed=xx[3],
        sign=sign_name,
        sign_degree=sign_deg,
        house=house,
        is_retrograde=is_retro,
        decan=decan,
        julian_day=jd,
    )


def _find_house(longitude: float, cusps: list) -> int:
    """
    Return house number 1-12 for an ecliptic longitude.
    Correctly handles the zodiac wrap-around (e.g. H8 spanning 352°→22°).
    cusps[0]=H1 cusp, cusps[11]=H12 cusp (0-indexed, from pyswisseph).
    """
    lon = longitude % 360
    for i in range(12):
        start = cusps[i]
        end   = cusps[(i + 1) % 12]
        if end > start:          # normal segment, no 0° crossing
            if start <= lon < end:
                return i + 1
        else:                    # segment wraps across 0° (e.g. 352° → 22°)
            if lon >= start or lon < end:
                return i + 1
    return 1  # fallback


def get_houses(
    jd: float,
    geo_lat: float,
    geo_lon: float,
    hsys: str = "P",
) -> HouseSystem:
    """
    Calculate house cusps using swe_houses.
    cusps[0] is unused; cusps[1..12] are the house cusps.
    ascmc[0]=Asc, ascmc[1]=MC, ascmc[3]=Vertex
    """
    cusps, ascmc = swe.houses(jd, geo_lat, geo_lon, hsys.encode())
    # pyswisseph returns 12 cusps (0-indexed: cusps[0]=house1 .. cusps[11]=house12)
    from .config import HOUSE_SYSTEMS
    return HouseSystem(
        house_cusps=list(cusps[0:12]),
        asc=ascmc[0],
        mc=ascmc[1],
        vertex=ascmc[3],
        house_system=HOUSE_SYSTEMS.get(hsys, hsys),
    )


def get_moon_phase_raw(jd: float) -> MoonPhase:
    """
    Basic moon phase using Moon-Sun elongation angle (0-360°).
    0°=New Moon, 90°=First Quarter, 180°=Full Moon, 270°=Last Quarter.
    Illumination from pheno_ut attr[1].
    VOC and next-phase fields are filled by moon_tracker.py.
    """
    # Moon-Sun elongation: the standard astrological phase angle
    sun_lon  = swe.calc_ut(jd, swe.SUN,  CALC_FLAGS)[0][0]
    moon_lon = swe.calc_ut(jd, swe.MOON, CALC_FLAGS)[0][0]
    phase_angle = (moon_lon - sun_lon) % 360.0

    # Illumination from pheno_ut (attr[1] = illuminated fraction)
    attr = swe.pheno_ut(jd, swe.MOON, CALC_FLAGS)
    illum_pct = round(attr[1] * 100, 1)
    phase_name = _phase_angle_to_name(phase_angle)

    return MoonPhase(
        phase_angle=phase_angle,
        phase_name=phase_name,
        illumination_pct=illum_pct,
        days_to_next_phase=0.0,
        next_phase_name="",
        next_phase_jd=0.0,
        is_void_of_course=False,
        voc_starts_jd=None,
        voc_ends_jd=None,
        voc_starts_utc=None,
        voc_ends_utc=None,
    )


def _phase_angle_to_name(angle: float) -> str:
    """Map Moon-Sun elongation (0-360°) to phase name."""
    if angle < 22.5:   return "New Moon"
    if angle < 67.5:   return "Waxing Crescent"
    if angle < 112.5:  return "First Quarter"
    if angle < 157.5:  return "Waxing Gibbous"
    if angle < 202.5:  return "Full Moon"
    if angle < 247.5:  return "Waning Gibbous"
    if angle < 292.5:  return "Last Quarter"
    if angle < 337.5:  return "Waning Crescent"
    return "New Moon"


def get_next_eclipse(jd: float, solar: bool = True) -> Optional[Eclipse]:
    """Find the next solar or lunar eclipse from the given Julian Day."""
    if solar:
        ifltype = (swe.ECL_TOTAL | swe.ECL_ANNULAR | swe.ECL_PARTIAL
                   | swe.ECL_ANNULAR_TOTAL | swe.ECL_NONCENTRAL | swe.ECL_CENTRAL)
        ret_flag, tret = swe.sol_eclipse_when_glob(jd, swe.FLG_MOSEPH, ifltype, False)
    else:
        ifltype = swe.ECL_TOTAL | swe.ECL_PARTIAL | swe.ECL_PENUMBRAL
        ret_flag, tret = swe.lun_eclipse_when(jd, swe.FLG_MOSEPH, ifltype, False)

    if ret_flag < 0:
        return None

    ecl_jd = tret[0]
    ecl_dt = jd_to_datetime(ecl_jd)
    days_away = int(ecl_jd - jd)
    ecl_type_str = _eclipse_flag_to_str(ret_flag, solar)

    return Eclipse(
        eclipse_type=ecl_type_str,
        julian_day=ecl_jd,
        utc_datetime=ecl_dt.isoformat(),
        days_away=days_away,
        flags=ret_flag,
    )


def _eclipse_flag_to_str(flags: int, solar: bool) -> str:
    if solar:
        if flags & swe.ECL_TOTAL:         return "Solar Total"
        if flags & swe.ECL_ANNULAR:       return "Solar Annular"
        if flags & swe.ECL_ANNULAR_TOTAL: return "Solar Hybrid"
        if flags & swe.ECL_PARTIAL:       return "Solar Partial"
        return "Solar Eclipse"
    else:
        if flags & swe.ECL_TOTAL:         return "Lunar Total"
        if flags & swe.ECL_PARTIAL:       return "Lunar Partial"
        if flags & swe.ECL_PENUMBRAL:     return "Lunar Penumbral"
        return "Lunar Eclipse"


def get_rise_set(
    jd: float,
    planet_id: int,
    geo_lon: float,
    geo_lat: float,
) -> dict:
    """Return rise, set, and meridian transit times as JD values."""
    geopos = [geo_lon, geo_lat, 0.0]
    results = {}
    # rise_trans signature: (tjdut, body, rsmi, geopos, atpress, attemp, flags)
    for event_flag, label in [
        (swe.CALC_RISE,     "rise"),
        (swe.CALC_SET,      "set"),
        (swe.CALC_MTRANSIT, "transit"),
    ]:
        ret, tret = swe.rise_trans(
            jd, planet_id, event_flag,
            geopos, 1013.25, 15.0, swe.FLG_MOSEPH,
        )
        results[label] = tret[0] if ret >= 0 else None
    return results
