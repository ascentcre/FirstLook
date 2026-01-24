#!/usr/bin/env python3
"""
Check remaining duplicates in sales_tax_permits
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import Database
import psycopg.rows


def main():
    """Check remaining duplicates"""
    db = Database()

    with db.get_connection() as conn:
        with conn.cursor(row_factory=psycopg.rows.tuple_row) as cur:
            # Check one of the duplicate groups
            cur.execute("""
                SELECT taxpayer_number, outlet_number, responsibility_begin_date, loaded_at
                FROM raw.sales_tax_permits
                WHERE taxpayer_number = '12708840850' AND outlet_number = '120'
                ORDER BY responsibility_begin_date, loaded_at
            """, prepare=False)

            rows = cur.fetchall()

            print(f"Found {len(rows)} records for taxpayer 12708840850, outlet 120:")
            print()

            for r in rows:
                print(f"  {r[0]}/{r[1]} | begin_date={r[2]} | loaded_at={r[3]}")

            print()

            # Check if they have different responsibility_begin_date values
            unique_dates = set(r[2] for r in rows)
            print(f"Unique responsibility_begin_date values: {len(unique_dates)}")

            if len(unique_dates) == len(rows):
                print("[OK] These are NOT duplicates - each has a different responsibility_begin_date")
            elif len(unique_dates) == 1:
                print("[!] These ARE duplicates - all have the same responsibility_begin_date")
            else:
                print(f"[!] Mixed - some duplicates exist across {len(unique_dates)} unique dates")


if __name__ == "__main__":
    main()
