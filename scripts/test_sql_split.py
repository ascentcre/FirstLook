#!/usr/bin/env python3
"""Test SQL splitting to debug the issue"""
import sys
import re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

def split_sql_statements(sql_content):
    """Split SQL content into individual statements."""
    # First, extract DO blocks and replace with placeholders
    do_blocks = []
    placeholder_pattern = "___DO_BLOCK_{}___"
    
    # Find DO blocks using regex
    do_pattern = r'DO\s+\$\$.*?\$\$;'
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
        if not raw_stmt or raw_stmt.startswith('--'):
            continue
        
        # Restore DO block placeholders
        for idx, do_block in enumerate(do_blocks):
            raw_stmt = raw_stmt.replace(placeholder_pattern.format(idx), do_block)
        
        # Only add if it's not just whitespace
        stmt = raw_stmt.strip()
        if stmt:
            # Add semicolon if not already present (DO blocks already have it)
            if not stmt.endswith(';'):
                stmt += ';'
            statements.append(stmt)
    
    return statements


if __name__ == "__main__":
    schema_file = Path(__file__).parent / "setup_mvp_schema.sql"
    with open(schema_file, 'r', encoding='utf-8') as f:
        sql = f.read()
    
    statements = split_sql_statements(sql)
    
    print(f"Found {len(statements)} statements\n")
    
    # Look for key statements
    for i, stmt in enumerate(statements, 1):
        stmt_lower = stmt.lower()
        if 'create schema' in stmt_lower:
            print(f"{i}. CREATE SCHEMA: {stmt[:60]}...")
        elif 'create table' in stmt_lower and 'naics_tiers' in stmt_lower:
            print(f"{i}. CREATE TABLE naics_tiers: {stmt[:60]}...")
        elif 'do $$' in stmt_lower:
            print(f"{i}. DO BLOCK (insert naics): {len(stmt)} chars")
        elif 'create materialized view' in stmt_lower and 'leads' in stmt_lower:
            print(f"{i}. CREATE MATERIALIZED VIEW core.leads: {stmt[:60]}...")
        elif 'drop materialized view' in stmt_lower:
            print(f"{i}. DROP MATERIALIZED VIEW: {stmt[:60]}...")
