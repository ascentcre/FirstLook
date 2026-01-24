from typing import List, Dict, Optional
from datetime import datetime
import json
import logging

import requests
from config.database import db
from config.settings import settings
from services.rate_limiter import hubspot_rate_limiter

logger = logging.getLogger(__name__)


class HubSpotExporter:
    """Export leads from FirstLook database to HubSpot deals"""
    
    # Pipeline stage mappings
    STATUS_TO_PIPELINE = {
        "Golden Window": {
            "pipeline": "Leasing",
            "stage": "L1: Intake / Needs Analysis",
            "dealtype": "Lease"
        },
        "New Entrant": {
            "pipeline": "Leasing",
            "stage": "L1: Intake / Needs Analysis",
            "dealtype": "Lease"
        },
        "Expansion": {
            "pipeline": "Leasing",
            "stage": "L1: Intake / Needs Analysis",
            "dealtype": "Lease"
        },
        "Rocket Ship": {
            "pipeline": "Leasing",
            "stage": "L1: Intake / Needs Analysis",
            "dealtype": "Lease"
        },
        "Distressed": {
            "pipeline": "Sales & Acquisition",
            "stage": "S1: Lead / Prospecting",
            "dealtype": "Sale"
        },
        "Owner-Occupied": {
            "pipeline": "Sales & Acquisition",
            "stage": "S1: Lead / Prospecting",
            "dealtype": "Sale"
        },
        "Home-Based": {
            "pipeline": None,  # Skip home-based businesses
            "stage": None,
            "dealtype": None
        },
        "Under Review": {
            "pipeline": "Leasing",
            "stage": "L1: Intake / Needs Analysis",
            "dealtype": "Lease"
        }
    }

    def __init__(self):
        self.api_base = settings.HUBSPOT_API_BASE
        self.access_token = settings.HUBSPOT_ACCESS_TOKEN
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

    def _format_date_for_hubspot(self, date_value: Optional[datetime]) -> Optional[str]:
        """Convert datetime to HubSpot timestamp (milliseconds since epoch)"""
        if not date_value:
            return None
        if isinstance(date_value, datetime):
            return str(int(date_value.timestamp() * 1000))
        return None

    def _format_boolean(self, value: Optional[bool]) -> Optional[str]:
        """Convert boolean to HubSpot string format"""
        if value is None:
            return None
        return "true" if value else "false"

    def _get_revenue_analytics(self, taxpayer_number: str, outlet_address: Optional[str]) -> Dict:
        """Get latest revenue analytics for a business"""
        if not outlet_address:
            return {}
        
        query = """
            SELECT 
                total_receipts,
                mom_growth_rate,
                is_rocket_ship,
                is_distressed,
                concept_type,
                obligation_end_date
            FROM mixed_beverage_receipts
            WHERE taxpayer_number = %s
            AND (
                location_address ILIKE %s 
                OR location_address ILIKE %s
            )
            ORDER BY obligation_end_date DESC
            LIMIT 1
        """
        # Extract first part of address for matching
        address_part = outlet_address.split(',')[0].strip()
        params = (
            taxpayer_number,
            f"%{address_part}%",
            f"%{outlet_address}%"
        )
        result = db.execute_query(query, params, fetch=True)
        if result and len(result) > 0:
            return result[0]
        return {}

    def fetch_leads_for_export(
        self,
        min_score: Optional[int] = None,
        status_filter: Optional[List[str]] = None,
        days_back: int = 90
    ) -> List[Dict]:
        """
        Fetch leads from database for export
        Args:
            min_score: Minimum lead score (defaults to settings.MIN_LEAD_SCORE)
            status_filter: List of statuses to include (None = all)
            days_back: Only export leads updated in last N days
        Returns:
            List of lead dictionaries
        """
        if min_score is None:
            min_score = settings.MIN_LEAD_SCORE

        query = """
            SELECT 
                id,
                taxpayer_number,
                outlet_number,
                taxpayer_name,
                outlet_address,
                outlet_city,
                outlet_zip,
                outlet_county,
                inside_city_limits,
                outlet_first_sales_date,
                permit_issue_date,
                naics_code,
                naics_description,
                taxpayer_mail_address,
                property_type,
                status,
                is_new_entrant,
                is_expansion,
                is_golden_window,
                is_home_based,
                is_tenant,
                cad_owner_name,
                occupancy_confidence,
                lead_score,
                latitude,
                longitude,
                updated_at
            FROM sales_tax_permits
            WHERE lead_score >= %s
            AND updated_at >= NOW() - INTERVAL '%s days'
        """
        
        params = [min_score, days_back]
        
        if status_filter:
            placeholders = ','.join(['%s'] * len(status_filter))
            query += f" AND status IN ({placeholders})"
            params.extend(status_filter)
        
        query += " ORDER BY lead_score DESC, updated_at DESC"
        
        return db.execute_query(query, tuple(params), fetch=True) or []

    def transform_lead_to_deal(self, lead: Dict) -> Optional[Dict]:
        """
        Transform a database lead record to HubSpot deal format
        Args:
            lead: Lead dictionary from database
        Returns:
            HubSpot deal dictionary or None if should be skipped
        """
        # Get pipeline mapping for this status
        pipeline_config = self.STATUS_TO_PIPELINE.get(lead.get("status"), {})
        
        # Skip if no pipeline configured (e.g., Home-Based)
        if not pipeline_config.get("pipeline"):
            return None

        # Get revenue analytics if available
        revenue_data = {}
        if lead.get("outlet_address"):
            revenue_data = self._get_revenue_analytics(
                lead["taxpayer_number"],
                lead["outlet_address"]
            )

        # Build deal properties
        deal_properties = {
            "dealname": f"{lead['taxpayer_name']} - [{lead.get('status', 'Under Review')}]",
            "pipeline": pipeline_config["pipeline"],
            "dealstage": pipeline_config["stage"],
            "dealtype": pipeline_config["dealtype"],
            
            # Lead classification
            "lead_status": lead.get("status"),
            "lead_score": str(lead.get("lead_score", 0)),
            
            # Business information
            "property_type": lead.get("property_type"),
            "naics_code": str(lead.get("naics_code")) if lead.get("naics_code") else None,
            "naics_description": lead.get("naics_description"),
            "taxpayer_number": str(lead.get("taxpayer_number")),
            "outlet_number": str(lead.get("outlet_number")),
            
            # Location
            "outlet_address": lead.get("outlet_address"),
            "outlet_city": lead.get("outlet_city"),
            "outlet_zip": str(lead.get("outlet_zip")) if lead.get("outlet_zip") else None,
            "outlet_county": lead.get("outlet_county"),
            "inside_city_limits": self._format_boolean(lead.get("inside_city_limits")),
            
            # Dates
            "outlet_first_sales_date": self._format_date_for_hubspot(lead.get("outlet_first_sales_date")),
            "permit_issue_date": self._format_date_for_hubspot(lead.get("permit_issue_date")),
            
            # Additional business data
            "taxpayer_mail_address": lead.get("taxpayer_mail_address"),
            "is_new_entrant": self._format_boolean(lead.get("is_new_entrant")),
            "is_expansion": self._format_boolean(lead.get("is_expansion")),
            "is_golden_window": self._format_boolean(lead.get("is_golden_window")),
            "is_tenant": self._format_boolean(lead.get("is_tenant")),
            "cad_owner_name": lead.get("cad_owner_name"),
            "occupancy_confidence": str(lead.get("occupancy_confidence")) if lead.get("occupancy_confidence") else None,
            
            # Geolocation
            "latitude": str(lead.get("latitude")) if lead.get("latitude") else None,
            "longitude": str(lead.get("longitude")) if lead.get("longitude") else None,
            
            # Internal tracking
            "firstlook_id": str(lead.get("id"))
        }

        # Add revenue analytics if available
        if revenue_data:
            deal_properties.update({
                "monthly_revenue": str(revenue_data.get("total_receipts", "")) if revenue_data.get("total_receipts") else None,
                "mom_growth_rate": str(revenue_data.get("mom_growth_rate", "")) if revenue_data.get("mom_growth_rate") else None,
                "is_rocket_ship": self._format_boolean(revenue_data.get("is_rocket_ship")),
                "is_distressed": self._format_boolean(revenue_data.get("is_distressed")),
                "concept_type": revenue_data.get("concept_type")
            })

        # Remove None values (HubSpot doesn't like nulls in property updates)
        deal_properties = {k: v for k, v in deal_properties.items() if v is not None}

        return {
            "properties": deal_properties
        }

    def create_or_update_deal(self, deal_data: Dict) -> Optional[Dict]:
        """
        Create or update a deal in HubSpot
        Args:
            deal_data: Deal dictionary with properties
        Returns:
            HubSpot API response or None on error
        """
        firstlook_id = deal_data["properties"].get("firstlook_id")
        if not firstlook_id:
            return None

        # Check if deal already exists by searching for firstlook_id
        search_url = f"{self.api_base}/crm/v3/objects/deals/search"
        search_payload = {
            "filterGroups": [
                {
                    "filters": [
                        {
                            "propertyName": "firstlook_id",
                            "operator": "EQ",
                            "value": firstlook_id
                        }
                    ]
                }
            ],
            "properties": ["id", "dealname"]
        }

        try:
            # Apply rate limiting before API call
            hubspot_rate_limiter.wait_if_needed(tokens=1)

            # Search for existing deal
            search_response = requests.post(
                search_url,
                headers=self.headers,
                json=search_payload,
                timeout=30
            )
            
            existing_deal_id = None
            if search_response.status_code == 200:
                results = search_response.json().get("results", [])
                if results:
                    existing_deal_id = results[0]["id"]

            # Create or update deal
            if existing_deal_id:
                # Update existing deal
                # Apply rate limiting before API call
                hubspot_rate_limiter.wait_if_needed(tokens=1)

                update_url = f"{self.api_base}/crm/v3/objects/deals/{existing_deal_id}"
                response = requests.patch(
                    update_url,
                    headers=self.headers,
                    json=deal_data,
                    timeout=30
                )
            else:
                # Create new deal
                # Apply rate limiting before API call
                hubspot_rate_limiter.wait_if_needed(tokens=1)

                create_url = f"{self.api_base}/crm/v3/objects/deals"
                response = requests.post(
                    create_url,
                    headers=self.headers,
                    json=deal_data,
                    timeout=30
                )

            # Handle rate limit response (429) with exponential backoff
            if response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 10))
                logger.warning(
                    f"Rate limited by HubSpot API. Waiting {retry_after}s before retry"
                )
                import time
                time.sleep(retry_after)

                # Retry once after rate limit
                hubspot_rate_limiter.wait_if_needed(tokens=1)
                if existing_deal_id:
                    response = requests.patch(update_url, headers=self.headers, json=deal_data, timeout=30)
                else:
                    response = requests.post(create_url, headers=self.headers, json=deal_data, timeout=30)

            if response.status_code in (200, 201):
                return response.json()
            else:
                logger.error(f"HubSpot API error: {response.status_code} - {response.text}")
                print(f"ERROR: HubSpot API error: {response.status_code} - {response.text}")
                return None

        except requests.exceptions.Timeout:
            logger.error(f"HubSpot API timeout for deal: {deal_name}")
            print(f"ERROR: HubSpot API timeout")
            return None
        except Exception as e:
            logger.error(f"Failed to sync deal to HubSpot: {str(e)}")
            print(f"ERROR: Failed to sync deal to HubSpot: {str(e)}")
            return None

    def export_leads(
        self,
        min_score: Optional[int] = None,
        status_filter: Optional[List[str]] = None,
        days_back: int = 90,
        dry_run: bool = False
    ) -> Dict:
        """
        Export leads to HubSpot
        Args:
            min_score: Minimum lead score
            status_filter: List of statuses to export
            days_back: Only export leads updated in last N days
            dry_run: If True, don't actually send to HubSpot
        Returns:
            Dict with export statistics
        """
        print("=" * 60)
        print("FirstLook: HubSpot Export")
        print("=" * 60)

        # Fetch leads
        leads = self.fetch_leads_for_export(min_score, status_filter, days_back)
        print(f"Found {len(leads)} leads to export")

        if dry_run:
            print("DRY RUN MODE - Not sending to HubSpot")

        # Track results
        created = 0
        updated = 0
        skipped = 0
        errors = 0

        # Process each lead
        for lead in leads:
            try:
                # Transform to HubSpot format
                deal_data = self.transform_lead_to_deal(lead)
                
                if not deal_data:
                    skipped += 1
                    continue

                if dry_run:
                    print(f"  Would export: {deal_data['properties']['dealname']}")
                    created += 1
                else:
                    # Send to HubSpot
                    result = self.create_or_update_deal(deal_data)
                    
                    if result:
                        # Check if it was an update (we'd need to track this better)
                        # For now, assume all are creates if no existing deal found
                        created += 1
                    else:
                        errors += 1

            except Exception as e:
                print(f"ERROR processing lead {lead.get('id')}: {str(e)}")
                errors += 1

        # Log export
        if not dry_run:
            log_query = """
                INSERT INTO export_logs (export_type, record_count, filters, created_at)
                VALUES ('hubspot', %s, %s, NOW())
            """
            filters = json.dumps({
                "min_score": min_score or settings.MIN_LEAD_SCORE,
                "status_filter": status_filter,
                "days_back": days_back
            })
            db.execute_query(log_query, (created + updated, filters))

        print(f"OK Export complete: {created} created, {updated} updated, {skipped} skipped, {errors} errors")
        print("=" * 60)

        return {
            "total": len(leads),
            "created": created,
            "updated": updated,
            "skipped": skipped,
            "errors": errors
        }
