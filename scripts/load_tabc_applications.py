#!/usr/bin/env python3
"""
Load TABC Pending License Applications

Fetches pending license applications from Texas ODP, loads into raw layer,
enriches with scoring in core layer, and refreshes app views.

Usage:
    # Daily incremental load (recommended for scheduling)
    python scripts/load_tabc_applications.py --days-back 7 --refresh-views

    # Initial historical load
    python scripts/load_tabc_applications.py --days-back 180

    # Test raw loading only
    python scripts/load_tabc_applications.py --days-back 30 --skip-enrichment

    # Specific counties
    python scripts/load_tabc_applications.py --counties TRAVIS,WILLIAMSON
"""

import sys
import io
import argparse
from pathlib import Path
from datetime import datetime

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.texas_odp import TexasOpenDataClient
from services.raw_data_loader import RawDataLoader
from services.tabc_enricher_simple import TABCEnricherSimple
from config.database import db
from config.settings import settings


def refresh_app_views():
    """Refresh app.cre_prospects materialized view"""
    print("\n" + "=" * 70)
    print("Refreshing app.cre_prospects materialized view...")
    print("=" * 70)

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY app.cre_prospects")
                print("\n✓ Refreshed app.cre_prospects")
            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ ERROR: Failed to refresh view: {e}")
        raise


def main():
    parser = argparse.ArgumentParser(
        description="Load TABC pending license applications",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Daily incremental load
  python scripts/load_tabc_applications.py --days-back 7 --refresh-views

  # Historical backfill
  python scripts/load_tabc_applications.py --days-back 180

  # Specific counties only
  python scripts/load_tabc_applications.py --counties TRAVIS,WILLIAMSON
        """
    )
    parser.add_argument(
        "--days-back",
        type=int,
        default=90,
        help="Load applications from the past N days (default: 90)"
    )
    parser.add_argument(
        "--counties",
        type=str,
        help="Comma-separated list of counties (default: from settings)"
    )
    parser.add_argument(
        "--refresh-views",
        action="store_true",
        help="Refresh app.cre_prospects materialized view after loading"
    )
    parser.add_argument(
        "--skip-enrichment",
        action="store_true",
        help="Skip core layer enrichment (only load raw data)"
    )

    args = parser.parse_args()

    # Parse counties
    if args.counties:
        target_counties = [c.strip().upper() for c in args.counties.split(",")]
    else:
        target_counties = settings.TARGET_COUNTIES

    # Print header
    print("=" * 70)
    print("FirstLook: TABC Pending Applications ETL")
    print("=" * 70)
    print(f"\nConfiguration:")
    print(f"  Days back: {args.days_back}")
    print(f"  Target counties: {', '.join(target_counties)}")
    print(f"  Skip enrichment: {args.skip_enrichment}")
    print(f"  Refresh views: {args.refresh_views}")
    print()

    # Initialize clients
    odp_client = TexasOpenDataClient()
    raw_loader = RawDataLoader()
    enricher = TABCEnricherSimple()

    # ========================================================================
    # Step 1: Fetch from Texas Open Data Portal
    # ========================================================================
    print("\n" + "=" * 70)
    print("Step 1: Fetching TABC Pending Applications from Texas ODP")
    print("=" * 70)

    try:
        applications = odp_client.fetch_tabc_pending_applications(
            days_back=args.days_back,
            counties=target_counties
        )

        if not applications:
            print("\n[INFO] No applications fetched. This could mean:")
            print("  - No pending applications in the specified time range")
            print("  - API rate limit reached")
            print("  - Network connectivity issue")
            print("\nExiting.")
            return

        print(f"\n✓ Fetched {len(applications)} applications")

        # Show sample data
        if applications:
            sample = applications[0]
            print("\nSample application:")
            print(f"  Trade Name: {sample.get('trade_name', 'N/A')}")
            print(f"  License Type: {sample.get('license_type', 'N/A')}")
            print(f"  County: {sample.get('county', 'N/A')}")
            print(f"  Submission Date: {sample.get('submission_date', 'N/A')}")

    except Exception as e:
        print(f"\n✗ ERROR: Failed to fetch applications: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # ========================================================================
    # Step 2: Load to raw layer
    # ========================================================================
    print("\n" + "=" * 70)
    print("Step 2: Loading to raw.tabc_pending_applications")
    print("=" * 70)

    try:
        inserted = raw_loader.load_tabc_pending_applications(
            applications,
            source_file=f"tabc_pending_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        )

        print(f"\n✓ Loaded {inserted} new records to raw layer")
        if inserted < len(applications):
            duplicates = len(applications) - inserted
            print(f"  (Skipped {duplicates} duplicates via ON CONFLICT)")

    except Exception as e:
        print(f"\n✗ ERROR: Failed to load raw data: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    # ========================================================================
    # Step 3: Enrich to core layer (optional)
    # ========================================================================
    if not args.skip_enrichment:
        print("\n" + "=" * 70)
        print("Step 3: Enriching to core.tabc_prospects (with scoring)")
        print("=" * 70)

        try:
            enriched = enricher.enrich_tabc_applications(
                days_back=args.days_back,
                target_counties=target_counties
            )

            print(f"\n✓ Enriched {enriched} records to core layer")
            print("\nScoring breakdown:")
            print("  - License Type Score: 0-10 points (MB/RM=10, BG=7, P/PE=5)")
            print("  - Recency Score: 0-20 points (fresher = higher)")
            print("  - Market Heat Score: 0-15 points (from CLI indicators)")
            print("  - Total: 0-45 points max")

        except Exception as e:
            print(f"\n✗ ERROR: Failed to enrich data: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    else:
        print("\n[INFO] Skipping core layer enrichment (--skip-enrichment flag)")
        enriched = 0

    # ========================================================================
    # Step 4: Refresh app views (optional)
    # ========================================================================
    if args.refresh_views:
        try:
            refresh_app_views()
        except Exception as e:
            print(f"\n[WARNING] View refresh failed but data was loaded: {e}")

    # ========================================================================
    # Summary
    # ========================================================================
    print("\n" + "=" * 70)
    print("TABC Applications ETL Complete")
    print("=" * 70)
    print(f"\nSummary:")
    print(f"  Applications fetched: {len(applications)}")
    print(f"  Raw records loaded: {inserted}")
    if not args.skip_enrichment:
        print(f"  Core records enriched: {enriched}")
    if args.refresh_views:
        print(f"  App views refreshed: app.cre_prospects")

    print("\nNext steps:")
    print("  1. Verify data loaded successfully:")
    print("     SELECT COUNT(*) FROM core.tabc_prospects;")
    print()
    print("  2. Check scoring distribution:")
    print("     SELECT prospect_tier, COUNT(*), AVG(total_prospect_score)")
    print("     FROM core.tabc_prospects")
    print("     GROUP BY prospect_tier;")
    print()
    print("  3. View top prospects:")
    print("     SELECT * FROM app.cre_prospects")
    print("     WHERE signal_type = 'tabc_pending'")
    print("     ORDER BY lead_score DESC LIMIT 20;")
    print()


if __name__ == "__main__":
    main()
