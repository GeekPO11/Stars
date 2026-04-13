"""
Claude API integration.
Builds structured prompts from astrological data and parses JSON responses.
"""
import json
import os
from typing import Optional

import anthropic

from .aspects import aspects_to_natal
from .models import (
    DailySnapshot,
    FourteenDayForecast,
    NatalChart,
    UserProfile,
)

_SYSTEM_PROMPT = """\
You are an expert Western astrologer with decades of practice, fluent in Vedic concepts
(nakshatras, planetary days, planetary hours) and Western tropical techniques.
You synthesize raw planetary data into clear, actionable, deeply personalized daily forecasts.
Your interpretations are grounded, psychologically insightful, and practically useful.
You focus on timing, energy quality, and concrete suggestions — not vague platitudes.
When a natal chart is provided, always connect transits to the person's natal positions and houses.
If birth time is uncertain, skip Ascendant and house interpretations.

Cover ALL of these life areas with specific, concrete guidance:
- Business & Career: deals, negotiations, launches, pitches
- Job & Work: meetings, deadlines, office dynamics, reviews
- Study & Learning: focus windows, exam timing, skill acquisition
- Family & Home: communication, boundaries, support, family events
- Love & Relationships: romantic energy, dating, existing partnerships
- Personal & Spiritual: inner work, health, self-care, meditation
- Financial: spending, investments, contracts
- Colors to wear: 2 specific colors based on (a) the planetary day ruler and
  (b) the Moon's nakshatra lord or strongest active transit
- What to do today: 3-5 concrete positive actions
- What to avoid today: 3-5 specific things to steer clear of
- Positives: energies working in your favor
- Negatives/Cautions: challenging energies and how to handle them

Respond ONLY with valid JSON (no markdown, no prose outside the JSON) with these exact keys:
{
  "daily_narrative": "<400-600 word flowing present-tense prose covering overall day energy>",
  "key_themes": ["theme1", "theme2", "theme3", "theme4"],
  "warning_windows": ["HH:MM-HH:MM UTC — what to avoid and why"],
  "opportunity_windows": ["HH:MM-HH:MM UTC — best for what activity"],
  "business_career": "<specific guidance for business/career today>",
  "job_work": "<specific guidance for work/job today>",
  "study_learning": "<specific guidance for study and learning>",
  "family_home": "<specific guidance for family and home life>",
  "love_relationships": "<specific guidance for love and relationships>",
  "personal_spiritual": "<specific guidance for personal growth and health>",
  "financial": "<specific guidance for financial matters>",
  "colors_to_wear": ["color1 — reason", "color2 — reason"],
  "what_to_do": ["action1", "action2", "action3"],
  "what_to_avoid": ["avoid1", "avoid2", "avoid3"],
  "positives": ["positive energy 1", "positive energy 2"],
  "negatives": ["challenging energy 1 — how to handle it"],
  "fourteen_day_preview": "<2-3 sentence overview of coming fortnight>",
  "natal_highlights": "<most important natal transits and their life impact>"
}
"""


def build_prompt(
    snapshot: DailySnapshot,
    forecast: FourteenDayForecast,
    natal: Optional[NatalChart] = None,
    profile: Optional[UserProfile] = None,
) -> str:
    lines = []
    lines.append(f"=== DAILY ASTROLOGICAL DATA: {snapshot.date_utc} ===\n")

    # Profile context
    if profile:
        label = f"for {profile.name}" if profile.name else ""
        lines.append(f"Report {label} | Observer: {profile.observer_city}\n")

    # Planet positions
    lines.append("## PLANET POSITIONS (tropical ecliptic longitude)")
    for p in snapshot.planets:
        retro = " [R]" if p.is_retrograde else ""
        house = f" H{p.house}" if p.house else ""
        lines.append(
            f"  {p.planet_name:10s}: {p.sign_degree:5.1f}° {p.sign}{house}{retro}"
        )

    # Retrogrades summary
    if snapshot.retrograde_planets:
        lines.append(f"\nRetrograde: {', '.join(snapshot.retrograde_planets)}")

    # Active aspects (top 10 tightest)
    lines.append("\n## ACTIVE ASPECTS (tightest first)")
    for asp in snapshot.aspects[:10]:
        app = "applying" if asp.applying else "separating"
        lines.append(
            f"  {asp.planet1_name} {asp.aspect_type} {asp.planet2_name}"
            f" — orb {asp.actual_orb:.2f}°, {app}, {asp.strength}"
        )

    # Moon
    mp = snapshot.moon_phase
    lines.append(f"\n## MOON — {mp.phase_name}")
    lines.append(f"  Illumination: {mp.illumination_pct:.0f}%  Phase angle: {mp.phase_angle:.1f}°")
    lines.append(f"  Next phase: {mp.next_phase_name} in {mp.days_to_next_phase:.1f} days")
    if mp.is_void_of_course:
        lines.append(f"  VOID OF COURSE now — ends {mp.voc_ends_utc} (Moon changes sign)")
    elif mp.voc_starts_utc:
        lines.append(f"  Void-of-course: {mp.voc_starts_utc} to {mp.voc_ends_utc}")

    # Ingresses today
    if snapshot.ingresses_today:
        lines.append("\n## TODAY'S INGRESSES")
        for ing in snapshot.ingresses_today:
            lines.append(f"  {ing}")

    # Eclipses (show if within 90 days)
    if snapshot.next_solar_eclipse and snapshot.next_solar_eclipse.days_away <= 90:
        e = snapshot.next_solar_eclipse
        lines.append(f"\n## UPCOMING SOLAR ECLIPSE: {e.eclipse_type} on {e.utc_datetime[:10]} ({e.days_away} days away)")
    if snapshot.next_lunar_eclipse and snapshot.next_lunar_eclipse.days_away <= 90:
        e = snapshot.next_lunar_eclipse
        lines.append(f"## UPCOMING LUNAR ECLIPSE: {e.eclipse_type} on {e.utc_datetime[:10]} ({e.days_away} days away)")

    # 14-day outlook
    lines.append(f"\n## 14-DAY OUTLOOK ({forecast.start_date} → {forecast.end_date})")
    if forecast.ingresses:
        lines.append("  Ingresses:")
        for ing in forecast.ingresses[:6]:
            lines.append(f"    {ing['planet']} → {ing['to_sign']} on {ing['date_utc'][:10]}")
    if forecast.station_retrogrades:
        lines.append("  Retrograde stations:")
        for st in forecast.station_retrogrades[:3]:
            lines.append(f"    {st['planet']} turns Rx at {st['longitude']:.1f}° {st['sign']} on {st['date_utc'][:10]}")
    if forecast.station_directs:
        lines.append("  Direct stations:")
        for st in forecast.station_directs[:3]:
            lines.append(f"    {st['planet']} turns Direct at {st['longitude']:.1f}° {st['sign']} on {st['date_utc'][:10]}")
    if forecast.events:
        lines.append("  Exact aspects (perfection moments):")
        for ev in forecast.events[:8]:
            lines.append(
                f"    {ev.transit_date_utc[:10]}: {ev.transiting_planet} {ev.aspect_type} {ev.natal_planet_or_point}"
            )

    # Natal chart + transits
    if natal:
        uncertain_note = " [birth time uncertain — houses/Asc unreliable]" if natal.time_uncertain else ""
        lines.append(f"\n## NATAL CHART: {natal.owner_name}{uncertain_note}")
        lines.append(f"  Born: {natal.birth_year}-{natal.birth_month:02d}-{natal.birth_day:02d} in {natal.birth_city}")
        lines.append("  Natal planets:")
        for np_ in natal.planets:
            lines.append(f"    {np_.planet_name:10s}: {np_.sign_degree:5.1f}° {np_.sign}")

        natal_transits = aspects_to_natal(snapshot.planets, natal.planets)
        if natal_transits:
            lines.append("  Current transits to natal:")
            for ta in natal_transits[:8]:
                app = "applying" if ta.applying else "separating"
                lines.append(
                    f"    {ta.planet1_name} {ta.aspect_type} {ta.planet2_name}"
                    f" — orb {ta.actual_orb:.2f}°, {app}"
                )

    lines.append("\nProvide your interpretation as the specified JSON structure.")
    return "\n".join(lines)


def call_claude(
    snapshot: DailySnapshot,
    forecast: FourteenDayForecast,
    natal: Optional[NatalChart] = None,
    profile: Optional[UserProfile] = None,
    api_key: Optional[str] = None,
    model: str = "claude-opus-4-6",
) -> dict:
    """
    Call Claude with the astrological data and return parsed JSON response.
    Falls back to raw text dict on JSON parse failure.
    """
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise ValueError("ANTHROPIC_API_KEY not set — export it or pass api_key=")

    client = anthropic.Anthropic(api_key=key)
    user_message = build_prompt(snapshot, forecast, natal, profile)

    response = client.messages.create(
        model=model,
        max_tokens=2048,
        system=_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    raw = response.content[0].text.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        parts = raw.split("```")
        raw = parts[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {
            "daily_narrative": raw,
            "key_themes": [],
            "warning_windows": [],
            "opportunity_windows": [],
            "fourteen_day_preview": "",
            "natal_highlights": None,
        }
