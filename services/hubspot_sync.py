"""
HubSpot CRM Sync Service
Syncs leads to HubSpot using batch endpoints with proper rate limiting and duplicate handling.
"""
import time
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timezone
import json

import requests
from config.database import db
from config.settings import settings
from services.pipeline_router import Pipeline


class HubSpotSync:
    """Sync leads to HubSpot CRM using batch API endpoints"""
    
    # HubSpot Pipeline IDs (from HubSpot feedback)
    PIPELINE_LEASES = "default"  # Leases pipeline
    PIPELINE_SALES_ACQUISITIONS = "t_66819de5733b41551222486d3bdb743b"  # Sales & Acquisitions pipeline
    
    # Deal Stage IDs
    # Leases pipeline (default) - using first valid stage from default pipeline
    STAGE_LEASES_INTAKE = "appointmentscheduled"
    # Sales & Acquisitions pipeline - using first stage ID from pipeline t_66819de5733b41551222486d3bdb743b
    STAGE_SALES_PROSPECTING = "2863830724"
    
    # Rate limiting: 100 requests per 10 seconds (conservative: 90 to be safe)
    RATE_LIMIT_REQUESTS = 90
    RATE_LIMIT_WINDOW = 10  # seconds
    BATCH_SIZE = 100  # HubSpot batch limit
    
    def __init__(self):
        self.api_base = settings.HUBSPOT_API_BASE
        self.access_token = settings.HUBSPOT_ACCESS_TOKEN
        
        if not self.access_token:
            raise ValueError("HUBSPOT_ACCESS_TOKEN is required in environment variables")
        
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        # Rate limiting tracking
        self.request_times = []
    
    def _wait_for_rate_limit(self):
        """Wait if we're approaching rate limit"""
        now = time.time()
        # Remove requests older than the rate limit window
        self.request_times = [t for t in self.request_times if now - t < self.RATE_LIMIT_WINDOW]
        
        if len(self.request_times) >= self.RATE_LIMIT_REQUESTS:
            # Wait until the oldest request is outside the window
            sleep_time = self.RATE_LIMIT_WINDOW - (now - self.request_times[0]) + 0.1
            if sleep_time > 0:
                print(f"Rate limit: waiting {sleep_time:.1f} seconds...")
                time.sleep(sleep_time)
                # Clean up again after sleep
                now = time.time()
                self.request_times = [t for t in self.request_times if now - t < self.RATE_LIMIT_WINDOW]
        
        self.request_times.append(time.time())
    
    def _make_request(self, method: str, endpoint: str, data: Optional[Dict] = None) -> Dict:
        """Make API request with rate limiting"""
        self._wait_for_rate_limit()
        
        url = f"{self.api_base}{endpoint}"
        
        try:
            if method == "POST":
                response = requests.post(url, headers=self.headers, json=data, timeout=30)
            elif method == "PATCH":
                response = requests.patch(url, headers=self.headers, json=data, timeout=30)
            else:
                response = requests.get(url, headers=self.headers, params=data, timeout=30)
            
            response.raise_for_status()
            return response.json()
        except requests.exceptions.HTTPError as e:
            if response.status_code == 429:  # Rate limited
                retry_after = int(response.headers.get("Retry-After", 10))
                print(f"Rate limited. Waiting {retry_after} seconds...")
                time.sleep(retry_after)
                return self._make_request(method, endpoint, data)  # Retry
            else:
                print(f"HubSpot API error: {e}")
                print(f"Response: {response.text}")
                raise
        except Exception as e:
            print(f"Request error: {e}")
            raise
    
    @staticmethod
    def _date_to_unix_ms(date_value) -> Optional[int]:
        """Convert datetime to Unix timestamp in milliseconds (normalized to midnight UTC)"""
        if not date_value:
            return None
        if isinstance(date_value, str):
            try:
                date_value = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            except:
                return None
        if isinstance(date_value, datetime):
            # Normalize to midnight UTC (HubSpot requires dates at midnight)
            if date_value.tzinfo is None:
                # Assume local timezone if naive, convert to UTC
                date_value = date_value.replace(tzinfo=timezone.utc)
            # Convert to UTC and set to midnight
            date_utc = date_value.astimezone(timezone.utc)
            date_midnight = date_utc.replace(hour=0, minute=0, second=0, microsecond=0)
            return int(date_midnight.timestamp() * 1000)
        return None
    
    @staticmethod
    def _extract_name_from_company(company_name: str) -> Tuple[Optional[str], Optional[str]]:
        """Extract first/last name from company name (best effort)"""
        if not company_name:
            return None, None
        
        # Remove common business suffixes
        suffixes = ["LLC", "INC", "CORP", "CORPORATION", "COMPANY", "CO", "LTD", "LP", "LLP"]
        words = company_name.upper().split()
        filtered_words = [w for w in words if w not in suffixes and not w.isdigit()]
        
        # If 2-3 words and no digits, treat as name
        if 2 <= len(filtered_words) <= 3:
            first = filtered_words[0].title()
            last = " ".join(filtered_words[1:]).title() if len(filtered_words) > 1 else None
            return first, last
        
        return None, None
    
    def _build_contact_properties(self, lead: Dict) -> Dict:
        """Build contact properties from lead data"""
        first_name, last_name = self._extract_name_from_company(lead.get("taxpayer_name", ""))
        
        properties = {
            "company": lead.get("taxpayer_name", ""),
            "address": lead.get("outlet_address", ""),
            "city": lead.get("outlet_city", ""),
            "state": "TX",
            "zip": lead.get("outlet_zip", ""),
            "firstlook_taxpayer_number": lead.get("taxpayer_number", ""),
            "firstlook_property_type": lead.get("property_type", ""),
            "firstlook_naics_code": lead.get("naics_code", ""),
            "firstlook_county": lead.get("outlet_county", ""),
            "firstlook_source": "Texas Open Data Portal",
        }
        
        if first_name:
            properties["firstname"] = first_name
        if last_name:
            properties["lastname"] = last_name
        
        if lead.get("outlet_number"):
            properties["firstlook_outlet_number"] = lead.get("outlet_number")
        
        if lead.get("naics_description"):
            properties["firstlook_naics_description"] = lead.get("naics_description")
        
        if lead.get("inside_city_limits") is not None:
            properties["firstlook_inside_city_limits"] = "true" if lead.get("inside_city_limits") else "false"
        
        if lead.get("occupancy_confidence") is not None:
            properties["firstlook_occupancy_confidence"] = str(lead.get("occupancy_confidence"))
        
        if lead.get("cad_owner_name"):
            properties["firstlook_cad_owner_name"] = lead.get("cad_owner_name")
        
        extracted_date = self._date_to_unix_ms(lead.get("extracted_at"))
        if extracted_date:
            properties["firstlook_extracted_date"] = str(extracted_date)
        
        return properties
    
    def _build_deal_properties(self, lead: Dict, pipeline: Pipeline) -> Dict:
        """Build deal properties from lead data"""
        business_name = lead.get("taxpayer_name", "Unknown Business")
        city = lead.get("outlet_city", "")
        
        if pipeline == Pipeline.LEASES:
            deal_name = f"Lease Opportunity: {business_name} - {city}"
            pipeline_id = self.PIPELINE_LEASES
            deal_stage = self.STAGE_LEASES_INTAKE
        elif pipeline == Pipeline.SALES_ACQUISITIONS:
            deal_name = f"Acquisition Opportunity: {business_name} - {city}"
            pipeline_id = self.PIPELINE_SALES_ACQUISITIONS
            deal_stage = self.STAGE_SALES_PROSPECTING
        else:
            raise ValueError(f"Cannot create deal for pipeline: {pipeline.value}")
        
        properties = {
            "dealname": deal_name,
            "pipeline": pipeline_id,
            "dealstage": deal_stage,
        }
        
        # Add pipeline-specific properties
        if pipeline == Pipeline.LEASES:
            # Use correct property name: firstlook_lead_status_leases
            # Filter invalid statuses - only allow valid enum values
            status = lead.get("status", "")
            valid_statuses = ["Golden Window", "New Entrant", "Expansion", "Rocket Ship"]
            if status in valid_statuses:
                properties["firstlook_lead_status_leases"] = status
            # Skip "Under Review" status as it's not valid for Leases pipeline
            
            properties.update({
                "firstlook_is_tenant": "true" if lead.get("is_tenant") is True else "false",
                "firstlook_is_expansion": "true" if lead.get("is_expansion") else "false",
                "firstlook_is_new_entrant": "true" if lead.get("is_new_entrant") else "false",
                "firstlook_is_golden_window": "true" if lead.get("is_golden_window") else "false",
                "firstlook_is_rocket_ship": "true" if lead.get("status") == "Rocket Ship" else "false",
                "firstlook_space_urgency": self._determine_urgency(lead),
                "firstlook_property_type_needed": lead.get("property_type", ""),
                "firstlook_location_preference": f"{lead.get('outlet_county', '')} County, TX",
            })
            
            # Add sqft estimates if available
            if lead.get("typical_sqft_min") is not None:
                properties["firstlook_estimated_sqft_min"] = str(int(lead.get("typical_sqft_min")))
            if lead.get("typical_sqft_max") is not None:
                properties["firstlook_estimated_sqft_max"] = str(int(lead.get("typical_sqft_max")))
            
            first_sales_date = self._date_to_unix_ms(lead.get("outlet_first_sales_date"))
            if first_sales_date:
                properties["firstlook_first_sales_date"] = str(first_sales_date)
                properties["closedate"] = str(first_sales_date)  # Use as close date
            
            permit_date = self._date_to_unix_ms(lead.get("permit_issue_date"))
            if permit_date:
                properties["firstlook_permit_issue_date"] = str(permit_date)
        
        elif pipeline == Pipeline.SALES_ACQUISITIONS:
            # Use correct property name: firstlook_lead_status_sales
            # Filter invalid statuses - only allow valid enum values
            status = lead.get("status", "")
            valid_statuses = ["Distressed", "Owner-Occupied", "Rocket Ship"]
            if status in valid_statuses:
                properties["firstlook_lead_status_sales"] = status
            # Skip "Under Review" status as it's not valid for Sales pipeline
            
            properties.update({
                "firstlook_is_owner_occupied": "true" if lead.get("is_tenant") is False else "false",
                "firstlook_is_distressed": "true" if lead.get("status") == "Distressed" else "false",
                "firstlook_is_rocket_ship": "true" if lead.get("status") == "Rocket Ship" else "false",
                "firstlook_acquisition_type": self._determine_acquisition_type(lead),
            })
            
            # Add CAD data if available
            if lead.get("cad_market_value") is not None:
                properties["firstlook_cad_market_value"] = str(int(lead.get("cad_market_value")))
            if lead.get("cad_building_sqft") is not None:
                properties["firstlook_cad_building_sqft"] = str(int(lead.get("cad_building_sqft")))
            if lead.get("cad_year_built") is not None:
                properties["firstlook_cad_year_built"] = str(int(lead.get("cad_year_built")))
            
            # Add revenue data if available
            if lead.get("mom_growth_rate") is not None:
                try:
                    mom_rate = float(lead.get("mom_growth_rate"))
                    properties["firstlook_mom_growth_rate"] = str(round(mom_rate, 2))
                except (ValueError, TypeError):
                    pass  # Skip if can't convert to number
            
            # Calculate revenue trend
            revenue_trend = self._determine_revenue_trend(lead)
            if revenue_trend:
                properties["firstlook_revenue_trend"] = revenue_trend
            
            # Add property owner
            if lead.get("cad_owner_name"):
                properties["firstlook_property_owner"] = lead.get("cad_owner_name")
                properties["firstlook_cad_owner_name"] = lead.get("cad_owner_name")
        
        # Remove None values (HubSpot doesn't like nulls in property updates)
        return {k: v for k, v in properties.items() if v is not None and v != ""}
    
    @staticmethod
    def _determine_urgency(lead: Dict) -> str:
        """Determine space urgency for lease leads"""
        if lead.get("is_golden_window"):
            return "High"
        elif lead.get("is_new_entrant"):
            return "Medium"
        elif lead.get("is_expansion"):
            return "Low"
        return "Medium"
    
    @staticmethod
    def _determine_acquisition_type(lead: Dict) -> str:
        """Determine acquisition type for sales leads"""
        if lead.get("status") == "Distressed":
            return "Distressed Business"
        elif lead.get("is_tenant") is False:
            return "Owner-Occupied Sale"
        else:
            return "Property Sale"
    
    @staticmethod
    def _determine_revenue_trend(lead: Dict) -> Optional[str]:
        """Determine revenue trend for sales leads"""
        mom_growth = lead.get("mom_growth_rate")
        is_rocket_ship = lead.get("status") == "Rocket Ship"
        is_distressed = lead.get("status") == "Distressed"
        
        # Convert to float if it's a Decimal or string
        if mom_growth is not None:
            try:
                mom_growth = float(mom_growth)
            except (ValueError, TypeError):
                mom_growth = None
        
        if is_rocket_ship or (mom_growth is not None and mom_growth > 5):
            return "Growing"
        elif is_distressed or (mom_growth is not None and mom_growth < -5):
            return "Declining"
        elif mom_growth is not None:
            return "Stable"
        return None
    
    def _search_contact_by_taxpayer_number(self, taxpayer_number: str) -> Optional[str]:
        """Search for existing contact by firstlook_taxpayer_number. Returns contact_id or None"""
        if not taxpayer_number:
            return None
        
        try:
            # Search for contacts with matching taxpayer_number
            search_url = f"/crm/v3/objects/contacts/search"
            search_payload = {
                "filterGroups": [{
                    "filters": [{
                        "propertyName": "firstlook_taxpayer_number",
                        "operator": "EQ",
                        "value": taxpayer_number
                    }]
                }],
                "limit": 1,
                "properties": ["firstlook_taxpayer_number"]
            }
            
            response = self._make_request("POST", search_url, search_payload)
            results = response.get("results", [])
            
            if results and len(results) > 0:
                return results[0].get("id")
            
            return None
        except Exception as e:
            # If search fails, return None (will create new contact)
            return None
    
    def _upsert_contacts_batch(self, contacts: List[Dict]) -> Dict[str, str]:
        """
        Upsert contacts in batch (creates or updates by searching first).
        Returns mapping of taxpayer_number to contact_id
        """
        if not contacts:
            return {}
        
        contact_map = {}  # taxpayer_number -> contact_id
        
        # Step 1: Search for existing contacts
        existing_contacts = {}  # taxpayer_number -> contact_id
        contacts_to_create = []
        contacts_to_update = []  # contact_id -> properties
        
        for contact in contacts:
            taxpayer_number = contact.get("properties", {}).get("firstlook_taxpayer_number")
            if not taxpayer_number:
                continue
            
            # Search for existing contact
            existing_id = self._search_contact_by_taxpayer_number(taxpayer_number)
            
            if existing_id:
                # Contact exists - will update
                existing_contacts[taxpayer_number] = existing_id
                contacts_to_update.append({
                    "id": existing_id,
                    "properties": contact["properties"]
                })
            else:
                # Contact doesn't exist - will create
                contacts_to_create.append(contact)
        
        # Step 2: Update existing contacts in batch
        if contacts_to_update:
            update_payload = {
                "inputs": contacts_to_update
            }
            try:
                response = self._make_request("POST", "/crm/v3/objects/contacts/batch/update", update_payload)
                for result in response.get("results", []):
                    contact_id = result.get("id")
                    # Find taxpayer_number for this contact_id
                    for tn, cid in existing_contacts.items():
                        if cid == contact_id:
                            contact_map[tn] = contact_id
                            break
            except Exception as e:
                print(f"Error updating contacts: {e}")
                # Still add existing contacts to map
                contact_map.update(existing_contacts)
        
        # Step 3: Create new contacts in batch
        if contacts_to_create:
            create_payload = {
                "inputs": contacts_to_create
            }
            try:
                response = self._make_request("POST", "/crm/v3/objects/contacts/batch/create", create_payload)
                for result in response.get("results", []):
                    taxpayer_number = result.get("properties", {}).get("firstlook_taxpayer_number")
                    contact_id = result.get("id")
                    if taxpayer_number and contact_id:
                        contact_map[taxpayer_number] = contact_id
            except Exception as e:
                print(f"Error creating contacts: {e}")
        
        return contact_map
    
    def _create_deals_batch(self, deals: List[Dict]) -> List[str]:
        """Create deals in batch. Returns list of deal IDs"""
        if not deals:
            return []
        
        payload = {"inputs": deals}
        
        try:
            response = self._make_request("POST", "/crm/v3/objects/deals/batch/create", payload)
            return [result.get("id") for result in response.get("results", []) if result.get("id")]
        except Exception as e:
            print(f"Error creating deals: {e}")
            return []
    
    def _associate_contacts_to_deals(self, associations: List[Dict]):
        """Associate contacts to deals in batch"""
        if not associations:
            return
        
        payload = {"inputs": associations}
        
        try:
            self._make_request("POST", "/crm/v3/associations/batch/create", payload)
        except Exception as e:
            print(f"Error creating associations: {e}")
    
    def sync_leads_to_hubspot(
        self,
        pipeline: Optional[Pipeline] = None,
        min_score: int = 60,
        limit: Optional[int] = None,
        counties: Optional[List[str]] = None
    ) -> Dict[str, int]:
        """
        Sync leads to HubSpot CRM.
        
        Args:
            pipeline: Specific pipeline to sync (None = all assigned pipelines)
            min_score: Minimum lead score to sync
            limit: Maximum number of leads to sync (None = all)
            counties: List of counties to filter (None = use settings)
            
        Returns:
            Dictionary with sync statistics
        """
        print("=" * 60)
        print("HubSpot Sync: Starting")
        print("=" * 60)
        
        # Build query
        where_parts = [
            f"lead_score >= {min_score}",
            "hubspot_pipeline IS NOT NULL",
            "hubspot_pipeline != 'Skip'",
            "hubspot_pipeline != 'Needs Review'"
        ]
        
        if pipeline:
            where_parts.append(f"hubspot_pipeline = '{pipeline.value}'")
        
        if counties:
            county_list = "', '".join(counties)
            where_parts.append(f"outlet_county IN ('{county_list}')")
        else:
            county_list = "', '".join(settings.TARGET_COUNTIES)
            where_parts.append(f"outlet_county IN ('{county_list}')")
        
        where_clause = " AND ".join(where_parts)
        
        # Build query - check if hubspot_synced_at column exists
        # If column doesn't exist yet, just check for NULL
        # Join with secondary data sources for enhanced properties
        query = f"""
            SELECT 
                stp.id, stp.taxpayer_number, stp.outlet_number, stp.taxpayer_name,
                stp.outlet_address, stp.outlet_city, stp.outlet_zip, stp.outlet_county,
                stp.inside_city_limits, stp.outlet_first_sales_date, stp.permit_issue_date,
                stp.naics_code, stp.naics_description, stp.property_type, stp.status,
                stp.is_tenant, stp.is_expansion, stp.is_new_entrant, stp.is_golden_window,
                stp.lead_score, stp.cad_owner_name, stp.occupancy_confidence, stp.extracted_at,
                stp.hubspot_pipeline,
                -- Secondary data for Leases pipeline (sqft estimates)
                naics.typical_sqft_min,
                naics.typical_sqft_max,
                -- Secondary data for Sales pipeline (CAD data)
                cad.market_value as cad_market_value,
                cad.building_sqft as cad_building_sqft,
                cad.year_built as cad_year_built,
                -- Secondary data for Sales pipeline (revenue data)
                latest_receipts.mom_growth_rate
            FROM sales_tax_permits stp
            -- Join NAICS taxonomy for sqft estimates (Leases pipeline)
            LEFT JOIN naics_taxonomy naics ON stp.naics_code = naics.naics_code
            -- Join CAD property records (Sales pipeline)
            LEFT JOIN cad_property_records cad 
                ON LOWER(TRIM(stp.outlet_address)) = LOWER(TRIM(cad.property_address))
                AND UPPER(stp.outlet_county) = UPPER(cad.cad_district)
            -- Join latest revenue data (Sales pipeline)
            LEFT JOIN LATERAL (
                SELECT mom_growth_rate
                FROM mixed_beverage_receipts mbr
                WHERE mbr.taxpayer_number = stp.taxpayer_number
                AND mbr.obligation_end_date >= CURRENT_DATE - INTERVAL '90 days'
                ORDER BY mbr.obligation_end_date DESC
                LIMIT 1
            ) latest_receipts ON TRUE
            WHERE {where_clause}
            AND (
                stp.hubspot_synced_at IS NULL 
                OR stp.hubspot_synced_at < stp.updated_at
            )
            ORDER BY stp.lead_score DESC, stp.extracted_at DESC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        try:
            leads = db.execute_query(query, fetch=True)
        except Exception as e:
            error_msg = str(e)
            if "connection timeout" in error_msg.lower() or "connection" in error_msg.lower():
                print(f"\n❌ Database connection error: {error_msg}")
                print("\nTroubleshooting:")
                print("1. Check that PostgreSQL database is running")
                print("2. Verify DATABASE_URL in .env file is correct")
                print("3. Check network/firewall settings")
                print("4. Ensure database server is accessible")
                raise
            else:
                print(f"\n❌ Database query error: {error_msg}")
                print(f"Query: {query[:200]}...")
                raise
        
        if not leads:
            print("No leads to sync")
            return {"contacts": 0, "deals": 0, "associations": 0, "errors": 0}
        
        print(f"Found {len(leads)} leads to sync")
        
        # Group leads by pipeline
        leads_by_pipeline = {}
        for lead in leads:
            pipeline_name = lead.get("hubspot_pipeline")
            if pipeline_name not in leads_by_pipeline:
                leads_by_pipeline[pipeline_name] = []
            leads_by_pipeline[pipeline_name].append(lead)
        
        stats = {"contacts": 0, "deals": 0, "associations": 0, "errors": 0}
        
        # Process in batches
        for pipeline_name, pipeline_leads in leads_by_pipeline.items():
            try:
                pipeline_enum = Pipeline(pipeline_name)
            except ValueError:
                print(f"Skipping unknown pipeline: {pipeline_name}")
                continue
            
            print(f"\nProcessing {len(pipeline_leads)} leads for {pipeline_name} pipeline...")
            
            # Process contacts in batches
            contact_batches = [
                pipeline_leads[i:i + self.BATCH_SIZE]
                for i in range(0, len(pipeline_leads), self.BATCH_SIZE)
            ]
            
            contact_map = {}  # taxpayer_number -> contact_id
            
            for batch in contact_batches:
                contact_properties = [{"properties": self._build_contact_properties(lead)} for lead in batch]
                batch_map = self._upsert_contacts_batch(contact_properties)
                contact_map.update(batch_map)
                stats["contacts"] += len(batch_map)
                print(f"  Synced {len(batch_map)} contacts")
            
            # Process deals in batches
            deal_batches = [
                pipeline_leads[i:i + self.BATCH_SIZE]
                for i in range(0, len(pipeline_leads), self.BATCH_SIZE)
            ]
            
            deal_ids = []
            for batch in deal_batches:
                deals = []
                for lead in batch:
                    deal_props = self._build_deal_properties(lead, pipeline_enum)
                    deals.append({"properties": deal_props})
                
                batch_deal_ids = self._create_deals_batch(deals)
                deal_ids.extend(batch_deal_ids)
                stats["deals"] += len(batch_deal_ids)
                print(f"  Created {len(batch_deal_ids)} deals")
            
            # Create associations
            associations = []
            for lead in pipeline_leads:
                taxpayer_number = lead.get("taxpayer_number")
                contact_id = contact_map.get(taxpayer_number)
                
                # Find corresponding deal (by index)
                lead_index = pipeline_leads.index(lead)
                if lead_index < len(deal_ids):
                    deal_id = deal_ids[lead_index]
                    
                    if contact_id and deal_id:
                        associations.append({
                            "from": {"id": contact_id},
                            "to": {"id": deal_id},
                            "type": "contact_to_deal"
                        })
            
            # Batch create associations
            association_batches = [
                associations[i:i + self.BATCH_SIZE]
                for i in range(0, len(associations), self.BATCH_SIZE)
            ]
            
            for batch in association_batches:
                self._associate_contacts_to_deals(batch)
                stats["associations"] += len(batch)
            
            print(f"  Created {len(associations)} associations")
            
            # Update sync timestamp (only if column exists)
            lead_ids = [lead["id"] for lead in pipeline_leads]
            if lead_ids:
                try:
                    update_query = """
                        UPDATE sales_tax_permits
                        SET hubspot_synced_at = NOW()
                        WHERE id = ANY(%s)
                    """
                    db.execute_query(update_query, (lead_ids,))
                except Exception as e:
                    # Column might not exist yet - that's OK
                    print(f"  Note: Could not update sync timestamp (column may not exist): {e}")
        
        print("\n" + "=" * 60)
        print("HubSpot Sync: Complete")
        print(f"  Contacts: {stats['contacts']}")
        print(f"  Deals: {stats['deals']}")
        print(f"  Associations: {stats['associations']}")
        print("=" * 60)
        
        return stats
