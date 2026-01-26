#!/usr/bin/env python3
"""
Apply analytics raw data layer schema extensions
Creates raw.tabc_pending_applications and raw.warn_notices tables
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

from config.database import Database


def apply_analytics_raw_schema():
    """Apply analytics raw schema extensions"""
    print("=" * 70)
    print("FirstLook: Analytics Raw Data Layer Schema Extensions")
    print("=" * 70)

    migration_path = Path(__file__).parent.parent / "models" / "analytics_raw_schema.sql"

    if not migration_path.exists():
        print(f"ERROR: Schema file not found: {migration_path}")
        sys.exit(1)

    with open(migration_path, "r", encoding="utf-8") as f:
        migration_sql = f.read()

    print("Applying analytics raw schema extensions...")
    print(f"Schema file: {migration_path}")
    print("\nThis will create:")
    print("  - raw.tabc_pending_applications table")
    print("  - raw.warn_notices table")
    print()

    db = Database()

    try:
        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                # Execute the migration SQL
                cursor.execute(migration_sql, prepare=False)
                print("✓ Analytics raw schema created successfully")
                print()
                print("Next steps:")
                print("  1. Load TABC and WARN data:")
                print("     python scripts/load_analytics_data.py --start-date 2024-01-01 --end-date 2024-12-31")
                print("  2. Create application layer views:")
                print("     python scripts/apply_app_views.py")
                print("  3. Query raw.tabc_pending_applications and raw.warn_notices for analytics")
            finally:
                cursor.close()
    except Exception as e:
        print(f"\n✗ ERROR: Migration failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

    print("=" * 70)


if __name__ == "__main__":
    apply_analytics_raw_schema()
