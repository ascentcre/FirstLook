#!/usr/bin/env python3
"""
Check progress of data loaded from 2024-01-01

This script queries how many records have been loaded for each data type
since January 1, 2024. Safe to run simultaneously with load_from_2024.py
since it only performs read-only queries.

Usage:
    python scripts/check_progress_2024.py
"""
import sys
import io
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

from config.database import db

def check_progress():
    """Check progress of 2024 data load"""
    start_date = "2024-01-01"
    today = datetime.now().strftime("%Y-%m-%d")
    
    print("=" * 70)
    print("2024 Data Load Progress Check")
    print("=" * 70)
    print(f"Checking records from {start_date} to {today}")
    print()
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # 1. Sales Tax Permits
                cursor.execute("""
                    SELECT COUNT(*)::integer AS count 
                    FROM raw.sales_tax_permits 
                    WHERE outlet_permit_issue_date >= %s
                """, (start_date,), prepare=False)
                permits_result = cursor.fetchone()
                permits_count = permits_result.get('count') if hasattr(permits_result, 'get') else permits_result[0]
                
                # Check how many have socrata_id
                cursor.execute("""
                    SELECT COUNT(*)::integer AS count 
                    FROM raw.sales_tax_permits 
                    WHERE outlet_permit_issue_date >= %s
                      AND socrata_id IS NOT NULL
                """, (start_date,), prepare=False)
                permits_with_id_result = cursor.fetchone()
                permits_with_id = permits_with_id_result.get('count') if hasattr(permits_with_id_result, 'get') else permits_with_id_result[0]
                
                print("1. Sales Tax Permits:")
                print(f"   Total records: {permits_count:,}")
                print(f"   With socrata_id: {permits_with_id:,}")
                if permits_count > 0:
                    pct = (permits_with_id / permits_count) * 100
                    print(f"   Coverage: {pct:.1f}%")
                print()
                
                # 2. Mixed Beverage Receipts
                cursor.execute("""
                    SELECT COUNT(*)::integer AS count 
                    FROM raw.beverage_receipts 
                    WHERE report_month >= %s
                """, (start_date,), prepare=False)
                receipts_result = cursor.fetchone()
                receipts_count = receipts_result.get('count') if hasattr(receipts_result, 'get') else receipts_result[0]
                
                print("2. Mixed Beverage Receipts:")
                print(f"   Total records: {receipts_count:,}")
                print()
                
                # 3. Franchise Tax Status
                cursor.execute("""
                    SELECT COUNT(*)::integer AS count 
                    FROM raw.franchise_tax_status 
                    WHERE snapshot_date >= %s
                """, (start_date,), prepare=False)
                franchise_result = cursor.fetchone()
                franchise_count = franchise_result.get('count') if hasattr(franchise_result, 'get') else franchise_result[0]
                
                print("3. Franchise Tax Status:")
                print(f"   Total records: {franchise_count:,}")
                print()
                
                # Summary
                print("=" * 70)
                print("Summary:")
                print(f"  Sales Tax Permits: {permits_count:,}")
                print(f"  Beverage Receipts: {receipts_count:,}")
                print(f"  Franchise Tax: {franchise_count:,}")
                print(f"  Total: {permits_count + receipts_count + franchise_count:,}")
                print("=" * 70)
                
            finally:
                cursor.close()
                
    except Exception as e:
        print(f"\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    check_progress()
