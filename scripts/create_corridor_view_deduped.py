#!/usr/bin/env python3
"""Create deduplicated corridor view"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

print("Creating deduplicated corridor view...")

# Read SQL file
sql_content = open('scripts/create_corridor_view.sql', 'r', encoding='utf-8').read()

# Execute with longer timeout
with db.get_connection() as conn:
    conn.execute("SET statement_timeout = '300000'")  # 5 minutes
    with conn.cursor() as cur:
        cur.execute(sql_content)
    conn.commit()

print("View created successfully!")

# Check count
result = db.execute_query('SELECT COUNT(*) as total FROM app.corridor_hubspot_leads', fetch=True)
print(f"Total records in view: {result[0]['total']}")
