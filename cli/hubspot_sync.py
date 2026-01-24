#!/usr/bin/env python3
"""
HubSpot Sync CLI
Command-line interface for syncing leads to HubSpot CRM
"""
import sys
from pathlib import Path
from typing import Optional, List

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.hubspot_sync import HubSpotSync
from services.pipeline_router import Pipeline
from config.settings import settings


def main():
    """Main CLI entry point"""
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python cli/hubspot_sync.py all [--limit N] [--min-score N]")
        print("  python cli/hubspot_sync.py leases [--limit N] [--min-score N]")
        print("  python cli/hubspot_sync.py sales [--limit N] [--min-score N]")
        print("\nOptions:")
        print("  --limit N        Maximum number of leads to sync")
        print("  --min-score N    Minimum lead score (default: 60)")
        print("  --counties X,Y   Comma-separated list of counties")
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    # Parse arguments
    limit: Optional[int] = None
    min_score = 60
    counties: Optional[List[str]] = None
    
    i = 2
    while i < len(sys.argv):
        arg = sys.argv[i]
        if arg == "--limit" and i + 1 < len(sys.argv):
            limit = int(sys.argv[i + 1])
            i += 2
        elif arg == "--min-score" and i + 1 < len(sys.argv):
            min_score = int(sys.argv[i + 1])
            i += 2
        elif arg == "--counties" and i + 1 < len(sys.argv):
            counties = [c.strip() for c in sys.argv[i + 1].split(",")]
            i += 2
        else:
            i += 1
    
    # Determine pipeline
    pipeline: Optional[Pipeline] = None
    if command == "leases":
        pipeline = Pipeline.LEASES
    elif command == "sales":
        pipeline = Pipeline.SALES_ACQUISITIONS
    elif command == "all":
        pipeline = None
    else:
        print(f"Unknown command: {command}")
        sys.exit(1)
    
    # Reload settings to pick up any .env changes
    from config.settings import settings
    settings.reload()
    
    # Validate settings before proceeding
    try:
        settings.validate()
    except ValueError as e:
        print(f"❌ Configuration Error: {e}")
        print(f"\nMake sure your .env file exists and contains DATABASE_URL")
        print(f"Expected format: DATABASE_URL=postgresql://user:password@host:port/database")
        
        # Debug: Check if DATABASE_URL is loaded
        db_url = settings.DATABASE_URL
        if db_url:
            # Mask password for display
            if "@" in db_url:
                parts = db_url.split("@")
                if ":" in parts[0]:
                    user_pass = parts[0].split("://", 1)[1]
                    if ":" in user_pass:
                        user, _ = user_pass.split(":", 1)
                        masked = f"{db_url.split('://')[0]}://{user}:****@{parts[1]}"
                        print(f"\nDebug: DATABASE_URL is set (masked): {masked}")
                    else:
                        print(f"\nDebug: DATABASE_URL is set (first 50 chars): {db_url[:50]}...")
                else:
                    print(f"\nDebug: DATABASE_URL is set: {db_url[:50]}...")
            else:
                print(f"\nDebug: DATABASE_URL is set but seems invalid: {db_url[:50]}...")
        else:
            print(f"\nDebug: DATABASE_URL is empty or not loaded")
            print(f"Check your .env file at: {Path(__file__).parent.parent / '.env'}")
        
        sys.exit(1)
    
    # Run sync
    try:
        syncer = HubSpotSync()
        stats = syncer.sync_leads_to_hubspot(
            pipeline=pipeline,
            min_score=min_score,
            limit=limit,
            counties=counties
        )
        
        print(f"\nSync Summary:")
        print(f"  Contacts synced: {stats['contacts']}")
        print(f"  Deals created: {stats['deals']}")
        print(f"  Associations created: {stats['associations']}")
        
        if stats['errors'] > 0:
            print(f"  Errors: {stats['errors']}")
            sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
