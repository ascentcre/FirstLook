#!/usr/bin/env python3
"""
Test ETL Flow Script

Quick test to verify the full ETL flow:
1. Fetch permits from Texas ODP (with socrata_id)
2. Load into raw.sales_tax_permits
3. Verify socrata_id is stored correctly
4. Check deduplication works
"""
import sys
from pathlib import Path
from datetime import datetime, timedelta

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.texas_odp import TexasOpenDataClient
from services.raw_data_loader import RawDataLoader
from config.database import db


def test_etl_flow(days_back: int = 7):
    """Test the complete ETL flow"""
    print("=" * 70)
    print("Testing Full ETL Flow")
    print("=" * 70)
    
    # Step 1: Fetch permits from API
    print(f"\n[1/4] Fetching permits from Texas ODP (last {days_back} days)...")
    client = TexasOpenDataClient()
    permits = client.fetch_sales_tax_permits(days_back=days_back)
    
    if not permits:
        print("❌ No permits fetched from API")
        return False
    
    print(f"✓ Fetched {len(permits)} permits from API")
    
    # Check socrata_id in fetched data
    sample = permits[0]
    if "socrata_id" not in sample or not sample["socrata_id"]:
        print("❌ socrata_id not found in fetched permits!")
        print(f"   Sample keys: {list(sample.keys())[:10]}")
        return False
    
    print(f"✓ socrata_id found in fetched data: {sample['socrata_id']}")
    
    # Step 2: Load into raw table
    print(f"\n[2/4] Loading permits into raw.sales_tax_permits...")
    loader = RawDataLoader()
    
    # Convert normalized permits back to raw format for loader
    # The loader expects raw permit dicts, but we have normalized ones
    # We need to use the raw data from fetch_sales_tax_permits_by_date_range
    # OR the loader can handle normalized dicts if they have the right keys
    
    # Actually, let's use fetch_sales_tax_permits_by_date_range which returns raw data
    start_date = (datetime.now() - timedelta(days=days_back)).strftime("%Y-%m-%d")
    end_date = datetime.now().strftime("%Y-%m-%d")
    
    print(f"   Fetching raw permits from {start_date} to {end_date}...")
    raw_permits = client.fetch_sales_tax_permits_by_date_range(
        start_date=start_date,
        end_date=end_date,
        apply_naics_filter=True  # Same filter as fetch_sales_tax_permits
    )
    
    if not raw_permits:
        print("❌ No raw permits fetched")
        return False
    
    print(f"✓ Fetched {len(raw_permits)} raw permits")
    
    # Check socrata_id in raw data
    raw_sample = raw_permits[0]
    raw_id = raw_sample.get(":id") or raw_sample.get("id") or raw_sample.get("socrata_id")
    if not raw_id:
        print("❌ :id not found in raw permits!")
        print(f"   Sample keys: {list(raw_sample.keys())[:10]}")
        return False
    
    print(f"✓ :id found in raw data: {raw_id}")
    
    # Load first 50 permits (small test batch)
    test_batch = raw_permits[:50]
    print(f"\n[3/4] Loading {len(test_batch)} permits into database...")
    inserted = loader.load_sales_tax_permits(
        test_batch,
        source_file=f"test_etl_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    )
    
    print(f"✓ Inserted {inserted} new records (skipped {len(test_batch) - inserted} duplicates)")
    
    # Step 3: Verify data in database
    print(f"\n[4/4] Verifying data in raw.sales_tax_permits...")
    with db.get_connection() as conn:
        cursor = conn.cursor()
        try:
            # Check if socrata_id is populated
            cursor.execute("""
                SELECT socrata_id, taxpayer_number, outlet_number, outlet_permit_issue_date
                FROM raw.sales_tax_permits
                WHERE socrata_id IS NOT NULL
                ORDER BY loaded_at DESC
                LIMIT 5
            """)
            rows = cursor.fetchall()
            
            if not rows:
                print("❌ No records with socrata_id found in database!")
                return False
            
            print(f"✓ Found {len(rows)} records with socrata_id in database:")
            for row in rows:
                socrata_id, taxpayer_num, outlet_num, issue_date = row
                print(f"   socrata_id: {socrata_id}, taxpayer: {taxpayer_num}, outlet: {outlet_num}")
            
            # Check for duplicates (should have none if socrata_id is primary key)
            cursor.execute("""
                SELECT socrata_id, COUNT(*) as cnt
                FROM raw.sales_tax_permits
                WHERE socrata_id IS NOT NULL
                GROUP BY socrata_id
                HAVING COUNT(*) > 1
                LIMIT 5
            """)
            duplicates = cursor.fetchall()
            
            if duplicates:
                print(f"⚠ Warning: Found {len(duplicates)} duplicate socrata_id values!")
                for dup_id, cnt in duplicates:
                    print(f"   socrata_id {dup_id} appears {cnt} times")
            else:
                print("✓ No duplicate socrata_id values found (primary key constraint working)")
            
        finally:
            cursor.close()
    
    print("\n" + "=" * 70)
    print("✓ ETL Flow Test Complete!")
    print(f"  - Fetched: {len(permits)} normalized permits, {len(raw_permits)} raw permits")
    print(f"  - Loaded: {inserted} new records")
    print(f"  - Verified: socrata_id stored correctly")
    print("=" * 70)
    
    return True


if __name__ == "__main__":
    try:
        success = test_etl_flow(days_back=7)
        sys.exit(0 if success else 1)
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
