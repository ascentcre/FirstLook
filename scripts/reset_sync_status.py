#!/usr/bin/env python3
"""
Reset hubspot_synced_at for leads (for testing/debugging)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from config.database import db


def reset_sync_status(lead_ids=None):
    """Reset hubspot_synced_at to NULL for specified leads or all eligible leads"""
    if lead_ids:
        # Reset specific lead IDs
        query = """
            UPDATE sales_tax_permits
            SET hubspot_synced_at = NULL
            WHERE id = ANY(%s)
        """
        db.execute_query(query, (lead_ids,))
        print(f"Reset sync status for {len(lead_ids)} leads")
    else:
        # Reset all eligible leads
        query = """
            UPDATE sales_tax_permits
            SET hubspot_synced_at = NULL
            WHERE hubspot_pipeline IN ('Leases', 'Sales & Acquisitions')
            AND hubspot_pipeline IS NOT NULL
        """
        db.execute_query(query)
        print("Reset sync status for all eligible leads")


if __name__ == "__main__":
    reset_sync_status()
