#!/usr/bin/env python3
"""
Export leads from FirstLook database to HubSpot
"""
import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.settings import settings
from services.hubspot_exporter import HubSpotExporter


def main():
    parser = argparse.ArgumentParser(description="Export leads to HubSpot")
    parser.add_argument(
        "--min-score",
        type=int,
        default=None,
        help=f"Minimum lead score (default: {settings.MIN_LEAD_SCORE})"
    )
    parser.add_argument(
        "--status",
        action="append",
        help="Filter by status (can be used multiple times). Options: Golden Window, New Entrant, Expansion, Rocket Ship, Distressed, Owner-Occupied, Under Review"
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=90,
        help="Only export leads updated in last N days (default: 90)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Dry run mode - don't actually send to HubSpot"
    )

    args = parser.parse_args()

    # Validate HubSpot token
    if not settings.HUBSPOT_ACCESS_TOKEN and not args.dry_run:
        print("ERROR: HUBSPOT_ACCESS_TOKEN not set in environment variables")
        sys.exit(1)

    # Create exporter
    exporter = HubSpotExporter()

    # Run export
    results = exporter.export_leads(
        min_score=args.min_score,
        status_filter=args.status,
        days_back=args.days_back,
        dry_run=args.dry_run
    )

    # Exit with error code if there were errors
    if results["errors"] > 0:
        sys.exit(1)

    sys.exit(0)


if __name__ == "__main__":
    main()
