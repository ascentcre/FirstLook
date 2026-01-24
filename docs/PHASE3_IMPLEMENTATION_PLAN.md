# Phase 3: HubSpot Integration - Implementation Plan

## Overview

Phase 3 focuses on syncing leads from FirstLook to HubSpot CRM using the custom properties that have been created. This plan ensures all data is properly mapped and synced based on the HubSpot property setup.

## HubSpot Properties Created

### Contact Properties (11 properties)
All contacts use these properties regardless of pipeline:

1. **firstlook_property_type** (enumeration) - Retail, Office, Industrial, Medical
2. **firstlook_naics_code** (string) - 6-digit business classification code
3. **firstlook_naics_description** (string) - Business type description
4. **firstlook_taxpayer_number** (string) - Unique 11-digit Texas taxpayer identifier (used for deduplication)
5. **firstlook_outlet_number** (string) - Outlet location identifier
6. **firstlook_county** (string) - Texas county name
7. **firstlook_inside_city_limits** (booleancheckbox) - Yes/No
8. **firstlook_occupancy_confidence** (number) - Confidence score 0.00-1.00
9. **firstlook_cad_owner_name** (string) - Property owner name from CAD
10. **firstlook_source** (string) - Data source (e.g., "Texas Open Data Portal")
11. **firstlook_extracted_date** (date) - When lead was extracted from source

**Plus standard HubSpot contact properties:**
- `company` - Business name
- `firstname` / `lastname` - Extracted from business name when possible
- `address`, `city`, `state`, `zip` - Location data

### Deal Properties - Leases Pipeline (13 properties)

1. **firstlook_lead_status_leases** (enumeration) - Golden Window, New Entrant, Expansion, Rocket Ship
2. **firstlook_is_tenant** (booleancheckbox) - Yes/No
3. **firstlook_is_expansion** (booleancheckbox) - Yes/No
4. **firstlook_is_new_entrant** (booleancheckbox) - Yes/No
5. **firstlook_is_golden_window** (booleancheckbox) - Yes/No
6. **firstlook_is_rocket_ship** (booleancheckbox) - Yes/No
7. **firstlook_first_sales_date** (date) - Date of first recorded sales
8. **firstlook_permit_issue_date** (date) - Date sales tax permit was issued
9. **firstlook_space_urgency** (enumeration) - High, Medium, Low
10. **firstlook_property_type_needed** (enumeration) - Retail, Office, Industrial, Medical
11. **firstlook_estimated_sqft_min** (number) - Minimum estimated square footage needed
12. **firstlook_estimated_sqft_max** (number) - Maximum estimated square footage needed
13. **firstlook_location_preference** (string) - Preferred location/submarket

**Plus standard deal properties:**
- `dealname` - "Lease Opportunity: [Business] - [City]"
- `pipeline` - Leases pipeline ID
- `dealstage` - Intake / Needs Analysis
- `closedate` - Set to first_sales_date

### Deal Properties - Sales & Acquisitions Pipeline (12 properties)

1. **firstlook_lead_status_sales** (enumeration) - Distressed, Owner-Occupied, Rocket Ship
2. **firstlook_is_owner_occupied** (booleancheckbox) - Yes/No
3. **firstlook_is_distressed** (booleancheckbox) - Yes/No
4. **firstlook_cad_market_value** (number) - Property market value from CAD
5. **firstlook_cad_building_sqft** (number) - Building square footage from CAD
6. **firstlook_cad_year_built** (number) - Year building was constructed
7. **firstlook_property_owner** (string) - Property owner name
8. **firstlook_acquisition_type** (enumeration) - Distressed Business, Property Sale, Owner-Occupied Sale
9. **firstlook_revenue_trend** (enumeration) - Growing, Stable, Declining
10. **firstlook_mom_growth_rate** (number) - Month-over-month growth rate (can be negative)
11. **firstlook_is_rocket_ship** (booleancheckbox) - Yes/No
12. **firstlook_cad_owner_name** (string) - Property owner name from CAD

**Plus standard deal properties:**
- `dealname` - "Acquisition Opportunity: [Business] - [City]"
- `pipeline` - Sales & Acquisitions pipeline ID
- `dealstage` - Lead / Prospecting

**Plus shared deal property:**
- `firstlook_lead_score` (number) - Lead score 0-100 (added to both pipelines)

## Data Mapping

### Contact Data Source
All contact data comes from `sales_tax_permits` table.

### Deal Data Sources

#### Leases Pipeline
- Primary: `sales_tax_permits` table
- Secondary: `naics_taxonomy` table (for sqft estimates)
  - `typical_sqft_min` → `firstlook_estimated_sqft_min`
  - `typical_sqft_max` → `firstlook_estimated_sqft_max`

#### Sales & Acquisitions Pipeline
- Primary: `sales_tax_permits` table
- Secondary: `cad_property_records` table (for CAD data)
  - `market_value` → `firstlook_cad_market_value`
  - `building_sqft` → `firstlook_cad_building_sqft`
  - `year_built` → `firstlook_cad_year_built`
- Secondary: `mixed_beverage_receipts` table (for revenue data)
  - `mom_growth_rate` → `firstlook_mom_growth_rate`
  - Revenue trend calculation → `firstlook_revenue_trend`

### Revenue Trend Calculation
For Sales pipeline, determine `firstlook_revenue_trend`:
- **Growing**: If recent MoM growth rate > 5% OR is_rocket_ship = TRUE
- **Declining**: If recent MoM growth rate < -5% OR is_distressed = TRUE
- **Stable**: Otherwise

## Implementation Tasks

### 1. Update Property Names
- [x] HubSpot properties created (via `setup_hubspot_properties.py`)
- [x] Update `hubspot_sync.py` to use correct property names:
  - [x] Use `firstlook_lead_status_leases` for Leases pipeline
  - [x] Use `firstlook_lead_status_sales` for Sales pipeline

### 2. Add Missing Leases Properties
- [x] Add `firstlook_estimated_sqft_min` from `naics_taxonomy.typical_sqft_min`
- [x] Add `firstlook_estimated_sqft_max` from `naics_taxonomy.typical_sqft_max`
- [x] Add `firstlook_lead_score` to deals (now included in both pipelines)

### 3. Add Missing Sales Properties
- [x] Add `firstlook_cad_market_value` from `cad_property_records.market_value`
- [x] Add `firstlook_cad_building_sqft` from `cad_property_records.building_sqft`
- [x] Add `firstlook_cad_year_built` from `cad_property_records.year_built`
- [x] Add `firstlook_mom_growth_rate` from latest `mixed_beverage_receipts.mom_growth_rate`
- [x] Add `firstlook_revenue_trend` (calculated from revenue data)

### 4. Enhance Database Queries
- [x] Update `sync_leads_to_hubspot()` to join `naics_taxonomy` for Leases
- [x] Update `sync_leads_to_hubspot()` to join `cad_property_records` for Sales
- [x] Update `sync_leads_to_hubspot()` to join latest `mixed_beverage_receipts` for Sales

### 5. Add Contact Property
- [x] Add `firstlook_outlet_number` to contact properties

### 6. Testing
- [ ] Test sync with Leases pipeline (verify all properties populated)
- [ ] Test sync with Sales pipeline (verify all properties populated)
- [ ] Verify CAD data is linked correctly
- [ ] Verify revenue data is linked correctly
- [ ] Test with leads that have missing secondary data (sqft, CAD, revenue)

## Data Joining Strategy

### For Leases Pipeline:
```sql
SELECT 
    stp.*,
    naics.typical_sqft_min,
    naics.typical_sqft_max
FROM sales_tax_permits stp
LEFT JOIN naics_taxonomy naics ON stp.naics_code = naics.naics_code
```

### For Sales & Acquisitions Pipeline:
```sql
SELECT 
    stp.*,
    cad.market_value as cad_market_value,
    cad.building_sqft as cad_building_sqft,
    cad.year_built as cad_year_built,
    latest_receipts.mom_growth_rate
FROM sales_tax_permits stp
LEFT JOIN cad_property_records cad 
    ON LOWER(TRIM(stp.outlet_address)) = LOWER(TRIM(cad.property_address))
    AND stp.outlet_county = cad.cad_district
LEFT JOIN LATERAL (
    SELECT mom_growth_rate
    FROM mixed_beverage_receipts mbr
    WHERE mbr.taxpayer_number = stp.taxpayer_number
    AND mbr.obligation_end_date >= CURRENT_DATE - INTERVAL '90 days'
    ORDER BY mbr.obligation_end_date DESC
    LIMIT 1
) latest_receipts ON TRUE
```

## Property Value Formatting

### Enumerations
- Use exact value match: "Golden Window", "Retail", "High", etc.
- Values are case-sensitive

### Boolean Checkboxes
- HubSpot expects: "true" or "false" (lowercase strings)
- Convert Python booleans: `"true" if value else "false"`

### Numbers
- Convert to strings: `str(value)`
- Handle None/null: Don't include in properties dict if None

### Dates
- Convert to Unix timestamp in milliseconds
- Format: `int(datetime.timestamp() * 1000)`
- Convert to string for API: `str(timestamp_ms)`

## Success Criteria

1. ✅ All HubSpot custom properties are created
2. ✅ All contact properties are synced correctly (implementation complete)
3. ✅ All Leases pipeline deal properties are synced correctly (implementation complete)
4. ✅ All Sales pipeline deal properties are synced correctly (implementation complete)
5. ✅ Secondary data (sqft, CAD, revenue) is properly joined and synced (implementation complete)
6. ✅ Property names match HubSpot setup exactly (implementation complete)
7. ✅ No duplicate contacts (deduplication by taxpayer_number works - already implemented)
8. ✅ Contacts and deals are properly associated (already implemented)

## Implementation Status

✅ **COMPLETE** - All code changes have been implemented:
- Property names updated to match HubSpot setup
- All missing properties added
- Database queries enhanced to join secondary data
- Contact properties include `firstlook_outlet_number`
- Leases pipeline includes sqft estimates
- Sales pipeline includes CAD data and revenue metrics

## Next Steps

1. ✅ Update `hubspot_sync.py` with correct property mappings - **DONE**
2. ✅ Enhance database queries to include secondary data - **DONE**
3. ⏳ **Test with small batch (5-10 leads)** - READY FOR TESTING
4. ⏳ Verify all properties in HubSpot - READY FOR TESTING
5. ⏳ Run full sync - READY FOR TESTING

## Testing Instructions

To test the implementation:

```bash
# Test with Leases pipeline
python cli/hubspot_sync.py leases --limit 5 --min-score 60

# Test with Sales pipeline
python cli/hubspot_sync.py sales --limit 5 --min-score 60

# Test with all pipelines
python cli/hubspot_sync.py all --limit 10 --min-score 60
```

After testing, verify in HubSpot:
1. Check that contacts have all properties populated (especially `firstlook_outlet_number`)
2. Check that Leases deals have sqft estimates (`firstlook_estimated_sqft_min`, `firstlook_estimated_sqft_max`)
3. Check that Sales deals have CAD data (`firstlook_cad_market_value`, `firstlook_cad_building_sqft`, `firstlook_cad_year_built`)
4. Check that Sales deals have revenue data (`firstlook_mom_growth_rate`, `firstlook_revenue_trend`)
5. Verify property names match exactly (`firstlook_lead_status_leases` vs `firstlook_lead_status_sales`)
