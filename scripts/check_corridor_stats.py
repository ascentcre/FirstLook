#!/usr/bin/env python3
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

# Get lead statistics
results = db.execute_query('''
    SELECT lead_signal, is_veteran, COUNT(*) as count
    FROM app.corridor_hubspot_leads
    GROUP BY lead_signal, is_veteran
    ORDER BY is_veteran DESC, count DESC
''', fetch=True)

print('\nCorridor Lead Signal Summary:')
print('-' * 70)
print(f'{"Lead Signal":35s} | {"Veteran":7s} | {"Count":>5s}')
print('-' * 70)

for r in results:
    print(f'{r["lead_signal"]:35s} | {r["is_veteran"]:7s} | {r["count"]:5d}')

print('-' * 70)

# Get total
total = db.execute_query('SELECT COUNT(*) as total FROM app.corridor_hubspot_leads', fetch=True)[0]['total']
print(f'Total: {total}\n')

# Get county breakdown
county_results = db.execute_query('''
    SELECT county, is_veteran, COUNT(*) as count
    FROM app.corridor_hubspot_leads
    GROUP BY county, is_veteran
    ORDER BY is_veteran DESC, count DESC
''', fetch=True)

print('\nCounty Breakdown:')
print('-' * 70)
print(f'{"County":15s} | {"Veteran":7s} | {"Count":>5s}')
print('-' * 70)

for r in county_results:
    print(f'{r["county"]:15s} | {r["is_veteran"]:7s} | {r["count"]:5d}')

print('-' * 70)
