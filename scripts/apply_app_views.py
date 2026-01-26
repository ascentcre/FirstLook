#!/usr/bin/env python3
"""
Apply CRE analytics application views schema
Creates 5 app.* materialized views for R analysis and tactical CSV export
"""
import sys
import io
from pathlib import Path

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import Database


def apply_app_views():
    """Apply CRE analytics application views schema"""
    print("=" * 70)
    print("FirstLook: CRE Analytics Application Views")
    print("=" * 70)

    migration_path = Path(__file__).parent.parent / "models" / "app_views_schema.sql"

    if not migration_path.exists():
        print(f"ERROR: Schema file not found: {migration_path}")
        sys.exit(1)

    with open(migration_path, "r", encoding="utf-8") as f:
        migration_sql = f.read()

    print("Applying CRE analytics application views...")
    print(f"Schema file: {migration_path}")
    print("\nThis will create 5 materialized views:")
    print("  1. app.cre_prospects - Master denormalized view (all 6 signals + economic context)")
    print("  2. app.formation_trends - Monthly time series by county/NAICS")
    print("  3. app.revenue_trends - Quarterly beverage revenue analytics")
    print("  4. app.expansion_tracker - Multi-location operator patterns")
    print("  5. app.distress_signals - Combined WARN + revenue decline")
    print()
    print("Note: This may take 2-5 minutes depending on raw data volume.")
    print()

    db = Database()

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Execute the migration SQL
                print("Creating materialized views...")
                cursor.execute(migration_sql, prepare=False)
                print("> All 5 app.* views created successfully")
                print()

                # Query row counts
                print("View row counts:")
                cursor.execute("SELECT COUNT(*) as count FROM app.cre_prospects", prepare=False)
                prospects_count = cursor.fetchone()['count']
                print(f"  app.cre_prospects: {prospects_count:,} prospects")

                cursor.execute("SELECT COUNT(*) as count FROM app.formation_trends", prepare=False)
                trends_count = cursor.fetchone()['count']
                print(f"  app.formation_trends: {trends_count:,} monthly observations")

                cursor.execute("SELECT COUNT(*) as count FROM app.revenue_trends", prepare=False)
                revenue_count = cursor.fetchone()['count']
                print(f"  app.revenue_trends: {revenue_count:,} revenue observations")

                cursor.execute("SELECT COUNT(*) as count FROM app.expansion_tracker", prepare=False)
                expansion_count = cursor.fetchone()['count']
                print(f"  app.expansion_tracker: {expansion_count:,} multi-location operators")

                cursor.execute("SELECT COUNT(*) as count FROM app.distress_signals", prepare=False)
                distress_count = cursor.fetchone()['count']
                print(f"  app.distress_signals: {distress_count:,} distress signals")
                print()

                # Show signal distribution
                print("Signal distribution in app.cre_prospects:")
                cursor.execute("""
                    SELECT signal_type, COUNT(*) as count
                    FROM app.cre_prospects
                    GROUP BY signal_type
                    ORDER BY count DESC
                """, prepare=False)
                for row in cursor.fetchall():
                    print(f"  {row['signal_type']}: {row['count']:,}")
                print()

                print("Next steps:")
                print("  1. Load TABC and WARN data:")
                print("     python scripts/load_analytics_data.py --start-date 2024-01-01 --end-date 2024-12-31")
                print("  2. Refresh views after loading new data:")
                print("     python scripts/refresh_app_views.py")
                print("  3. Export top prospects for outreach:")
                print("     python scripts/export_top_prospects.py --min-score 60 --limit 100")
                print("  4. Query from R using RPostgres:")
                print("     See docs/ANALYTICS_USAGE.md for connection guide")
            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    print("=" * 70)


if __name__ == "__main__":
    apply_app_views()
