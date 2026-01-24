#!/usr/bin/env python3
"""
Quick fix script to check constraint status and provide guidance
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

with db.get_connection() as conn:
    cursor = conn.cursor()
    try:
        # Check if socrata_id primary key exists
        cursor.execute("""
            SELECT constraint_name
            FROM information_schema.table_constraints
            WHERE table_schema = 'raw'
            AND table_name = 'sales_tax_permits'
            AND constraint_type = 'PRIMARY KEY'
        """, prepare=False)
        pk_constraint = cursor.fetchone()
        
        if pk_constraint:
            print("✓ Primary key constraint exists")
            # Check which column it's on
            cursor.execute("""
                SELECT a.attname
                FROM pg_index i
                JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                WHERE i.indrelid = 'raw.sales_tax_permits'::regclass
                AND i.indisprimary
            """, prepare=False)
            pk_cols = [row[0] if hasattr(row, '__getitem__') else getattr(row, 'attname', str(row)) for row in cursor.fetchall()]
            print(f"  Primary key columns: {pk_cols}")
            if 'socrata_id' in pk_cols:
                print("  ✓ socrata_id is the primary key - ON CONFLICT should work")
            else:
                print(f"  ⚠ Primary key is on {pk_cols}, not socrata_id")
        else:
            print("❌ No primary key constraint found on raw.sales_tax_permits")
            print("  This is why ON CONFLICT (socrata_id) is failing")
            print()
            print("Solution: Run the migration to set socrata_id as primary key:")
            print("  python scripts/migrate_add_socrata_id.py")
            print()
            print("But FIRST, you need data with socrata_id populated!")
            print("The loader will fail because ON CONFLICT requires the constraint.")
    finally:
        cursor.close()
