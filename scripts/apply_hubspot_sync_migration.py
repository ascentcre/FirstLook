#!/usr/bin/env python3
"""
Apply HubSpot sync field migration
Adds hubspot_synced_at field to sales_tax_permits table
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def apply_migration():
    """Apply HubSpot sync field migration"""
    print("=" * 60)
    print("FirstLook: HubSpot Sync Migration")
    print("=" * 60)
    
    migration_path = Path(__file__).parent / "add_hubspot_sync_field.sql"
    
    with open(migration_path, "r") as f:
        migration_sql = f.read()
    
    print("Applying migration...")
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute(migration_sql, prepare=False)
                conn.commit()
            finally:
                cursor.close()
        print("OK Migration applied successfully")
    except Exception as e:
        print(f"ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    print("=" * 60)


if __name__ == "__main__":
    apply_migration()
