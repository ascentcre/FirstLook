# FirstLook System Workflow & Processes

## Overview

This document provides a comprehensive guide to the FirstLook system's data flow, from fetching external data to syncing leads to HubSpot CRM. It covers inputs, processing steps, database storage, and final outputs.

---

## Table of Contents

1. [Data Fetching](#data-fetching)
2. [Data Storage](#data-storage)
3. [Data Processing](#data-processing)
4. [Pipeline Routing](#pipeline-routing)
5. [HubSpot Sync](#hubspot-sync)
6. [Complete Workflow Diagram](#complete-workflow-diagram)

---

## Data Fetching

### Scripts That Execute Fetches

#### 1. `scripts/import_leads.py`
**Purpose**: Main entry point for importing leads from Texas Open Data Portal

**What It Fetches**:
- Sales tax permits for new businesses

**Execution**:
```bash
python scripts/import_leads.py --days 30 --limit 100
```

**Parameters**:
- `--days`: Number of days back to fetch (default: 30)
- `--limit`: Maximum number of permits to process (optional)

**Data Source**: Texas Open Data Portal API
- Endpoint: `https://data.texas.gov/resource/jrea-zgmq.json`
- Uses SODA 3 API with pagination (1000 records per page)
- Falls back to SODA 2 API if SODA 3 unavailable

**Filters Applied**:
- Date range: Permits issued in last N days
- Counties: Target counties from settings (default: TRAVIS, WILLIAMSON)
- NAICS codes: Only CRE-relevant business types (Retail, Office, Industrial, Medical)

**What Data Is Fetched**:
- `taxpayer_number` - Unique 11-digit identifier
- `outlet_number` - Location identifier
- `taxpayer_name` - Business name
- `outlet_address`, `outlet_city`, `outlet_zip`, `outlet_county` - Location data
- `outlet_first_sales_date` - When business plans to start sales
- `permit_issue_date` - When permit was issued
- `naics_code` - Business classification code
- `inside_city_limits` - Y/N indicator
- `taxpayer_mailing_address` - Mailing address

---

### Additional Fetch Methods (Available but Not in Main Script)

#### 2. `data/texas_odp.py` - `fetch_mixed_beverage_receipts()`
**Purpose**: Fetch revenue data for restaurants/bars

**What It Fetches**:
- Monthly beverage receipts (liquor, wine, beer)
- Revenue analytics data

**When Used**: 
- Can be called separately for revenue analysis
- Used to identify "Rocket Ships" (growing businesses) and "Distressed" businesses

**Data Source**: Texas Open Data Portal
- Endpoint: `https://data.texas.gov/resource/naix-2893.json`

**What Data Is Fetched**:
- `taxpayer_number` - Business identifier
- `location_name`, `location_address` - Business location
- `obligation_end_date` - Month of reporting
- `total_receipts`, `liquor_receipts`, `wine_receipts`, `beer_receipts` - Revenue data
- `tabc_permit_number` - Alcohol permit number

#### 3. `data/texas_odp.py` - `fetch_franchise_tax_permits()`
**Purpose**: Fetch franchise tax data for office tenant pipeline

**What It Fetches**:
- New business formations (LLCs, Corporations)

**When Used**:
- For identifying new office tenants
- Can be called separately for office pipeline

**Data Source**: Texas Open Data Portal
- Endpoint: `https://data.texas.gov/resource/9cir-efmm.json`

**What Data Is Fetched**:
- `taxpayer_number` - Business identifier
- `taxpayer_name` - Business name
- `mailing_address`, `mailing_city`, `mailing_zip` - Mailing address
- `responsibility_begin_date` - When business was formed
- `right_to_transact_status` - Active/Forfeited status
- `entity_type` - LLC, Corporation, etc.

---

## Data Storage

### Where Fetched Data Goes

#### 1. `sales_tax_permits` Table
**Primary storage for leads**

**When Data Is Inserted**:
- Immediately after fetching from Texas ODP
- Processed by `LeadDetector.process_sales_tax_permits()`

**What Gets Stored**:
- All raw permit data from fetch
- **Plus computed fields**:
  - `property_type` - Retail, Office, Industrial, Medical (from NAICS)
  - `status` - Golden Window, New Entrant, Expansion, etc.
  - `is_new_entrant` - Boolean (outlet_number = "00001")
  - `is_expansion` - Boolean (detected later)
  - `is_golden_window` - Boolean (30-90 days before first sales, address TBD)
  - `lead_score` - 0-100 score
  - `is_tenant` - Boolean (from CAD matching, NULL if unknown)
  - `cad_owner_name` - Property owner (from CAD matching)
  - `occupancy_confidence` - 0.00-1.00 (from CAD matching)
  - `hubspot_pipeline` - Leases, Sales & Acquisitions, Needs Review, or Skip
  - `hubspot_synced_at` - Timestamp of last HubSpot sync

**Unique Constraint**: `(taxpayer_number, outlet_number)`
- Prevents duplicates
- Updates existing records if permit already exists

**Indexes**:
- County, NAICS code, sales date, property type, status, lead score

---

#### 2. `mixed_beverage_receipts` Table
**Revenue analytics data**

**When Data Is Inserted**:
- When `LeadDetector.process_beverage_receipts()` is called
- Can be fetched separately and processed

**What Gets Stored**:
- Monthly receipt data
- **Plus computed fields**:
  - `concept_type` - Bar/Nightclub, Full-Service Restaurant, Casual Dining/Brewery
  - `mom_growth_rate` - Month-over-month growth percentage
  - `is_rocket_ship` - Boolean (15%+ growth for 3+ consecutive months)
  - `is_distressed` - Boolean (revenue decline indicators)

**Unique Constraint**: `(taxpayer_number, location_address, obligation_end_date)`
- Prevents duplicate monthly records

**Used For**:
- Identifying growing businesses (Rocket Ships)
- Identifying struggling businesses (Distressed)
- Revenue trend analysis

---

#### 3. `franchise_tax_permits` Table
**Office tenant pipeline data**

**When Data Is Inserted**:
- When franchise tax data is fetched and processed
- Currently not in main import script, but available

**What Gets Stored**:
- New business formation data
- Entity type, formation date, mailing address

**Used For**:
- Office tenant identification
- New business tracking

---

#### 4. `cad_property_records` Table
**Property ownership data**

**When Data Is Inserted**:
- Manually imported (not fetched via API)
- Contains property ownership records from County Appraisal Districts

**What Gets Stored**:
- Property address
- Owner name
- Market value, building square footage, year built
- Property type (Commercial, Residential, Industrial)
- CAD district (county)

**Used For**:
- Matching permits to property owners
- Determining tenant vs owner-occupied status
- Property valuation data

**Unique Constraint**: `(property_address, cad_district)`

---

#### 5. `naics_taxonomy` Table
**Reference data for business classifications**

**When Data Is Inserted**:
- Seeded during database setup
- Reference table, not fetched from external source

**What Gets Stored**:
- NAICS code and description
- Property type mapping
- Typical square footage ranges (min/max)
- Average sales per square foot
- Average occupancy cost percentage

**Used For**:
- Classifying permits by property type
- Estimating space requirements for lease leads
- Business type categorization

---

## Data Processing

### When and Why Data Is Processed

#### 1. Initial Processing (During Import)
**When**: Immediately after fetching permits
**Script**: `scripts/import_leads.py` → `LeadDetector.process_sales_tax_permits()`

**Processing Steps**:
1. **NAICS Classification**
   - Maps NAICS code to property type (Retail, Office, Industrial, Medical)
   - Filters out non-CRE businesses
   - Source: `config/naics_taxonomy.py`

2. **Lead Scoring**
   - Calculates 0-100 lead score
   - Factors:
     - Time urgency (30 pts) - Days until first sales date
     - Property type value (20 pts) - Retail highest, Industrial lowest
     - Revenue potential (20 pts) - If beverage data available
     - Tenant status (15 pts) - Confirmed tenant gets points
     - Expansion signal (10 pts) - Multi-unit operators
     - Home-based signal (5 pts) - Penalty for home businesses
   - Source: `services/lead_scorer.py`

3. **Status Determination**
   - Assigns status based on permit characteristics:
     - **Golden Window**: 30-90 days before first sales, address TBD
     - **New Entrant**: First outlet (outlet_number = "00001")
     - **Expansion**: Detected later via `detect_expansions()`
     - **Owner-Occupied**: Determined via CAD matching
     - **Home-Based**: Flagged if home-based business
     - **Under Review**: Default for unclassified
   - Source: `services/lead_scorer.py`

4. **Database Insert**
   - Inserts/updates `sales_tax_permits` table
   - Uses `ON CONFLICT` to update existing records
   - Sets `extracted_at` timestamp

---

#### 2. Expansion Detection
**When**: Can be run separately or as part of processing
**Method**: `LeadDetector.detect_expansions()`

**Why**: Identify multi-unit operators (expansion opportunities)

**Processing Steps**:
1. Finds taxpayers with multiple outlets in last 60 days
2. Flags latest permit as expansion
3. Updates `is_expansion = TRUE`
4. Updates `status = 'Expansion'`
5. Increases `lead_score` by 30 points

**When to Run**:
```python
detector = LeadDetector()
detector.detect_expansions()
```

---

#### 3. CAD Matching
**When**: Can be run separately to enrich existing permits
**Method**: `CADMatcher.match_permits_to_cad()`

**Why**: Determine tenant vs owner-occupied status

**Processing Steps**:
1. Finds permits without CAD data
2. Searches `cad_property_records` by address and county
3. Compares taxpayer name to CAD owner name (fuzzy matching)
4. Calculates similarity score (0.00-1.00)
5. Determines tenant status:
   - `is_tenant = TRUE` if similarity < 0.7 (different names = tenant)
   - `is_tenant = FALSE` if similarity >= 0.7 (same name = owner)
6. Updates permit with:
   - `cad_owner_name`
   - `is_tenant`
   - `occupancy_confidence` (similarity score)
   - `status = 'Owner-Occupied'` if owner-occupied
   - Increases `lead_score` by 5 if owner-occupied

**When to Run**:
```python
from data.cad_matcher import CADMatcher
matcher = CADMatcher()
matcher.match_permits_to_cad(limit=100)
```

---

#### 4. Revenue Analytics Processing
**When**: After beverage receipts are fetched
**Method**: `LeadDetector.calculate_revenue_analytics()`

**Why**: Identify Rocket Ships and Distressed businesses

**Processing Steps**:

1. **Calculate Month-over-Month Growth**
   - Uses window functions to compare current month to previous
   - Calculates percentage change
   - Stores in `mom_growth_rate` field

2. **Flag Rocket Ships**
   - Criteria: 15%+ growth for 3 consecutive months
   - Updates `is_rocket_ship = TRUE`
   - Updates corresponding `sales_tax_permits.status = 'Rocket Ship'`
   - Increases `lead_score` by 20

3. **Flag Distressed Businesses**
   - Criteria (any of):
     - MoM decline > 20% for 2+ consecutive months
     - 12-month revenue decline > 40%
     - Revenue below median by > 30%
     - Extended period with near-zero receipts (< $1000)
   - Updates `is_distressed = TRUE`
   - Updates corresponding `sales_tax_permits.status = 'Distressed'`
   - Decreases `lead_score` by 10

**When to Run**:
```python
detector = LeadDetector()
analytics = detector.calculate_revenue_analytics()
# Returns: {"rocket_ships": count, "distressed": count}
```

---

## Pipeline Routing

### When and Why Leads Are Routed

**When**: After leads are imported and processed
**Script**: `cli/review.py route` or `PipelineRouter.route_leads()`

**Why**: Categorize leads for appropriate HubSpot pipeline

### Routing Logic

#### → Leases Pipeline
**Criteria** (meets ANY):
- `is_tenant = TRUE` (confirmed tenant)
- `status = 'Golden Window'` (new business, address TBD)
- `status = 'New Entrant'` (first outlet)
- `status = 'Expansion'` (multi-unit operator)
- `status = 'Rocket Ship'` (growing business)

**Why**: These businesses need commercial space to lease

#### → Sales & Acquisitions Pipeline
**Criteria** (meets ANY):
- `is_tenant = FALSE` (owner-occupied)
- `status = 'Distressed'` (struggling business)
- Owner-occupied + `lead_score >= 60` + Property Type (Retail/Office)

**Why**: Property owners or distressed businesses (acquisition opportunities)

#### → Needs Review
**Criteria** (meets ANY):
- `is_tenant = NULL` (unknown tenant status)
- `status = 'Under Review'`
- `occupancy_confidence < 0.5` (low confidence CAD match)

**Why**: Requires manual human judgment

#### → Skip
**Criteria** (meets ANY):
- `lead_score < 30` (low quality)
- `is_home_based = TRUE` (not CRE opportunity)

**Why**: Not suitable for HubSpot sync

### Routing Execution

**Command**:
```bash
# Auto-route all unassigned leads
python cli/review.py route

# Route with limit
python cli/review.py route 100
```

**What Happens**:
1. Queries `sales_tax_permits` where `hubspot_pipeline IS NULL`
2. Filters by `lead_score >= 30` (minimum threshold)
3. For each lead, determines pipeline using routing logic
4. Updates `hubspot_pipeline` field in database
5. Returns counts per pipeline

**Manual Review**:
```bash
# Review ambiguous leads
python cli/review.py review 20
```

---

## HubSpot Sync

### When and Why Data Is Synced

**When**: After leads are routed to pipelines
**Script**: `cli/hubspot_sync.py` or `HubSpotSync.sync_leads_to_hubspot()`

**Why**: Send qualified leads to HubSpot CRM for sales team

### Sync Process

#### 1. Query Qualified Leads
**Criteria**:
- `lead_score >= 60` (configurable, default: 60)
- `hubspot_pipeline IS NOT NULL`
- `hubspot_pipeline != 'Skip'`
- `hubspot_pipeline != 'Needs Review'`
- `hubspot_synced_at IS NULL` OR `hubspot_synced_at < updated_at` (only new/updated)

**Joins** (for enriched data):
- `naics_taxonomy` - For sqft estimates (Leases pipeline)
- `cad_property_records` - For property data (Sales pipeline)
- `mixed_beverage_receipts` - For revenue trends (Sales pipeline)

#### 2. Create/Update Contacts
**Batch Processing**: Up to 100 contacts per batch

**Contact Properties**:
- Standard: `company`, `firstname`, `lastname`, `address`, `city`, `state`, `zip`
- Custom: `firstlook_taxpayer_number` (unique identifier for deduplication)
- Custom: `firstlook_property_type`, `firstlook_naics_code`, `firstlook_county`, etc.

**Deduplication**: Uses `firstlook_taxpayer_number` to update existing contacts

#### 3. Create Deals
**Batch Processing**: Up to 100 deals per batch

**Deal Properties** (varies by pipeline):

**Leases Pipeline**:
- `dealname`: "Lease Opportunity: [Business] - [City]"
- `pipeline`: Leases pipeline ID
- `dealstage`: Intake / Needs Analysis
- Custom properties: `firstlook_lead_status_leases`, `firstlook_is_tenant`, `firstlook_space_urgency`, `firstlook_estimated_sqft_min/max`, etc.

**Sales & Acquisitions Pipeline**:
- `dealname`: "Acquisition Opportunity: [Business] - [City]"
- `pipeline`: Sales & Acquisitions pipeline ID
- `dealstage`: Lead / Prospecting
- Custom properties: `firstlook_lead_status_sales`, `firstlook_is_distressed`, `firstlook_cad_market_value`, `firstlook_mom_growth_rate`, etc.

#### 4. Create Associations
**Links**: Contacts to Deals
- Creates `contact_to_deal` associations
- Batch processed (up to 100 per batch)

#### 5. Update Sync Timestamp
- Sets `hubspot_synced_at = NOW()` for synced leads
- Prevents duplicate syncs

### Sync Execution

**Command**:
```bash
# Sync all pipelines
python cli/hubspot_sync.py all --limit 50 --min-score 60

# Sync Leases only
python cli/hubspot_sync.py leases --limit 100 --min-score 60

# Sync Sales only
python cli/hubspot_sync.py sales --limit 50 --min-score 65

# Filter by counties
python cli/hubspot_sync.py all --counties TRAVIS,WILLIAMSON
```

**Rate Limiting**:
- Respects HubSpot rate limits (100 requests/10 seconds)
- Conservative limit: 90 requests/10 seconds
- Automatic throttling and retry on 429 errors

**Output**:
- Statistics: contacts synced, deals created, associations created, errors

---

## Complete Workflow Diagram

```
┌─────────────────────────────────────────────────────────────────┐
│                    DATA FETCHING PHASE                         │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  scripts/import_leads.py            │
        │  (Main Entry Point)                  │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  data/texas_odp.py                  │
        │  fetch_sales_tax_permits()          │
        │                                     │
        │  Source: Texas Open Data Portal    │
        │  Filters: Counties, Dates, NAICS    │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  Raw Permit Data                    │
        │  - taxpayer_number                  │
        │  - outlet_number                    │
        │  - taxpayer_name                    │
        │  - outlet_address, city, zip       │
        │  - outlet_first_sales_date          │
        │  - naics_code                       │
        │  - etc.                             │
        └─────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    DATA PROCESSING PHASE                        │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  services/lead_detector.py           │
        │  process_sales_tax_permits()         │
        │                                     │
        │  Processing Steps:                  │
        │  1. NAICS → Property Type           │
        │  2. Calculate Lead Score (0-100)    │
        │  3. Determine Status                │
        │  4. Flag New Entrant/Expansion      │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  services/lead_scorer.py             │
        │  calculate_score()                  │
        │  determine_status()                 │
        └─────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────┐
│                    DATA STORAGE PHASE                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  PostgreSQL Database                  │
        │                                     │
        │  sales_tax_permits                   │
        │  ├─ Raw permit data                 │
        │  ├─ Computed fields                │
        │  │  ├─ property_type               │
        │  │  ├─ status                      │
        │  │  ├─ lead_score                  │
        │  │  ├─ is_new_entrant              │
        │  │  ├─ is_golden_window            │
        │  │  └─ etc.                        │
        │  └─ hubspot_pipeline (NULL)        │
        └─────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    ENRICHMENT PHASE (Optional)                  │
└─────────────────────────────────────────────────────────────────┘
                              │
        ┌─────────────────────┴─────────────────────┐
        │                                             │
        ▼                                             ▼
┌───────────────────┐                    ┌───────────────────┐
│ CAD Matching      │                    │ Revenue Analytics  │
│                   │                    │                   │
│ data/cad_matcher  │                    │ lead_detector     │
│ .py               │                    │ .calculate_       │
│                   │                    │ revenue_analytics │
│ - Match permits   │                    │ ()                │
│   to property     │                    │                   │
│   records         │                    │ - Calculate MoM   │
│ - Determine       │                    │   growth           │
│   tenant status   │                    │ - Flag Rocket      │
│ - Update          │                    │   Ships            │
│   occupancy_      │                    │ - Flag Distressed  │
│   confidence      │                    │ - Update status    │
└───────────────────┘                    └───────────────────┘
        │                                             │
        └─────────────────────┬─────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  Updated sales_tax_permits           │
        │  - is_tenant (TRUE/FALSE/NULL)      │
        │  - cad_owner_name                   │
        │  - occupancy_confidence             │
        │  - status (Rocket Ship/Distressed) │
        └─────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    PIPELINE ROUTING PHASE                      │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  services/pipeline_router.py         │
        │  route_leads()                       │
        │                                     │
        │  Routing Logic:                      │
        │  - Leases: Tenants, Golden Window,  │
        │    New Entrants, Expansions         │
        │  - Sales: Owner-occupied,          │
        │    Distressed                       │
        │  - Needs Review: Ambiguous cases    │
        │  - Skip: Low score, home-based      │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  Updated sales_tax_permits           │
        │  - hubspot_pipeline =                │
        │    'Leases' |                        │
        │    'Sales & Acquisitions' |          │
        │    'Needs Review' |                 │
        │    'Skip'                           │
        └─────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────┐
│                    HUBSPOT SYNC PHASE                          │
└─────────────────────────────────────────────────────────────────┘
                              │
                              ▼
        ┌─────────────────────────────────────┐
        │  services/hubspot_sync.py            │
        │  sync_leads_to_hubspot()            │
        │                                     │
        │  Query:                             │
        │  - lead_score >= 60                 │
        │  - hubspot_pipeline != NULL         │
        │  - hubspot_pipeline != 'Skip'       │
        │  - hubspot_synced_at IS NULL        │
        │    OR updated_at > synced_at       │
        │                                     │
        │  Joins:                             │
        │  - naics_taxonomy (sqft estimates) │
        │  - cad_property_records (property)  │
        │  - mixed_beverage_receipts (revenue)│
        └─────────────────────────────────────┘
                      │
        ┌─────────────┴─────────────┐
        │                           │
        ▼                           ▼
┌──────────────────┐      ┌──────────────────┐
│ Create/Update    │      │ Create Deals     │
│ Contacts         │      │                  │
│                  │      │ - Leases         │
│ - Batch upsert   │      │ - Sales & Acq.   │
│ - Dedupe by      │      │ - Properties     │
│   taxpayer_num   │      │   vary by        │
│ - Custom props   │      │   pipeline       │
└──────────────────┘      └──────────────────┘
        │                           │
        └─────────────┬─────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  Create Associations                 │
        │  - Contact to Deal links            │
        │  - Batch processed                  │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  Update Sync Timestamp               │
        │  - hubspot_synced_at = NOW()        │
        └─────────────────────────────────────┘
                      │
                      ▼
        ┌─────────────────────────────────────┐
        │  HubSpot CRM                         │
        │                                     │
        │  Contacts:                          │
        │  - Company info                     │
        │  - Custom FirstLook properties      │
        │                                     │
        │  Deals:                             │
        │  - Leases Pipeline                  │
        │    └─ Intake / Needs Analysis      │
        │  - Sales & Acquisitions Pipeline    │
        │    └─ Lead / Prospecting            │
        │                                     │
        │  Associations:                      │
        │  - Contact ↔ Deal links            │
        └─────────────────────────────────────┘
```

---

## Summary: Inputs, Processing, Outputs

### Inputs
1. **External API Data** (Texas Open Data Portal)
   - Sales tax permits
   - Mixed beverage receipts (optional)
   - Franchise tax permits (optional)

2. **Reference Data**
   - CAD property records (manually imported)
   - NAICS taxonomy (seeded in database)

### Processing
1. **Initial Processing**
   - NAICS classification → Property type
   - Lead scoring (0-100)
   - Status determination
   - Database storage

2. **Enrichment** (Optional)
   - CAD matching → Tenant status
   - Revenue analytics → Rocket Ships/Distressed
   - Expansion detection

3. **Pipeline Routing**
   - Automatic categorization
   - Manual review for ambiguous cases

### Outputs
1. **Database Tables**
   - `sales_tax_permits` - Main leads table
   - `mixed_beverage_receipts` - Revenue data
   - `franchise_tax_permits` - Office tenant data
   - `cad_property_records` - Property ownership

2. **HubSpot CRM**
   - Contacts (businesses)
   - Deals (opportunities in Leases or Sales pipelines)
   - Associations (contact-deal links)

---

## Typical Workflow Execution

### Daily/Weekly Routine

1. **Fetch New Leads**
   ```bash
   python scripts/import_leads.py --days 7
   ```

2. **Detect Expansions** (if needed)
   ```python
   from services.lead_detector import LeadDetector
   detector = LeadDetector()
   detector.detect_expansions()
   ```

3. **Match CAD Records** (if needed)
   ```python
   from data.cad_matcher import CADMatcher
   matcher = CADMatcher()
   matcher.match_permits_to_cad(limit=100)
   ```

4. **Calculate Revenue Analytics** (if beverage data available)
   ```python
   from services.lead_detector import LeadDetector
   detector = LeadDetector()
   detector.calculate_revenue_analytics()
   ```

5. **Route Leads to Pipelines**
   ```bash
   python cli/review.py route
   ```

6. **Review Ambiguous Leads** (if needed)
   ```bash
   python cli/review.py review 20
   ```

7. **Sync to HubSpot**
   ```bash
   python cli/hubspot_sync.py all --limit 50 --min-score 60
   ```

---

## Key Database Tables Reference

| Table | Purpose | Key Fields |
|-------|---------|------------|
| `sales_tax_permits` | Main leads table | `taxpayer_number`, `outlet_number`, `status`, `lead_score`, `hubspot_pipeline` |
| `mixed_beverage_receipts` | Revenue analytics | `taxpayer_number`, `total_receipts`, `mom_growth_rate`, `is_rocket_ship`, `is_distressed` |
| `franchise_tax_permits` | Office tenant data | `taxpayer_number`, `responsibility_begin_date`, `entity_type` |
| `cad_property_records` | Property ownership | `property_address`, `owner_name`, `market_value`, `building_sqft` |
| `naics_taxonomy` | Business classification | `naics_code`, `property_type`, `typical_sqft_min/max` |

---

## Related Documentation

- [Pipeline Routing Guide](PIPELINE_ROUTING.md) - Detailed routing rules
- [HubSpot Sync Usage](HUBSPOT_SYNC_USAGE.md) - Sync commands and options
- [Phase 3 Implementation Plan](PHASE3_IMPLEMENTATION_PLAN.md) - HubSpot integration details
