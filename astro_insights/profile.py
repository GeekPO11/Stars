"""
User profile management.

Collects accurate birth details through a guided wizard:
  - City → lat/lon via geopy (user confirms)
  - Timezone auto-detected from coordinates via timezonefinder
  - Local birth time → UT via pytz (DST-aware)
  - Current location asked only if user wants localized daily reports

Profiles are persisted as JSON in data/profiles/{profile_id}.json
"""
import dataclasses
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import pytz
from geopy.geocoders import Nominatim
from timezonefinder import TimezoneFinder

from .models import UserProfile

_PROFILES_DIR = Path("/home/user/Stars/data/profiles")
_TF = TimezoneFinder()
_GEO = Nominatim(user_agent="astro_insights_v1", timeout=10)


# ── Geocoding helpers ─────────────────────────────────────────────────────────

def geocode_city(city: str, country: str) -> Optional[tuple]:
    """
    Look up lat/lon for a city+country string.
    Returns (lat, lon, display_name) or None on failure.
    """
    query = f"{city}, {country}"
    try:
        location = _GEO.geocode(query)
        if location:
            return location.latitude, location.longitude, location.address
    except Exception:
        pass
    return None


def detect_timezone(lat: float, lon: float) -> Optional[str]:
    """Return IANA timezone string for the given coordinates."""
    return _TF.timezone_at(lat=lat, lng=lon)


def local_to_ut(
    year: int, month: int, day: int,
    hour: int, minute: int,
    tz_str: str,
) -> float:
    """
    Convert local birth time to Universal Time using pytz.
    Returns UT as decimal hours (e.g., 14.5 = 14:30 UT).
    Handles historical DST transitions correctly.
    """
    tz = pytz.timezone(tz_str)
    local_dt = datetime(year, month, day, hour, minute, 0)
    local_dt_aware = tz.localize(local_dt, is_dst=None)
    utc_dt = local_dt_aware.astimezone(pytz.utc)
    return utc_dt.hour + utc_dt.minute / 60.0 + utc_dt.second / 3600.0


# ── Input helpers ─────────────────────────────────────────────────────────────

def _ask(prompt: str, default: str = "") -> str:
    suffix = f" [{default}]" if default else ""
    val = input(f"{prompt}{suffix}: ").strip()
    return val if val else default


def _ask_int(prompt: str, lo: int, hi: int) -> int:
    while True:
        try:
            val = int(input(f"{prompt} ({lo}-{hi}): ").strip())
            if lo <= val <= hi:
                return val
        except ValueError:
            pass
        print(f"  Please enter a number between {lo} and {hi}.")


def _validate_date(y: int, m: int, d: int) -> bool:
    try:
        datetime(y, m, d)
        return True
    except ValueError:
        return False


# ── Profile wizard ────────────────────────────────────────────────────────────

def create_profile_interactive() -> UserProfile:
    print("\n" + "=" * 60)
    print("  NEW PROFILE — Astrological Birth Data Wizard")
    print("=" * 60)
    print("  Accuracy matters:")
    print("  • Every 4 minutes of birth time shifts the Ascendant ~1°")
    print("  • A DST error moves ALL planets by their daily motion")
    print("=" * 60 + "\n")

    # Step 1: Name
    name = _ask("Your name or alias")
    while not name:
        name = _ask("Name cannot be empty. Name")

    # Step 2: Birth date
    print("\n-- Step 2: Birth date --")
    while True:
        year  = _ask_int("Birth year", 1800, 2100)
        month = _ask_int("Birth month", 1, 12)
        day   = _ask_int("Birth day", 1, 31)
        if _validate_date(year, month, day):
            break
        print(f"  {year}-{month:02d}-{day:02d} is not a valid date. Try again.")

    # Step 3: Birth time
    print("\n-- Step 3: Birth time (local clock) --")
    print("  Type 'unknown' if you don't know the exact time.")
    time_input = _ask("Birth time HH:MM (local)", "unknown").strip().lower()
    if time_input == "unknown":
        birth_hour, birth_minute, time_uncertain = 12, 0, True
        print("  Birth time unknown — using noon (12:00). Houses/Ascendant will be omitted.")
    else:
        time_uncertain = False
        while True:
            try:
                parts = time_input.split(":")
                birth_hour   = int(parts[0])
                birth_minute = int(parts[1]) if len(parts) > 1 else 0
                if 0 <= birth_hour <= 23 and 0 <= birth_minute <= 59:
                    break
            except (ValueError, IndexError):
                pass
            time_input = _ask("Invalid format. Enter HH:MM (e.g. 14:35)", "unknown").strip().lower()
            if time_input == "unknown":
                birth_hour, birth_minute, time_uncertain = 12, 0, True
                break

    # Step 4: Birth city + auto-geocoding
    print("\n-- Step 4: Birth location --")
    birth_lat, birth_lon, birth_city, birth_country = None, None, "", ""
    while birth_lat is None:
        birth_city    = _ask("City of birth")
        birth_country = _ask("Country of birth")
        print(f"  Looking up coordinates for '{birth_city}, {birth_country}'...")
        result = geocode_city(birth_city, birth_country)
        if result:
            lat, lon, display = result
            print(f"  Found: {display}")
            print(f"  Coordinates: lat={lat:.4f}, lon={lon:.4f}")
            confirm = _ask("Is this correct? (y/n)", "y").lower()
            if confirm.startswith("y"):
                birth_lat, birth_lon = lat, lon
            else:
                manual = _ask("Enter coordinates manually? (y/n)", "y").lower()
                if manual.startswith("y"):
                    birth_lat = float(_ask("Birth latitude (decimal, N=positive)"))
                    birth_lon = float(_ask("Birth longitude (decimal, E=positive)"))
        else:
            print("  Could not auto-locate city. Please enter coordinates manually.")
            birth_lat = float(_ask("Birth latitude (decimal, N=positive)"))
            birth_lon = float(_ask("Birth longitude (decimal, E=positive)"))

    # Step 5: Timezone detection
    print("\n-- Step 5: Timezone --")
    detected_tz = detect_timezone(birth_lat, birth_lon)
    if detected_tz:
        print(f"  Detected timezone: {detected_tz}")
        confirm = _ask("Is this correct? (y/n)", "y").lower()
        if confirm.startswith("y"):
            tz_str = detected_tz
        else:
            tz_str = _ask("Enter IANA timezone (e.g. America/New_York, Asia/Kolkata)")
    else:
        print("  Could not auto-detect timezone.")
        tz_str = _ask("Enter IANA timezone (e.g. America/New_York, Asia/Kolkata)")

    # Validate timezone and convert to UT
    while True:
        try:
            birth_ut = local_to_ut(year, month, day, birth_hour, birth_minute, tz_str)
            ut_h = int(birth_ut)
            ut_m = int((birth_ut % 1) * 60)
            print(f"  Birth time in UT: {ut_h:02d}:{ut_m:02d} UTC")
            break
        except pytz.exceptions.UnknownTimeZoneError:
            print(f"  Unknown timezone '{tz_str}'.")
            tz_str = _ask("Enter a valid IANA timezone")

    # Step 6: Current observer location (optional)
    print("\n-- Step 6: Your current location (optional) --")
    print("  Used for rise/set times and daily house cusps in reports.")
    want_current = _ask("Add current location? (y/n)", "y").lower()

    observer_lat, observer_lon, observer_city = birth_lat, birth_lon, birth_city
    if want_current.startswith("y"):
        obs_city    = _ask("Current city")
        obs_country = _ask("Current country")
        result = geocode_city(obs_city, obs_country)
        if result:
            olat, olon, odisplay = result
            print(f"  Found: {odisplay} ({olat:.4f}, {olon:.4f})")
            confirm = _ask("Correct? (y/n)", "y").lower()
            if confirm.startswith("y"):
                observer_lat, observer_lon, observer_city = olat, olon, obs_city
            else:
                observer_lat = float(_ask("Observer latitude"))
                observer_lon = float(_ask("Observer longitude"))
                observer_city = obs_city
        else:
            print("  Could not auto-locate. Enter manually:")
            observer_lat  = float(_ask("Observer latitude"))
            observer_lon  = float(_ask("Observer longitude"))
            observer_city = obs_city

    # Step 7: House system preference
    print("\n-- Step 7: House system --")
    print("  P=Placidus (Western standard)  W=Whole Sign (Vedic/Traditional)")
    print("  K=Koch  R=Regiomontanus  E=Equal")
    house_system = _ask("House system", "P").upper()
    if house_system not in ("P", "W", "K", "R", "E", "C"):
        house_system = "P"

    # Step 8: Optional notes
    notes = _ask("Any notes? (e.g. birth time approximate ±30 min)", "")

    # Step 9: Summary and confirmation
    profile_id = str(uuid.uuid4())[:8]
    print("\n" + "=" * 60)
    print("  PROFILE SUMMARY")
    print("=" * 60)
    print(f"  Name:         {name}")
    print(f"  Born:         {year}-{month:02d}-{day:02d} at {birth_hour:02d}:{birth_minute:02d} local")
    if time_uncertain:
        print("  Birth time:   UNKNOWN (noon used, houses omitted)")
    print(f"  City:         {birth_city}, {birth_country}")
    print(f"  Coordinates:  {birth_lat:.4f}N, {birth_lon:.4f}E")
    print(f"  Timezone:     {tz_str}")
    print(f"  UT birth time:{ut_h:02d}:{ut_m:02d} UTC")
    print(f"  Observer:     {observer_city} ({observer_lat:.4f}, {observer_lon:.4f})")
    print(f"  House system: {house_system}")
    if notes:
        print(f"  Notes:        {notes}")
    print("=" * 60)

    confirm = _ask("Save this profile? (y/n)", "y").lower()
    if not confirm.startswith("y"):
        print("  Profile not saved.")
        raise SystemExit(0)

    profile = UserProfile(
        profile_id=profile_id,
        name=name,
        birth_year=year,
        birth_month=month,
        birth_day=day,
        birth_hour=birth_hour,
        birth_minute=birth_minute,
        birth_city=birth_city,
        birth_country=birth_country,
        birth_lat=birth_lat,
        birth_lon=birth_lon,
        timezone_str=tz_str,
        birth_ut=birth_ut,
        observer_lat=observer_lat,
        observer_lon=observer_lon,
        observer_city=observer_city,
        house_system=house_system,
        time_uncertain=time_uncertain,
        created_at=datetime.now(timezone.utc).isoformat(),
        notes=notes,
    )
    save_profile(profile)
    return profile


# ── Persistence ───────────────────────────────────────────────────────────────

def save_profile(profile: UserProfile) -> Path:
    _PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    path = _PROFILES_DIR / f"{profile.profile_id}.json"
    path.write_text(json.dumps(dataclasses.asdict(profile), indent=2))
    print(f"  Profile saved: {path}")
    return path


def load_profile(profile_id: str) -> UserProfile:
    path = _PROFILES_DIR / f"{profile_id}.json"
    if not path.exists():
        raise FileNotFoundError(f"Profile '{profile_id}' not found in {_PROFILES_DIR}")
    return UserProfile(**json.loads(path.read_text()))


def list_profiles() -> list:
    """Return list of dicts with summary info for all saved profiles."""
    profiles = []
    for p in sorted(_PROFILES_DIR.glob("*.json")):
        try:
            data = json.loads(p.read_text())
            profiles.append({
                "id":         data["profile_id"],
                "name":       data["name"],
                "birth_date": f"{data['birth_year']}-{data['birth_month']:02d}-{data['birth_day']:02d}",
                "city":       data["birth_city"],
                "country":    data["birth_country"],
            })
        except Exception:
            pass
    return profiles


def select_profile_interactive() -> UserProfile:
    """Display numbered list and let user pick one."""
    profiles = list_profiles()
    if not profiles:
        print("  No profiles found. Create one first with: profile --create")
        raise SystemExit(1)

    print("\n-- Saved profiles --")
    for i, p in enumerate(profiles, 1):
        print(f"  {i}. {p['name']} — born {p['birth_date']} in {p['city']}, {p['country']}  [id: {p['id']}]")

    while True:
        try:
            choice = int(input("\nSelect profile number: ").strip())
            if 1 <= choice <= len(profiles):
                return load_profile(profiles[choice - 1]["id"])
        except ValueError:
            pass
        print(f"  Enter a number between 1 and {len(profiles)}.")
