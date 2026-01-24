#!/usr/bin/env python3
"""
Backfill socrata_id for existing records in raw.sales_tax_permits

This script re-fetches permits from Texas ODP API to populate socrata_id
for records that currently have socrata_id IS NULL.

Usage:
    python scripts/backfill_socrata_ids.py --days-back 365
"""

import sys
import io
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict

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
from config.database import db


def backfill_socrata_ids(days_back: int = 365, batch_size: int = 1000):
    """
    Backfill socrata_id for existing records that don't have one.
    
    Args:
        days_back: Number of days to look back for permits
        batch_size: Batch size for updates
    """
    print("=" * 70)
    print("Backfilling socrata_id for existing records")
    print("=" * 70)
    
    # Check how many records need socrata_id
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            # Check records with NULL responsibility_begin_date (need to match without date)
            cur.execute("""
                SELECT COUNT(*)::integer as count
                FROM raw.sales_tax_permits
                WHERE socrata_id IS NULL
                  AND responsibility_end_date IS NULL
                  AND responsibility_begin_date IS NULL
            """, prepare=False)
            result = cur.fetchone()
            records_null_date = result.get("count") if hasattr(result, 'get') else result[0] if result else 0
            
            # Check records with non-NULL responsibility_begin_date (can match by date)
            cur.execute("""
                SELECT COUNT(*)::integer as count
                FROM raw.sales_tax_permits
                WHERE socrata_id IS NULL
                  AND responsibility_end_date IS NULL
                  AND responsibility_begin_date IS NOT NULL
                  AND responsibility_begin_date >= CURRENT_DATE - INTERVAL '%s days'
            """, (days_back,), prepare=False)
            result = cur.fetchone()
            records_with_date = result.get("count") if hasattr(result, 'get') else result[0] if result else 0
            
            records_needing_id = records_null_date + records_with_date
    
    if records_needing_id == 0:
        print("✓ No records need socrata_id backfill")
        return 0
    
    print(f"Found {records_needing_id} records needing socrata_id")
    print(f"  - {records_null_date} with NULL responsibility_begin_date (match by taxpayer/outlet)")
    print(f"  - {records_with_date} with date >= {days_back} days ago (match by taxpayer/outlet/date)")
    print(f"Fetching permits from last {days_back} days to match...")
    
    # Fetch permits from API
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    # Use 2024-01-01 as baseline start date (COVID baseline), or calculate from days_back
    baseline_start = datetime(2024, 1, 1)
    calculated_start = datetime.now() - timedelta(days=days_back)
    # Use whichever is more recent (smaller date range)
    actual_start = max(baseline_start, calculated_start)
    
    # Use fetch_sales_tax_permits_by_date_range to get raw permit dicts with :id
    start_date = actual_start.strftime("%Y-%m-%d")
    end_date = datetime.now().strftime("%Y-%m-%d")
    
    print(f"Fetching permits from {start_date} to {end_date}...")
    permits = client.fetch_sales_tax_permits_by_date_range(
        start_date=start_date,
        end_date=end_date,
        apply_naics_filter=False,  # Get all permits, not just relevant NAICS
        page_size=1000
    )
    
    print(f"Fetched {len(permits)} permit records from API")
    
    # Create mapping of (taxpayer_number, outlet_number) -> socrata_id
    # Also create date-specific mapping for records with dates
    permit_map_by_key = {}  # (taxpayer, outlet) -> socrata_id (for NULL dates)
    permit_map_by_date = {}  # (taxpayer, outlet, date) -> socrata_id (for non-NULL dates)
    
    for permit in permits:
        taxpayer_number = permit.get("taxpayer_number")
        outlet_number = permit.get("outlet_number")
        responsibility_begin_date = permit.get("responsibility_begin_date")
        socrata_id = permit.get(":id") or permit.get("id")
        
        if taxpayer_number and outlet_number and socrata_id:
            key = (str(taxpayer_number), str(outlet_number))
            permit_map_by_key[key] = socrata_id  # Always store for taxpayer/outlet match
            
            # Also store with date for precise matching when date is available
            if responsibility_begin_date:
                date_key = (str(taxpayer_number), str(outlet_number), str(responsibility_begin_date))
                permit_map_by_date[date_key] = socrata_id
    
    print(f"Created mapping for {len(permit_map_by_key)} permits (by taxpayer/outlet)")
    if permit_map_by_date:
        print(f"  - {len(permit_map_by_date)} with date matches available")
    
    # Update existing records with socrata_id where we have a match
    updated_count = 0
    
    with db.get_connection() as conn:
        with conn.cursor() as cur:
            # Get all records needing socrata_id (both NULL and non-NULL dates)
            cur.execute("""
                SELECT taxpayer_number, outlet_number, responsibility_begin_date
                FROM raw.sales_tax_permits
                WHERE socrata_id IS NULL
                  AND responsibility_end_date IS NULL
            """, prepare=False)
            records = cur.fetchall()
            
            print(f"Updating {len(records)} records...")
            
            # Update query - handle both NULL and non-NULL dates
            update_query_with_date = """
                UPDATE raw.sales_tax_permits
                SET socrata_id = %s
                WHERE taxpayer_number = %s
                  AND outlet_number = %s
                  AND responsibility_begin_date = %s
                  AND socrata_id IS NULL
            """
            
            update_query_null_date = """
                UPDATE raw.sales_tax_permits
                SET socrata_id = %s
                WHERE taxpayer_number = %s
                  AND outlet_number = %s
                  AND responsibility_begin_date IS NULL
                  AND socrata_id IS NULL
            """
            
            for record in records:
                taxpayer_number = str(record.get("taxpayer_number") or record[0])
                outlet_number = str(record.get("outlet_number") or record[1])
                responsibility_begin_date = record.get("responsibility_begin_date") if hasattr(record, 'get') else record[2]
                
                # Try date-specific match first (more precise), then fall back to taxpayer/outlet only
                socrata_id = None
                if responsibility_begin_date:
                    date_key = (taxpayer_number, outlet_number, str(responsibility_begin_date))
                    socrata_id = permit_map_by_date.get(date_key)
                
                # Fall back to taxpayer/outlet match if date match failed or date is NULL
                if not socrata_id:
                    key = (taxpayer_number, outlet_number)
                    socrata_id = permit_map_by_key.get(key)
                
                if socrata_id:
                    try:
                        if responsibility_begin_date:
                            cur.execute(
                                update_query_with_date,
                                (socrata_id, taxpayer_number, outlet_number, responsibility_begin_date),
                                prepare=False
                            )
                        else:
                            cur.execute(
                                update_query_null_date,
                                (socrata_id, taxpayer_number, outlet_number),
                                prepare=False
                            )
                        if cur.rowcount > 0:
                            updated_count += 1
                    except Exception as e:
                        print(f"  Warning: Failed to update {taxpayer_number}/{outlet_number}: {e}")
            
            conn.commit()
    
    print(f"✓ Updated {updated_count} records with socrata_id")
    print("=" * 70)
    
    return updated_count


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Backfill socrata_id for existing records")
    parser.add_argument(
        "--days-back",
        type=int,
        default=365,
        help="Number of days to look back (default: 365)"
    )
    
    args = parser.parse_args()
    
    try:
        updated = backfill_socrata_ids(days_back=args.days_back)
        print(f"\nCompleted: {updated} records updated")
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
