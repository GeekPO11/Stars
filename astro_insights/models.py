from dataclasses import dataclass, field
from typing import Optional


@dataclass
class UserProfile:
    profile_id: str
    name: str
    birth_year: int
    birth_month: int
    birth_day: int
    birth_hour: int          # local clock hour (0-23)
    birth_minute: int        # local clock minute (0-59)
    birth_city: str
    birth_country: str
    birth_lat: float         # decimal degrees, N=positive
    birth_lon: float         # decimal degrees, E=positive
    timezone_str: str        # IANA timezone e.g. "Asia/Kolkata"
    birth_ut: float          # birth time in Universal Time (decimal hours)
    observer_lat: float      # current observer latitude
    observer_lon: float      # current observer longitude
    observer_city: str
    house_system: str        # "P", "W", "K", etc.
    time_uncertain: bool     # True if birth time was unknown (noon used)
    created_at: str
    notes: str = ""


@dataclass
class PlanetPosition:
    planet_id: int
    planet_name: str
    longitude: float         # ecliptic longitude 0-360
    latitude: float          # ecliptic latitude
    distance_au: float
    longitude_speed: float   # deg/day; negative = retrograde
    sign: str
    sign_degree: float       # 0-29.999 within sign
    house: Optional[int]     # 1-12 or None
    is_retrograde: bool
    decan: int               # 1, 2, or 3
    julian_day: float


@dataclass
class Aspect:
    planet1_name: str
    planet2_name: str
    planet1_lon: float
    planet2_lon: float
    aspect_type: str         # "Conjunction", "Opposition", etc.
    exact_angle: float       # ideal angle (0, 180, 120, 90, 60, 150)
    actual_orb: float        # degrees from exact
    applying: bool           # True = moving toward exact
    strength: str            # "Exact" (<1°), "Close" (<3°), "Wide"


@dataclass
class HouseSystem:
    house_cusps: list         # 12 cusps [cus1..cusp12]
    asc: float
    mc: float
    vertex: float
    house_system: str         # "Placidus", etc.


@dataclass
class MoonPhase:
    phase_angle: float        # 0=new, 180=full (elongation from Sun)
    phase_name: str
    illumination_pct: float
    days_to_next_phase: float
    next_phase_name: str
    next_phase_jd: float
    is_void_of_course: bool
    voc_starts_jd: Optional[float]
    voc_ends_jd: Optional[float]
    voc_starts_utc: Optional[str]
    voc_ends_utc: Optional[str]


@dataclass
class Eclipse:
    eclipse_type: str
    julian_day: float
    utc_datetime: str
    days_away: int
    flags: int


@dataclass
class DailySnapshot:
    date_utc: str
    julian_day: float
    planets: list             # list of PlanetPosition
    aspects: list             # list of Aspect
    moon_phase: MoonPhase
    houses: Optional[HouseSystem]
    retrograde_planets: list  # list of str
    ingresses_today: list     # list of str
    next_solar_eclipse: Optional[Eclipse]
    next_lunar_eclipse: Optional[Eclipse]


@dataclass
class TransitEvent:
    transit_date_utc: str
    transit_jd: float
    transiting_planet: str
    natal_planet_or_point: str
    aspect_type: str
    orb_at_date: float
    is_exact: bool
    days_from_today: int


@dataclass
class FourteenDayForecast:
    start_date: str
    end_date: str
    events: list              # list of TransitEvent
    ingresses: list           # list of dict
    station_retrogrades: list # list of dict
    station_directs: list     # list of dict


@dataclass
class NatalChart:
    owner_name: str
    birth_year: int
    birth_month: int
    birth_day: int
    birth_ut: float
    birth_lon: float
    birth_lat: float
    birth_city: str
    time_uncertain: bool
    planets: list             # list of PlanetPosition
    houses: Optional[HouseSystem]
    aspects: list             # list of Aspect


@dataclass
class DailyReport:
    generated_at: str
    target_date: str
    profile_name: str
    snapshot: DailySnapshot
    fourteen_day: FourteenDayForecast
    natal_transits: Optional[list]   # list of Aspect or None
    ai_daily_prediction: str
    ai_key_themes: list
    ai_warning_windows: list
    ai_opportunity_windows: list
    ai_business_career: str = ""
    ai_job_work: str = ""
    ai_study_learning: str = ""
    ai_family_home: str = ""
    ai_love_relationships: str = ""
    ai_personal_spiritual: str = ""
    ai_financial: str = ""
    ai_colors_to_wear: list = field(default_factory=list)
    ai_what_to_do: list = field(default_factory=list)
    ai_what_to_avoid: list = field(default_factory=list)
    ai_positives: list = field(default_factory=list)
    ai_negatives: list = field(default_factory=list)
    ai_fourteen_day_preview: str = ""
    ai_natal_highlights: Optional[str] = None
    raw_ai_json: dict = field(default_factory=dict)
