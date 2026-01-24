#!/usr/bin/env python3
"""
Apply raw data layer schema migration
Creates raw schema and tables for immutable source data storage
"""
import sys
import io
from pathlib import Path

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def apply_raw_schema():
    """Apply raw schema migration"""
    print("=" * 70)
    print("FirstLook: Raw Data Layer Schema Migration")
    print("=" * 70)
    
    migration_path = Path(__file__).parent.parent / "models" / "raw_schema.sql"
    
    if not migration_path.exists():
        print(f"ERROR: Schema file not found: {migration_path}")
        sys.exit(1)
    
    with open(migration_path, "r", encoding="utf-8") as f:
        migration_sql = f.read()
    
    print("Applying raw schema migration...")
    print(f"Schema file: {migration_path}")
    print("\nThis will create:")
    print("  - raw schema")
    print("  - raw.sales_tax_permits table")
    print("  - raw.beverage_receipts table")
    print("  - raw.franchise_tax_status table")
    print()
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Execute the migration SQL
                cursor.execute(migration_sql, prepare=False)
                print("✓ Raw schema created successfully")
                print()
                print("Next steps:")
                print("  1. Run backfill script to load historical data:")
                print("     python scripts/backfill_raw_data.py --data-type all --start-year 2015")
                print("  2. Query raw tables directly for analytics")
            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    
    print("=" * 70)


if __name__ == "__main__":
    apply_raw_schema()
