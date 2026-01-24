#!/usr/bin/env python3
"""
Load Mixed Beverage Receipts from Texas ODP

This script fetches and loads mixed beverage receipts into raw.beverage_receipts.

Usage:
    python scripts/load_beverage_receipts.py
    python scripts/load_beverage_receipts.py --start-date 2024-01-01 --end-date 2024-12-31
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


def load_beverage_receipts(start_date: str, end_date: str):
    """Load mixed beverage receipts from start_date to end_date"""
    print("=" * 70)
    print("Loading Mixed Beverage Receipts")
    print("=" * 70)
    print(f"Date range: {start_date} to {end_date}")
    print()
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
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
                source_file=f"load_beverage_receipts_{start_date}_{end_date}"
            )
            
            print(f"  ✓ Inserted: {inserted:,} new records")
            print(f"  ✓ Skipped: {len(receipts) - inserted:,} duplicates")
            
            print("\n" + "=" * 70)
            print("✓ Load Complete!")
            print("=" * 70)
            print(f"Total records inserted: {inserted:,}")
            print("=" * 70)
            
            return inserted
        else:
            print("  ⚠ No beverage receipts fetched from API")
            return 0
    except Exception as e:
        error_msg = str(e)
        print(f"  ✗ Error fetching beverage receipts: {error_msg}")
        
        # Provide helpful error message for 400 Bad Request
        if "400" in error_msg or "Bad Request" in error_msg:
            print()
            print("  💡 Troubleshooting tips:")
            print("     - The API may not support this date range")
            print("     - Try a smaller date range (e.g., one year at a time)")
            print("     - Ensure dates are not in the future")
            print("     - Check if the API endpoint is available")
            print(f"     - Current date range: {start_date} to {end_date}")
        
        import traceback
        traceback.print_exc()
        sys.exit(1)


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description="Load mixed beverage receipts from Texas ODP into raw.beverage_receipts"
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
    
    args = parser.parse_args()
    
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
        loaded = load_beverage_receipts(start_date, end_date)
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
