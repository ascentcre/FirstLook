#!/usr/bin/env python3
"""
Load Franchise Tax Status from Texas ODP

⚠️ WARNING: DATASET HAS 3.3 MILLION RECORDS ⚠️

This data is NOT currently used in the FirstLook application.
It was designed for a future "office tenant pipeline" feature that is not yet implemented.

RECOMMENDED: Do NOT use --fetch-all (loads 3.3M records, ~850 MB, takes 3 hours)
RECOMMENDED: Use incremental loading with date range + target counties only

This script fetches and loads franchise tax status records into raw.franchise_tax_status.

Usage:
    # RECOMMENDED: Load recent data only (last 180 days)
    python scripts/load_franchise_tax.py --start-date 2025-07-01 --end-date 2026-01-20

    # Load by date range (use narrow ranges)
    python scripts/load_franchise_tax.py --start-date 2024-01-01 --end-date 2024-12-31

    # ⛔ NOT RECOMMENDED: Load ALL records (3.3M records, ~3 hours)
    # python scripts/load_franchise_tax.py --fetch-all

See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details and recommendations.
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


def load_franchise_tax(start_date: str = None, end_date: str = None, fetch_all: bool = False):
    """
    Load franchise tax status from start_date to end_date, or fetch all records.
    
    ⛔ DISABLED: Franchise tax loading has been stopped per user request.
    This function will exit immediately without fetching or loading any data.
    
    Args:
        start_date: Start date in YYYY-MM-DD format (optional if fetch_all=True)
        end_date: End date in YYYY-MM-DD format (optional if fetch_all=True)
        fetch_all: If True, fetch all records without date filtering
    """
    print("=" * 70)
    print("⛔ Franchise Tax Status Loading - DISABLED")
    print("=" * 70)
    print()
    print("Franchise tax status data fetching and loading to Supabase has been stopped.")
    print()
    print("Reason: Dataset has 3.3M records and data is not currently used in the application.")
    print()
    print("To re-enable franchise tax loading:")
    print("  1. Remove or modify this early exit in scripts/load_franchise_tax.py")
    print("  2. See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details")
    print()
    print("=" * 70)
    sys.exit(0)
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    if fetch_all:
        print("Fetching ALL franchise tax status records (no date filter)...")
        print()
        
        try:
            franchise_records = client.fetch_all_franchise_tax_status()
            snapshot_date = end_date or datetime.now().strftime("%Y-%m-%d")
        except Exception as e:
            print(f"  ✗ Error fetching all franchise tax records: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    else:
        if not start_date or not end_date:
            print("✗ Error: start_date and end_date are required when fetch_all=False")
            sys.exit(1)
        
        print(f"Date range: {start_date} to {end_date}")
        print()
        print(f"Fetching franchise tax permits from {start_date} to {end_date}...")
        print()
        
        try:
            franchise_records = client.fetch_franchise_tax_permits_by_date_range(
                start_date=start_date,
                end_date=end_date
            )
            snapshot_date = end_date
        except Exception as e:
            print(f"  ✗ Error fetching franchise tax records: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)
    
    if franchise_records:
            print(f"✓ Fetched {len(franchise_records):,} franchise tax records from API")
            print()
            
            print(f"Loading into raw.franchise_tax_status...")
            if fetch_all:
                source_file = f"load_franchise_tax_all_{snapshot_date}"
            else:
                source_file = f"load_franchise_tax_{start_date}_{end_date}"
            
            inserted = loader.load_franchise_tax_status(
                franchise_records,
                source_file=source_file,
                snapshot_date=snapshot_date
            )
            
            print(f"  ✓ Inserted: {inserted:,} new records")
            print(f"  ✓ Skipped: {len(franchise_records) - inserted:,} duplicates")
            
            print("\n" + "=" * 70)
            print("✓ Load Complete!")
            print("=" * 70)
            print(f"Total records inserted: {inserted:,}")
            print("=" * 70)
            
            return inserted
    else:
        print("  ⚠ No franchise tax records fetched from API")
        return 0


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description="Load franchise tax status from Texas ODP into raw.franchise_tax_status"
    )
    parser.add_argument(
        "--start-date",
        type=str,
        default="2024-01-01",
        help="Start date in YYYY-MM-DD format (default: 2024-01-01)"
    )
    parser.add_argument(
        "--end-date",
        type=str,
        default=None,
        help="End date in YYYY-MM-DD format (default: today)"
    )
    parser.add_argument(
        "--fetch-all",
        action="store_true",
        help="Fetch all franchise tax status records without date filtering"
    )
    
    args = parser.parse_args()
    
    fetch_all = args.fetch_all
    
    if fetch_all:
        # When fetching all, we still need an end_date for snapshot_date
        end_date = args.end_date or datetime.now().strftime("%Y-%m-%d")
        start_date = None
        
        # Validate end_date format if provided
        if args.end_date:
            try:
                datetime.strptime(end_date, "%Y-%m-%d")
            except ValueError:
                print(f"✗ Error: Invalid end_date format. Use YYYY-MM-DD format.")
                print(f"  End date: {end_date}")
                sys.exit(1)
    else:
        start_date = args.start_date
        end_date = args.end_date or datetime.now().strftime("%Y-%m-%d")
        
        # Validate dates
        today = datetime.now().date()
        try:
            start_date_obj = datetime.strptime(start_date, "%Y-%m-%d").date()
            end_date_obj = datetime.strptime(end_date, "%Y-%m-%d").date()
        except ValueError as e:
            print(f"✗ Error: Invalid date format. Use YYYY-MM-DD format.")
            print(f"  Start date: {start_date}")
            print(f"  End date: {end_date}")
            sys.exit(1)
        
        # Validate end_date is not in the future (safety check)
        if end_date_obj > today:
            print(f"⚠ Warning: end_date {end_date} is in the future, using today's date ({today.strftime('%Y-%m-%d')}) instead")
            end_date = today.strftime("%Y-%m-%d")
            end_date_obj = today
        
        # Validate start_date <= end_date
        if start_date_obj > end_date_obj:
            print(f"✗ Error: start_date ({start_date}) must be <= end_date ({end_date})")
            sys.exit(1)
    
    try:
        loaded = load_franchise_tax(start_date, end_date, fetch_all=fetch_all)
        sys.exit(0)
    except KeyboardInterrupt:
        print("\n\n⚠ Load interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
