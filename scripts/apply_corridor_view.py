#!/usr/bin/env python3
"""Apply corridor view SQL"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

print("Applying corridor view...")

# Read and split SQL
with open('scripts/create_corridor_view.sql', 'r', encoding='utf-8') as f:
    sql_content = f.read()

# Split by semicolons (simplified - assumes no semicolons in strings)
statements = [s.strip() for s in sql_content.split(';') if s.strip() and not s.strip().startswith('--')]

print(f"Found {len(statements)} statements")

with db.get_connection() as conn:
    conn.autocommit = False
    try:
        with conn.cursor() as cur:
            for i, stmt in enumerate(statements, 1):
                if stmt.strip():
                    print(f"Executing statement {i}...")
                    cur.execute(stmt)
        conn.commit()
        print("All statements executed successfully!")
    except Exception as e:
        conn.rollback()
        print(f"Error: {e}")
        raise

# Check count
result = db.execute_query('SELECT COUNT(*) as total FROM app.corridor_hubspot_leads', fetch=True)
print(f"\nTotal records: {result[0]['total']}")
