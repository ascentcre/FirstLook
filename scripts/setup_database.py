#!/usr/bin/env python3
"""
Setup database schema
"""
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def setup_database():
    """Create all database tables"""
    print("=" * 60)
    print("FirstLook: Database Setup")
    print("=" * 60)

    # Read schema file
    schema_path = Path(__file__).parent.parent / "models" / "database_schema.sql"

    with open(schema_path, "r") as f:
        schema_sql = f.read()

    # Execute schema
    print("Creating tables...")
    with db.get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(schema_sql, prepare=False)

    print("OK Database schema created successfully")
    print("=" * 60)


if __name__ == "__main__":
    setup_database()
