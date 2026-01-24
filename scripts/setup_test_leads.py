#!/usr/bin/env python3
"""
Setup test leads for HubSpot sync
Manually score and route leads for testing
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import Database

def setup_test_leads():
    """Manually score and route leads for testing"""
    db = Database()

    print("=" * 70)
    print("Setting up test leads for HubSpot sync")
    print("=" * 70)

    # Update lead scores based on business name patterns
    update_scores_sql = """
    UPDATE sales_tax_permits
    SET
        lead_score = CASE
            WHEN taxpayer_name ILIKE '%CHIPOTLE%' THEN 75
            WHEN taxpayer_name ILIKE '%TACO%' THEN 72
            WHEN taxpayer_name ILIKE '%RESTAURANT%' THEN 65
            WHEN taxpayer_name ILIKE '%COFFEE%' THEN 60
            ELSE 55
        END,
        status = CASE
            WHEN taxpayer_name ILIKE '%CHIPOTLE%' THEN 'Expansion'
            WHEN taxpayer_name ILIKE '%TACO%' THEN 'Expansion'
            ELSE 'New Entrant'
        END
    WHERE lead_score = 50;  -- Only update default scores
    """

    # Route leads to pipelines
    route_sql = """
    UPDATE sales_tax_permits
    SET hubspot_pipeline = CASE
        WHEN lead_score >= 60 THEN 'Leases'
        WHEN lead_score >= 50 THEN 'Needs Review'
        ELSE 'Skip'
    END
    WHERE hubspot_pipeline IS NULL;
    """

    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                print("\n1. Updating lead scores...")
                cur.execute(update_scores_sql, prepare=False)
                conn.commit()

                print("2. Routing leads to pipelines...")
                cur.execute(route_sql, prepare=False)
                conn.commit()

                # Get stats
                cur.execute("""
                    SELECT hubspot_pipeline, COUNT(*), MIN(lead_score), MAX(lead_score)
                    FROM sales_tax_permits
                    GROUP BY hubspot_pipeline
                    ORDER BY hubspot_pipeline
                """, prepare=False)
                stats = cur.fetchall()

                print("\n[SUCCESS] Leads configured")
                print("\nPipeline Distribution:")
                print("  Pipeline              | Count | Min Score | Max Score")
                print("  " + "-" * 58)
                for row in stats:
                    pipeline = row['hubspot_pipeline'] or 'NULL'
                    count = row['count']
                    min_score = row['min']
                    max_score = row['max']
                    print(f"  {pipeline:<20} | {count:>5} | {min_score:>9} | {max_score:>9}")

                # Show sample Leases leads
                cur.execute("""
                    SELECT taxpayer_name, outlet_city, lead_score, status
                    FROM sales_tax_permits
                    WHERE hubspot_pipeline = 'Leases'
                    ORDER BY lead_score DESC
                    LIMIT 5
                """, prepare=False)
                leases = cur.fetchall()

                print("\nSample Leases Leads (ready for HubSpot sync):")
                for lead in leases:
                    name = lead['taxpayer_name'][:35]
                    city = lead['outlet_city'] or 'Unknown'
                    score = lead['lead_score']
                    status = lead['status']
                    print(f"  {name:<35} | {city:<15} | Score: {score:>2} | {status}")

                print("\nNext step:")
                print("  python cli/hubspot_sync_simple.py leases --limit 5 --min-score 60")

    except Exception as e:
        print(f"\n[ERROR] Failed to setup leads: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    setup_test_leads()
