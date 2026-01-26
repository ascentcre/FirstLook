#!/usr/bin/env python3
"""
Apply Economic Schema Migration

Sets up raw, core, and app layer tables/views for economic data pipeline.
Creates tables for Census building permits, FRED indicators, BLS employment data,
and calculates Commercial Lag Index (CLI).

Usage:
    python scripts/apply_economic_schema.py
"""

import sys
import re
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import db


def split_sql_statements(sql_content):
    """
    Split SQL content into individual statements.
    Handles DO blocks and functions ($$ delimited) that may contain semicolons.
    """
    # First, extract DO blocks and dollar-quoted functions and replace with placeholders
    do_blocks = []
    placeholder_pattern = "___DO_BLOCK_{}___"

    # Find DO blocks and CREATE FUNCTION/PROCEDURE blocks using regex
    # This pattern matches DO $$ ... $$; and CREATE ... FUNCTION ... AS $$ ... $$ LANGUAGE ...;
    do_pattern = r'(?:DO\s+\$\$.*?\$\$\s*;|CREATE(?:\s+OR\s+REPLACE)?\s+(?:FUNCTION|PROCEDURE)\s+.*?\$\$.*?\$\$\s+LANGUAGE\s+\w+\s*;)'
    do_matches = list(re.finditer(do_pattern, sql_content, re.DOTALL | re.IGNORECASE))

    # Replace DO blocks with placeholders (in reverse order to preserve indices)
    sql_placeholder = sql_content
    for idx, match in enumerate(reversed(do_matches)):
        do_block_text = match.group(0)
        do_blocks.insert(0, do_block_text)  # Insert at front to maintain order
        sql_placeholder = (
            sql_placeholder[:match.start()] +
            placeholder_pattern.format(len(do_matches) - 1 - idx) +
            sql_placeholder[match.end():]
        )

    # Now split by semicolons
    raw_statements = [s.strip() for s in sql_placeholder.split(';')]

    # Restore DO blocks and build final statements
    statements = []
    for raw_stmt in raw_statements:
        # Restore DO block placeholders first (before trimming)
        for idx, do_block in enumerate(do_blocks):
            raw_stmt = raw_stmt.replace(placeholder_pattern.format(idx), do_block)

        # Trim whitespace
        stmt = raw_stmt.strip()

        # Skip empty statements
        if not stmt:
            continue

        # Skip if entire statement is just comments (no actual SQL)
        # Check all non-empty lines - if all start with '--', skip this statement
        lines = [line.strip() for line in stmt.split('\n') if line.strip()]
        if not lines:
            continue
        # Skip if all non-empty lines are comments (no SQL keywords)
        sql_keywords = ['CREATE', 'DROP', 'ALTER', 'INSERT', 'UPDATE', 'DELETE', 'SELECT',
                       'DO', 'BEGIN', 'END', 'IF', 'THEN', 'ELSE', 'FOR', 'WHILE',
                       'FUNCTION', 'PROCEDURE', 'VIEW', 'TABLE', 'INDEX', 'SCHEMA',
                       'COMMENT', 'GRANT', 'REVOKE']
        has_sql = any(any(keyword in line.upper() for keyword in sql_keywords)
                     for line in lines if not line.startswith('--'))
        if not has_sql and all(line.startswith('--') or not line for line in lines):
            continue

        # Add semicolon if not already present (DO blocks already have it)
        if not stmt.endswith(';'):
            stmt += ';'
        statements.append(stmt)

    return statements


def apply_schema():
    """Apply economic schema from SQL file"""
    schema_file = project_root / "scripts" / "setup_economic_schema.sql"

    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_file}")

    print("=" * 70)
    print("FirstLook: Economic Data Pipeline Schema Migration")
    print("=" * 70)
    print(f"\nReading schema from: {schema_file}")

    with open(schema_file, 'r', encoding='utf-8') as f:
        schema_sql = f.read()

    print("\nThis will create:")
    print("  - raw.census_building_permits")
    print("  - raw.fred_economic_indicators")
    print("  - raw.bls_employment_data")
    print("  - core.market_indicators")
    print("  - core.economic_signals")
    print("  - app.market_dashboard (materialized view)")
    print("  - app.refresh_market_dashboard() function")
    print()

    print("Applying schema to database...")
    try:
        # Split SQL into individual statements
        statements = split_sql_statements(schema_sql)
        print(f"Found {len(statements)} SQL statements to execute\n")

        with db.get_connection() as conn:
            cursor = conn.cursor()
            try:
                for i, statement in enumerate(statements, 1):
                    # Skip empty statements
                    if not statement.strip():
                        continue

                    # Skip comment-only statements (statements where ALL lines are comments)
                    # But keep statements that have SQL keywords even if they start with a comment
                    lines = [line.strip() for line in statement.split('\n') if line.strip()]
                    if not lines:
                        continue

                    # Check if this is a comment-only statement (all non-empty lines are comments)
                    # But allow statements that have SQL keywords mixed with comments
                    sql_keywords = ['CREATE', 'DROP', 'ALTER', 'INSERT', 'UPDATE', 'DELETE', 'SELECT',
                                   'DO', 'BEGIN', 'END', 'IF', 'THEN', 'ELSE', 'FOR', 'WHILE',
                                   'FUNCTION', 'PROCEDURE', 'VIEW', 'TABLE', 'INDEX', 'SCHEMA',
                                   'COMMENT', 'GRANT', 'REVOKE']
                    has_sql_keyword = any(any(keyword in line.upper() for keyword in sql_keywords)
                                         for line in lines if not line.startswith('--'))
                    all_comments = all(line.startswith('--') for line in lines)

                    # Skip if all lines are comments AND no SQL keywords found
                    if all_comments and not has_sql_keyword:
                        continue

                    # Debug: Print what we're about to execute for key statements
                    if 'CREATE TABLE' in statement or 'CREATE MATERIALIZED VIEW' in statement:
                        preview = statement[:80].replace('\n', ' ')
                        print(f"  Executing: {preview}...")

                    try:
                        cursor.execute(statement, prepare=False)
                        if i % 10 == 0:
                            print(f"  Progress: {i}/{len(statements)} statements executed...")
                    except Exception as e:
                        # Print the statement that failed for debugging
                        print(f"\n[ERROR] Error executing statement {i}/{len(statements)}")
                        print(f"Error: {e}")
                        print(f"Statement preview: {statement[:200]}...")
                        raise

                conn.commit()
            finally:
                cursor.close()

        print("\n[SUCCESS] Schema applied successfully!")
        print("\n" + "=" * 70)
        print("Economic Data Pipeline - Ready for Use")
        print("=" * 70)
        print("\nNext steps:")
        print("  1. Load economic data: python scripts/load_economic_data.py --months-back 12")
        print("  2. Calculate CLI: python scripts/calculate_commercial_lag_index.py --months-back 24")
        print("  3. Refresh dashboard: SELECT app.refresh_market_dashboard();")
        print("  4. View market conditions: SELECT * FROM app.market_dashboard LIMIT 10;")
        print("\nFor historical backfill:")
        print("  python scripts/backfill_economic_data.py --start-year 2020")
        print()

    except Exception as e:
        print(f"\n[ERROR] Error applying schema: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    apply_schema()
