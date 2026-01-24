#!/usr/bin/env python3
"""
Simplified HubSpot Sync CLI
Syncs only essential lead data to HubSpot
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.hubspot_exporter_simple import HubSpotExporterSimple


def main():
    """Main CLI entry point"""
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python cli/hubspot_sync_simple.py all [--limit N] [--min-score N]")
        print("  python cli/hubspot_sync_simple.py leases [--limit N] [--min-score N]")
        print("  python cli/hubspot_sync_simple.py sales [--limit N] [--min-score N]")
        print("\nOptions:")
        print("  --limit N        Maximum number of leads to sync (default: 50)")
        print("  --min-score N    Minimum lead score (default: 50)")
        print("\nThis simplified version syncs only:")
        print("  - Business name, address, city, zip, county")
        print("  - NAICS code and description")
        print("  - Lead score and status (Golden Window, Expansion, etc.)")
        print("  - Pipeline routing (Leases or Sales & Acquisitions)")
        sys.exit(1)

    command = sys.argv[1].lower()

    # Parse arguments
    limit = 50
    min_score = 50

    i = 2
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--limit" and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
            i += 2
        elif arg == "--min-score" and i + 1 < len(sys.argv):
            min_score = int(sys.argv[i + 1])
            i += 2
        else:
            i += 1

    # Determine pipeline filter
    pipeline = None
    if command == "leases":
        pipeline = "Leases"
    elif command == "sales":
        pipeline = "Sales & Acquisitions"
    elif command == "all":
        pipeline = None
    else:
        print(f"Unknown command: {command}")
        print("Valid commands: all, leases, sales")
        sys.exit(1)

    # Initialize exporter and sync
    try:
        exporter = HubSpotExporterSimple()
        result = exporter.sync_leads_to_hubspot(
            pipeline=pipeline,
            limit=limit,
            min_score=min_score
        )

        # Exit code based on results
        if result["errors"] > 0:
            sys.exit(1)
        elif result["deals_created"] == 0 and result["deals_updated"] == 0:
            print("\nNo leads were synced. Check:")
            print("  1. Leads have been routed: python cli/review.py route 100")
            print("  2. Lead scores meet minimum: --min-score N")
            print("  3. Pipeline filter matches routed leads")
            sys.exit(0)
        else:
            sys.exit(0)

    except ValueError as e:
        print(f"\n[ERROR] Configuration error: {e}")
        print("\nMake sure HUBSPOT_ACCESS_TOKEN is set in .env file")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Sync failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
