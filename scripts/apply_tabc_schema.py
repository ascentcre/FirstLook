#!/usr/bin/env python3
"""
Apply TABC core schema migration
Creates core.tabc_prospects table for enriched TABC pending applications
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


def apply_tabc_schema():
    """Apply TABC core schema migration"""
    print("=" * 70)
    print("FirstLook: TABC Core Schema Migration")
    print("=" * 70)

    migration_path = Path(__file__).parent.parent / "models" / "core_tabc_schema.sql"

    if not migration_path.exists():
        print(f"ERROR: Schema file not found: {migration_path}")
        sys.exit(1)

    with open(migration_path, "r", encoding="utf-8") as f:
        migration_sql = f.read()

    print("Applying TABC core schema migration...")
    print(f"Schema file: {migration_path}")
    print("\nThis will create:")
    print("  - core.tabc_prospects table (enriched TABC applications)")
    print("  - Indexes for query performance")
    print("  - Table comments and documentation")
    print()

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Execute the migration SQL
                cursor.execute(migration_sql, prepare=False)
                print("✓ TABC core schema created successfully")
                print()
                print("Next steps:")
                print("  1. Load TABC applications to core layer:")
                print("     python scripts/load_tabc_applications.py --days-back 90")
                print()
                print("  2. Verify scoring components:")
                print("     SELECT prospect_tier, COUNT(*), AVG(total_prospect_score)")
                print("     FROM core.tabc_prospects")
                print("     GROUP BY prospect_tier;")
                print()
                print("  3. Update app.cre_prospects view to integrate TABC:")
                print("     python scripts/apply_app_views.py")
            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    print("=" * 70)


if __name__ == "__main__":
    apply_tabc_schema()
