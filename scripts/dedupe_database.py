#!/usr/bin/env python3
"""
Deduplicate FirstLook database tables
Removes duplicate records keeping the most recent entry (by loaded_at timestamp)
"""

import sys
import argparse
from pathlib import Path
from typing import Dict, List
from tabulate import tabulate

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import Database
import psycopg
from psycopg.rows import tuple_row


class DatabaseDeduplicator:
    """Removes duplicate records from database tables"""

    def __init__(self, dry_run: bool = True):
        self.db = Database()
        self.dry_run = dry_run
        self.stats = {}

    def _get_cursor(self, conn):
        """Get a cursor that returns tuples instead of dicts"""
        return conn.cursor(row_factory=tuple_row)

    def dedupe_all(self) -> Dict[str, Dict]:
        """Deduplicate all tables"""
        print("=" * 80)
        print(f"FIRSTLOOK DATABASE DEDUPLICATION {'(DRY RUN)' if self.dry_run else '(EXECUTING)'}")
        print("=" * 80)
        print()

        if self.dry_run:
            print("[DRY RUN] DRY RUN MODE - No changes will be made")
            print()

        with self.db.get_connection() as conn:
            try:
                # Deduplicate each table
                self.dedupe_sales_tax_permits(conn)
                self.dedupe_beverage_receipts(conn)
                self.dedupe_franchise_tax_status(conn)
                self.dedupe_veteran_businesses(conn)

                if self.dry_run:
                    print("\n[!]  DRY RUN - Rolling back all changes")
                    conn.rollback()
                else:
                    print("\n[OK] Committing changes...")
                    conn.commit()

                # Print summary
                self.print_summary()

            except Exception as e:
                print(f"\n[ERROR] Error during deduplication: {e}")
                conn.rollback()
                raise

        return self.stats

    def dedupe_sales_tax_permits(self, conn):
        """
        Deduplicate raw.sales_tax_permits
        Keep most recent record for each (taxpayer_number, outlet_number)
        Note: responsibility_begin_date is often NULL, so we use just taxpayer_number + outlet_number
        """
        print("[*] Deduplicating raw.sales_tax_permits...")
        print("-" * 80)

        with self._get_cursor(conn) as cur:
            # Count before
            cur.execute("SELECT COUNT(*) FROM raw.sales_tax_permits", prepare=False)
            before_count = cur.fetchone()[0]

            # Find and delete duplicates - keep the most recent by loaded_at
            # Using a CTE to identify records to DELETE (all but the newest per key)
            # Use just taxpayer_number + outlet_number since responsibility_begin_date is often NULL
            # Use ctid since many records have NULL socrata_id
            dedupe_sql = """
                WITH ranked_records AS (
                    SELECT
                        ctid,
                        ROW_NUMBER() OVER (
                            PARTITION BY taxpayer_number, outlet_number
                            ORDER BY loaded_at DESC NULLS LAST, socrata_id DESC NULLS LAST
                        ) AS rn
                    FROM raw.sales_tax_permits
                ),
                records_to_delete AS (
                    SELECT ctid
                    FROM ranked_records
                    WHERE rn > 1
                )
                DELETE FROM raw.sales_tax_permits
                WHERE ctid IN (SELECT ctid FROM records_to_delete)
            """

            cur.execute(dedupe_sql, prepare=False)
            deleted_count = cur.rowcount

            # Count after
            cur.execute("SELECT COUNT(*) FROM raw.sales_tax_permits", prepare=False)
            after_count = cur.fetchone()[0]

            self.stats['sales_tax_permits'] = {
                'before': before_count,
                'after': after_count,
                'deleted': deleted_count
            }

            print(f"  Before: {before_count:,} records")
            print(f"  After:  {after_count:,} records")
            print(f"  Deleted: {deleted_count:,} duplicates")
            print()

    def dedupe_beverage_receipts(self, conn):
        """
        Deduplicate raw.beverage_receipts
        Keep most recent record for each (taxpayer_number, report_month)
        """
        print("[*] Deduplicating raw.beverage_receipts...")
        print("-" * 80)

        with self._get_cursor(conn) as cur:
            # Count before
            cur.execute("SELECT COUNT(*) FROM raw.beverage_receipts", prepare=False)
            before_count = cur.fetchone()[0]

            # Find and delete duplicates
            dedupe_sql = """
                WITH ranked_records AS (
                    SELECT
                        ctid,
                        ROW_NUMBER() OVER (
                            PARTITION BY taxpayer_number, report_month
                            ORDER BY loaded_at DESC NULLS LAST
                        ) AS rn
                    FROM raw.beverage_receipts
                ),
                records_to_delete AS (
                    SELECT ctid
                    FROM ranked_records
                    WHERE rn > 1
                )
                DELETE FROM raw.beverage_receipts
                WHERE ctid IN (SELECT ctid FROM records_to_delete)
            """

            cur.execute(dedupe_sql, prepare=False)
            deleted_count = cur.rowcount

            # Count after
            cur.execute("SELECT COUNT(*) FROM raw.beverage_receipts", prepare=False)
            after_count = cur.fetchone()[0]

            self.stats['beverage_receipts'] = {
                'before': before_count,
                'after': after_count,
                'deleted': deleted_count
            }

            print(f"  Before: {before_count:,} records")
            print(f"  After:  {after_count:,} records")
            print(f"  Deleted: {deleted_count:,} duplicates")
            print()

    def dedupe_franchise_tax_status(self, conn):
        """
        Deduplicate raw.franchise_tax_status
        Keep most recent record for each (taxpayer_number, snapshot_date)
        """
        print("[*] Deduplicating raw.franchise_tax_status...")
        print("-" * 80)

        with self._get_cursor(conn) as cur:
            # Count before
            cur.execute("SELECT COUNT(*) FROM raw.franchise_tax_status", prepare=False)
            before_count = cur.fetchone()[0]

            # Find and delete duplicates
            dedupe_sql = """
                WITH ranked_records AS (
                    SELECT
                        ctid,
                        ROW_NUMBER() OVER (
                            PARTITION BY taxpayer_number, snapshot_date
                            ORDER BY loaded_at DESC NULLS LAST
                        ) AS rn
                    FROM raw.franchise_tax_status
                ),
                records_to_delete AS (
                    SELECT ctid
                    FROM ranked_records
                    WHERE rn > 1
                )
                DELETE FROM raw.franchise_tax_status
                WHERE ctid IN (SELECT ctid FROM records_to_delete)
            """

            cur.execute(dedupe_sql, prepare=False)
            deleted_count = cur.rowcount

            # Count after
            cur.execute("SELECT COUNT(*) FROM raw.franchise_tax_status", prepare=False)
            after_count = cur.fetchone()[0]

            self.stats['franchise_tax_status'] = {
                'before': before_count,
                'after': after_count,
                'deleted': deleted_count
            }

            print(f"  Before: {before_count:,} records")
            print(f"  After:  {after_count:,} records")
            print(f"  Deleted: {deleted_count:,} duplicates")
            print()

    def dedupe_veteran_businesses(self, conn):
        """
        Deduplicate raw.veteran_businesses
        Keep most recent record for each filing_number
        """
        print("[*] Deduplicating raw.veteran_businesses...")
        print("-" * 80)

        with self._get_cursor(conn) as cur:
            # Count before
            cur.execute("SELECT COUNT(*) FROM raw.veteran_businesses", prepare=False)
            before_count = cur.fetchone()[0]

            # Find and delete duplicates
            dedupe_sql = """
                WITH ranked_records AS (
                    SELECT
                        filing_number,
                        ROW_NUMBER() OVER (
                            PARTITION BY filing_number
                            ORDER BY loaded_at DESC NULLS LAST
                        ) AS rn
                    FROM raw.veteran_businesses
                ),
                records_to_delete AS (
                    SELECT filing_number
                    FROM ranked_records
                    WHERE rn > 1
                )
                DELETE FROM raw.veteran_businesses
                WHERE filing_number IN (SELECT filing_number FROM records_to_delete)
                AND filing_number IN (
                    SELECT filing_number
                    FROM raw.veteran_businesses
                    GROUP BY filing_number
                    HAVING COUNT(*) > 1
                )
                AND ctid NOT IN (
                    SELECT ctid FROM (
                        SELECT DISTINCT ON (filing_number) ctid
                        FROM raw.veteran_businesses
                        ORDER BY filing_number, loaded_at DESC NULLS LAST
                    ) keeper
                )
            """

            cur.execute(dedupe_sql, prepare=False)
            deleted_count = cur.rowcount

            # Count after
            cur.execute("SELECT COUNT(*) FROM raw.veteran_businesses", prepare=False)
            after_count = cur.fetchone()[0]

            self.stats['veteran_businesses'] = {
                'before': before_count,
                'after': after_count,
                'deleted': deleted_count
            }

            print(f"  Before: {before_count:,} records")
            print(f"  After:  {after_count:,} records")
            print(f"  Deleted: {deleted_count:,} duplicates")
            print()

    def print_summary(self):
        """Print summary of deduplication results"""
        print("=" * 80)
        print("SUMMARY")
        print("=" * 80)

        summary_data = []
        total_deleted = 0

        for table, data in self.stats.items():
            deleted = data['deleted']
            total_deleted += deleted
            pct_removed = (deleted / data['before'] * 100) if data['before'] > 0 else 0

            summary_data.append([
                table,
                f"{data['before']:,}",
                f"{data['after']:,}",
                f"{deleted:,}",
                f"{pct_removed:.2f}%"
            ])

        print()
        print(tabulate(summary_data,
                      headers=["Table", "Before", "After", "Deleted", "% Removed"],
                      tablefmt="grid"))
        print()

        if self.dry_run:
            print("[DRY RUN] DRY RUN COMPLETE - No changes were made")
            print()
            print(f"Would delete {total_deleted:,} duplicate records")
            print()
            print("To execute deduplication, run:")
            print("  python scripts/dedupe_database.py --execute")
        else:
            print(f"[OK] DEDUPLICATION COMPLETE - Deleted {total_deleted:,} duplicate records")
            print()
            print("Next steps:")
            print("  1. Refresh materialized views: SELECT core.refresh_leads();")
            print("  2. Verify data integrity with sample queries")

        print()


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Deduplicate FirstLook database tables",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Analyze what would be deleted (safe, no changes)
  python scripts/dedupe_database.py --dry-run

  # Execute deduplication (WARNING: deletes duplicates)
  python scripts/dedupe_database.py --execute

  # Show help
  python scripts/dedupe_database.py --help
        """
    )

    parser.add_argument(
        '--dry-run',
        action='store_true',
        default=True,
        help='Show what would be deleted without making changes (default)'
    )

    parser.add_argument(
        '--execute',
        action='store_true',
        help='Actually execute deduplication (WARNING: deletes duplicates)'
    )

    args = parser.parse_args()

    # If --execute is specified, turn off dry-run
    dry_run = not args.execute

    if not dry_run:
        print("\n" + "!" * 80)
        print("WARNING: This will DELETE duplicate records from your database!")
        print("!" * 80)
        response = input("\nAre you sure you want to proceed? Type 'yes' to continue: ")
        if response.lower() != 'yes':
            print("Aborted.")
            sys.exit(0)
        print()

    try:
        deduplicator = DatabaseDeduplicator(dry_run=dry_run)
        deduplicator.dedupe_all()
    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
