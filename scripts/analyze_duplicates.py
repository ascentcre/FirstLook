#!/usr/bin/env python3
"""
Analyze duplicate records in FirstLook database tables
Identifies duplicates based on business keys for each table
"""

import sys
from pathlib import Path
from typing import Dict, List, Tuple
from tabulate import tabulate

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import Database
import psycopg
from psycopg.rows import tuple_row


class DuplicateAnalyzer:
    """Analyzes and reports duplicate records across all tables"""

    def __init__(self):
        self.db = Database()
        self.results = {}

    def _get_cursor(self, conn):
        """Get a cursor that returns tuples instead of dicts"""
        return conn.cursor(row_factory=tuple_row)

    def analyze_all(self) -> Dict[str, Dict]:
        """Analyze all tables for duplicates"""
        print("=" * 80)
        print("FIRSTLOOK DATABASE DUPLICATE ANALYSIS")
        print("=" * 80)
        print()

        # Analyze each table
        self.analyze_sales_tax_permits()
        self.analyze_beverage_receipts()
        self.analyze_franchise_tax_status()
        self.analyze_veteran_businesses()

        # Summary report
        self.print_summary()

        return self.results

    def analyze_sales_tax_permits(self):
        """Analyze raw.sales_tax_permits for duplicates"""
        print("[*] Analyzing raw.sales_tax_permits...")
        print("-" * 80)

        with self.db.get_connection() as conn:
            with self._get_cursor(conn) as cur:
                # Total records
                cur.execute("SELECT COUNT(*) FROM raw.sales_tax_permits", prepare=False)
                total_count = cur.fetchone()[0]

                # Duplicates by socrata_id (should be primary key)
                cur.execute("""
                    SELECT socrata_id, COUNT(*) as count
                    FROM raw.sales_tax_permits
                    WHERE socrata_id IS NOT NULL
                    GROUP BY socrata_id
                    HAVING COUNT(*) > 1
                    ORDER BY count DESC
                    LIMIT 10
                """, prepare=False)
                socrata_dupes = cur.fetchall()

                # Duplicates by business key (taxpayer_number, outlet_number)
                cur.execute("""
                    SELECT taxpayer_number, outlet_number, COUNT(*) as count
                    FROM raw.sales_tax_permits
                    GROUP BY taxpayer_number, outlet_number
                    HAVING COUNT(*) > 1
                    ORDER BY count DESC
                    LIMIT 10
                """, prepare=False)
                business_key_dupes = cur.fetchall()

                # NULL socrata_id records
                cur.execute("""
                    SELECT COUNT(*)
                    FROM raw.sales_tax_permits
                    WHERE socrata_id IS NULL
                """, prepare=False)
                null_socrata = cur.fetchone()[0]

                # Store results
                self.results['sales_tax_permits'] = {
                    'total': total_count,
                    'socrata_dupes': len(socrata_dupes),
                    'business_key_dupes': len(business_key_dupes),
                    'null_socrata': null_socrata,
                    'socrata_examples': socrata_dupes[:5],
                    'business_key_examples': business_key_dupes[:5]
                }

                print(f"  Total records: {total_count:,}")
                print(f"  NULL socrata_id: {null_socrata:,}")
                print(f"  Duplicate socrata_ids: {len(socrata_dupes):,}")
                print(f"  Duplicate (taxpayer_number, outlet_number): {len(business_key_dupes):,}")

                if socrata_dupes:
                    print("\n  Top socrata_id duplicates:")
                    for row in socrata_dupes[:5]:
                        print(f"    {row[0]}: {row[1]} records")

                if business_key_dupes:
                    print("\n  Top business key duplicates:")
                    for row in business_key_dupes[:5]:
                        print(f"    {row[0]}/{row[1]}: {row[2]} records")

                print()

    def analyze_beverage_receipts(self):
        """Analyze raw.beverage_receipts for duplicates"""
        print("[*] Analyzing raw.beverage_receipts...")
        print("-" * 80)

        with self.db.get_connection() as conn:
            with self._get_cursor(conn) as cur:
                # Total records
                cur.execute("SELECT COUNT(*) FROM raw.beverage_receipts", prepare=False)
                total_count = cur.fetchone()[0]

                # Duplicates by unique key (taxpayer_number, report_month)
                cur.execute("""
                    SELECT taxpayer_number, report_month, COUNT(*) as count
                    FROM raw.beverage_receipts
                    GROUP BY taxpayer_number, report_month
                    HAVING COUNT(*) > 1
                    ORDER BY count DESC
                    LIMIT 10
                """, prepare=False)
                dupes = cur.fetchall()

                # Store results
                self.results['beverage_receipts'] = {
                    'total': total_count,
                    'dupes': len(dupes),
                    'examples': dupes[:5]
                }

                print(f"  Total records: {total_count:,}")
                print(f"  Duplicate (taxpayer_number, report_month): {len(dupes):,}")

                if dupes:
                    print("\n  Top duplicates:")
                    for row in dupes[:5]:
                        print(f"    {row[0]} @ {row[1]}: {row[2]} records")

                print()

    def analyze_franchise_tax_status(self):
        """Analyze raw.franchise_tax_status for duplicates"""
        print("[*] Analyzing raw.franchise_tax_status...")
        print("-" * 80)

        with self.db.get_connection() as conn:
            with self._get_cursor(conn) as cur:
                # Total records
                cur.execute("SELECT COUNT(*) FROM raw.franchise_tax_status", prepare=False)
                total_count = cur.fetchone()[0]

                # Duplicates by unique key (taxpayer_number, snapshot_date)
                cur.execute("""
                    SELECT taxpayer_number, snapshot_date, COUNT(*) as count
                    FROM raw.franchise_tax_status
                    GROUP BY taxpayer_number, snapshot_date
                    HAVING COUNT(*) > 1
                    ORDER BY count DESC
                    LIMIT 10
                """, prepare=False)
                dupes = cur.fetchall()

                # Store results
                self.results['franchise_tax_status'] = {
                    'total': total_count,
                    'dupes': len(dupes),
                    'examples': dupes[:5]
                }

                print(f"  Total records: {total_count:,}")
                print(f"  Duplicate (taxpayer_number, snapshot_date): {len(dupes):,}")

                if dupes:
                    print("\n  Top duplicates:")
                    for row in dupes[:5]:
                        print(f"    {row[0]} @ {row[1]}: {row[2]} records")

                print()

    def analyze_veteran_businesses(self):
        """Analyze raw.veteran_businesses for duplicates"""
        print("[*] Analyzing raw.veteran_businesses...")
        print("-" * 80)

        with self.db.get_connection() as conn:
            with self._get_cursor(conn) as cur:
                # Total records
                cur.execute("SELECT COUNT(*) FROM raw.veteran_businesses", prepare=False)
                total_count = cur.fetchone()[0]

                # Duplicates by primary key (filing_number)
                cur.execute("""
                    SELECT filing_number, COUNT(*) as count
                    FROM raw.veteran_businesses
                    GROUP BY filing_number
                    HAVING COUNT(*) > 1
                    ORDER BY count DESC
                    LIMIT 10
                """, prepare=False)
                dupes = cur.fetchall()

                # Store results
                self.results['veteran_businesses'] = {
                    'total': total_count,
                    'dupes': len(dupes),
                    'examples': dupes[:5]
                }

                print(f"  Total records: {total_count:,}")
                print(f"  Duplicate filing_numbers: {len(dupes):,}")

                if dupes:
                    print("\n  Top duplicates:")
                    for row in dupes[:5]:
                        print(f"    {row[0]}: {row[1]} records")

                print()

    def print_summary(self):
        """Print summary of all duplicate analysis"""
        print("=" * 80)
        print("SUMMARY")
        print("=" * 80)

        summary_data = []
        total_dupes = 0

        for table, data in self.results.items():
            if 'socrata_dupes' in data:
                # sales_tax_permits has multiple duplicate types
                dupes = data['business_key_dupes']
            else:
                dupes = data['dupes']

            total_dupes += dupes
            summary_data.append([
                table,
                f"{data['total']:,}",
                f"{dupes:,}",
                "[!] YES" if dupes > 0 else "[OK] CLEAN"
            ])

        print()
        print(tabulate(summary_data,
                      headers=["Table", "Total Records", "Duplicates", "Status"],
                      tablefmt="grid"))
        print()

        if total_dupes > 0:
            print(f"[!]  Total duplicate groups found: {total_dupes:,}")
            print()
            print("Next steps:")
            print("  1. Run: python scripts/dedupe_database.py --dry-run")
            print("  2. Review the deduplication plan")
            print("  3. Run: python scripts/dedupe_database.py --execute")
        else:
            print("[OK] No duplicates found! Database is clean.")

        print()


def main():
    """Main entry point"""
    try:
        analyzer = DuplicateAnalyzer()
        analyzer.analyze_all()
    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
