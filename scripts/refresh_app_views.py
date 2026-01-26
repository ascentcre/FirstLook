#!/usr/bin/env python3
"""
Refresh CRE analytics application views

Refreshes all 6 app.* materialized views using REFRESH MATERIALIZED VIEW CONCURRENTLY.
Run after loading new raw data or when views become stale.

Views refreshed (in dependency order):
1. app.cre_prospects - Master denormalized view (all 6 signals + economic context)
2. app.formation_trends - Monthly time series by county/NAICS
3. app.formation_trends_detailed - Looker-optimized with ZIP code + granular NAICS
4. app.revenue_trends - Quarterly beverage revenue analytics
5. app.expansion_tracker - Multi-location operator patterns
6. app.distress_signals - Combined WARN + revenue decline

Usage:
    # Refresh all views
    python scripts/refresh_app_views.py

    # Refresh specific views only
    python scripts/refresh_app_views.py --views cre_prospects,formation_trends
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

from config.database import Database


AVAILABLE_VIEWS = [
    "cre_prospects",
    "formation_trends",
    "formation_trends_detailed",  # Looker Studio optimized view with ZIP + granular NAICS
    "revenue_trends",
    "expansion_tracker",
    "distress_signals"
]


def refresh_view(cursor, view_name, view_number, total_views):
    """Refresh a single materialized view"""
    print(f"\n{'=' * 70}")
    print(f"{view_number}. Refreshing app.{view_name}")
    print(f"{'=' * 70}")

    start_time = datetime.now()

    try:
        # Use CONCURRENTLY to avoid blocking queries
        print(f"Executing REFRESH MATERIALIZED VIEW CONCURRENTLY app.{view_name}...")
        cursor.execute(
            f"REFRESH MATERIALIZED VIEW CONCURRENTLY app.{view_name}",
            prepare=False
        )

        elapsed = (datetime.now() - start_time).total_seconds()
        print(f"✓ Refresh complete ({elapsed:.1f}s)")

        # Query row count
        cursor.execute(f"SELECT COUNT(*) FROM app.{view_name}", prepare=False)
        row_count = cursor.fetchone()[0]
        print(f"  Row count: {row_count:,}")

        return True

    except Exception as e:
        elapsed = (datetime.now() - start_time).total_seconds()
        print(f"✗ Refresh failed ({elapsed:.1f}s): {e}")
        return False


def refresh_all_views(views_to_refresh=None):
    """Refresh all CRE analytics views"""
    if views_to_refresh is None:
        views_to_refresh = AVAILABLE_VIEWS

    print("=" * 70)
    print("FirstLook CRE Analytics View Refresh")
    print("=" * 70)
    print(f"Refreshing {len(views_to_refresh)} view(s)")
    print(f"Start time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    print("Note: Using CONCURRENTLY to avoid blocking queries.")
    print("      This requires unique indexes (already created during schema setup).")
    print()

    db = Database()
    overall_start = datetime.now()
    success_count = 0
    failure_count = 0

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Refresh views in order
                for i, view_name in enumerate(views_to_refresh, 1):
                    if view_name not in AVAILABLE_VIEWS:
                        print(f"\n⚠ Warning: Unknown view '{view_name}', skipping...")
                        continue

                    success = refresh_view(cursor, view_name, i, len(views_to_refresh))
                    if success:
                        success_count += 1
                    else:
                        failure_count += 1

                # Show summary statistics for cre_prospects
                if "cre_prospects" in views_to_refresh:
                    print(f"\n{'=' * 70}")
                    print("Signal Distribution (app.cre_prospects)")
                    print(f"{'=' * 70}")
                    cursor.execute("""
                        SELECT
                            signal_type,
                            COUNT(*) as count,
                            ROUND(AVG(lead_score), 1) as avg_score
                        FROM app.cre_prospects
                        GROUP BY signal_type
                        ORDER BY count DESC
                    """, prepare=False)

                    for row in cursor.fetchall():
                        signal_type, count, avg_score = row['signal_type'], row['count'], row['avg_score']
                        print(f"  {signal_type:30} {count:6,} prospects (avg score: {avg_score:.1f})")

                    print()

                # Summary
                overall_elapsed = (datetime.now() - overall_start).total_seconds()
                print(f"\n{'=' * 70}")
                print("✓ Refresh Complete!")
                print(f"{'=' * 70}")
                print(f"Total time: {overall_elapsed:.1f}s")
                print(f"Success: {success_count}/{len(views_to_refresh)}")
                if failure_count > 0:
                    print(f"Failures: {failure_count}")
                print()
                print("Next steps:")
                print("  1. Export top prospects:")
                print("     python scripts/export_top_prospects.py --min-score 60 --limit 100")
                print("  2. Query from R using RPostgres (see docs/ANALYTICS_USAGE.md)")
                print("  3. Schedule daily refresh:")
                print("     python scripts/update_analytics_incremental.py (runs load + refresh)")
                print(f"{'=' * 70}")

                return failure_count == 0

            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Refresh CRE analytics application views",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Available views:
  - cre_prospects: Master denormalized view (all 6 signals + economic context)
  - formation_trends: Monthly time series by county/NAICS
  - formation_trends_detailed: Looker-optimized view with ZIP + granular NAICS
  - revenue_trends: Quarterly beverage revenue analytics
  - expansion_tracker: Multi-location operator patterns
  - distress_signals: Combined WARN + revenue decline

Examples:
  # Refresh all views
  python scripts/refresh_app_views.py

  # Refresh specific views only
  python scripts/refresh_app_views.py --views cre_prospects,formation_trends

  # Refresh after data load
  python scripts/load_analytics_data.py --data-type tabc-warn && python scripts/refresh_app_views.py
        """
    )

    parser.add_argument(
        "--views",
        type=str,
        help=f"Comma-separated list of views to refresh. Available: {', '.join(AVAILABLE_VIEWS)}"
    )

    args = parser.parse_args()

    # Parse views argument
    if args.views:
        views_to_refresh = [v.strip() for v in args.views.split(",")]
        # Validate
        invalid_views = [v for v in views_to_refresh if v not in AVAILABLE_VIEWS]
        if invalid_views:
            print(f"✗ Error: Invalid view name(s): {', '.join(invalid_views)}")
            print(f"Available views: {', '.join(AVAILABLE_VIEWS)}")
            sys.exit(1)
    else:
        views_to_refresh = AVAILABLE_VIEWS

    success = refresh_all_views(views_to_refresh)

    if success:
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n⚠ Refresh interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
