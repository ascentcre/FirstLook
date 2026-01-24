#!/usr/bin/env python3
"""
Import leads from Texas Open Data Portal
Fetches sales tax permits and processes them into leads
"""
import sys
import io
from pathlib import Path
from datetime import datetime, timedelta

# Fix Windows console encoding issues
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        pass

sys.path.insert(0, str(Path(__file__).parent.parent))

from data.texas_odp import TexasOpenDataClient
from services.lead_detector import LeadDetector
from config.settings import settings


def import_leads(days_back: int = 30, limit: int = None):
    """
    Import leads from Texas Open Data Portal
    
    Args:
        days_back: Number of days back to fetch permits from
        limit: Maximum number of permits to process (None = all)
    """
    print("=" * 60)
    print("FirstLook: Import Leads from Texas Open Data Portal")
    print("=" * 60)
    
    # Initialize clients
    client = TexasOpenDataClient()
    detector = LeadDetector()
    
    # Calculate date range
    end_date = datetime.now()
    start_date = end_date - timedelta(days=days_back)
    
    print(f"\nFetching sales tax permits from {start_date.date()} to {end_date.date()}")
    print(f"Target counties: {', '.join(settings.TARGET_COUNTIES)}")
    if limit:
        print(f"Will limit processing to {limit} permits")
    
    # Fetch permits
    try:
        permits = client.fetch_sales_tax_permits(
            counties=settings.TARGET_COUNTIES,
            days_back=days_back
        )
        
        if not permits:
            print("\nNo permits found in the specified date range.")
            return
        
        print(f"\nFetched {len(permits)} permits from Texas Open Data Portal")
        
        # Apply limit if specified (after fetching, before processing)
        if limit and len(permits) > limit:
            permits = permits[:limit]
            print(f"Limiting to {limit} permits for processing")
        
        # Process permits into leads
        print("\nProcessing permits into leads...")
        processed = detector.process_sales_tax_permits(permits)
        
        print(f"\n[SUCCESS] Successfully imported {processed} leads")
        print("=" * 60)
        
        # Suggest next steps
        print("\nNext steps:")
        print("1. Route leads to pipelines: python cli/review.py route")
        print("2. Sync to HubSpot: python cli/hubspot_sync.py leases --limit 5 --min-score 60")
        
    except Exception as e:
        print(f"\n[ERROR] Error importing leads: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Import leads from Texas Open Data Portal")
    parser.add_argument("--days", type=int, default=30, help="Number of days back to fetch (default: 30)")
    parser.add_argument("--limit", type=int, default=None, help="Maximum number of permits to process (default: all)")
    
    args = parser.parse_args()
    
    import_leads(days_back=args.days, limit=args.limit)
