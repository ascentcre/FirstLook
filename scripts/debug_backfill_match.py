#!/usr/bin/env python3
"""Debug script to check why matches aren't working"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db
from data.texas_odp import TexasOpenDataClient
from datetime import datetime, timedelta

# Get sample records from database
print("Sample records from database (with NULL socrata_id):")
with db.get_connection() as conn:
    cursor = conn.cursor()
    cursor.execute("""
        SELECT taxpayer_number, outlet_number, responsibility_begin_date
        FROM raw.sales_tax_permits
        WHERE socrata_id IS NULL
          AND responsibility_end_date IS NULL
        LIMIT 5
    """, prepare=False)
    db_records = cursor.fetchall()
    for i, rec in enumerate(db_records, 1):
        tn = rec.get("taxpayer_number") if hasattr(rec, 'get') else rec[0]
        on = rec.get("outlet_number") if hasattr(rec, 'get') else rec[1]
        rbd = rec.get("responsibility_begin_date") if hasattr(rec, 'get') else rec[2]
        print(f"  {i}. taxpayer={tn!r} (type: {type(tn).__name__}), outlet={on!r} (type: {type(on).__name__}), date={rbd}")

print("\nFetching sample permits from API (last 30 days)...")
client = TexasOpenDataClient()
start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
end_date = datetime.now().strftime("%Y-%m-%d")
permits = client.fetch_sales_tax_permits_by_date_range(
    start_date=start_date,
    end_date=end_date,
    apply_naics_filter=False,
    page_size=100
)

print(f"Sample permits from API ({len(permits)} fetched):")
for i, permit in enumerate(permits[:5], 1):
    tn = permit.get("taxpayer_number")
    on = permit.get("outlet_number")
    rbd = permit.get("responsibility_begin_date")
    sid = permit.get(":id") or permit.get("id")
    print(f"  {i}. taxpayer={tn!r} (type: {type(tn).__name__}), outlet={on!r} (type: {type(on).__name__}), date={rbd}, :id={sid}")

# Check for matches
print("\nChecking for matches...")
db_keys = set()
for rec in db_records:
    tn = str(rec.get("taxpayer_number") if hasattr(rec, 'get') else rec[0])
    on = str(rec.get("outlet_number") if hasattr(rec, 'get') else rec[1])
    db_keys.add((tn, on))

api_keys = set()
for permit in permits[:100]:  # Check first 100
    tn = str(permit.get("taxpayer_number", ""))
    on = str(permit.get("outlet_number", ""))
    if tn and on:
        api_keys.add((tn, on))

matches = db_keys.intersection(api_keys)
print(f"  Database keys: {len(db_keys)}")
print(f"  API keys: {len(api_keys)}")
print(f"  Matches: {len(matches)}")
if matches:
    print(f"  Matched keys: {list(matches)[:5]}")
else:
    print("  No matches found - checking why...")
    print(f"  Sample DB key: {list(db_keys)[0] if db_keys else 'none'}")
    print(f"  Sample API key: {list(api_keys)[0] if api_keys else 'none'}")
