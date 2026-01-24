"""
Add performance indexes to FirstLook database

This script adds indexes to frequently queried columns to improve query performance
as the dataset grows. Safe to run multiple times (uses IF NOT EXISTS).

Usage:
    python scripts/add_performance_indexes.py
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import db


def add_indexes():
    """Add performance indexes to database tables"""

    indexes = [
        # Sales tax permits indexes
        {
            "name": "idx_permits_issue_date",
            "table": "sales_tax_permits",
            "columns": "permit_issue_date DESC",
            "reason": "Speeds up queries filtering by permit issue date"
        },
        {
            "name": "idx_permits_county",
            "table": "sales_tax_permits",
            "columns": "outlet_county",
            "reason": "Speeds up county-based filtering"
        },
        {
            "name": "idx_permits_status",
            "table": "sales_tax_permits",
            "columns": "status",
            "reason": "Speeds up queries filtering by lead status"
        },
        {
            "name": "idx_permits_taxpayer",
            "table": "sales_tax_permits",
            "columns": "taxpayer_number",
            "reason": "Speeds up lookups by taxpayer number"
        },
        {
            "name": "idx_permits_score",
            "table": "sales_tax_permits",
            "columns": "lead_score DESC",
            "reason": "Speeds up sorting by lead score for daily call list"
        },
        {
            "name": "idx_permits_naics",
            "table": "sales_tax_permits",
            "columns": "naics_code",
            "reason": "Speeds up NAICS-based filtering and analytics"
        },

        # Mixed beverage receipts indexes
        {
            "name": "idx_beverages_obligation_date",
            "table": "mixed_beverage_receipts",
            "columns": "obligation_end_date DESC",
            "reason": "Speeds up date-based queries for revenue analytics"
        },
        {
            "name": "idx_beverages_taxpayer",
            "table": "mixed_beverage_receipts",
            "columns": "taxpayer_number",
            "reason": "Speeds up joining with sales tax permits"
        },
        {
            "name": "idx_beverages_taxpayer_date",
            "table": "mixed_beverage_receipts",
            "columns": "taxpayer_number, obligation_end_date DESC",
            "reason": "Speeds up revenue trend queries for specific businesses"
        },
        {
            "name": "idx_beverages_rocket_ship",
            "table": "mixed_beverage_receipts",
            "columns": "is_rocket_ship",
            "reason": "Speeds up filtering for high-growth businesses"
        },
        {
            "name": "idx_beverages_distressed",
            "table": "mixed_beverage_receipts",
            "columns": "is_distressed",
            "reason": "Speeds up filtering for distressed businesses"
        },

        # Call log indexes (for learning loop)
        {
            "name": "idx_call_log_taxpayer",
            "table": "app.call_log",
            "columns": "taxpayer_number",
            "reason": "Speeds up joining with leads for conversion analytics"
        },
        {
            "name": "idx_call_log_called_at",
            "table": "app.call_log",
            "columns": "called_at DESC",
            "reason": "Speeds up time-based analytics (30-day windows)"
        },
        {
            "name": "idx_call_log_outcome",
            "table": "app.call_log",
            "columns": "outcome",
            "reason": "Speeds up conversion rate calculations"
        },
    ]

    print("Adding performance indexes to FirstLook database...")
    print("=" * 70)

    created_count = 0
    skipped_count = 0
    error_count = 0

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for index in indexes:
                index_name = index["name"]
                table_name = index["table"]
                columns = index["columns"]
                reason = index["reason"]

                try:
                    # Create index if it doesn't exist
                    sql = f"""
                        CREATE INDEX IF NOT EXISTS {index_name}
                        ON {table_name} ({columns});
                    """

                    print(f"\nCreating index: {index_name}")
                    print(f"  Table: {table_name}")
                    print(f"  Columns: {columns}")
                    print(f"  Reason: {reason}")

                    cur.execute(sql)

                    # Check if index was actually created (vs already existed)
                    cur.execute("""
                        SELECT COUNT(*) as count
                        FROM pg_indexes
                        WHERE indexname = %s
                    """, (index_name,))
                    result = cur.fetchone()

                    if result and result['count'] > 0:
                        print(f"  ✅ Index created/verified")
                        created_count += 1
                    else:
                        print(f"  ⚠️  Index verification failed")
                        error_count += 1

                except Exception as e:
                    # Check if error is because table doesn't exist yet
                    if "does not exist" in str(e):
                        print(f"  ⏭️  Skipped (table {table_name} doesn't exist yet)")
                        skipped_count += 1
                    else:
                        print(f"  ❌ Error: {e}")
                        error_count += 1

    print("\n" + "=" * 70)
    print("Index creation summary:")
    print(f"  ✅ Created/verified: {created_count}")
    if skipped_count > 0:
        print(f"  ⏭️  Skipped: {skipped_count}")
    if error_count > 0:
        print(f"  ❌ Errors: {error_count}")
    print("\n✅ Index creation complete!")

    # Show current indexes
    print("\n" + "=" * 70)
    print("Current indexes on main tables:")

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                SELECT
                    schemaname,
                    tablename,
                    indexname,
                    indexdef
                FROM pg_indexes
                WHERE tablename IN ('sales_tax_permits', 'mixed_beverage_receipts', 'call_log')
                ORDER BY tablename, indexname;
            """)

            results = cur.fetchall()
            current_table = None

            for row in results:
                if row['tablename'] != current_table:
                    current_table = row['tablename']
                    print(f"\n{row['schemaname']}.{row['tablename']}:")

                print(f"  - {row['indexname']}")


if __name__ == "__main__":
    try:
        add_indexes()
    except KeyboardInterrupt:
        print("\n\n⚠️  Index creation interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\n❌ Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
