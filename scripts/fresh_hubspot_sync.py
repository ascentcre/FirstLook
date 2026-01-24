#!/usr/bin/env python3
"""
Fresh HubSpot Sync - Clean slate approach

This script will:
1. Check current HubSpot deals count
2. Provide instructions for bulk delete in HubSpot UI
3. Sync corridor leads (221 unique businesses)
4. Optionally sync main table leads (11 current high-score leads)
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db
from config.settings import settings

def check_corridor_view_count():
    """Check if corridor view exists and has records"""
    try:
        result = db.execute_query(
            "SELECT COUNT(*) as total FROM app.corridor_hubspot_leads",
            fetch=True
        )
        return result[0]['total'] if result else 0
    except Exception as e:
        print(f"Error checking corridor view: {e}")
        return None

def check_main_table_count():
    """Check main table eligible leads"""
    try:
        result = db.execute_query("""
            SELECT COUNT(*) as total
            FROM sales_tax_permits
            WHERE lead_score >= 60
            AND hubspot_pipeline IS NOT NULL
            AND hubspot_pipeline NOT IN ('Skip', 'Needs Review')
        """, fetch=True)
        return result[0]['total'] if result else 0
    except Exception as e:
        print(f"Error checking main table: {e}")
        return 0

def main():
    print("=" * 80)
    print("Fresh HubSpot Sync - Starting Clean")
    print("=" * 80)

    # Check corridor view
    print("\n1. Checking corridor view status...")
    corridor_count = check_corridor_view_count()

    if corridor_count is None:
        print("   ERROR: Corridor view doesn't exist or database connection failed")
        print("\n   Fix: Run this command first:")
        print("   python scripts/apply_corridor_view.py")
        sys.exit(1)

    print(f"   OK Corridor view has {corridor_count} unique leads")

    # Check main table
    print("\n2. Checking main table status...")
    main_count = check_main_table_count()
    print(f"   OK Main table has {main_count} eligible leads")

    # Instructions
    print("\n" + "=" * 80)
    print("NEXT STEPS FOR FRESH START")
    print("=" * 80)

    print("\nSTEP 1: Delete existing HubSpot deals")
    print("-" * 80)
    print("Go to HubSpot and bulk delete your 600+ existing deals:")
    print("  1. Navigate to: Sales > Deals")
    print("  2. Select all deals (or filter by date/source)")
    print("  3. Click 'More' > 'Delete'")
    print("  4. Confirm deletion")
    print("\nOR use HubSpot API (faster for large deletions):")
    print("  - We can create a bulk delete script if needed")

    print("\n\nSTEP 2: Sync corridor leads (RECOMMENDED)")
    print("-" * 80)
    print(f"This will sync {corridor_count} unique businesses from San Marcos to Waco corridor")
    print("Includes:")
    print("  - 115 veteran-owned businesses (flagged with [VETERAN])")
    print("  - 106 non-veteran businesses")
    print("  - 8 counties: Hays, Comal, Guadalupe, Caldwell, Travis, Williamson, Bell, McLennan")
    print("\nCommand:")
    print("  python scripts/sync_corridor_to_hubspot.py")
    print("\nDry run first (preview):")
    print("  python scripts/sync_corridor_to_hubspot.py --dry-run")

    print("\n\nSTEP 3: Sync main table leads (OPTIONAL)")
    print("-" * 80)
    print(f"This will sync {main_count} leads from the main FirstLook system")
    print("Includes:")
    print("  - All 20 TARGET_COUNTIES")
    print("  - Automated pipeline routing (Leases, Sales & Acquisitions)")
    print("  - Lead score >= 60")
    print("\nCommand:")
    print("  python cli/hubspot_sync.py all --min-score 60")

    print("\n\nSTEP 4: Verify and monitor")
    print("-" * 80)
    print("After sync:")
    print("  1. Check HubSpot deal count matches expected")
    print("  2. Verify veteran flags appear: [VETERAN] prefix in deal names")
    print("  3. Check deals are in correct pipeline (Leases)")
    print("  4. Set up daily/weekly sync schedule")

    print("\n" + "=" * 80)
    print("READY TO BEGIN")
    print("=" * 80)
    print("\nOnce you've deleted the old HubSpot deals, run:")
    print("  python scripts/sync_corridor_to_hubspot.py --dry-run")
    print("\nThen if it looks good:")
    print("  python scripts/sync_corridor_to_hubspot.py")
    print("=" * 80)

if __name__ == "__main__":
    main()
