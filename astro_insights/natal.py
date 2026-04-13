"""
Natal chart engine.
Builds a frozen natal chart from birth data and handles
save/load to JSON for persistence.
"""
import dataclasses
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .aspects import find_aspects
from .config import PLANETS
from .ephemeris import datetime_to_jd, get_houses, get_planet_position, init_swe
from .models import Aspect, HouseSystem, NatalChart, PlanetPosition


def build_natal_chart(
    name: str,
    birth_year: int,
    birth_month: int,
    birth_day: int,
    birth_ut: float,          # Universal Time in decimal hours
    birth_lon: float,
    birth_lat: float,
    birth_city: str,
    time_uncertain: bool = False,
    house_system: str = "P",
    ephe_path: Optional[str] = None,
) -> NatalChart:
    """
    Compute a full natal chart at the given birth moment.
    birth_ut must already be in Universal Time (convert with pytz before calling).
    """
    if ephe_path:
        init_swe(ephe_path)

    birth_dt = datetime(
        birth_year, birth_month, birth_day,
        int(birth_ut),
        int((birth_ut % 1) * 60),
        tzinfo=timezone.utc,
    )
    jd = datetime_to_jd(birth_dt)

    # Houses (skip if birth time is uncertain)
    houses: Optional[HouseSystem] = None
    house_cusps = None
    if not time_uncertain:
        houses = get_houses(jd, birth_lat, birth_lon, house_system)
        house_cusps = houses.house_cusps

    planet_ids = list(PLANETS.values())
    positions = [get_planet_position(jd, pid, house_cusps) for pid in planet_ids]
    aspects = find_aspects(positions)

    return NatalChart(
        owner_name=name,
        birth_year=birth_year,
        birth_month=birth_month,
        birth_day=birth_day,
        birth_ut=birth_ut,
        birth_lon=birth_lon,
        birth_lat=birth_lat,
        birth_city=birth_city,
        time_uncertain=time_uncertain,
        planets=positions,
        houses=houses,
        aspects=aspects,
    )


# ── Serialization ─────────────────────────────────────────────────────────────

def _natal_to_dict(chart: NatalChart) -> dict:
    d = dataclasses.asdict(chart)
    return d


def _dict_to_natal(data: dict) -> NatalChart:
    planets = [PlanetPosition(**p) for p in data["planets"]]
    houses = HouseSystem(**data["houses"]) if data.get("houses") else None
    aspects = [Aspect(**a) for a in data.get("aspects", [])]
    return NatalChart(
        owner_name=data["owner_name"],
        birth_year=data["birth_year"],
        birth_month=data["birth_month"],
        birth_day=data["birth_day"],
        birth_ut=data["birth_ut"],
        birth_lon=data["birth_lon"],
        birth_lat=data["birth_lat"],
        birth_city=data["birth_city"],
        time_uncertain=data.get("time_uncertain", False),
        planets=planets,
        houses=houses,
        aspects=aspects,
    )


def save_natal_chart(chart: NatalChart, path: str | Path) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(_natal_to_dict(chart), indent=2))


def load_natal_chart(path: str | Path) -> NatalChart:
    data = json.loads(Path(path).read_text())
    return _dict_to_natal(data)
