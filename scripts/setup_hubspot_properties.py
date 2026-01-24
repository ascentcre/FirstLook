#!/usr/bin/env python3
"""
Setup HubSpot Custom Properties
Creates all custom properties and property groups required for Phase 3.
This script is idempotent - safe to run multiple times.
"""
import sys
import time
import io
from pathlib import Path
from typing import Dict, List, Optional

# Fix Windows console encoding issues
if sys.platform == 'win32':
    # Try to set UTF-8 encoding for stdout/stderr
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')
    except (AttributeError, LookupError):
        # Fallback if buffer doesn't exist or UTF-8 not available
        pass

# Add parent directory to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Ensure .env is loaded from project root
from dotenv import load_dotenv
load_dotenv(project_root / ".env")

import requests
from config.settings import settings


# Property group configuration
PROPERTY_GROUP = {
    "name": "firstlook_data",
    "label": "FirstLook Data",
    "displayOrder": 1
}

# Contact Properties (11 properties)
CONTACT_PROPERTIES = [
    {
        "name": "firstlook_property_type",
        "label": "FirstLook Property Type",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Retail", "value": "Retail", "displayOrder": 1},
            {"label": "Office", "value": "Office", "displayOrder": 2},
            {"label": "Industrial", "value": "Industrial", "displayOrder": 3},
            {"label": "Medical", "value": "Medical", "displayOrder": 4}
        ]
    },
    {
        "name": "firstlook_naics_code",
        "label": "FirstLook NAICS Code",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "6-digit business classification code"
    },
    {
        "name": "firstlook_naics_description",
        "label": "FirstLook NAICS Description",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Business type description"
    },
    {
        "name": "firstlook_taxpayer_number",
        "label": "FirstLook Taxpayer Number",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Unique 11-digit Texas taxpayer identifier"
    },
    {
        "name": "firstlook_outlet_number",
        "label": "FirstLook Outlet Number",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Outlet location identifier"
    },
    {
        "name": "firstlook_county",
        "label": "FirstLook County",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Texas county name"
    },
    {
        "name": "firstlook_inside_city_limits",
        "label": "FirstLook Inside City Limits",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_occupancy_confidence",
        "label": "FirstLook Occupancy Confidence",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Confidence score 0.00-1.00"
    },
    {
        "name": "firstlook_cad_owner_name",
        "label": "FirstLook CAD Owner Name",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Property owner name from county appraisal district"
    },
    {
        "name": "firstlook_source",
        "label": "FirstLook Source",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Data source (e.g., Texas Open Data Portal)"
    },
    {
        "name": "firstlook_extracted_date",
        "label": "FirstLook Extracted Date",
        "type": "date",
        "fieldType": "date",
        "groupName": "firstlook_data",
        "description": "When lead was extracted from source"
    }
]

# Deal Properties - Leases Pipeline (13 properties)
LEASES_DEAL_PROPERTIES = [
    {
        "name": "firstlook_lead_status_leases",
        "label": "FirstLook Lead Status (Leases)",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Golden Window", "value": "Golden Window", "displayOrder": 1},
            {"label": "New Entrant", "value": "New Entrant", "displayOrder": 2},
            {"label": "Expansion", "value": "Expansion", "displayOrder": 3},
            {"label": "Rocket Ship", "value": "Rocket Ship", "displayOrder": 4}
        ]
    },
    {
        "name": "firstlook_is_tenant",
        "label": "FirstLook Is Tenant",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_is_expansion",
        "label": "FirstLook Is Expansion",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_is_new_entrant",
        "label": "FirstLook Is New Entrant",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_is_golden_window",
        "label": "FirstLook Is Golden Window",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_is_rocket_ship",
        "label": "FirstLook Is Rocket Ship",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_first_sales_date",
        "label": "FirstLook First Sales Date",
        "type": "date",
        "fieldType": "date",
        "groupName": "firstlook_data",
        "description": "Date of first recorded sales"
    },
    {
        "name": "firstlook_permit_issue_date",
        "label": "FirstLook Permit Issue Date",
        "type": "date",
        "fieldType": "date",
        "groupName": "firstlook_data",
        "description": "Date sales tax permit was issued"
    },
    {
        "name": "firstlook_space_urgency",
        "label": "FirstLook Space Urgency",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "High", "value": "High", "displayOrder": 1},
            {"label": "Medium", "value": "Medium", "displayOrder": 2},
            {"label": "Low", "value": "Low", "displayOrder": 3}
        ]
    },
    {
        "name": "firstlook_property_type_needed",
        "label": "FirstLook Property Type Needed",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Retail", "value": "Retail", "displayOrder": 1},
            {"label": "Office", "value": "Office", "displayOrder": 2},
            {"label": "Industrial", "value": "Industrial", "displayOrder": 3},
            {"label": "Medical", "value": "Medical", "displayOrder": 4}
        ]
    },
    {
        "name": "firstlook_estimated_sqft_min",
        "label": "FirstLook Estimated SqFt Min",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Minimum estimated square footage needed"
    },
    {
        "name": "firstlook_estimated_sqft_max",
        "label": "FirstLook Estimated SqFt Max",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Maximum estimated square footage needed"
    },
    {
        "name": "firstlook_location_preference",
        "label": "FirstLook Location Preference",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Preferred location/submarket"
    }
]

# Deal Properties - Sales & Acquisitions Pipeline (12 properties)
SALES_DEAL_PROPERTIES = [
    {
        "name": "firstlook_lead_status_sales",
        "label": "FirstLook Lead Status (Sales)",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Distressed", "value": "Distressed", "displayOrder": 1},
            {"label": "Owner-Occupied", "value": "Owner-Occupied", "displayOrder": 2},
            {"label": "Rocket Ship", "value": "Rocket Ship", "displayOrder": 3}
        ]
    },
    {
        "name": "firstlook_is_owner_occupied",
        "label": "FirstLook Is Owner Occupied",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_is_distressed",
        "label": "FirstLook Is Distressed",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_cad_market_value",
        "label": "FirstLook CAD Market Value",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Property market value from county appraisal district"
    },
    {
        "name": "firstlook_cad_building_sqft",
        "label": "FirstLook CAD Building SqFt",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Building square footage from CAD records"
    },
    {
        "name": "firstlook_cad_year_built",
        "label": "FirstLook CAD Year Built",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Year building was constructed"
    },
    {
        "name": "firstlook_property_owner",
        "label": "FirstLook Property Owner",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Property owner name"
    },
    {
        "name": "firstlook_acquisition_type",
        "label": "FirstLook Acquisition Type",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Distressed Business", "value": "Distressed Business", "displayOrder": 1},
            {"label": "Property Sale", "value": "Property Sale", "displayOrder": 2},
            {"label": "Owner-Occupied Sale", "value": "Owner-Occupied Sale", "displayOrder": 3}
        ]
    },
    {
        "name": "firstlook_revenue_trend",
        "label": "FirstLook Revenue Trend",
        "type": "enumeration",
        "fieldType": "select",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Growing", "value": "Growing", "displayOrder": 1},
            {"label": "Stable", "value": "Stable", "displayOrder": 2},
            {"label": "Declining", "value": "Declining", "displayOrder": 3}
        ]
    },
    {
        "name": "firstlook_mom_growth_rate",
        "label": "FirstLook MoM Growth Rate",
        "type": "number",
        "fieldType": "number",
        "groupName": "firstlook_data",
        "description": "Month-over-month growth rate (can be negative)"
    },
    {
        "name": "firstlook_is_rocket_ship",
        "label": "FirstLook Is Rocket Ship",
        "type": "enumeration",
        "fieldType": "booleancheckbox",
        "groupName": "firstlook_data",
        "options": [
            {"label": "Yes", "value": "true", "displayOrder": 1},
            {"label": "No", "value": "false", "displayOrder": 2}
        ]
    },
    {
        "name": "firstlook_cad_owner_name",
        "label": "FirstLook CAD Owner Name",
        "type": "string",
        "fieldType": "text",
        "groupName": "firstlook_data",
        "description": "Property owner name from county appraisal district"
    }
]


class HubSpotPropertySetup:
    """Setup HubSpot custom properties and property groups"""
    
    def __init__(self):
        self.api_base = settings.HUBSPOT_API_BASE
        self.access_token = settings.HUBSPOT_ACCESS_TOKEN
        
        if not self.access_token:
            raise ValueError("HUBSPOT_ACCESS_TOKEN is required in environment variables")
        
        # Verify token format (should start with 'pat-' or 'na2-' for private apps)
        if not (self.access_token.startswith('pat-') or self.access_token.startswith('na2-')):
            print(f"WARNING: Token format may be incorrect. Expected 'pat-' or 'na2-' prefix.")
        
        self.headers = {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json"
        }
        
        # Statistics tracking
        self.stats = {
            "groups_created": 0,
            "groups_skipped": 0,
            "properties_created": 0,
            "properties_skipped": 0,
            "errors": 0
        }
        
        # Validate token by making a test API call
        self._validate_token()
    
    def _validate_token(self):
        """Validate the HubSpot access token by making a test API call"""
        test_url = f"{self.api_base}/crm/v3/objects/contacts?limit=1"
        try:
            response = requests.get(test_url, headers=self.headers, timeout=10)
            if response.status_code == 401:
                print("ERROR: Invalid HubSpot access token. Please verify:")
                print("  1. The token is correct and not expired")
                print("  2. The token has the required scopes:")
                print("     - crm.objects.contacts.write")
                print("     - crm.objects.deals.write")
                print("     - crm.schemas.contacts.write")
                print("     - crm.schemas.deals.write")
                print(f"  3. Token format: {self.access_token[:10]}...")
                raise ValueError("Invalid HubSpot access token")
            elif response.status_code not in (200, 403):
                # 403 might mean token is valid but lacks permissions, which is OK for validation
                print(f"WARNING: Token validation returned status {response.status_code}")
        except requests.exceptions.RequestException as e:
            print(f"WARNING: Could not validate token: {e}")
            print("Continuing anyway...")
    
    def create_property_group(self, object_type: str, group_name: str, group_label: str) -> bool:
        """
        Create a property group for the specified object type.
        
        Args:
            object_type: 'contacts' or 'deals'
            group_name: Internal name of the group
            group_label: Display label of the group
            
        Returns:
            True if created or already exists, False on error
        """
        url = f"{self.api_base}/crm/v3/properties/{object_type}/groups"
        payload = {
            "name": group_name,
            "label": group_label,
            "displayOrder": 1
        }
        
        try:
            response = requests.post(url, headers=self.headers, json=payload, timeout=30)
            
            if response.status_code == 201:
                print(f"  [OK] Created property group: {group_label} for {object_type}")
                self.stats["groups_created"] += 1
                return True
            elif response.status_code == 409:
                print(f"  [SKIP] Property group {group_label} already exists for {object_type}")
                self.stats["groups_skipped"] += 1
                return True
            else:
                error_msg = response.text
                print(f"  [ERROR] Error creating property group {group_label}: {response.status_code} - {error_msg}")
                self.stats["errors"] += 1
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"  [ERROR] Request error creating property group {group_label}: {str(e)}")
            self.stats["errors"] += 1
            return False
    
    def create_property(self, object_type: str, property_config: Dict) -> bool:
        """
        Create a single property for the specified object type.
        
        Args:
            object_type: 'contacts' or 'deals'
            property_config: Property configuration dictionary
            
        Returns:
            True if created or already exists, False on error
        """
        url = f"{self.api_base}/crm/v3/properties/{object_type}"
        
        try:
            response = requests.post(url, headers=self.headers, json=property_config, timeout=30)
            
            if response.status_code == 201:
                print(f"    [OK] Created: {property_config['label']}")
                self.stats["properties_created"] += 1
                return True
            elif response.status_code == 409:
                print(f"    [SKIP] Already exists: {property_config['label']}")
                self.stats["properties_skipped"] += 1
                return True
            elif response.status_code == 429:
                # Rate limited - wait and retry
                retry_after = int(response.headers.get("Retry-After", 10))
                print(f"    [WAIT] Rate limited. Waiting {retry_after} seconds...")
                time.sleep(retry_after)
                return self.create_property(object_type, property_config)  # Retry
            else:
                error_msg = response.text
                print(f"    [ERROR] Error creating {property_config['label']}: {response.status_code} - {error_msg}")
                self.stats["errors"] += 1
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"    [ERROR] Request error creating {property_config['label']}: {str(e)}")
            self.stats["errors"] += 1
            return False
    
    def create_all_properties(self):
        """Orchestrate creation of all property groups and properties"""
        print("=" * 60)
        print("HubSpot Custom Properties Setup")
        print("=" * 60)
        print()
        
        # Step 1: Create property group for Deals (Contacts group already exists)
        print("Step 1: Creating property groups...")
        self.create_property_group(
            "deals",
            PROPERTY_GROUP["name"],
            PROPERTY_GROUP["label"]
        )
        print()
        
        # Step 2: Create Contact properties
        print("Step 2: Creating Contact properties...")
        for prop in CONTACT_PROPERTIES:
            self.create_property("contacts", prop)
            time.sleep(0.2)  # Rate limiting: 200ms delay
        print()
        
        # Step 3: Create Deal properties for Leases pipeline
        print("Step 3: Creating Deal properties (Leases pipeline)...")
        for prop in LEASES_DEAL_PROPERTIES:
            self.create_property("deals", prop)
            time.sleep(0.2)  # Rate limiting: 200ms delay
        print()
        
        # Step 4: Create Deal properties for Sales & Acquisitions pipeline
        print("Step 4: Creating Deal properties (Sales & Acquisitions pipeline)...")
        for prop in SALES_DEAL_PROPERTIES:
            self.create_property("deals", prop)
            time.sleep(0.2)  # Rate limiting: 200ms delay
        print()
        
        # Summary
        print("=" * 60)
        print("Setup Complete - Summary")
        print("=" * 60)
        print(f"Property Groups:")
        print(f"  Created: {self.stats['groups_created']}")
        print(f"  Skipped (already exists): {self.stats['groups_skipped']}")
        print()
        print(f"Properties:")
        print(f"  Created: {self.stats['properties_created']}")
        print(f"  Skipped (already exists): {self.stats['properties_skipped']}")
        print(f"  Errors: {self.stats['errors']}")
        print("=" * 60)
        
        if self.stats["errors"] > 0:
            print("\n[WARNING] Some errors occurred. Review the output above.")
            return False
        else:
            print("\n[SUCCESS] All properties set up successfully!")
            return True


def main():
    """Main entry point"""
    try:
        # Debug: Check if token is loaded (masked for security)
        token_preview = settings.HUBSPOT_ACCESS_TOKEN[:10] + "..." if settings.HUBSPOT_ACCESS_TOKEN else "NOT SET"
        print(f"Using HubSpot token: {token_preview}")
        print()
        
        setup = HubSpotPropertySetup()
        success = setup.create_all_properties()
        sys.exit(0 if success else 1)
    except ValueError as e:
        print(f"ERROR: {e}")
        print("\nTo fix this:")
        print("1. Create a .env file in the project root, or")
        print("2. Set the environment variable: HUBSPOT_ACCESS_TOKEN")
        print("\nExample .env file content:")
        print("  HUBSPOT_ACCESS_TOKEN=your_hubspot_private_app_token_here")
        sys.exit(1)
    except Exception as e:
        print(f"ERROR: Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
