#!/usr/bin/env python3
"""
Lead Review Interface
Interactive CLI for reviewing and routing leads to HubSpot pipelines
"""
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

from services.pipeline_router import PipelineRouter, Pipeline
from config.database import db


class LeadReviewer:
    """Interactive lead review interface"""
    
    def __init__(self):
        self.router = PipelineRouter()
    
    def display_lead(self, lead: dict, index: int, total: int):
        """Display a lead for review"""
        print("\n" + "=" * 70)
        print(f"Lead {index + 1} of {total}")
        print("=" * 70)
        print(f"ID: {lead['id']}")
        print(f"Business: {lead['taxpayer_name']}")
        print(f"Address: {lead.get('outlet_address', 'N/A')}")
        print(f"City/County: {lead.get('outlet_city', 'N/A')}, {lead.get('outlet_county', 'N/A')}")
        print(f"Status: {lead.get('status', 'N/A')}")
        print(f"Property Type: {lead.get('property_type', 'N/A')}")
        print(f"Lead Score: {lead.get('lead_score', 0)}")
        print(f"Tenant Status: {self._format_tenant_status(lead.get('is_tenant'))}")
        print(f"NAICS: {lead.get('naics_code', 'N/A')}")
        if lead.get('cad_owner_name'):
            print(f"CAD Owner: {lead.get('cad_owner_name')}")
            print(f"Occupancy Confidence: {lead.get('occupancy_confidence', 0):.2f}")
        if lead.get('outlet_first_sales_date'):
            print(f"First Sales Date: {lead.get('outlet_first_sales_date')}")
        print(f"Current Pipeline: {lead.get('hubspot_pipeline', 'Unassigned')}")
        print("=" * 70)
    
    def _format_tenant_status(self, is_tenant: Optional[bool]) -> str:
        """Format tenant status for display"""
        if is_tenant is True:
            return "Tenant (Lease Opportunity)"
        elif is_tenant is False:
            return "Owner-Occupied (Sale Opportunity)"
        else:
            return "Unknown (Needs Review)"
    
    def get_suggested_pipeline(self, lead: dict) -> Pipeline:
        """Get suggested pipeline for a lead"""
        return self.router.determine_pipeline(lead)
    
    def review_lead(self, lead: dict) -> Optional[Pipeline]:
        """Review a single lead and get user decision"""
        suggested = self.get_suggested_pipeline(lead)
        
        print(f"\nSuggested Pipeline: {suggested.value}")
        print("\nOptions:")
        print("  [L] Leases")
        print("  [S] Sales & Acquisitions")
        print("  [R] Needs Review")
        print("  [K] Skip (Don't send to HubSpot)")
        print("  [N] Next (Keep current assignment)")
        print("  [Q] Quit")
        
        while True:
            choice = input("\nYour choice: ").strip().upper()
            
            if choice == 'L':
                return Pipeline.LEASES
            elif choice == 'S':
                return Pipeline.SALES_ACQUISITIONS
            elif choice == 'R':
                return Pipeline.NEEDS_REVIEW
            elif choice == 'K':
                return Pipeline.SKIP
            elif choice == 'N':
                return None  # Keep current
            elif choice == 'Q':
                return 'QUIT'
            else:
                print("Invalid choice. Please try again.")
    
    def review_queue(self, limit: int = 20):
        """Review leads in the review queue"""
        print("\n" + "=" * 70)
        print("Lead Review Queue")
        print("=" * 70)
        
        leads = self.router.get_review_queue(limit=limit)
        
        if not leads:
            print("\nNo leads in review queue!")
            return
        
        print(f"\nFound {len(leads)} leads needing review\n")
        
        for i, lead in enumerate(leads):
            self.display_lead(lead, i, len(leads))
            
            decision = self.review_lead(lead)
            
            if decision == 'QUIT':
                print("\nReview session ended.")
                break
            elif decision:
                self.router.assign_pipeline(lead['id'], decision)
                print(f"\n✓ Assigned to {decision.value}")
            else:
                print("\n✓ Kept current assignment")
        
        print("\n" + "=" * 70)
        print("Review complete!")
        print("=" * 70)
    
    def show_stats(self):
        """Show pipeline assignment statistics"""
        print("\n" + "=" * 70)
        print("Pipeline Assignment Statistics")
        print("=" * 70)
        
        stats = self.router.get_pipeline_stats()
        
        if not stats:
            print("\nNo leads assigned yet.")
            return
        
        print()
        for pipeline, count in stats.items():
            print(f"  {pipeline}: {count}")
        
        total = sum(stats.values())
        print(f"\n  Total: {total}")
        print("=" * 70)


def main():
    """Main review interface"""
    reviewer = LeadReviewer()
    
    if len(sys.argv) > 1:
        command = sys.argv[1]
        
        if command == "stats":
            reviewer.show_stats()
        elif command == "route":
            # Auto-route unassigned leads
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else None
            PipelineRouter.route_leads(limit=limit)
        elif command == "review":
            limit = int(sys.argv[2]) if len(sys.argv) > 2 else 20
            reviewer.review_queue(limit=limit)
        else:
            print(f"Unknown command: {command}")
            print("\nUsage:")
            print("  python cli/review.py stats          - Show pipeline statistics")
            print("  python cli/review.py route [limit]  - Auto-route unassigned leads")
            print("  python cli/review.py review [limit] - Review leads manually")
    else:
        # Interactive mode
        print("\n" + "=" * 70)
        print("FirstLook Lead Review Interface")
        print("=" * 70)
        print("\nOptions:")
        print("  1. Show statistics")
        print("  2. Auto-route unassigned leads")
        print("  3. Review leads manually")
        print("  4. Quit")
        
        while True:
            choice = input("\nYour choice: ").strip()
            
            if choice == '1':
                reviewer.show_stats()
            elif choice == '2':
                limit_str = input("Limit (press Enter for all): ").strip()
                limit = int(limit_str) if limit_str else None
                PipelineRouter.route_leads(limit=limit)
            elif choice == '3':
                limit_str = input("Number of leads to review (default 20): ").strip()
                limit = int(limit_str) if limit_str else 20
                reviewer.review_queue(limit=limit)
            elif choice == '4':
                print("\nGoodbye!")
                break
            else:
                print("Invalid choice. Please try again.")


if __name__ == "__main__":
    main()
