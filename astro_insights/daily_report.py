"""
Top-level orchestrator for the daily report pipeline.

Pipeline:
  1. Build DailySnapshot (planet positions, aspects, moon, eclipses)
  2. Build FourteenDayForecast (ingresses, stations, aspect perfections)
  3. Compute transit-to-natal aspects (if natal chart available)
  4. Call Claude for AI interpretation
  5. Assemble DailyReport
  6. Save JSON + text reports to output/reports/
"""
import dataclasses
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .aspects import aspects_to_natal
from .claude_client import call_claude
from .ephemeris import init_swe
from .models import DailyReport, NatalChart, UserProfile
from .natal import build_natal_chart
from .report_builder import build_daily_snapshot
from .transits import build_fourteen_day_forecast

_OUTPUT_DIR = Path("/home/user/Stars/output/reports")


def generate_daily_report(
    profile: Optional[UserProfile] = None,
    target_dt: Optional[datetime] = None,
    api_key: Optional[str] = None,
    model: str = "claude-opus-4-6",
    ephe_path: str = "/home/user/Stars/data/ephe",
) -> DailyReport:
    """
    Run the full pipeline and return a DailyReport.
    If profile is provided, uses its birth data and location.
    target_dt defaults to today at 12:00 UTC if not given.
    """
    init_swe(ephe_path)

    if target_dt is None:
        target_dt = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0, microsecond=0)

    # Build natal chart from profile if available
    natal: Optional[NatalChart] = None
    if profile:
        natal = build_natal_chart(
            name=profile.name,
            birth_year=profile.birth_year,
            birth_month=profile.birth_month,
            birth_day=profile.birth_day,
            birth_ut=profile.birth_ut,
            birth_lon=profile.birth_lon,
            birth_lat=profile.birth_lat,
            birth_city=profile.birth_city,
            time_uncertain=profile.time_uncertain,
            house_system=profile.house_system,
        )

    # Stage 1: Daily snapshot
    snapshot = build_daily_snapshot(target_dt, profile=profile, ephe_path=ephe_path)

    # Stage 2: 14-day forecast
    natal_planets = natal.planets if natal else None
    forecast = build_fourteen_day_forecast(
        start_jd=snapshot.julian_day,
        natal_planets=natal_planets,
    )

    # Stage 3: Natal transits for today
    natal_transits = None
    if natal:
        natal_transits = aspects_to_natal(snapshot.planets, natal.planets)

    # Stage 4: Claude interpretation
    ai_response = call_claude(
        snapshot=snapshot,
        forecast=forecast,
        natal=natal,
        profile=profile,
        api_key=api_key,
        model=model,
    )

    # Stage 5: Assemble report
    profile_name = profile.name if profile else "General"
    report = DailyReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        target_date=target_dt.strftime("%Y-%m-%d"),
        profile_name=profile_name,
        snapshot=snapshot,
        fourteen_day=forecast,
        natal_transits=natal_transits,
        ai_daily_prediction=ai_response.get("daily_narrative", ""),
        ai_key_themes=ai_response.get("key_themes", []),
        ai_warning_windows=ai_response.get("warning_windows", []),
        ai_opportunity_windows=ai_response.get("opportunity_windows", []),
        ai_business_career=ai_response.get("business_career", ""),
        ai_job_work=ai_response.get("job_work", ""),
        ai_study_learning=ai_response.get("study_learning", ""),
        ai_family_home=ai_response.get("family_home", ""),
        ai_love_relationships=ai_response.get("love_relationships", ""),
        ai_personal_spiritual=ai_response.get("personal_spiritual", ""),
        ai_financial=ai_response.get("financial", ""),
        ai_colors_to_wear=ai_response.get("colors_to_wear", []),
        ai_what_to_do=ai_response.get("what_to_do", []),
        ai_what_to_avoid=ai_response.get("what_to_avoid", []),
        ai_positives=ai_response.get("positives", []),
        ai_negatives=ai_response.get("negatives", []),
        ai_fourteen_day_preview=ai_response.get("fourteen_day_preview", ""),
        ai_natal_highlights=ai_response.get("natal_highlights"),
        raw_ai_json=ai_response,
    )

    # Stage 6: Save outputs
    _save_report(report, target_dt, profile_name)
    return report


def _save_report(report: DailyReport, target_dt: datetime, profile_name: str) -> None:
    safe_name = profile_name.lower().replace(" ", "_")
    date_str  = target_dt.strftime("%Y-%m-%d")
    out_dir   = _OUTPUT_DIR / safe_name
    out_dir.mkdir(parents=True, exist_ok=True)

    json_path = out_dir / f"{date_str}_report.json"
    txt_path  = out_dir / f"{date_str}_report.txt"

    json_path.write_text(
        json.dumps(dataclasses.asdict(report), indent=2, default=str)
    )
    txt_path.write_text(_render_text_report(report))
    print(f"\n  Reports saved:")
    print(f"    {json_path}")
    print(f"    {txt_path}")


def _render_text_report(report: DailyReport) -> str:
    lines = []
    sep = "=" * 62
    thin = "-" * 62

    lines.append(sep)
    title = f"  DAILY ASTROLOGICAL REPORT — {report.target_date}"
    if report.profile_name and report.profile_name != "General":
        title += f"  |  {report.profile_name}"
    lines.append(title)
    lines.append(sep)

    lines.append("\n" + report.ai_daily_prediction)

    if report.ai_key_themes:
        lines.append(f"\n{thin}")
        lines.append("  KEY THEMES")
        lines.append(thin)
        for t in report.ai_key_themes:
            lines.append(f"  • {t}")

    if report.ai_colors_to_wear:
        lines.append(f"\n{thin}")
        lines.append("  COLORS TO WEAR TODAY")
        lines.append(thin)
        for c in report.ai_colors_to_wear:
            lines.append(f"  • {c}")

    if report.ai_what_to_do:
        lines.append(f"\n{thin}")
        lines.append("  WHAT TO DO TODAY")
        lines.append(thin)
        for d in report.ai_what_to_do:
            lines.append(f"  + {d}")

    if report.ai_what_to_avoid:
        lines.append(f"\n{thin}")
        lines.append("  WHAT TO AVOID TODAY")
        lines.append(thin)
        for a in report.ai_what_to_avoid:
            lines.append(f"  - {a}")

    if report.ai_positives:
        lines.append(f"\n{thin}")
        lines.append("  POSITIVES")
        lines.append(thin)
        for p in report.ai_positives:
            lines.append(f"  + {p}")

    if report.ai_negatives:
        lines.append(f"\n{thin}")
        lines.append("  CAUTIONS")
        lines.append(thin)
        for n in report.ai_negatives:
            lines.append(f"  ! {n}")

    if report.ai_warning_windows:
        lines.append(f"\n{thin}")
        lines.append("  CAUTION WINDOWS")
        lines.append(thin)
        for w in report.ai_warning_windows:
            lines.append(f"  ! {w}")

    if report.ai_opportunity_windows:
        lines.append(f"\n{thin}")
        lines.append("  OPPORTUNITY WINDOWS")
        lines.append(thin)
        for o in report.ai_opportunity_windows:
            lines.append(f"  * {o}")

    # Life area guidance sections
    _life_areas = [
        ("BUSINESS & CAREER", report.ai_business_career),
        ("JOB & WORK", report.ai_job_work),
        ("STUDY & LEARNING", report.ai_study_learning),
        ("FAMILY & HOME", report.ai_family_home),
        ("LOVE & RELATIONSHIPS", report.ai_love_relationships),
        ("PERSONAL & SPIRITUAL", report.ai_personal_spiritual),
        ("FINANCIAL", report.ai_financial),
    ]
    for heading, content in _life_areas:
        if content:
            lines.append(f"\n{thin}")
            lines.append(f"  {heading}")
            lines.append(thin)
            lines.append(f"  {content}")

    # Astronomical data sections
    lines.append(f"\n{sep}")
    lines.append("  ASTRONOMICAL DATA")
    lines.append(sep)

    lines.append("\n  PLANETARY POSITIONS")
    for p in report.snapshot.planets:
        retro = " [R]" if p.is_retrograde else ""
        house = f" H{p.house}" if p.house else ""
        lines.append(f"    {p.planet_name:10s}  {p.sign_degree:5.1f}° {p.sign}{house}{retro}")

    if report.snapshot.aspects:
        lines.append("\n  ACTIVE ASPECTS")
        for a in report.snapshot.aspects[:10]:
            arrow = "->" if a.applying else "<-"
            lines.append(
                f"    {a.planet1_name:10s} {a.aspect_type:12s} {a.planet2_name:10s}"
                f" {arrow} orb {a.actual_orb:.1f}°  [{a.strength}]"
            )

    mp = report.snapshot.moon_phase
    lines.append(f"\n  MOON: {mp.phase_name} ({mp.illumination_pct:.0f}%)")
    if mp.is_void_of_course:
        lines.append(f"    VOID OF COURSE — ends {mp.voc_ends_utc}")
    elif mp.voc_starts_utc:
        lines.append(f"    Next void-of-course: {mp.voc_starts_utc} to {mp.voc_ends_utc}")
    lines.append(f"    Next: {mp.next_phase_name} in {mp.days_to_next_phase:.1f} days")

    if report.snapshot.retrograde_planets:
        lines.append(f"\n    Retrograde: {', '.join(report.snapshot.retrograde_planets)}")

    if report.snapshot.ingresses_today:
        lines.append("\n  TODAY'S INGRESSES")
        for ing in report.snapshot.ingresses_today:
            lines.append(f"    {ing}")

    if report.natal_transits:
        lines.append("\n  NATAL TRANSITS (tightest)")
        for ta in report.natal_transits[:10]:
            app = "APPLYING" if ta.applying else "sep."
            lines.append(
                f"    {ta.planet1_name:14s} {ta.aspect_type:13s} {ta.planet2_name:14s}"
                f"  orb {ta.actual_orb:.2f}°  {app}"
            )

    if report.ai_natal_highlights:
        lines.append(f"\n{thin}")
        lines.append("  NATAL HIGHLIGHTS")
        lines.append(thin)
        lines.append(f"  {report.ai_natal_highlights}")

    if report.ai_fourteen_day_preview:
        lines.append(f"\n{thin}")
        lines.append("  14-DAY OUTLOOK")
        lines.append(thin)
        lines.append(f"  {report.ai_fourteen_day_preview}")

    ecl = report.snapshot.next_solar_eclipse
    if ecl and ecl.days_away <= 90:
        lines.append(f"\n    Next solar eclipse: {ecl.eclipse_type} on {ecl.utc_datetime[:10]} ({ecl.days_away} days)")
    ecl = report.snapshot.next_lunar_eclipse
    if ecl and ecl.days_away <= 90:
        lines.append(f"    Next lunar eclipse: {ecl.eclipse_type} on {ecl.utc_datetime[:10]} ({ecl.days_away} days)")

    lines.append(f"\n{sep}")
    lines.append(f"  Generated: {report.generated_at}")
    lines.append(sep)

    return "\n".join(lines)
