#!/usr/bin/env python3
"""
Load Veteran-Owned Business Records from Texas ODP

Fetches veteran business data from TX Secretary of State and loads into
raw.veteran_businesses table.

Usage:
    python scripts/load_veteran_businesses.py
    python scripts/load_veteran_businesses.py --status "In existence"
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

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.texas_odp import TexasOpenDataClient
from services.raw_data_loader import RawDataLoader


def load_veteran_businesses(status_filter: str):
    """Load veteran business records"""
    print("=" * 70)
    print("Loading Veteran-Owned Businesses")
    print("=" * 70)
    print(f"Status filter: {status_filter}")
    print()

    client = TexasOpenDataClient()
    loader = RawDataLoader()

    print("Fetching veteran businesses from Texas ODP API...")
    print(f"(This may take a while - fetching all TX veteran-owned businesses)")
    print()

    records = client.fetch_veteran_businesses(
        status_filter=status_filter,
        page_size=1000
    )

    if records:
        print(f"✓ Fetched {len(records):,} veteran business records from API")

        # Check how many have socrata_id
        with_socrata_id = sum(1 for r in records if r.get("socrata_id"))
        print(f"  - {with_socrata_id:,} have :id from API")
        print()

        print(f"Loading into raw.veteran_businesses...")
        inserted = loader.load_veteran_businesses(
            records,
            source_file=f"load_veteran_businesses_{status_filter.replace(' ', '_')}"
        )

        print(f"  ✓ Inserted: {inserted:,} new records")
        print(f"  ✓ Skipped: {len(records) - inserted:,} duplicates")

        print("\n" + "=" * 70)
        print("✓ Load Complete!")
        print("=" * 70)
        print(f"Total records inserted: {inserted:,}")
        print()
        print("Next step: Join with sales_tax_permits to find veteran businesses in target counties:")
        print("  SELECT COUNT(*) FROM raw.veteran_businesses vb")
        print("  INNER JOIN raw.sales_tax_permits stp ON vb.taxid = stp.taxpayer_number")
        print("  WHERE stp.outlet_county_code IN ('227', '246', '105');")
        print("=" * 70)

        return inserted
    else:
        print("  ⚠ No veteran business records fetched from API")
        return 0


def main():
    """Main entry point with argument parsing"""
    parser = argparse.ArgumentParser(
        description="Load veteran-owned business records from TX SOS into raw.veteran_businesses"
    )
    parser.add_argument(
        "--status",
        type=str,
        default="In existence",
        help="Business status filter (default: 'In existence' for active businesses)"
    )

    args = parser.parse_args()
    status_filter = args.status

    print(f"Loading veteran businesses with status: {status_filter}")
    print()

    try:
        loaded = load_veteran_businesses(status_filter)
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
