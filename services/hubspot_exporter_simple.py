"""
Simplified HubSpot Exporter
Syncs only essential lead data to HubSpot CRM
"""
import os
import time
import logging
from typing import Dict, List, Optional
import requests
from dotenv import load_dotenv

from config.database import Database
from services.rate_limiter import hubspot_rate_limiter

load_dotenv()
logger = logging.getLogger(__name__)

class HubSpotExporterSimple:
    """Simplified HubSpot exporter - only essential fields"""

    def __init__(self):
        self.access_token = os.getenv('HUBSPOT_ACCESS_TOKEN')
        if not self.access_token:
            raise ValueError("HUBSPOT_ACCESS_TOKEN not found in environment variables")

        self.base_url = "https://api.hubapi.com"
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        self.db = Database()

    def sync_leads_to_hubspot(
        self,
        pipeline: Optional[str] = None,
        limit: int = 50,
        min_score: int = 50
    ) -> Dict[str, int]:
        """
        Sync leads to HubSpot with simplified properties

        Args:
            pipeline: Filter by hubspot_pipeline ('Leases' or 'Sales & Acquisitions')
            limit: Maximum number of leads to sync
            min_score: Minimum lead score

        Returns:
            Dictionary with sync statistics
        """
        print("=" * 70)
        print("HubSpot Sync: Starting (Simplified)")
        print("=" * 70)

        # Build query for leads ready to sync
        where_parts = [
            f"lead_score >= {min_score}",
            "hubspot_pipeline IS NOT NULL",
            "hubspot_pipeline != 'Skip'",
            "hubspot_pipeline != 'Needs Review'"
        ]

        if pipeline:
            where_parts.append(f"hubspot_pipeline = '{pipeline}'")

        # Only sync leads that haven't been synced or were updated since last sync
        where_parts.append("(hubspot_synced_at IS NULL OR updated_at > hubspot_synced_at)")

        where_clause = " AND ".join(where_parts)

        # Simple query - only essential fields
        query = f"""
            SELECT
                id,
                taxpayer_number,
                outlet_number,
                taxpayer_name,
                outlet_address,
                outlet_city,
                outlet_zip,
                outlet_county,
                naics_code,
                naics_description,
                lead_score,
                status,
                hubspot_pipeline
            FROM sales_tax_permits
            WHERE {where_clause}
            ORDER BY lead_score DESC, extracted_at DESC
            LIMIT {limit}
        """

        try:
            leads = self.db.execute_query(query, fetch=True)
        except Exception as e:
            print(f"\n[ERROR] Database query failed: {e}")
            return {"deals_created": 0, "deals_updated": 0, "errors": 1}

        if not leads:
            print("No leads to sync")
            print("\nTip: Make sure leads have been routed to pipelines:")
            print("  python cli/review.py route 100")
            return {"deals_created": 0, "deals_updated": 0, "errors": 0}

        print(f"\nFound {len(leads)} leads to sync")

        deals_created = 0
        deals_updated = 0
        errors = 0

        for i, lead in enumerate(leads, 1):
            try:
                # Extract lead data (dict rows from database)
                lead_id = lead['id']
                taxpayer_number = lead['taxpayer_number']
                outlet_number = lead['outlet_number']
                taxpayer_name = lead['taxpayer_name']
                outlet_address = lead['outlet_address'] or "TBD"
                outlet_city = lead['outlet_city'] or "Unknown"
                outlet_zip = lead['outlet_zip'] or ""
                outlet_county = lead['outlet_county'] or ""
                naics_code = lead['naics_code'] or ""
                naics_description = lead['naics_description'] or ""
                lead_score = lead['lead_score'] or 50
                status = lead['status'] or "Under Review"
                hubspot_pipeline = lead['hubspot_pipeline']

                print(f"\n[{i}/{len(leads)}] Syncing: {taxpayer_name[:40]}")
                print(f"  City: {outlet_city} | Score: {lead_score} | Status: {status}")
                print(f"  Pipeline: {hubspot_pipeline}")

                # Check if deal already exists
                deal_id = self._find_existing_deal(taxpayer_number, outlet_number)

                if deal_id:
                    # Update existing deal
                    success = self._update_deal(
                        deal_id,
                        taxpayer_name,
                        outlet_address,
                        outlet_city,
                        outlet_zip,
                        outlet_county,
                        naics_code,
                        naics_description,
                        lead_score,
                        status,
                        hubspot_pipeline
                    )
                    if success:
                        deals_updated += 1
                        self._mark_as_synced(lead_id)
                        print(f"  [OK] Updated deal {deal_id}")
                    else:
                        errors += 1
                else:
                    # Create new deal
                    deal_id = self._create_deal(
                        taxpayer_number,
                        outlet_number,
                        taxpayer_name,
                        outlet_address,
                        outlet_city,
                        outlet_zip,
                        outlet_county,
                        naics_code,
                        naics_description,
                        lead_score,
                        status,
                        hubspot_pipeline
                    )
                    if deal_id:
                        deals_created += 1
                        self._mark_as_synced(lead_id)
                        print(f"  [OK] Created deal {deal_id}")
                    else:
                        errors += 1

            except Exception as e:
                logger.error(f"Error syncing lead {i}: {e}")
                print(f"  [ERROR] {e}")
                errors += 1
                continue

        # Print summary
        print("\n" + "=" * 70)
        print("Sync Summary:")
        print(f"  Deals created: {deals_created}")
        print(f"  Deals updated: {deals_updated}")
        print(f"  Errors: {errors}")
        print("=" * 70)

        return {
            "deals_created": deals_created,
            "deals_updated": deals_updated,
            "errors": errors
        }

    def _find_existing_deal(self, taxpayer_number: str, outlet_number: str) -> Optional[str]:
        """Search for existing deal by taxpayer_number + outlet_number"""
        hubspot_rate_limiter.wait_if_needed(tokens=1)

        search_url = f"{self.base_url}/crm/v3/objects/deals/search"
        search_body = {
            "filterGroups": [{
                "filters": [
                    {
                        "propertyName": "taxpayer_number",
                        "operator": "EQ",
                        "value": taxpayer_number
                    },
                    {
                        "propertyName": "outlet_number",
                        "operator": "EQ",
                        "value": outlet_number
                    }
                ]
            }],
            "properties": ["dealname", "hs_object_id"],
            "limit": 1
        }

        try:
            response = requests.post(search_url, headers=self.headers, json=search_body, timeout=10)

            if response.status_code == 200:
                data = response.json()
                if data.get("total", 0) > 0:
                    return data["results"][0]["id"]
            elif response.status_code == 429:
                # Rate limited - wait and retry
                retry_after = int(response.headers.get('Retry-After', 10))
                logger.warning(f"Rate limited. Waiting {retry_after}s")
                time.sleep(retry_after)
                return self._find_existing_deal(taxpayer_number, outlet_number)

        except Exception as e:
            logger.error(f"Error searching for deal: {e}")

        return None

    def _create_deal(
        self,
        taxpayer_number: str,
        outlet_number: str,
        taxpayer_name: str,
        address: str,
        city: str,
        zipcode: str,
        county: str,
        naics_code: str,
        naics_description: str,
        lead_score: int,
        status: str,
        pipeline: str
    ) -> Optional[str]:
        """Create new deal in HubSpot"""
        hubspot_rate_limiter.wait_if_needed(tokens=1)

        # Determine pipeline ID based on pipeline name
        pipeline_id = "default"  # You'll need to set your actual pipeline IDs
        if pipeline == "Leases":
            pipeline_id = "default"  # Replace with your Leases pipeline ID
        elif pipeline == "Sales & Acquisitions":
            pipeline_id = "default"  # Replace with your Sales pipeline ID

        # Map status to lowercase internal values for HubSpot dropdown
        status_map = {
            "Golden Window": "golden_window",
            "New Entrant": "new_entrant",
            "Expansion": "expansion",
            "Rocket Ship": "rocket_ship",
            "Distressed": "distressed",
            "Owner Occupied": "owner_occupied",
            "Home Based": "home_based",
            "Under Review": "under_review"
        }

        create_url = f"{self.base_url}/crm/v3/objects/deals"
        deal_data = {
            "properties": {
                "dealname": f"{taxpayer_name} - {city}",
                "taxpayer_number": taxpayer_number,
                "outlet_number": outlet_number,
                "business_name": taxpayer_name,
                "address": address,
                "city": city,
                # "zip": zipcode,  # Skipping for now - property doesn't exist in HubSpot
                "county": county,
                "naics_code": naics_code,
                "industry": naics_description,
                "lead_score": int(lead_score),  # Ensure it's an integer, not string
                "lead_status": status_map.get(status, "under_review"),  # Map to lowercase
                "pipeline": pipeline_id,
                "dealstage": "appointmentscheduled"  # Default stage
            }
        }

        try:
            response = requests.post(create_url, headers=self.headers, json=deal_data, timeout=10)

            if response.status_code in [200, 201]:
                data = response.json()
                return data.get("id")
            elif response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 10))
                logger.warning(f"Rate limited. Waiting {retry_after}s")
                time.sleep(retry_after)
                return self._create_deal(
                    taxpayer_number, outlet_number, taxpayer_name, address,
                    city, zipcode, county, naics_code, naics_description,
                    lead_score, status, pipeline
                )
            else:
                logger.error(f"Failed to create deal: {response.status_code} - {response.text}")

        except Exception as e:
            logger.error(f"Error creating deal: {e}")

        return None

    def _update_deal(
        self,
        deal_id: str,
        taxpayer_name: str,
        address: str,
        city: str,
        zipcode: str,
        county: str,
        naics_code: str,
        naics_description: str,
        lead_score: int,
        status: str,
        pipeline: str
    ) -> bool:
        """Update existing deal in HubSpot"""
        hubspot_rate_limiter.wait_if_needed(tokens=1)

        # Map status to lowercase internal values for HubSpot dropdown
        status_map = {
            "Golden Window": "golden_window",
            "New Entrant": "new_entrant",
            "Expansion": "expansion",
            "Rocket Ship": "rocket_ship",
            "Distressed": "distressed",
            "Owner Occupied": "owner_occupied",
            "Home Based": "home_based",
            "Under Review": "under_review"
        }

        update_url = f"{self.base_url}/crm/v3/objects/deals/{deal_id}"
        deal_data = {
            "properties": {
                "dealname": f"{taxpayer_name} - {city}",
                "business_name": taxpayer_name,
                "address": address,
                "city": city,
                # "zip": zipcode,  # Skipping for now - property doesn't exist in HubSpot
                "county": county,
                "naics_code": naics_code,
                "industry": naics_description,
                "lead_score": int(lead_score),  # Ensure it's an integer, not string
                "lead_status": status_map.get(status, "under_review")  # Map to lowercase
            }
        }

        try:
            response = requests.patch(update_url, headers=self.headers, json=deal_data, timeout=10)

            if response.status_code == 200:
                return True
            elif response.status_code == 429:
                retry_after = int(response.headers.get('Retry-After', 10))
                logger.warning(f"Rate limited. Waiting {retry_after}s")
                time.sleep(retry_after)
                return self._update_deal(
                    deal_id, taxpayer_name, address, city, zipcode, county,
                    naics_code, naics_description, lead_score, status, pipeline
                )
            else:
                logger.error(f"Failed to update deal: {response.status_code} - {response.text}")

        except Exception as e:
            logger.error(f"Error updating deal: {e}")

        return False

    def _mark_as_synced(self, lead_id: int):
        """Mark lead as synced in database"""
        update_sql = """
            UPDATE sales_tax_permits
            SET hubspot_synced_at = NOW()
            WHERE id = %s
        """
        try:
            self.db.execute_query(update_sql, params=(lead_id,))
        except Exception as e:
            logger.error(f"Error marking lead as synced: {e}")
