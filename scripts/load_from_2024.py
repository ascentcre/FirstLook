#!/usr/bin/env python3
"""
Load all data from 2024-01-01 to today

This script fetches and loads active data types from the 2024 baseline:
- Sales Tax Permits (with socrata_id populated)
- Mixed Beverage Receipts

NOT LOADED (by design):
- Franchise Tax Status (3.3M records, not currently used)
  See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details

Usage:
    python scripts/load_from_2024.py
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

from data.texas_odp import TexasOpenDataClient
from services.raw_data_loader import RawDataLoader


def load_from_2024():
    """Load all data from 2024-01-01 to today"""
    print("=" * 70)
    print("Loading All Data from 2024-01-01")
    print("=" * 70)
    
    start_date = "2024-01-01"
    end_date = datetime.now().strftime("%Y-%m-%d")
    
    # Validate end_date is not in the future (safety check)
    today = datetime.now().date()
    end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
    if end_date_obj > today:
        print(f"⚠ Warning: end_date {end_date} is in the future, using today's date instead")
        end_date = today.strftime("%Y-%m-%d")
    
    print(f"Date range: {start_date} to {end_date}")
    print()
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    total_inserted = 0
    
    # ========================================================================
    # 1. Sales Tax Permits
    # ========================================================================
    print("\n" + "=" * 70)
    print("1. Loading Sales Tax Permits")
    print("=" * 70)
    print(f"Fetching permits from Texas ODP API...")
    print(f"(This may take a while - fetching ALL permits from {start_date})")
    print()
    
    permits = client.fetch_sales_tax_permits_by_date_range(
        start_date=start_date,
        end_date=end_date,
        apply_naics_filter=False,  # Get ALL permits, not just relevant NAICS
        page_size=1000
    )
    
    if permits:
        print(f"✓ Fetched {len(permits):,} permit records from API")
        
        # Check how many have socrata_id
        with_socrata_id = sum(1 for p in permits if p.get(":id") or p.get("id"))
        print(f"  - {with_socrata_id:,} have :id from API")
        print()
        
        print(f"Loading into raw.sales_tax_permits...")
        inserted = loader.load_sales_tax_permits(
            permits,
            source_file=f"load_from_2024_{start_date}_{end_date}"
        )
        total_inserted += inserted
        
        print(f"  ✓ Inserted: {inserted:,} new records")
        print(f"  ✓ Skipped: {len(permits) - inserted:,} duplicates")
    else:
        print("  ⚠ No permits fetched from API")
    
    # ========================================================================
    # 2. Mixed Beverage Receipts
    # ========================================================================
    print("\n" + "=" * 70)
    print("2. Loading Mixed Beverage Receipts")
    print("=" * 70)
    print(f"Fetching beverage receipts from {start_date} to {end_date}...")
    print()
    
    try:
        receipts = client.fetch_mixed_beverage_receipts_by_date_range(
            start_date=start_date,
            end_date=end_date
        )
        
        if receipts:
            print(f"✓ Fetched {len(receipts):,} receipt records from API")
            print()
            
            print(f"Loading into raw.beverage_receipts...")
            inserted = loader.load_beverage_receipts(
                receipts,
                source_file=f"load_from_2024_{start_date}_{end_date}"
            )
            total_inserted += inserted
            
            print(f"  ✓ Inserted: {inserted:,} new records")
            print(f"  ✓ Skipped: {len(receipts) - inserted:,} duplicates")
        else:
            print("  ⚠ No beverage receipts fetched from API")
    except Exception as e:
        print(f"  ✗ Error fetching beverage receipts: {e}")
        print("  ⚠ Skipping beverage receipts and continuing with other data types...")
        import traceback
        traceback.print_exc()
    
    # ========================================================================
    # 3. Franchise Tax Status - SKIPPED
    # ========================================================================
    # NOTE: Franchise Tax Status loading is DISABLED
    # Reason: Dataset has 3.3M records and data is not currently used in the application
    #
    # This data was designed for a future "office tenant pipeline" feature that is not yet implemented.
    # Loading 3.3M unused records would:
    # - Consume ~850 MB storage (exceeds Supabase free tier)
    # - Take ~3 hours to load
    # - Require 3,300 API requests
    # - Provide no immediate value
    #
    # To re-enable if needed:
    # 1. Use incremental loading (last 180 days, target counties only ~25K records)
    # 2. Uncomment the code below
    # 3. See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details
    # ========================================================================
    print("\n" + "=" * 70)
    print("3. Franchise Tax Status - SKIPPED")
    print("=" * 70)
    print("⏭️  Franchise tax loading is disabled (3.3M records, not currently used)")
    print("   See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details")
    print()

    # COMMENTED OUT - Uncomment only if implementing office tenant pipeline
    # try:
    #     franchise_records = client.fetch_franchise_tax_permits_by_date_range(
    #         start_date=start_date,
    #         end_date=end_date
    #     )
    #
    #     if franchise_records:
    #         print(f"✓ Fetched {len(franchise_records):,} franchise tax records from API")
    #         print()
    #
    #         print(f"Loading into raw.franchise_tax_status...")
    #         inserted = loader.load_franchise_tax_status(
    #             franchise_records,
    #             source_file=f"load_from_2024_{start_date}_{end_date}",
    #             snapshot_date=end_date
    #         )
    #         total_inserted += inserted
    #
    #         print(f"  ✓ Inserted: {inserted:,} new records")
    #         print(f"  ✓ Skipped: {len(franchise_records) - inserted:,} duplicates")
    #     else:
    #         print("  ⚠ No franchise tax records fetched from API")
    # except Exception as e:
    #     print(f"  ✗ Error fetching franchise tax records: {e}")
    #     print("  ⚠ Skipping franchise tax and continuing...")
    #     import traceback
    #     traceback.print_exc()
    
    # ========================================================================
    # Summary
    # ========================================================================
    print("\n" + "=" * 70)
    print("✓ Load Complete!")
    print("=" * 70)
    print(f"Total records inserted: {total_inserted:,}")
    print()
    print("Next step: Run migration to set socrata_id as primary key:")
    print("  python scripts/migrate_add_socrata_id.py")
    print("=" * 70)
    
    return total_inserted


if __name__ == "__main__":
    try:
        loaded = load_from_2024()
        sys.exit(0)
    except KeyboardInterrupt:
        print("\n\n⚠ Load interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
