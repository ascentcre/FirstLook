#!/usr/bin/env python3
"""Quick script to check NULL socrata_id counts by criteria"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

with db.get_connection() as conn:
    cursor = conn.cursor()
    try:
        # Total NULL records
        cursor.execute("SELECT COUNT(*)::integer AS count FROM raw.sales_tax_permits WHERE socrata_id IS NULL", prepare=False)
        total = cursor.fetchone()
        total_count = total.get('count') if hasattr(total, 'get') else total[0]
        print(f"Total NULL socrata_id records: {total_count:,}")
        
        # Active permits (responsibility_end_date IS NULL) from last 90 days
        cursor.execute("""
            SELECT COUNT(*)::integer AS count 
            FROM raw.sales_tax_permits 
            WHERE socrata_id IS NULL
              AND responsibility_end_date IS NULL
              AND responsibility_begin_date >= CURRENT_DATE - INTERVAL '90 days'
        """, prepare=False)
        active_90 = cursor.fetchone()
        active_90_count = active_90.get('count') if hasattr(active_90, 'get') else active_90[0]
        print(f"Active permits (last 90 days): {active_90_count:,}")
        
        # Active permits from last 365 days
        cursor.execute("""
            SELECT COUNT(*)::integer AS count 
            FROM raw.sales_tax_permits 
            WHERE socrata_id IS NULL
              AND responsibility_end_date IS NULL
              AND responsibility_begin_date >= CURRENT_DATE - INTERVAL '365 days'
        """, prepare=False)
        active_365 = cursor.fetchone()
        active_365_count = active_365.get('count') if hasattr(active_365, 'get') else active_365[0]
        print(f"Active permits (last 365 days): {active_365_count:,}")
        
        # All active permits (any date)
        cursor.execute("""
            SELECT COUNT(*)::integer AS count 
            FROM raw.sales_tax_permits 
            WHERE socrata_id IS NULL
              AND responsibility_end_date IS NULL
        """, prepare=False)
        all_active = cursor.fetchone()
        all_active_count = all_active.get('count') if hasattr(all_active, 'get') else all_active[0]
        print(f"All active permits (any date): {all_active_count:,}")
        
        # Check how many have NULL responsibility_begin_date
        cursor.execute("""
            SELECT COUNT(*)::integer AS count 
            FROM raw.sales_tax_permits 
            WHERE socrata_id IS NULL
              AND responsibility_end_date IS NULL
              AND responsibility_begin_date IS NULL
        """, prepare=False)
        null_dates = cursor.fetchone()
        null_dates_count = null_dates.get('count') if hasattr(null_dates, 'get') else null_dates[0]
        print(f"Active permits with NULL responsibility_begin_date: {null_dates_count:,}")
        
        # Check date range of non-NULL dates
        cursor.execute("""
            SELECT 
                MIN(responsibility_begin_date) as min_date,
                MAX(responsibility_begin_date) as max_date
            FROM raw.sales_tax_permits 
            WHERE socrata_id IS NULL
              AND responsibility_end_date IS NULL
              AND responsibility_begin_date IS NOT NULL
        """, prepare=False)
        date_range = cursor.fetchone()
        if date_range and (date_range.get('min_date') if hasattr(date_range, 'get') else date_range[0]):
            min_date = date_range.get('min_date') if hasattr(date_range, 'get') else date_range[0]
            max_date = date_range.get('max_date') if hasattr(date_range, 'get') else date_range[1]
            print(f"Date range (non-NULL dates): {min_date} to {max_date}")
        else:
            print("No records with non-NULL responsibility_begin_date found")
        
        print("\nRecommendation:")
        if null_dates_count > 0:
            print(f"  {null_dates_count:,} records have NULL responsibility_begin_date")
            print("  The backfill script filters by date, so these won't match.")
            print("  Consider: Remove date filter or handle NULL dates differently")
        elif all_active_count > 0:
            print(f"  Run: python scripts/backfill_socrata_ids.py --days-back 365")
            print("  (or larger if you have records older than 1 year)")
    finally:
        cursor.close()
