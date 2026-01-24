#!/usr/bin/env python3
"""
Apply MVP schema migration
Sets up raw, core, and app schemas with all tables and views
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
                       'FUNCTION', 'PROCEDURE', 'VIEW', 'TABLE', 'INDEX', 'SCHEMA']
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
    """Apply MVP schema from SQL file"""
    schema_file = project_root / "scripts" / "setup_mvp_schema.sql"
    
    if not schema_file.exists():
        raise FileNotFoundError(f"Schema file not found: {schema_file}")
    
    print(f"Reading schema from: {schema_file}")
    with open(schema_file, 'r', encoding='utf-8') as f:
        schema_sql = f.read()
    
    print("Applying schema to database...")
    try:
        # Split SQL into individual statements
        statements = split_sql_statements(schema_sql)
        print(f"Found {len(statements)} SQL statements to execute")
        
        # Debug: Print ALL statements to verify order
        print(f"\nAll {len(statements)} statements:")
        for i, stmt in enumerate(statements, 1):
            preview = stmt[:80].replace('\n', ' ')
            # Identify key statements
            if 'CREATE SCHEMA' in stmt:
                print(f"  {i}. [SCHEMA] {preview}...")
            elif 'CREATE TABLE' in stmt and 'naics_tiers' in stmt:
                print(f"  {i}. [TABLE naics_tiers] {preview}...")
            elif 'naics_tiers' in stmt and not 'CREATE TABLE' in stmt:
                # This might be a comment mentioning naics_tiers but not the CREATE TABLE
                print(f"  {i}. [COMMENT/OTHER with naics_tiers] {preview}...")
            elif 'DO $$' in stmt:
                print(f"  {i}. [DO BLOCK] {len(stmt)} chars")
            elif 'DROP MATERIALIZED VIEW' in stmt:
                print(f"  {i}. [DROP VIEW] {preview}...")
            elif 'CREATE MATERIALIZED VIEW' in stmt and 'leads' in stmt:
                print(f"  {i}. [CREATE VIEW leads] {preview}...")
            elif stmt.strip().startswith('--'):
                print(f"  {i}. [COMMENT] {preview}...")
            else:
                print(f"  {i}. {preview}...")
        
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
                        if i <= 10:  # Debug: show first 10 skipped statements
                            preview = statement[:60].replace('\n', ' ')
                            print(f"  [SKIPPED {i}] Comment-only: {preview}...")
                        continue
                    
                    # Debug: Print what we're about to execute for first few
                    if i <= 5:
                        preview = statement[:60].replace('\n', ' ')
                        print(f"\n  Executing {i}/{len(statements)}: {preview}...")
                    
                    try:
                        cursor.execute(statement, prepare=False)
                        if i % 10 == 0:
                            print(f"  Executed {i}/{len(statements)} statements...")
                    except Exception as e:
                        # Print the statement that failed for debugging
                        print(f"\n❌ Error executing statement {i}/{len(statements)}")
                        print(f"Error: {e}")
                        print(f"Statement preview: {statement[:200]}...")
                        raise
                
                conn.commit()
            finally:
                cursor.close()
        
        print("✅ Schema applied successfully!")
        print("\nNext steps:")
        print("1. Refresh the leads materialized view: SELECT core.refresh_leads();")
        print("2. Test the daily call list: SELECT * FROM app.daily_call_list LIMIT 5;")
        
    except Exception as e:
        print(f"❌ Error applying schema: {e}")
        raise


if __name__ == "__main__":
    apply_schema()
