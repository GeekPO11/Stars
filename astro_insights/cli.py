"""
Command-line entry point for astro_insights.

Usage:
  python -m astro_insights profile --create
  python -m astro_insights profile --list
  python -m astro_insights report
  python -m astro_insights report --profile-id <id>
  python -m astro_insights report --date 2026-04-20
  python -m astro_insights report --all-profiles
"""
import argparse
import os
import sys
from datetime import datetime, timezone

from .daily_report import generate_daily_report
from .ephemeris import init_swe
from .profile import (
    create_profile_interactive,
    list_profiles,
    load_profile,
    select_profile_interactive,
)


def _parse_date(date_str: str) -> datetime:
    try:
        d = datetime.strptime(date_str, "%Y-%m-%d")
        return d.replace(hour=12, tzinfo=timezone.utc)
    except ValueError:
        print(f"Invalid date format '{date_str}'. Use YYYY-MM-DD.")
        sys.exit(1)


def cmd_profile(args: argparse.Namespace) -> None:
    if args.create:
        create_profile_interactive()
    elif args.list:
        profiles = list_profiles()
        if not profiles:
            print("No profiles found. Create one with: profile --create")
            return
        print(f"\n{'ID':10s}  {'Name':20s}  {'Born':12s}  City")
        print("-" * 60)
        for p in profiles:
            print(f"  {p['id']:8s}  {p['name']:20s}  {p['birth_date']:12s}  {p['city']}, {p['country']}")
    else:
        print("Use --create or --list with the profile command.")


def cmd_report(args: argparse.Namespace) -> None:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable not set.")
        print("  export ANTHROPIC_API_KEY='your-key-here'")
        sys.exit(1)

    target_dt = _parse_date(args.date) if args.date else None

    if args.all_profiles:
        profiles = list_profiles()
        if not profiles:
            print("No profiles found. Create one with: profile --create")
            return
        for p_info in profiles:
            print(f"\n{'='*62}")
            print(f"  Generating report for: {p_info['name']}")
            print(f"{'='*62}")
            profile = load_profile(p_info["id"])
            _run_report(profile, target_dt, api_key, args.model)
    elif args.profile_id:
        profile = load_profile(args.profile_id)
        _run_report(profile, target_dt, api_key, args.model)
    else:
        # Interactive: pick from saved profiles or run general
        profiles = list_profiles()
        if profiles:
            profile = select_profile_interactive()
            _run_report(profile, target_dt, api_key, args.model)
        else:
            print("No profiles found — generating general (no natal chart) report.")
            _run_report(None, target_dt, api_key, args.model)


def _run_report(profile, target_dt, api_key, model):
    print("\n  Calculating planetary positions...")
    report = generate_daily_report(
        profile=profile,
        target_dt=target_dt,
        api_key=api_key,
        model=model,
    )
    # Print the text report to console
    print("\n")
    print("=" * 62)
    print(report.ai_daily_prediction)
    print()
    if report.ai_key_themes:
        print("Key themes:")
        for t in report.ai_key_themes:
            print(f"  • {t}")
    if report.ai_warning_windows:
        print("\nCaution:")
        for w in report.ai_warning_windows:
            print(f"  ⚠  {w}")
    if report.ai_opportunity_windows:
        print("\nOpportunities:")
        for o in report.ai_opportunity_windows:
            print(f"  ✓  {o}")


def main() -> None:
    init_swe()

    parser = argparse.ArgumentParser(
        prog="astro_insights",
        description="Daily astrological insights powered by Swiss Ephemeris + Claude AI",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # profile subcommand
    p_profile = subparsers.add_parser("profile", help="Manage user profiles")
    p_profile.add_argument("--create", action="store_true", help="Create a new profile")
    p_profile.add_argument("--list",   action="store_true", help="List all saved profiles")

    # report subcommand
    p_report = subparsers.add_parser("report", help="Generate a daily astrological report")
    p_report.add_argument("--profile-id",   help="Profile ID to use")
    p_report.add_argument("--all-profiles", action="store_true", help="Generate for all profiles")
    p_report.add_argument("--date",         help="Target date YYYY-MM-DD (default: today)")
    p_report.add_argument(
        "--model",
        default="claude-opus-4-6",
        help="Claude model (default: claude-opus-4-6)",
    )

    args = parser.parse_args()

    if args.command == "profile":
        cmd_profile(args)
    elif args.command == "report":
        cmd_report(args)


if __name__ == "__main__":
    main()
