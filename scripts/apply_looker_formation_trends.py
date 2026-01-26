#!/usr/bin/env python3
"""
Apply Looker Studio Formation Trends View

Creates the app.formation_trends_detailed materialized view optimized for
Looker Studio dashboards with ZIP code and granular NAICS breakdowns.

Usage:
    python scripts/apply_looker_formation_trends.py

    # With automatic refresh after creation
    python scripts/apply_looker_formation_trends.py --refresh
"""

import sys
import io
import argparse
from pathlib import Path

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        pass

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import Database

def apply_looker_formation_trends(refresh: bool = False):
    """
    Apply the Looker formation trends view

    Args:
        refresh: If True, refresh the view after creation
    """
    db = Database()

    # Read SQL file
    sql_file = Path(__file__).parent.parent / 'models' / 'looker_formation_trends.sql'

    print(f"Reading SQL from: {sql_file}")
    with open(sql_file, 'r') as f:
        sql = f.read()

    print("Applying Looker formation trends view...")

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            try:
                # Execute the SQL (includes DROP, CREATE, and CREATE INDEX statements)
                # Use prepare=False to allow multiple statements
                cur.execute(sql, prepare=False)
                conn.commit()

                print("+ Successfully created app.formation_trends_detailed")

                # Get row count
                cur.execute("SELECT COUNT(*) as cnt FROM app.formation_trends_detailed", prepare=False)
                result = cur.fetchone()
                count = result['cnt'] if isinstance(result, dict) else result[0]
                print(f"+ View contains {count:,} records")

                # Show sample of dimensions
                print("\nSample geographic coverage:")
                cur.execute("""
                    SELECT
                        county_name,
                        COUNT(DISTINCT zip_code) as zip_count,
                        COUNT(DISTINCT naics_sector_name) as sector_count,
                        SUM(formation_count) as total_formations
                    FROM app.formation_trends_detailed
                    GROUP BY county_name
                    ORDER BY total_formations DESC
                """, prepare=False)

                print(f"{'County':<15} {'ZIPs':<8} {'Sectors':<10} {'Total Formations'}")
                print("-" * 50)
                for row in cur.fetchall():
                    if isinstance(row, dict):
                        print(f"{row['county_name']:<15} {row['zip_count']:<8} {row['sector_count']:<10} {row['total_formations']:>15,}")
                    else:
                        print(f"{row[0]:<15} {row[1]:<8} {row[2]:<10} {row[3]:>15,}")

                # Show time range
                print("\nTime range coverage:")
                cur.execute("""
                    SELECT
                        MIN(formation_month) as earliest,
                        MAX(formation_month) as latest,
                        COUNT(DISTINCT formation_month) as month_count
                    FROM app.formation_trends_detailed
                """, prepare=False)
                result = cur.fetchone()
                if isinstance(result, dict):
                    earliest, latest, month_count = result['earliest'], result['latest'], result['month_count']
                else:
                    earliest, latest, month_count = result
                print(f"  Earliest: {earliest}")
                print(f"  Latest: {latest}")
                print(f"  Months: {month_count}")

                # Refresh if requested
                if refresh:
                    print("\nRefreshing materialized view...")
                    cur.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY app.formation_trends_detailed", prepare=False)
                    conn.commit()
                    print("+ View refreshed successfully")

            except Exception as e:
                conn.rollback()
                print(f"X Error applying view: {e}")
                raise

def main():
    parser = argparse.ArgumentParser(
        description='Apply Looker Studio formation trends view'
    )
    parser.add_argument(
        '--refresh',
        action='store_true',
        help='Refresh the view after creation'
    )

    args = parser.parse_args()

    apply_looker_formation_trends(refresh=args.refresh)

    print("\n" + "="*70)
    print("NEXT STEPS FOR LOOKER STUDIO CONNECTION")
    print("="*70)
    print("""
1. Connect to Supabase from Looker Studio:
   - Go to Looker Studio (https://lookerstudio.google.com)
   - Create new data source → PostgreSQL
   - Connection details:
     * Host: db.your-project.supabase.co
     * Port: 5432
     * Database: postgres
     * Schema: app
     * Table: formation_trends_detailed

2. Key Dimensions to add to your dashboard:
   - Time: formation_month, formation_quarter, formation_year
   - Geography: county_name, city, zip_code
   - Industry: naics_sector_name, naics_subsector_name, cre_property_type

3. Key Metrics:
   - formation_count (SUM)
   - rolling_3m_avg (AVG) - for trend smoothing
   - yoy_change_pct (AVG) - for growth analysis

4. Suggested Visualizations:
   a) Time Series Line Chart:
      - X-axis: formation_month
      - Y-axis: SUM(formation_count)
      - Breakdown: county_name or naics_sector_name

   b) Geographic Heat Map:
      - Geographic dimension: zip_code
      - Metric: SUM(formation_count)
      - Filter: Last 12 months

   c) Sector Breakdown Pie Chart:
      - Dimension: cre_property_type
      - Metric: SUM(formation_count)

   d) Growth Table:
      - Dimensions: county_name, naics_sector_name
      - Metrics: SUM(formation_count), AVG(yoy_change_pct)
      - Sort by: yoy_change_pct DESC

5. Recommended Filters:
   - Date range slider (formation_month)
   - County dropdown (county_name)
   - Property type dropdown (cre_property_type)
   - Sector dropdown (naics_sector_name)

6. Refresh Schedule:
   - Set Looker to refresh data: Daily at 9:00 AM
   - Matches your ETL refresh pattern
   - Or manually refresh view: python scripts/refresh_app_views.py
""")

if __name__ == '__main__':
    main()
