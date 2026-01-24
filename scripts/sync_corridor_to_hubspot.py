#!/usr/bin/env python3
"""
Sync San Marcos to Waco Corridor Leads to HubSpot
End-to-end pipeline that pushes corridor leads with veteran flags to HubSpot CRM
"""
import sys
from pathlib import Path
from typing import Optional, Dict, List
from datetime import datetime
import time

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import db
from config.settings import settings
import requests


class CorridorHubSpotSync:
    """Sync corridor leads to HubSpot CRM"""

    # HubSpot Pipeline and Stage IDs
    PIPELINE_LEASES = "default"
    STAGE_LEASES_INTAKE = "appointmentscheduled"

    # Rate limiting: 100 requests per 10 seconds (conservative: 90)
    RATE_LIMIT_REQUESTS = 90
    RATE_LIMIT_WINDOW = 10

    def __init__(self):
        self.api_base = settings.HUBSPOT_API_BASE
        self.access_token = settings.HUBSPOT_ACCESS_TOKEN

        if not self.access_token:
            raise ValueError("HUBSPOT_ACCESS_TOKEN is required in .env file")

        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }

        self.request_times = []

    def _wait_for_rate_limit(self):
        """Wait if approaching rate limit"""
        now = time.time()
        self.request_times = [t for t in self.request_times if now - t < self.RATE_LIMIT_WINDOW]

        if len(self.request_times) >= self.RATE_LIMIT_REQUESTS:
            sleep_time = self.RATE_LIMIT_WINDOW - (now - self.request_times[0]) + 0.1
            if sleep_time > 0:
                print(f"  Rate limit: waiting {sleep_time:.1f}s...")
                time.sleep(sleep_time)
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
            if response.status_code == 429:
                retry_after = int(response.headers.get("Retry-After", 10))
                print(f"  Rate limited. Waiting {retry_after}s...")
                time.sleep(retry_after)
                return self._make_request(method, endpoint, data)
            else:
                print(f"  HubSpot API error: {e}")
                print(f"  Response: {response.text}")
                raise
        except Exception as e:
            print(f"  Request error: {e}")
            raise

    @staticmethod
    def _date_to_unix_ms(date_value) -> Optional[int]:
        """Convert date to Unix timestamp in milliseconds"""
        if not date_value:
            return None
        if isinstance(date_value, str):
            try:
                date_value = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            except:
                return None
        if isinstance(date_value, datetime):
            return int(date_value.timestamp() * 1000)
        return None

    def fetch_corridor_leads(self) -> List[Dict]:
        """Fetch leads from corridor materialized view"""
        query = """
            SELECT
                taxpayer_number,
                outlet_number,
                business_name,
                naics_code,
                address,
                city,
                county,
                state,
                zip_code,
                inside_city_limits,
                permit_issued_date,
                planned_opening_date,
                days_until_opening,
                lead_signal,
                monthly_revenue,
                revenue_growth_pct,
                revenue_as_of_date,
                is_veteran,
                lead_score,
                hubspot_pipeline,
                deal_stage,
                is_first_location,
                special_designation
            FROM app.corridor_hubspot_leads
            ORDER BY
                CASE WHEN is_veteran = 'YES' THEN 1 ELSE 2 END,
                lead_score DESC,
                planned_opening_date NULLS LAST
        """

        try:
            results = db.execute_query(query, fetch=True)
            return results or []
        except Exception as e:
            print(f"Error fetching corridor leads: {e}")
            raise

    def _build_contact_properties(self, lead: Dict) -> Dict:
        """Build HubSpot contact properties"""
        properties = {
            "company": lead.get("business_name", ""),
            "address": lead.get("address", ""),
            "city": lead.get("city", ""),
            "state": lead.get("state", "TX"),
            "zip": lead.get("zip_code", ""),
            "firstlook_taxpayer_number": lead.get("taxpayer_number", ""),
            "firstlook_county": lead.get("county", ""),
            "firstlook_source": "San Marcos to Waco Corridor",
        }

        # Veteran flag is added to deals, not contacts

        # Add NAICS code if available
        if lead.get("naics_code"):
            properties["firstlook_naics_code"] = str(lead.get("naics_code"))

        # Add outlet number
        if lead.get("outlet_number"):
            properties["firstlook_outlet_number"] = str(lead.get("outlet_number"))

        # Remove empty values
        return {k: v for k, v in properties.items() if v}

    def _build_deal_properties(self, lead: Dict) -> Dict:
        """Build HubSpot deal properties"""
        business_name = lead.get("business_name", "Unknown Business")
        city = lead.get("city", "")
        county = lead.get("county", "")

        # Build deal name with veteran flag and key info
        is_veteran = lead.get("is_veteran") == "YES"
        lead_signal = lead.get("lead_signal", "")

        if is_veteran:
            deal_name = f"[VETERAN] {business_name} - {city}, {county}"
        else:
            deal_name = f"{business_name} - {city}, {county}"

        # Add lead signal to description
        description = f"Lead Signal: {lead_signal}\n"
        description += f"County: {county}\n"
        description += f"Veteran-Owned: {'YES' if is_veteran else 'NO'}\n"
        description += f"Score: {lead.get('lead_score', 0)}\n"

        if lead.get("days_until_opening"):
            description += f"Days Until Opening: {lead.get('days_until_opening')}\n"

        if lead.get("revenue_growth_pct"):
            description += f"Revenue Growth: {lead.get('revenue_growth_pct')}%\n"

        properties = {
            "dealname": deal_name,
            "pipeline": self.PIPELINE_LEASES,
            "dealstage": self.STAGE_LEASES_INTAKE,
            "description": description.strip(),
        }

        # Add opening date if available (use closedate - standard HubSpot property)
        if lead.get("planned_opening_date"):
            opening_date = self._date_to_unix_ms(lead.get("planned_opening_date"))
            if opening_date:
                properties["closedate"] = str(opening_date)

        # Add amount if revenue available
        if lead.get("monthly_revenue"):
            # Use monthly revenue * 12 as estimated annual value
            annual_value = float(lead.get("monthly_revenue")) * 12
            properties["amount"] = str(int(annual_value))

        # Remove empty values
        return {k: v for k, v in properties.items() if v}

    def _search_contact_by_taxpayer(self, taxpayer_number: str) -> Optional[str]:
        """Search for existing contact by taxpayer number"""
        if not taxpayer_number:
            return None

        try:
            search_payload = {
                "filterGroups": [{
                    "filters": [{
                        "propertyName": "firstlook_taxpayer_number",
                        "operator": "EQ",
                        "value": taxpayer_number
                    }]
                }],
                "limit": 1
            }

            response = self._make_request("POST", "/crm/v3/objects/contacts/search", search_payload)
            results = response.get("results", [])

            if results:
                return results[0].get("id")

            return None
        except:
            return None

    def _create_or_update_contact(self, lead: Dict) -> Optional[str]:
        """Create or update contact, return contact ID"""
        taxpayer_number = lead.get("taxpayer_number")
        if not taxpayer_number:
            return None

        properties = self._build_contact_properties(lead)

        # Search for existing contact
        existing_id = self._search_contact_by_taxpayer(taxpayer_number)

        try:
            if existing_id:
                # Update existing
                response = self._make_request(
                    "PATCH",
                    f"/crm/v3/objects/contacts/{existing_id}",
                    {"properties": properties}
                )
                return response.get("id")
            else:
                # Create new
                response = self._make_request(
                    "POST",
                    "/crm/v3/objects/contacts",
                    {"properties": properties}
                )
                return response.get("id")
        except Exception as e:
            print(f"  Error with contact {lead.get('business_name')}: {e}")
            return None

    def _create_deal(self, lead: Dict) -> Optional[str]:
        """Create deal, return deal ID"""
        properties = self._build_deal_properties(lead)

        try:
            response = self._make_request(
                "POST",
                "/crm/v3/objects/deals",
                {"properties": properties}
            )
            return response.get("id")
        except Exception as e:
            print(f"  Error creating deal for {lead.get('business_name')}: {e}")
            return None

    def _associate_contact_to_deal(self, contact_id: str, deal_id: str):
        """Associate contact to deal using batch associations API"""
        try:
            # Use v4 associations API
            payload = {
                "inputs": [{
                    "from": {"id": deal_id},
                    "to": {"id": contact_id},
                    "type": "deal_to_contact"
                }]
            }
            self._make_request("POST", "/crm/v4/associations/deals/contacts/batch/create", payload)
        except Exception as e:
            # Association errors are non-fatal - deals and contacts still created
            pass

    def sync_leads(self, limit: Optional[int] = None, dry_run: bool = False) -> Dict[str, int]:
        """
        Sync corridor leads to HubSpot

        Args:
            limit: Maximum number of leads to sync (None = all)
            dry_run: If True, print actions without executing

        Returns:
            Stats dictionary
        """
        print("=" * 70)
        print("San Marcos to Waco Corridor -> HubSpot Sync")
        print("=" * 70)

        # Fetch leads
        print("\nFetching corridor leads...")
        leads = self.fetch_corridor_leads()

        if not leads:
            print("No leads found to sync")
            return {"contacts": 0, "deals": 0, "errors": 0}

        print(f"Found {len(leads)} corridor leads")

        # Apply limit
        if limit:
            leads = leads[:limit]
            print(f"Limited to {limit} leads")

        # Show veteran count
        veteran_count = sum(1 for lead in leads if lead.get("is_veteran") == "YES")
        print(f"  • Veterans: {veteran_count}")
        print(f"  • Non-veterans: {len(leads) - veteran_count}")

        if dry_run:
            print("\n[DRY RUN] DRY RUN MODE - No changes will be made")
            for i, lead in enumerate(leads[:10], 1):
                veteran_flag = "[VET] VETERAN" if lead.get("is_veteran") == "YES" else ""
                print(f"  {i}. {lead.get('business_name')} - {lead.get('city')} {veteran_flag}")
                print(f"     Signal: {lead.get('lead_signal')} | Score: {lead.get('lead_score')}")
            if len(leads) > 10:
                print(f"  ... and {len(leads) - 10} more")
            return {"contacts": len(leads), "deals": len(leads), "errors": 0}

        # Sync leads
        print(f"\nSyncing {len(leads)} leads to HubSpot...")
        stats = {"contacts": 0, "deals": 0, "errors": 0}

        for i, lead in enumerate(leads, 1):
            business_name = lead.get("business_name", "Unknown")
            veteran_flag = "[VET]" if lead.get("is_veteran") == "YES" else "  "

            try:
                print(f"{veteran_flag} [{i}/{len(leads)}] {business_name}...", end=" ")

                # Create/update contact
                contact_id = self._create_or_update_contact(lead)
                if contact_id:
                    stats["contacts"] += 1
                else:
                    print("ERROR Contact failed")
                    stats["errors"] += 1
                    continue

                # Create deal
                deal_id = self._create_deal(lead)
                if deal_id:
                    stats["deals"] += 1
                else:
                    print("ERROR Deal failed")
                    stats["errors"] += 1
                    continue

                # Associate
                if contact_id and deal_id:
                    self._associate_contact_to_deal(contact_id, deal_id)

                print("OK")

            except Exception as e:
                print(f"ERROR Error: {e}")
                stats["errors"] += 1

        print("\n" + "=" * 70)
        print("Sync Complete!")
        print(f"  Contacts synced: {stats['contacts']}")
        print(f"  Deals created: {stats['deals']}")
        print(f"  Errors: {stats['errors']}")
        print("=" * 70)

        return stats


def main():
    """Main CLI entry point"""
    import argparse

    parser = argparse.ArgumentParser(
        description="Sync San Marcos to Waco corridor leads to HubSpot"
    )
    parser.add_argument(
        "--limit",
        type=int,
        help="Maximum number of leads to sync"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview leads without syncing"
    )
    parser.add_argument(
        "--refresh-view",
        action="store_true",
        help="Refresh materialized view before syncing"
    )

    args = parser.parse_args()

    try:
        # Validate settings
        settings.validate()

        # Refresh view if requested
        if args.refresh_view:
            print("Refreshing corridor leads view...")
            db.execute_query("REFRESH MATERIALIZED VIEW app.corridor_hubspot_leads")
            print("OK View refreshed\n")

        # Run sync
        syncer = CorridorHubSpotSync()
        stats = syncer.sync_leads(limit=args.limit, dry_run=args.dry_run)

        # Exit with error code if there were errors
        if stats["errors"] > 0:
            sys.exit(1)

    except Exception as e:
        print(f"\nERROR Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
