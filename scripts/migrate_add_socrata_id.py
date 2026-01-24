#!/usr/bin/env python3
"""
Migration: Add socrata_id column to raw.sales_tax_permits

This migration:
1. Adds socrata_id column (nullable initially)
2. Drops existing primary key constraint if present
3. Sets socrata_id as new primary key (after populating)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def migrate_add_socrata_id():
    """Add socrata_id column and set as primary key"""
    print("=" * 70)
    print("Migration: Add socrata_id to raw.sales_tax_permits")
    print("=" * 70)
    
    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Check if socrata_id column exists
                cursor.execute("""
                    SELECT column_name 
                    FROM information_schema.columns 
                    WHERE table_schema = 'raw' 
                    AND table_name = 'sales_tax_permits' 
                    AND column_name = 'socrata_id'
                """)
                col_exists = cursor.fetchone() is not None
                
                if col_exists:
                    print("✓ socrata_id column already exists")
                    
                    # Check if it's the primary key
                    cursor.execute("""
                        SELECT constraint_name
                        FROM information_schema.table_constraints
                        WHERE table_schema = 'raw'
                        AND table_name = 'sales_tax_permits'
                        AND constraint_type = 'PRIMARY KEY'
                    """)
                    pk = cursor.fetchone()
                    
                    if pk:
                        cursor.execute("""
                            SELECT a.attname
                            FROM pg_index i
                            JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey)
                            WHERE i.indrelid = 'raw.sales_tax_permits'::regclass
                            AND i.indisprimary
                        """)
                        pk_rows = cursor.fetchall()
                        pk_cols = [row[0] if isinstance(row, (tuple, list)) else getattr(row, 'attname', str(row)) for row in pk_rows]
                        if 'socrata_id' in pk_cols:
                            print("✓ socrata_id is already the primary key")
                            return True
                        else:
                            print(f"  Current primary key: {pk_cols}")
                            print("  Need to change primary key to socrata_id...")
                    else:
                        print("  No primary key found, setting socrata_id as primary key...")
                else:
                    print("  Adding socrata_id column...")
                    
                    # Add column (nullable initially)
                    cursor.execute("""
                        ALTER TABLE raw.sales_tax_permits
                        ADD COLUMN socrata_id TEXT
                    """)
                    print("✓ Added socrata_id column")
                
                # Check for existing primary key constraint (may be on different columns)
                cursor.execute("""
                    SELECT constraint_name
                    FROM information_schema.table_constraints
                    WHERE table_schema = 'raw'
                    AND table_name = 'sales_tax_permits'
                    AND constraint_type = 'PRIMARY KEY'
                """)
                existing_pk = cursor.fetchone()
                
                if existing_pk:
                    # Access first element safely
                    if isinstance(existing_pk, (tuple, list)):
                        pk_name = existing_pk[0]
                    else:
                        # Try attribute access or string conversion
                        pk_name = getattr(existing_pk, 'constraint_name', str(existing_pk))
                    print(f"  Dropping existing primary key constraint: {pk_name}")
                    cursor.execute(f"ALTER TABLE raw.sales_tax_permits DROP CONSTRAINT {pk_name}")
                    print("✓ Dropped existing primary key")
                
                # Check if there are any NULL socrata_id values
                cursor.execute("""
                    SELECT COUNT(*)::integer AS count
                    FROM raw.sales_tax_permits 
                    WHERE socrata_id IS NULL
                """)
                null_row = cursor.fetchone()
                null_count = 0
                if null_row:
                    # Access count by key (dict-like row) or index (tuple-like row)
                    # Check if it's dict-like first (has 'get' method or 'count' key)
                    if hasattr(null_row, 'get'):
                        null_count = null_row.get('count', 0)
                    elif 'count' in null_row:
                        null_count = null_row['count']
                    else:
                        # Try index access (tuple-like row)
                        try:
                            null_count = null_row[0]
                        except (KeyError, TypeError, IndexError):
                            null_count = 0
                    # Ensure it's an integer
                    null_count = int(null_count) if null_count is not None else 0
                
                if null_count > 0:
                    print(f"  Warning: {null_count} rows have NULL socrata_id")
                    print("  These will need to be populated before setting primary key")
                    print("  You can run: python scripts/backfill_socrata_ids.py")
                    
                    response = input("  Do you want to set socrata_id as primary key anyway? (y/N): ")
                    if response.lower() != 'y':
                        print("  Skipping primary key constraint (column added, but not set as PK)")
                        return True
                
                # Set socrata_id as primary key
                print("  Setting socrata_id as primary key...")
                cursor.execute("""
                    ALTER TABLE raw.sales_tax_permits
                    ALTER COLUMN socrata_id SET NOT NULL
                """)
                
                cursor.execute("""
                    ALTER TABLE raw.sales_tax_permits
                    ADD PRIMARY KEY (socrata_id)
                """)
                print("✓ Set socrata_id as primary key")
                
                # Create index for deduplication queries if it doesn't exist
                cursor.execute("""
                    CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_taxpayer_outlet 
                    ON raw.sales_tax_permits(taxpayer_number, outlet_number)
                """)
                print("✓ Created/verified index on (taxpayer_number, outlet_number)")
                
                conn.commit()
                print("\n✓ Migration complete!")
                return True
                
            finally:
                cursor.close()
                
    except Exception as e:
        print(f"\n✗ ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        return False


if __name__ == "__main__":
    success = migrate_add_socrata_id()
    sys.exit(0 if success else 1)
