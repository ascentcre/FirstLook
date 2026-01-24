"""
Pipeline Router Service
Automatically routes leads to Sales & Acquisitions or Leases pipeline based on lead characteristics.
Leads that need manual review are flagged for the review interface.
"""
from typing import Optional, Dict, List
from enum import Enum

from config.database import db


class Pipeline(Enum):
    """HubSpot pipeline types"""
    LEASES = "Leases"
    SALES_ACQUISITIONS = "Sales & Acquisitions"
    NEEDS_REVIEW = "Needs Review"
    SKIP = "Skip"  # Not ready for HubSpot


class PipelineRouter:
    """Routes leads to appropriate HubSpot pipelines"""
    
    @staticmethod
    def determine_pipeline(lead: Dict) -> Pipeline:
        """
        Determine which pipeline a lead should go to based on lead characteristics.
        
        Routing Rules:
        - Leases: Confirmed tenants, new businesses needing space, expansions, rocket ships
        - Sales & Acquisitions: Owner-occupied, distressed properties, potential acquisitions
        - Needs Review: Ambiguous cases requiring manual decision
        
        Args:
            lead: Lead dictionary from sales_tax_permits table
            
        Returns:
            Pipeline enum value
        """
        status = lead.get("status", "").upper()
        is_tenant = lead.get("is_tenant")
        property_type = lead.get("property_type", "")
        lead_score = lead.get("lead_score", 0)
        is_distressed = (status == "DISTRESSED")
        is_owner_occupied = (status == "OWNER-OCCUPIED" or is_tenant is False)
        
        # Skip low-quality leads
        if lead_score < 30:
            return Pipeline.SKIP
        
        # Skip home-based businesses (not CRE opportunities)
        if lead.get("is_home_based") is True:
            return Pipeline.SKIP
        
        # LEASES PIPELINE - Clear tenant/space-seeking signals
        if (
            # Confirmed tenant
            is_tenant is True
            or
            # New business needing space
            status in ["GOLDEN WINDOW", "NEW ENTRANT"]
            or
            # Expansion (needs more space)
            status == "EXPANSION"
            or
            # Rocket ship (growing, likely needs expansion space)
            status == "ROCKET SHIP"
        ):
            return Pipeline.LEASES
        
        # SALES & ACQUISITIONS PIPELINE - Property ownership/sale signals
        if (
            # Owner-occupied (property owner, potential sale)
            is_owner_occupied
            or
            # Distressed (acquisition opportunity)
            is_distressed
            or
            # High-value owner-occupied properties
            (is_tenant is False and lead_score >= 60 and property_type in ["Retail", "Office"])
        ):
            return Pipeline.SALES_ACQUISITIONS
        
        # NEEDS REVIEW - Ambiguous cases
        if (
            # Unknown tenant status
            is_tenant is None
            or
            # Under review status
            status == "UNDER REVIEW"
            or
            # Low confidence matches
            (lead.get("occupancy_confidence") is not None and lead.get("occupancy_confidence") < 0.5)
        ):
            return Pipeline.NEEDS_REVIEW
        
        # Default: Needs Review for safety
        return Pipeline.NEEDS_REVIEW
    
    @staticmethod
    def route_leads(limit: Optional[int] = None, min_score: int = 30) -> Dict[str, int]:
        """
        Route all unassigned leads to appropriate pipelines.
        
        Args:
            limit: Maximum number of leads to process (None = all)
            min_score: Minimum lead score to route (below this = Skip)
            
        Returns:
            Dictionary with counts per pipeline
        """
        print("Routing leads to HubSpot pipelines...")
        
        # Get unassigned leads
        query = """
            SELECT 
                id, status, is_tenant, property_type, lead_score,
                is_home_based, occupancy_confidence, outlet_address,
                taxpayer_name, outlet_city, outlet_county
            FROM sales_tax_permits
            WHERE hubspot_pipeline IS NULL
            AND lead_score >= %s
            ORDER BY lead_score DESC, extracted_at DESC
        """
        params = (min_score,)
        if limit:
            query += f" LIMIT {limit}"
        
        leads = db.execute_query(query, params, fetch=True)
        
        if not leads:
            print("OK No unassigned leads to route")
            return {}
        
        pipeline_counts = {
            Pipeline.LEASES.value: 0,
            Pipeline.SALES_ACQUISITIONS.value: 0,
            Pipeline.NEEDS_REVIEW.value: 0,
            Pipeline.SKIP.value: 0,
        }
        
        updates = {
            Pipeline.LEASES: [],
            Pipeline.SALES_ACQUISITIONS: [],
            Pipeline.NEEDS_REVIEW: [],
            Pipeline.SKIP: [],
        }
        
        # Determine pipeline for each lead
        for lead in leads:
            pipeline = PipelineRouter.determine_pipeline(lead)
            updates[pipeline].append(lead["id"])
            pipeline_counts[pipeline.value] += 1
        
        # Batch update by pipeline
        for pipeline, lead_ids in updates.items():
            if not lead_ids:
                continue
            
            update_query = """
                UPDATE sales_tax_permits
                SET hubspot_pipeline = %s, updated_at = NOW()
                WHERE id = ANY(%s)
            """
            db.execute_query(update_query, (pipeline.value, lead_ids))
        
        print(f"OK Routed {len(leads)} leads:")
        for pipeline, count in pipeline_counts.items():
            if count > 0:
                print(f"   {pipeline}: {count}")
        
        return pipeline_counts
    
    @staticmethod
    def get_review_queue(limit: int = 50) -> List[Dict]:
        """
        Get leads that need manual review.
        
        Args:
            limit: Maximum number of leads to return
            
        Returns:
            List of lead dictionaries
        """
        query = """
            SELECT 
                id, taxpayer_name, outlet_address, outlet_city, outlet_county,
                status, is_tenant, property_type, lead_score, naics_code,
                outlet_first_sales_date, permit_issue_date, cad_owner_name,
                occupancy_confidence, hubspot_pipeline
            FROM sales_tax_permits
            WHERE hubspot_pipeline = 'Needs Review'
            ORDER BY lead_score DESC, extracted_at DESC
            LIMIT %s
        """
        return db.execute_query(query, (limit,), fetch=True)
    
    @staticmethod
    def assign_pipeline(lead_id: int, pipeline: Pipeline) -> bool:
        """
        Manually assign a lead to a pipeline.
        
        Args:
            lead_id: Lead ID
            pipeline: Pipeline to assign
            
        Returns:
            True if successful
        """
        query = """
            UPDATE sales_tax_permits
            SET hubspot_pipeline = %s, updated_at = NOW()
            WHERE id = %s
        """
        db.execute_query(query, (pipeline.value, lead_id))
        return True
    
    @staticmethod
    def get_pipeline_stats() -> Dict[str, int]:
        """
        Get statistics on pipeline assignments.
        
        Returns:
            Dictionary with counts per pipeline
        """
        query = """
            SELECT 
                COALESCE(hubspot_pipeline, 'Unassigned') as pipeline,
                COUNT(*) as count
            FROM sales_tax_permits
            WHERE lead_score >= 30
            GROUP BY hubspot_pipeline
            ORDER BY count DESC
        """
        results = db.execute_query(query, fetch=True)
        
        stats = {}
        for row in results:
            stats[row["pipeline"]] = row["count"]
        
        return stats
