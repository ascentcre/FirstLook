#!/usr/bin/env python3
"""Check for duplicate records in corridor leads"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

# Check for duplicates by taxpayer_number + outlet_number
print("\n" + "=" * 70)
print("Checking for Duplicate Records in Corridor Leads")
print("=" * 70)

# Find duplicates
duplicates = db.execute_query('''
    SELECT
        taxpayer_number,
        outlet_number,
        business_name,
        COUNT(*) as duplicate_count
    FROM app.corridor_hubspot_leads
    GROUP BY taxpayer_number, outlet_number, business_name
    HAVING COUNT(*) > 1
    ORDER BY duplicate_count DESC, business_name
''', fetch=True)

if not duplicates:
    print("\nNo duplicates found!")
else:
    print(f"\nFound {len(duplicates)} businesses with duplicate records:\n")
    print(f"{'Business Name':40s} | {'Taxpayer':12s} | {'Outlet':7s} | {'Count':>5s}")
    print("-" * 70)

    total_extra = 0
    for d in duplicates[:20]:  # Show top 20
        print(f"{d['business_name'][:40]:40s} | {d['taxpayer_number']:12s} | {d['outlet_number']:7s} | {d['duplicate_count']:5d}")
        total_extra += (d['duplicate_count'] - 1)

    if len(duplicates) > 20:
        print(f"... and {len(duplicates) - 20} more")

    print("-" * 70)
    print(f"Total duplicate records to remove: {total_extra}")

# Show sample of what's duplicated
if duplicates:
    sample = duplicates[0]
    print(f"\nSample duplicate records for {sample['business_name']}:")
    print("-" * 70)

    sample_records = db.execute_query('''
        SELECT
            socrata_id,
            taxpayer_number,
            outlet_number,
            business_name,
            address,
            city,
            county,
            lead_signal,
            is_veteran,
            lead_score
        FROM app.corridor_hubspot_leads
        WHERE taxpayer_number = %s AND outlet_number = %s
        ORDER BY lead_score DESC
    ''', (sample['taxpayer_number'], sample['outlet_number']), fetch=True)

    for i, rec in enumerate(sample_records, 1):
        print(f"\n{i}. Socrata ID: {rec['socrata_id']}")
        print(f"   Address: {rec['address']}")
        print(f"   City: {rec['city']}, {rec['county']}")
        print(f"   Signal: {rec['lead_signal']}")
        print(f"   Veteran: {rec['is_veteran']}")
        print(f"   Score: {rec['lead_score']}")

# Check total records
total = db.execute_query('SELECT COUNT(*) as total FROM app.corridor_hubspot_leads', fetch=True)[0]['total']
unique = db.execute_query('''
    SELECT COUNT(DISTINCT (taxpayer_number, outlet_number)) as unique_count
    FROM app.corridor_hubspot_leads
''', fetch=True)[0]['unique_count']

print("\n" + "=" * 70)
print(f"Total records: {total}")
print(f"Unique businesses (taxpayer_number + outlet_number): {unique}")
print(f"Duplicate records: {total - unique}")
print("=" * 70)
