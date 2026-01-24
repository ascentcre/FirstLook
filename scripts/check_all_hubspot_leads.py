#!/usr/bin/env python3
"""Check all leads that have been synced to HubSpot"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db

print("\n" + "=" * 80)
print("HubSpot Leads Analysis - All Sources")
print("=" * 80)

# Check main sales_tax_permits table (core.* schema)
print("\n1. MAIN TABLE (sales_tax_permits)")
print("-" * 80)

main_total = db.execute_query('''
    SELECT COUNT(*) as total FROM sales_tax_permits
    WHERE lead_score >= 60
    AND hubspot_pipeline IS NOT NULL
    AND hubspot_pipeline != 'Skip'
    AND hubspot_pipeline != 'Needs Review'
''', fetch=True)[0]['total']

print(f"Total leads ready for HubSpot (score >= 60): {main_total}")

# Breakdown by pipeline
pipeline_breakdown = db.execute_query('''
    SELECT
        hubspot_pipeline,
        COUNT(*) as count,
        AVG(lead_score) as avg_score
    FROM sales_tax_permits
    WHERE lead_score >= 60
    AND hubspot_pipeline IS NOT NULL
    AND hubspot_pipeline != 'Skip'
    AND hubspot_pipeline != 'Needs Review'
    GROUP BY hubspot_pipeline
    ORDER BY count DESC
''', fetch=True)

print("\nBy Pipeline:")
for row in pipeline_breakdown:
    print(f"  {row['hubspot_pipeline']:30s}: {row['count']:4d} leads (avg score: {row['avg_score']:.1f})")

# Check by county
county_breakdown = db.execute_query('''
    SELECT
        outlet_county,
        COUNT(*) as count
    FROM sales_tax_permits
    WHERE lead_score >= 60
    AND hubspot_pipeline IS NOT NULL
    AND hubspot_pipeline != 'Skip'
    AND hubspot_pipeline != 'Needs Review'
    GROUP BY outlet_county
    ORDER BY count DESC
    LIMIT 15
''', fetch=True)

print("\nTop 15 Counties:")
for row in county_breakdown:
    print(f"  {row['outlet_county']:20s}: {row['count']:4d} leads")

# Check by status
status_breakdown = db.execute_query('''
    SELECT
        status,
        COUNT(*) as count
    FROM sales_tax_permits
    WHERE lead_score >= 60
    AND hubspot_pipeline IS NOT NULL
    AND hubspot_pipeline != 'Skip'
    AND hubspot_pipeline != 'Needs Review'
    GROUP BY status
    ORDER BY count DESC
''', fetch=True)

print("\nBy Status:")
for row in status_breakdown:
    print(f"  {row['status']:30s}: {row['count']:4d} leads")

# Check corridor view
print("\n\n2. CORRIDOR VIEW (app.corridor_hubspot_leads)")
print("-" * 80)

corridor_total = db.execute_query('''
    SELECT COUNT(*) as total FROM app.corridor_hubspot_leads
''', fetch=True)[0]['total']

print(f"Total corridor leads: {corridor_total}")

corridor_veteran = db.execute_query('''
    SELECT
        is_veteran,
        COUNT(*) as count
    FROM app.corridor_hubspot_leads
    GROUP BY is_veteran
    ORDER BY is_veteran DESC
''', fetch=True)

print("\nBy Veteran Status:")
for row in corridor_veteran:
    print(f"  {row['is_veteran']:3s}: {row['count']:4d} leads")

# Business logic summary
print("\n\n3. BUSINESS LOGIC SUMMARY")
print("=" * 80)

print("""
TWO SEPARATE LEAD SOURCES FOR HUBSPOT:

A. MAIN TABLE (sales_tax_permits) - Used by services/hubspot_sync.py
   Source: cli/hubspot_sync.py all/leases/sales commands
   Criteria:
     ✓ lead_score >= 60 (configurable via --min-score)
     ✓ hubspot_pipeline IS NOT NULL (assigned by PipelineRouter)
     ✓ hubspot_pipeline NOT IN ('Skip', 'Needs Review')
     ✓ Counties in TARGET_COUNTIES setting (default: 20 counties)

   Pipeline Assignment Logic (services/pipeline_router.py):
     - LEASES: Confirmed tenants, new businesses, expansions, rocket ships
     - SALES & ACQUISITIONS: Owner-occupied, distressed properties
     - NEEDS REVIEW: Unknown tenant status, low confidence
     - SKIP: Home-based, low quality (score < 30)

B. CORRIDOR VIEW (app.corridor_hubspot_leads) - Used by scripts/sync_corridor_to_hubspot.py
   Source: scripts/sync_corridor_to_hubspot.py command (manual)
   Criteria:
     ✓ 8 counties only: Hays, Comal, Guadalupe, Caldwell, Travis, Williamson, Bell, McLennan
     ✓ Must have ONE of three signals:
       1. New opening (next 90 days)
       2. Revenue spike >20% MoM
       3. Veteran-owned (matched to TX SOS registry)
     ✓ Active permits only
     ✓ DISTINCT ON (taxpayer_number, outlet_number) - deduplicated

If you have 600+ leads in HubSpot, they likely came from:
  → The MAIN TABLE sync (services/hubspot_sync.py)
  → Which includes ALL TARGET_COUNTIES (not just corridor 8)
  → With broader criteria (any assigned pipeline, score >= 60)
""")

print("\n" + "=" * 80)
