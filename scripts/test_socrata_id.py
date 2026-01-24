#!/usr/bin/env python3
"""
Quick test script to verify :id is being extracted from Socrata API
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.texas_odp import TexasOpenDataClient

def test_socrata_id_extraction():
    """Test that :id is included in API responses"""
    print("Testing Socrata ID extraction...")
    print("=" * 70)
    
    client = TexasOpenDataClient()
    
    # Fetch a small sample - need to check raw API response
    print("Fetching raw permits from API to check :id field...")
    
    # Direct API call to check raw response
    from data.texas_odp import DEFAULT_PAGE_SIZE
    from datetime import datetime, timedelta
    start_date = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    where_clause = f"outlet_permit_issue_date >= '{start_date}'"
    soql = f"SELECT * WHERE {where_clause} ORDER BY outlet_permit_issue_date DESC LIMIT 5"
    
    query_url = client._resource_url_to_query_url(client.sales_tax_endpoint)
    
    # Try SODA 3 first
    try:
        raw_data = list(client._fetch_paginated_soda3(
            query_url, soql, page_size=5, include_system=True
        ))
        print(f"✓ SODA 3 query succeeded, got {len(raw_data)} records")
    except Exception as e:
        print(f"⚠ SODA 3 failed: {e}")
        print("Trying SODA 2 fallback with $select=:*,* to get system fields...")
        # SODA 2: Use $select=:*,* to include system fields like :id
        raw_data = client._soda2_fallback(
            client.sales_tax_endpoint,
            {"$select": ":*,*", "$where": where_clause, "$limit": 5}
        )
        print(f"✓ SODA 2 fallback succeeded, got {len(raw_data)} records")
    
    if not raw_data:
        print("❌ No raw data returned")
        return False
    
    # Check raw API response
    raw_sample = raw_data[0]
    print(f"\nRaw API response keys (first 15):")
    raw_keys = list(raw_sample.keys())[:15]
    print(f"  {raw_keys}")
    print()
    
    # Check for :id in raw response
    if ":id" in raw_sample:
        print(f"✓ ':id' found in raw response: {raw_sample[':id']}")
    elif "id" in raw_sample:
        print(f"✓ 'id' found in raw response: {raw_sample['id']}")
    else:
        print("❌ Neither ':id' nor 'id' found in raw API response")
        print("   All keys:", list(raw_sample.keys()))
    
    # Now check normalized response
    print("\n" + "="*70)
    print("Checking normalized response from fetch_sales_tax_permits()...")
    print("="*70)
    
    permits = client.fetch_sales_tax_permits(days_back=7)
    
    if not permits:
        print("❌ No permits returned")
        return False
    
    print(f"✓ Fetched {len(permits)} normalized permits")
    print()
    
    # Check first permit
    sample = permits[0]
    print("Normalized permit keys:")
    print(f"  {list(sample.keys())[:10]}...")
    print()
    
    # Check for socrata_id
    if "socrata_id" in sample:
        print(f"✓ 'socrata_id' found: {sample['socrata_id']}")
    else:
        print("❌ 'socrata_id' NOT found in normalized dict")
    
    print()
    print("Full sample permit:")
    for key, value in list(sample.items())[:15]:
        print(f"  {key}: {value}")
    
    return True

if __name__ == "__main__":
    try:
        test_socrata_id_extraction()
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
