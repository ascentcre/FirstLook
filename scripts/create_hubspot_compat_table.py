#!/usr/bin/env python3
"""
Create HubSpot compatibility table
Maps core.leads to a simplified sales_tax_permits table for HubSpot sync
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import Database

def create_compat_table():
    """
    Create simplified sales_tax_permits table for HubSpot sync
    Only includes essential fields needed for CRM
    """
    db = Database()

    print("=" * 70)
    print("Creating HubSpot Compatibility Table")
    print("=" * 70)

    # Drop existing table if it exists
    drop_sql = "DROP TABLE IF EXISTS sales_tax_permits CASCADE;"

    # Create simplified table with only essential fields
    create_sql = """
    CREATE TABLE sales_tax_permits (
        id SERIAL PRIMARY KEY,
        taxpayer_number TEXT NOT NULL,
        outlet_number TEXT NOT NULL,
        taxpayer_name TEXT NOT NULL,
        outlet_address TEXT,
        outlet_city TEXT,
        outlet_zip TEXT,
        outlet_county TEXT,
        naics_code TEXT,
        naics_description TEXT,
        lead_score INTEGER DEFAULT 50,
        status TEXT,  -- Lead status (Golden Window, Expansion, etc.)
        hubspot_pipeline TEXT,  -- Leases or Sales & Acquisitions
        hubspot_synced_at TIMESTAMP,
        extracted_at TIMESTAMP DEFAULT NOW(),
        updated_at TIMESTAMP DEFAULT NOW(),
        UNIQUE(taxpayer_number, outlet_number)
    );

    CREATE INDEX idx_stp_pipeline ON sales_tax_permits(hubspot_pipeline);
    CREATE INDEX idx_stp_score ON sales_tax_permits(lead_score);
    CREATE INDEX idx_stp_county ON sales_tax_permits(outlet_county);
    CREATE INDEX idx_stp_synced ON sales_tax_permits(hubspot_synced_at);
    """

    # Populate from raw.sales_tax_permits with basic data
    populate_sql = """
    INSERT INTO sales_tax_permits (
        taxpayer_number,
        outlet_number,
        taxpayer_name,
        outlet_address,
        outlet_city,
        outlet_zip,
        outlet_county,
        naics_code,
        lead_score,
        status,
        extracted_at
    )
    SELECT
        taxpayer_number,
        outlet_number,  -- Keep as-is (already variable length)
        taxpayer_name,
        outlet_address,
        outlet_city,
        outlet_zip_code as outlet_zip,
        outlet_county_code as outlet_county,
        outlet_naics_code as naics_code,
        50 as lead_score,  -- Default score
        'Under Review' as status,  -- Default status
        NOW() as extracted_at
    FROM raw.sales_tax_permits
    WHERE taxpayer_name IS NOT NULL
      AND outlet_address IS NOT NULL
      AND outlet_city IS NOT NULL
    LIMIT 1000  -- Load top 1000 for testing
    ON CONFLICT (taxpayer_number, outlet_number) DO NOTHING;
    """

    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                print("\n1. Dropping existing table...")
                cur.execute(drop_sql, prepare=False)
                conn.commit()

                print("2. Creating simplified schema...")
                # Split CREATE statements
                statements = [s.strip() + ';' for s in create_sql.split(';') if s.strip()]
                for stmt in statements:
                    cur.execute(stmt, prepare=False)
                conn.commit()

                print("3. Populating from raw.sales_tax_permits...")
                cur.execute(populate_sql, prepare=False)
                conn.commit()

                # Get count
                cur.execute("SELECT COUNT(*) FROM sales_tax_permits", prepare=False)
                result = cur.fetchone()
                count = list(result)[0] if result else 0

                print(f"\n[SUCCESS] Created sales_tax_permits table with {count} records")
                print("\nTable structure:")
                print("  - taxpayer_number, outlet_number (unique key)")
                print("  - taxpayer_name, address, city, zip, county")
                print("  - naics_code, naics_description")
                print("  - lead_score, status")
                print("  - hubspot_pipeline (NULL initially)")
                print("  - hubspot_synced_at (NULL initially)")

                print("\nNext steps:")
                print("  1. Run scoring: python scripts/import_leads.py --days 7")
                print("  2. Run routing: python cli/review.py route 100")
                print("  3. Sync to HubSpot: python cli/hubspot_sync.py leases --limit 5")

    except Exception as e:
        print(f"\n[ERROR] Failed to create compatibility table: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    create_compat_table()
