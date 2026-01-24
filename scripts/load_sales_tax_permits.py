#!/usr/bin/env python3
"""
Load Sales Tax Permits from Texas ODP

This script fetches and loads sales tax permits into raw.sales_tax_permits.

Usage:
    python scripts/load_sales_tax_permits.py
    python scripts/load_sales_tax_permits.py --start-date 2024-01-01 --end-date 2024-12-31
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


def load_sales_tax_permits(start_date: str, end_date: str):
    """Load sales tax permits from start_date to end_date"""
    print("=" * 70)
    print("Loading Sales Tax Permits")
    print("=" * 70)
    print(f"Date range: {start_date} to {end_date}")
    print()
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    print("Fetching permits from Texas ODP API...")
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
            source_file=f"load_sales_tax_permits_{start_date}_{end_date}"
        )
        
        print(f"  ✓ Inserted: {inserted:,} new records")
        print(f"  ✓ Skipped: {len(permits) - inserted:,} duplicates")
        
        print("\n" + "=" * 70)
        print("✓ Load Complete!")
        print("=" * 70)
        print(f"Total records inserted: {inserted:,}")
        print()
        print("Next step: Run migration to set socrata_id as primary key:")
        print("  python scripts/migrate_add_socrata_id.py")
        print("=" * 70)
        
        return inserted
    else:
        print("  ⚠ No permits fetched from API")
        return 0


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description="Load sales tax permits from Texas ODP into raw.sales_tax_permits"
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
        loaded = load_sales_tax_permits(start_date, end_date)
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
