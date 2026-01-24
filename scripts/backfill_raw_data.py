#!/usr/bin/env python3
"""
Historical Backfill Script for Raw Data Layer

Fetches and loads all historical data from Texas ODP (2015-present) into raw.* tables.
Supports chunking by year or quarter to avoid timeouts and rate limits.
"""
import sys
import io
import time
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Tuple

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
from config.settings import settings


def get_date_ranges_by_year(start_year: int, end_year: int) -> List[Tuple[str, str]]:
    """Generate date ranges by year"""
    ranges = []
    for year in range(start_year, end_year + 1):
        start_date = f"{year}-01-01"
        # End date is last day of year, or current date if current year
        if year == datetime.now().year:
            end_date = datetime.now().strftime("%Y-%m-%d")
        else:
            end_date = f"{year}-12-31"
        ranges.append((start_date, end_date))
    return ranges


def get_date_ranges_by_quarter(start_year: int, end_year: int) -> List[Tuple[str, str]]:
    """Generate date ranges by quarter"""
    ranges = []
    quarters = [
        ("01-01", "03-31"),
        ("04-01", "06-30"),
        ("07-01", "09-30"),
        ("10-01", "12-31"),
    ]
    
    for year in range(start_year, end_year + 1):
        for quarter_num, (start_month_day, end_month_day) in enumerate(quarters, 1):
            start_date = f"{year}-{start_month_day}"
            end_date = f"{year}-{end_month_day}"
            
            # If current year/quarter, use current date as end
            if year == datetime.now().year:
                current_quarter = (datetime.now().month - 1) // 3 + 1
                if quarter_num > current_quarter:
                    continue
                elif quarter_num == current_quarter:
                    end_date = datetime.now().strftime("%Y-%m-%d")
            
            ranges.append((start_date, end_date))
    return ranges


def backfill_sales_tax_permits(
    start_year: int = 2015,
    end_year: int = None,
    chunk_by: str = "year",
    counties: List[str] = None,
    rate_limit_seconds: float = 2.0,
) -> int:
    """
    Backfill sales tax permits into raw.sales_tax_permits.
    
    Args:
        start_year: Starting year (default: 2015)
        end_year: Ending year (default: current year)
        chunk_by: "year" or "quarter" for chunking
        counties: Optional county filter
        rate_limit_seconds: Seconds to wait between chunks
        
    Returns:
        Total number of records loaded
    """
    if end_year is None:
        end_year = datetime.now().year
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    if chunk_by == "year":
        date_ranges = get_date_ranges_by_year(start_year, end_year)
    elif chunk_by == "quarter":
        date_ranges = get_date_ranges_by_quarter(start_year, end_year)
    else:
        raise ValueError(f"Invalid chunk_by: {chunk_by}. Must be 'year' or 'quarter'")
    
    total_loaded = 0
    total_chunks = len(date_ranges)
    
    print("=" * 70)
    print(f"Backfilling Sales Tax Permits: {start_year}-{end_year} ({chunk_by} chunks)")
    print(f"Total chunks: {total_chunks}")
    print("=" * 70)
    
    for idx, (start_date, end_date) in enumerate(date_ranges, 1):
        print(f"\n[{idx}/{total_chunks}] Fetching {start_date} to {end_date}...")
        
        try:
            # Fetch ALL permits (no NAICS filter)
            permits = client.fetch_sales_tax_permits_by_date_range(
                start_date=start_date,
                end_date=end_date,
                counties=counties,
                apply_naics_filter=False,  # Fetch ALL businesses for raw layer
            )
            
            if not permits:
                print(f"  No permits found for this period")
                time.sleep(rate_limit_seconds)
                continue
            
            print(f"  Loaded {len(permits)} permits from API")
            
            # Load into raw table
            inserted = loader.load_sales_tax_permits(permits, source_file=f"backfill_{start_date}_{end_date}")
            total_loaded += inserted
            
            print(f"  ✓ Inserted {inserted} new records (skipped {len(permits) - inserted} duplicates)")
            
        except Exception as e:
            print(f"  ✗ Error processing {start_date} to {end_date}: {e}")
            import traceback
            traceback.print_exc()
            # Continue with next chunk
        
        # Rate limiting between chunks
        if idx < total_chunks:
            time.sleep(rate_limit_seconds)
    
    print("\n" + "=" * 70)
    print(f"✓ Backfill complete: {total_loaded} total records loaded")
    print("=" * 70)
    
    return total_loaded


def backfill_beverage_receipts(
    start_year: int = 2015,
    end_year: int = None,
    chunk_by: str = "year",
    counties: List[str] = None,
    rate_limit_seconds: float = 2.0,
) -> int:
    """
    Backfill beverage receipts into raw.beverage_receipts.
    
    Args:
        start_year: Starting year (default: 2015)
        end_year: Ending year (default: current year)
        chunk_by: "year" or "quarter" for chunking
        counties: Optional county filter
        rate_limit_seconds: Seconds to wait between chunks
        
    Returns:
        Total number of records loaded
    """
    if end_year is None:
        end_year = datetime.now().year
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    if chunk_by == "year":
        date_ranges = get_date_ranges_by_year(start_year, end_year)
    elif chunk_by == "quarter":
        date_ranges = get_date_ranges_by_quarter(start_year, end_year)
    else:
        raise ValueError(f"Invalid chunk_by: {chunk_by}. Must be 'year' or 'quarter'")
    
    total_loaded = 0
    total_chunks = len(date_ranges)
    
    print("=" * 70)
    print(f"Backfilling Beverage Receipts: {start_year}-{end_year} ({chunk_by} chunks)")
    print(f"Total chunks: {total_chunks}")
    print("=" * 70)
    
    for idx, (start_date, end_date) in enumerate(date_ranges, 1):
        print(f"\n[{idx}/{total_chunks}] Fetching {start_date} to {end_date}...")
        
        try:
            receipts = client.fetch_mixed_beverage_receipts_by_date_range(
                start_date=start_date,
                end_date=end_date,
                counties=counties,
            )
            
            if not receipts:
                print(f"  No receipts found for this period")
                time.sleep(rate_limit_seconds)
                continue
            
            print(f"  Loaded {len(receipts)} receipts from API")
            
            # Load into raw table
            inserted = loader.load_beverage_receipts(receipts, source_file=f"backfill_{start_date}_{end_date}")
            total_loaded += inserted
            
            print(f"  ✓ Inserted {inserted} new records (skipped {len(receipts) - inserted} duplicates)")
            
        except Exception as e:
            print(f"  ✗ Error processing {start_date} to {end_date}: {e}")
            import traceback
            traceback.print_exc()
            # Continue with next chunk
        
        # Rate limiting between chunks
        if idx < total_chunks:
            time.sleep(rate_limit_seconds)
    
    print("\n" + "=" * 70)
    print(f"✓ Backfill complete: {total_loaded} total records loaded")
    print("=" * 70)
    
    return total_loaded


def backfill_franchise_tax_status(
    start_year: int = 2015,
    end_year: int = None,
    chunk_by: str = "year",
    counties: List[str] = None,
    rate_limit_seconds: float = 2.0,
) -> int:
    """
    Backfill franchise tax status into raw.franchise_tax_status.
    
    Args:
        start_year: Starting year (default: 2015)
        end_year: Ending year (default: current year)
        chunk_by: "year" or "quarter" for chunking
        counties: Optional county filter
        rate_limit_seconds: Seconds to wait between chunks
        
    Returns:
        Total number of records loaded
    """
    if end_year is None:
        end_year = datetime.now().year
    
    client = TexasOpenDataClient()
    loader = RawDataLoader()
    
    if chunk_by == "year":
        date_ranges = get_date_ranges_by_year(start_year, end_year)
    elif chunk_by == "quarter":
        date_ranges = get_date_ranges_by_quarter(start_year, end_year)
    else:
        raise ValueError(f"Invalid chunk_by: {chunk_by}. Must be 'year' or 'quarter'")
    
    total_loaded = 0
    total_chunks = len(date_ranges)
    
    print("=" * 70)
    print(f"Backfilling Franchise Tax Status: {start_year}-{end_year} ({chunk_by} chunks)")
    print(f"Total chunks: {total_chunks}")
    print("=" * 70)
    
    for idx, (start_date, end_date) in enumerate(date_ranges, 1):
        print(f"\n[{idx}/{total_chunks}] Fetching {start_date} to {end_date}...")
        
        try:
            status_records = client.fetch_franchise_tax_permits_by_date_range(
                start_date=start_date,
                end_date=end_date,
                counties=counties,
            )
            
            if not status_records:
                print(f"  No franchise tax records found for this period")
                time.sleep(rate_limit_seconds)
                continue
            
            print(f"  Loaded {len(status_records)} franchise tax records from API")
            
            # Load into raw table (use end_date as snapshot_date)
            inserted = loader.load_franchise_tax_status(
                status_records,
                source_file=f"backfill_{start_date}_{end_date}",
                snapshot_date=end_date,
            )
            total_loaded += inserted
            
            print(f"  ✓ Inserted {inserted} new records (skipped {len(status_records) - inserted} duplicates)")
            
        except Exception as e:
            print(f"  ✗ Error processing {start_date} to {end_date}: {e}")
            import traceback
            traceback.print_exc()
            # Continue with next chunk
        
        # Rate limiting between chunks
        if idx < total_chunks:
            time.sleep(rate_limit_seconds)
    
    print("\n" + "=" * 70)
    print(f"✓ Backfill complete: {total_loaded} total records loaded")
    print("=" * 70)
    
    return total_loaded


def main():
    """Main entry point for backfill script"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Backfill historical raw data from Texas ODP (2015-present)"
    )
    parser.add_argument(
        "--start-year",
        type=int,
        default=2015,
        help="Starting year (default: 2015)"
    )
    parser.add_argument(
        "--end-year",
        type=int,
        default=None,
        help="Ending year (default: current year)"
    )
    parser.add_argument(
        "--data-type",
        type=str,
        choices=["permits", "receipts", "franchise", "all"],
        default="all",
        help="Type of data to backfill (default: all)"
    )
    parser.add_argument(
        "--chunk-by",
        type=str,
        choices=["year", "quarter"],
        default="year",
        help="Chunk size: year or quarter (default: year)"
    )
    parser.add_argument(
        "--rate-limit",
        type=float,
        default=2.0,
        help="Seconds to wait between chunks (default: 2.0)"
    )
    
    args = parser.parse_args()
    
    print("=" * 70)
    print("FirstLook: Historical Raw Data Backfill")
    print("=" * 70)
    print(f"Configuration:")
    print(f"  Start Year: {args.start_year}")
    print(f"  End Year: {args.end_year or datetime.now().year}")
    print(f"  Data Type: {args.data_type}")
    print(f"  Chunk By: {args.chunk_by}")
    print(f"  Rate Limit: {args.rate_limit}s between chunks")
    print("=" * 70)
    
    try:
        total_records = 0
        
        if args.data_type in ["permits", "all"]:
            print("\n>>> Backfilling Sales Tax Permits <<<")
            total_records += backfill_sales_tax_permits(
                start_year=args.start_year,
                end_year=args.end_year,
                chunk_by=args.chunk_by,
                rate_limit_seconds=args.rate_limit,
            )
        
        if args.data_type in ["receipts", "all"]:
            print("\n>>> Backfilling Beverage Receipts <<<")
            total_records += backfill_beverage_receipts(
                start_year=args.start_year,
                end_year=args.end_year,
                chunk_by=args.chunk_by,
                rate_limit_seconds=args.rate_limit,
            )
        
        if args.data_type in ["franchise", "all"]:
            print("\n>>> Backfilling Franchise Tax Status - DISABLED <<<")
            print("=" * 70)
            print("⛔ Franchise Tax Status loading is DISABLED")
            print("   Reason: Dataset has 3.3M records and data is not currently used")
            print("   See FRANCHISE_TAX_OPTIMIZATION_PLAN.md for details")
            print("=" * 70)
            # DISABLED: Franchise tax loading stopped per user request
            # To re-enable, uncomment the code below:
            # total_records += backfill_franchise_tax_status(
            #     start_year=args.start_year,
            #     end_year=args.end_year,
            #     chunk_by=args.chunk_by,
            #     rate_limit_seconds=args.rate_limit,
            # )
        
        print("\n" + "=" * 70)
        print(f"✓ All backfills complete!")
        print(f"  Total records loaded: {total_records:,}")
        print("=" * 70)
        
    except KeyboardInterrupt:
        print("\n\n⚠ Backfill interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n✗ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
