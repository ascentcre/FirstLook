#!/usr/bin/env python3
"""
Refresh materialized views after deduplication
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import Database
import psycopg.rows


def main():
    """Refresh materialized views"""
    db = Database()

    print("Refreshing materialized views...")

    with db.get_connection() as conn:
        with conn.cursor(row_factory=psycopg.rows.tuple_row) as cur:
            cur.execute("SELECT core.refresh_leads()", prepare=False)
            conn.commit()

    print("[OK] Materialized views refreshed successfully")


if __name__ == "__main__":
    main()
