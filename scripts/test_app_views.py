#!/usr/bin/env python3
"""Quick test to verify app views are working"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import Database

db = Database()

with db.get_connection() as conn:
    cur = conn.cursor()

    print("\n" + "=" * 80)
    print("Top 5 Prospects from app.cre_prospects")
    print("=" * 80)

    cur.execute("""
        SELECT
            signal_type,
            business_name,
            location_county,
            prospect_tier,
            lead_score
        FROM app.cre_prospects
        ORDER BY lead_score DESC
        LIMIT 5
    """, prepare=False)

    for row in cur.fetchall():
        signal = row['signal_type'][:25]
        name = (row['business_name'] or 'N/A')[:35]
        county = row['location_county']
        tier = row['prospect_tier']
        score = row['lead_score']
        print(f"{signal:25s} | {name:35s} | {county:5s} | Tier {tier} | Score: {score:.1f}")

    print("=" * 80)
    print("\nCounty Distribution:")
    cur.execute("""
        SELECT location_county, COUNT(*) as count
        FROM app.cre_prospects
        GROUP BY location_county
        ORDER BY count DESC
    """, prepare=False)

    for row in cur.fetchall():
        print(f"  County {row['location_county']}: {row['count']:,} prospects")

    cur.close()
