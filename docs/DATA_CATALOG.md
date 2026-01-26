# FirstLook Data Catalog

**Version**: 1.0
**Last Updated**: 2026-01-25
**Purpose**: Complete metadata documentation for FirstLook CRE Intelligence Platform

---

## Table of Contents

1. [Architecture Overview](#architecture-overview)
2. [Data Loading Process (ETL Pipeline)](#data-loading-process-etl-pipeline)
3. [Schema Layers](#schema-layers)
4. [Materialized Views Reference](#materialized-views-reference)
5. [Data Lineage](#data-lineage)
6. [Refresh Patterns](#refresh-patterns)
7. [Query Examples](#query-examples)

---

## Architecture Overview

FirstLook uses a **three-layer architecture** for data processing:

```
┌─────────────────────────────────────────────────────────────────┐
│                    EXTERNAL DATA SOURCES                        │
├─────────────────────────────────────────────────────────────────┤
│ • Texas Open Data Portal (Socrata API)                         │
│   - Sales Tax Permits                                           │
│   - Mixed Beverage Receipts                                     │
│   - Franchise Tax Status                                        │
│ • Economic Data APIs                                            │
│   - Census Building Permits                                     │
│   - FRED Economic Indicators                                    │
│   - BLS Employment Data                                         │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│                     RAW SCHEMA (Load Layer)                     │
├─────────────────────────────────────────────────────────────────┤
│ Purpose: Immutable source of truth, audit trail                │
│ Pattern: Idempotent loading (ON CONFLICT DO NOTHING)           │
│ Tables:                                                         │
│   • raw.sales_tax_permits (6,592 records)                      │
│   • raw.beverage_receipts (261,776 records)                    │
│   • raw.franchise_tax_status                                   │
│   • raw.warn_notices                                           │
│   • raw.tabc_pending_applications                              │
│   • raw.census_building_permits                                │
│   • raw.fred_economic_indicators                               │
│   • raw.bls_employment_data                                    │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│                 CORE SCHEMA (Transformation Layer)              │
├─────────────────────────────────────────────────────────────────┤
│ Purpose: Enriched, scored, business logic applied              │
│ Pattern: Calculated fields, joins, aggregations                │
│ Tables:                                                         │
│   • core.sales_tax_permits (scored, enhanced)                  │
│   • core.market_indicators (Commercial Lag Index)              │
│   • core.economic_signals (permits + market context)           │
└─────────────────────────────────────────────────────────────────┘
                            ↓
┌─────────────────────────────────────────────────────────────────┐
│                 APP SCHEMA (Application Layer)                  │
├─────────────────────────────────────────────────────────────────┤
│ Purpose: Optimized materialized views for analytics/frontend   │
│ Pattern: Denormalized, pre-computed, indexed                   │
│ Materialized Views:                                             │
│   • app.cre_prospects (594 prospects)                          │
│   • app.formation_trends (1,024 observations)                  │
│   • app.revenue_trends (2,050 observations)                    │
│   • app.expansion_tracker (418 operators)                      │
│   • app.distress_signals (71 signals)                          │
└─────────────────────────────────────────────────────────────────┘
```

**Key Principle**: Data flows **downward only**. Raw data is never modified. Each layer adds value through transformation.

---

## Data Loading Process (ETL Pipeline)

### Step-by-Step Loading Flow

#### 1. **Extract (E): Fetch from APIs**

**Script**: `scripts/load_from_2024.py`
**Service**: `services/raw_data_loader.py`

```python
# Example: Loading Sales Tax Permits
from data.texas_odp import fetch_sales_tax_permits

# Fetch data from Socrata API with pagination
data = fetch_sales_tax_permits(
    start_date='2024-01-01',
    end_date='2026-01-31',
    county='TRAVIS'
)
```

**What Happens:**
- Connects to Texas Open Data Portal Socrata API
- Uses pagination (1,000 records per batch)
- Filters by date range and county
- Returns JSON records

#### 2. **Transform (T): Basic Parsing**

**Service**: `services/raw_data_loader.py::load_sales_tax_permits()`

```python
# Parse dates, normalize fields
parsed_record = {
    'outlet_permit_issue_date': parse_date(record['outlet_permit_issue_date']),
    'outlet_county_code': normalize_county(record['outlet_county']),
    'outlet_naics_code': record.get('outlet_naics_code', '000000')
}
```

**What Happens:**
- Date parsing (text → DATE type)
- County normalization (name → code)
- NULL handling
- Data type conversion

#### 3. **Load (L): Insert to Raw Schema**

**Pattern**: Idempotent loading using unique constraints

```sql
INSERT INTO raw.sales_tax_permits (
    taxpayer_number,
    outlet_number,
    outlet_permit_issue_date,
    ...
)
VALUES (...)
ON CONFLICT (taxpayer_number, outlet_number) DO NOTHING;
```

**Key Features:**
- **Idempotent**: Can re-run safely without duplicates
- **Audit Trail**: `loaded_at` timestamp tracks ingestion time
- **Immutable**: Raw data never updated, only inserted

#### 4. **Enrich: Core Schema Processing**

**Script**: `scripts/apply_app_views.py`
**SQL**: `models/app_views_schema.sql`

This step happens when materialized views are created/refreshed:
- Joins raw tables
- Calculates scores
- Detects patterns (expansion, distress)
- Adds economic context

#### 5. **Materialize: App Schema Views**

**Command**: `REFRESH MATERIALIZED VIEW CONCURRENTLY app.cre_prospects`

Pre-computes and stores results for fast queries.

---

## Schema Layers

### Layer 1: RAW Schema

**Purpose**: Immutable source of truth from external APIs

#### raw.sales_tax_permits

**Source**: Texas Open Data Portal - Sales Tax Permits
**API**: `https://data.texas.gov/resource/jrea-zgmq.json`
**Update Frequency**: Daily (new business permits issued)
**Record Count**: 6,592 (as of 2026-01-25)

**Unique Key**: `(taxpayer_number, outlet_number)`

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `taxpayer_number` | VARCHAR | Unique business identifier from TX Comptroller | `32062101541` |
| `outlet_number` | VARCHAR | Location number for multi-unit operators | `1`, `2`, `3` |
| `outlet_permit_issue_date` | DATE | Date permit was issued | `2024-06-15` |
| `outlet_name` | TEXT | Legal business name | `PLUCKERS WING BAR` |
| `outlet_address` | TEXT | Street address | `123 CONGRESS AVE` |
| `outlet_city` | VARCHAR | City name | `AUSTIN` |
| `outlet_county_code` | VARCHAR | Texas county code (NOT name) | `227` (TRAVIS) |
| `outlet_zip` | VARCHAR | ZIP code | `78701` |
| `outlet_naics_code` | VARCHAR | 6-digit NAICS industry code | `722110` (restaurants) |
| `outlet_status` | VARCHAR | Permit status | `Active`, `Out of Business` |
| `responsibility_begin_date` | DATE | When business started operations | Usually NULL |
| `loaded_at` | TIMESTAMP | ETL ingestion timestamp | `2026-01-25 10:30:00` |
| `source_file` | TEXT | Source identifier | `texas_odp` |

**Important Notes:**
- `outlet_county_code` uses codes (227=TRAVIS), not names
- `responsibility_begin_date` is mostly NULL - use `outlet_permit_issue_date`
- `outlet_number` for first location is `1`, not `00001`

---

#### raw.beverage_receipts

**Source**: Texas Alcoholic Beverage Commission (TABC) via ODP
**API**: `https://data.texas.gov/resource/naix-2893.json`
**Update Frequency**: Monthly (reported by businesses)
**Record Count**: 261,776 (after deduplication)

**Unique Key**: `(taxpayer_number, tabc_permit_number, report_month)`

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `taxpayer_number` | VARCHAR | Links to sales tax permit | `32062101541` |
| `tabc_permit_number` | VARCHAR | TABC alcohol permit number | `MB200050302` |
| `report_month` | DATE | Month of reported receipts | `2024-11-01` |
| `obligation_end_date_yyyymmdd` | VARCHAR | Original date text from API | `2024-11-` |
| `location_name` | TEXT | Business name | `PLUCKERS WING BAR` |
| `location_address` | TEXT | Street address | `9070 RESEARCH BLVD` |
| `location_city` | VARCHAR | City | `AUSTIN` |
| `location_county` | VARCHAR | County code | `227` |
| `location_zip` | VARCHAR | ZIP code | `78758` |
| `location_state` | VARCHAR | State code | `TX` |
| `total_receipts` | NUMERIC | Total monthly revenue | `45000.00` |
| `liquor_receipts` | NUMERIC | Liquor sales | `15000.00` |
| `wine_receipts` | NUMERIC | Wine sales | `12000.00` |
| `beer_receipts` | NUMERIC | Beer sales | `18000.00` |
| `loaded_at` | TIMESTAMP | ETL timestamp | `2026-01-25 10:30:00` |
| `source_file` | TEXT | Source identifier | `texas_odp` |

**Data Quality Notes:**
- `report_month` populated by parsing `obligation_end_date_yyyymmdd` (format: "YYYY-MM-")
- Multi-location operators have separate records per permit
- 1,751 true duplicates were removed during cleanup
- Date range: 2024-01-01 to 2026-01-01

**Revenue Signal Calculation:**
Year-over-Year (YoY) growth calculated using:
```sql
LAG(total_receipts, 12) OVER (
    PARTITION BY taxpayer_number, tabc_permit_number
    ORDER BY report_month
)
```

**Window Requirement**: Need 27 months of data (12mo baseline + 15mo current) for reliable YoY calculations.

---

#### raw.franchise_tax_status

**Source**: Texas Comptroller - Franchise Tax Status
**API**: `https://data.texas.gov/resource/9cir-efmm.json`
**Update Frequency**: Quarterly

| Column | Type | Description |
|--------|------|-------------|
| `taxpayer_number` | VARCHAR | Business identifier |
| `taxpayer_name` | TEXT | Legal entity name |
| `franchise_tax_status` | VARCHAR | Active, Forfeited, etc. |
| `right_to_transact` | VARCHAR | Permission to do business in TX |
| `loaded_at` | TIMESTAMP | ETL timestamp |

---

#### raw.warn_notices

**Source**: Texas Workforce Commission - WARN Notices
**API**: Texas Open Data Portal
**Update Frequency**: As issued (irregular)

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `job_site_name` | TEXT | Company name | `DELL TECHNOLOGIES` |
| `county_name` | VARCHAR | County code | `227` |
| `city_name` | VARCHAR | City | `ROUND ROCK` |
| `total_layoff_number` | INTEGER | Employees affected | `500` |
| `notice_date` | DATE | When notice filed | `2025-06-01` |
| `layoff_date` | DATE | When layoffs occur | `2025-08-01` |
| `loaded_at` | TIMESTAMP | ETL timestamp | `2026-01-25 10:30:00` |

**Purpose**: Identifies distressed companies potentially vacating space.

---

### Layer 2: CORE Schema

**Purpose**: Enriched business logic layer (not extensively used in current implementation - most logic in app views)

#### core.market_indicators

**Purpose**: Commercial Lag Index (CLI) by county/month

| Column | Type | Description |
|--------|------|-------------|
| `county_fips` | VARCHAR | Federal county code (48453 = Travis) |
| `county_name` | VARCHAR | County name |
| `report_month` | DATE | Month of calculation |
| `residential_permits` | INTEGER | Residential building permits |
| `commercial_permits` | INTEGER | Commercial building permits |
| `cli_score` | DECIMAL | Commercial Lag Index value |
| `cli_percentile` | DECIMAL | Percentile ranking (0-100) |
| `employment_growth_pct` | DECIMAL | MoM employment growth |

**Commercial Lag Index (CLI)**: Measures gap between residential and commercial construction. High CLI = future commercial demand.

---

### Layer 3: APP Schema (Materialized Views)

**Purpose**: Optimized, denormalized views for analytics and frontend

---

## Materialized Views Reference

### 1. app.cre_prospects

**Purpose**: Master prospect list combining all 6 business signals with economic context

**Record Count**: 594 prospects
**Refresh Pattern**: Daily or on-demand
**Primary Use**: Daily call list, lead generation, CRM sync

**Signal Breakdown:**
- `new_formation`: 248 prospects - First-time businesses needing space
- `revenue_growth`: 152 prospects - Growing businesses (>15% YoY)
- `pre_opening`: 86 prospects - Permits issued, not yet opened
- `revenue_decline`: 71 prospects - Distressed businesses (<-20% YoY)
- `multi_location_expander`: 37 prospects - Multi-unit operators expanding

#### Column Reference

| Column | Type | Description | Example | Source |
|--------|------|-------------|---------|--------|
| **Identification** |
| `signal_type` | TEXT | Signal that triggered this prospect | `revenue_growth` | Derived |
| `business_stage` | TEXT | Lifecycle stage | `rocket_ship`, `new_entrant` | Derived |
| `business_name` | TEXT | Company name | `PLUCKERS WING BAR` | Raw permits |
| `taxpayer_number` | TEXT | TX Comptroller ID | `32062101541` | Raw permits |
| `outlet_number` | TEXT | Location identifier | `1`, `2`, `3` | Raw permits |
| **Location** |
| `location_address` | TEXT | Street address | `9070 RESEARCH BLVD` | Raw permits |
| `location_city` | TEXT | City | `AUSTIN` | Raw permits |
| `location_county` | TEXT | County code | `227` | Raw permits |
| `location_zip` | TEXT | ZIP code | `78758` | Raw permits |
| **Timing** |
| `submission_date` | DATE | Permit application date | `2024-06-01` | Raw permits |
| `opening_date` | DATE | Projected/actual opening | `2024-08-15` | Raw permits |
| `days_since_submission` | INTEGER | Days from submission to now | `238` | Calculated |
| `days_to_opening` | INTEGER | Days until opening (negative if open) | `-45` | Calculated |
| **Classification** |
| `property_type_target` | TEXT | CRE property type needed | `Restaurant/Bar`, `Retail` | NAICS mapping |
| `naics_code` | TEXT | 6-digit industry code | `722110` | Raw permits |
| **Scoring** |
| `base_score` | INTEGER | Lead quality score (0-100) | `85` | Multi-factor algorithm |
| `prospect_tier` | TEXT | Priority tier | `A`, `B`, `C` | Score-based |
| **Revenue Signals** (if applicable) |
| `total_receipts` | NUMERIC | Monthly beverage revenue | `45000.00` | Raw beverage |
| `yoy_growth` | DECIMAL | Year-over-year growth % | `23.5` | Calculated |
| **Expansion Signals** (if applicable) |
| `total_outlets` | INTEGER | Total locations for this taxpayer | `5` | Aggregated |
| `recent_outlets` | INTEGER | New locations in last 12mo | `2` | Aggregated |
| **Economic Context** |
| `cli_score` | DECIMAL | Commercial Lag Index for county | `6.2` | Core indicators |
| `cli_percentile` | DECIMAL | CLI ranking (0-100) | `85.0` | Core indicators |
| `employment_growth` | DECIMAL | County employment growth % | `2.3` | Core indicators |
| `market_heat_score` | DECIMAL | Composite market opportunity (0-100) | `78.5` | Calculated |

#### Lead Score Calculation

**Formula**: `base_score = time_urgency + property_type + revenue + market_heat + tenant_status + expansion + home_based`

**Components:**
- **Time Urgency (0-25 pts)**: Proximity to opening date
  - Formula: `25 - min(days_until_opening / 3.6, 25)`
  - Sweet spot: 30-90 days before opening
- **Property Type (5-20 pts)**:
  - Retail: 20 pts
  - Office/Medical: 15 pts
  - Industrial: 10 pts
  - Other: 5 pts
- **Revenue Potential (0-15 pts)**:
  - Based on beverage receipts: `min(monthly_revenue / 10000, 1) * 15`
- **Market Heat (0-15 pts)**:
  - CLI percentile score
  - Employment growth bonus
- **Tenant Status (0-15 pts)**:
  - Confirmed tenant: 15 pts
  - Unknown: 5 pts
  - Owner: 0 pts
- **Expansion Signal (0-10 pts)**:
  - Multi-location operator bonus
- **Home-Based Penalty (0-5 pts)**:
  - Deduction for residential addresses

**Prospect Tiers:**
- **A-Tier**: Score ≥ 80 (hot leads, immediate outreach)
- **B-Tier**: Score 60-79 (qualified, schedule follow-up)
- **C-Tier**: Score < 60 (monitor, nurture)

---

### 2. app.formation_trends

**Purpose**: Monthly time series of new business formations by county and industry (NAICS 2-digit)

**Record Count**: 1,024 monthly observations
**Refresh Pattern**: Daily
**Primary Use**: Market trend analysis, industry heatmaps, forecasting

#### Column Reference

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `formation_month` | DATE | Month of permit issuance | `2024-11-01` |
| `county` | VARCHAR | County code | `227` (TRAVIS) |
| `naics_2digit` | VARCHAR | Industry code (2-digit) | `72` (Accommodation/Food) |
| `formation_count` | INTEGER | Number of new permits | `45` |
| `property_type` | TEXT | Inferred CRE property type | `Restaurant/Bar` |
| `is_retail` | BOOLEAN | Retail industry flag | `true` |
| `is_restaurant` | BOOLEAN | Restaurant flag (NAICS 722) | `true` |
| `is_medical` | BOOLEAN | Medical flag (NAICS 621) | `false` |
| `is_office` | BOOLEAN | Office flag | `false` |

**NAICS 2-Digit Industry Codes:**
- `44-45`: Retail Trade
- `72`: Accommodation and Food Services
- `62`: Health Care
- `54`: Professional Services
- `52`: Finance and Insurance

**Query Example:**
```sql
-- Monthly restaurant formation trend in Travis County
SELECT
    formation_month,
    formation_count
FROM app.formation_trends
WHERE county = '227'
  AND naics_2digit = '72'
ORDER BY formation_month DESC
LIMIT 12;
```

---

### 3. app.revenue_trends

**Purpose**: Quarterly beverage revenue analytics with growth metrics

**Record Count**: 2,050 revenue observations
**Refresh Pattern**: Monthly
**Primary Use**: Revenue analysis, market sizing, tenant performance tracking

#### Column Reference

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `report_quarter` | DATE | Quarter start date | `2024-10-01` (Q4) |
| `county` | VARCHAR | County code | `227` |
| `taxpayer_number` | VARCHAR | Business identifier | `32062101541` |
| `tabc_permit_number` | VARCHAR | Permit number | `MB200050302` |
| `location_name` | TEXT | Business name | `PLUCKERS WING BAR` |
| `location_city` | TEXT | City | `AUSTIN` |
| `avg_monthly_receipts` | DECIMAL | Average monthly revenue in quarter | `42500.00` |
| `total_quarterly_receipts` | DECIMAL | Sum of 3 months | `127500.00` |
| `yoy_growth` | DECIMAL | Year-over-year growth % | `18.5` |
| `growth_tier` | TEXT | Growth classification | `high`, `medium`, `stable`, `declining` |

**Growth Tier Classification:**
- **high**: YoY ≥ 20%
- **medium**: YoY 5% to 20%
- **stable**: YoY -5% to 5%
- **declining**: YoY < -5%

**Query Example:**
```sql
-- Top 10 fastest growing restaurants in last quarter
SELECT
    location_name,
    avg_monthly_receipts,
    yoy_growth
FROM app.revenue_trends
WHERE report_quarter = (SELECT MAX(report_quarter) FROM app.revenue_trends)
  AND yoy_growth IS NOT NULL
ORDER BY yoy_growth DESC
LIMIT 10;
```

---

### 4. app.expansion_tracker

**Purpose**: Multi-location operator patterns and expansion velocity

**Record Count**: 418 multi-location operators
**Refresh Pattern**: Daily
**Primary Use**: Franchise tracking, expansion pattern analysis

#### Column Reference

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `taxpayer_number` | VARCHAR | Business identifier | `32062101541` |
| `business_name` | TEXT | Operator name | `PLUCKERS RESTAURANT MGMT` |
| `primary_county` | VARCHAR | County with most locations | `227` |
| `total_locations` | INTEGER | All-time location count | `8` |
| `active_locations` | INTEGER | Currently active | `7` |
| `locations_last_12mo` | INTEGER | Opened in last year | `2` |
| `locations_last_6mo` | INTEGER | Opened in last 6 months | `1` |
| `expansion_rate` | TEXT | Growth classification | `aggressive`, `steady`, `slow` |
| `avg_time_between_openings` | INTEGER | Days between new locations | `180` |
| `first_location_date` | DATE | First permit in system | `2015-03-01` |
| `latest_location_date` | DATE | Most recent permit | `2025-11-15` |
| `counties_operated` | TEXT[] | Array of county codes | `{227, 246, 105}` |
| `primary_naics` | VARCHAR | Main industry code | `722110` |

**Expansion Rate Classification:**
- **aggressive**: ≥2 locations in last 6 months
- **steady**: 1-2 locations in last 12 months
- **slow**: <1 location per year

**Query Example:**
```sql
-- Find aggressive expanders in Travis County
SELECT
    business_name,
    total_locations,
    locations_last_6mo,
    latest_location_date
FROM app.expansion_tracker
WHERE primary_county = '227'
  AND expansion_rate = 'aggressive'
ORDER BY locations_last_6mo DESC;
```

---

### 5. app.distress_signals

**Purpose**: Combined WARN layoff notices and revenue decline signals for sublease opportunity identification

**Record Count**: 71 distress signals
**Refresh Pattern**: Weekly
**Primary Use**: Sublease prospecting, space availability forecasting

#### Column Reference

| Column | Type | Description | Example |
|--------|------|-------------|---------|
| `signal_source` | TEXT | Type of distress signal | `WARN`, `revenue_decline` |
| `company_name` | TEXT | Business name | `DELL TECHNOLOGIES` |
| `county` | VARCHAR | County code | `227` |
| `city` | TEXT | City name | `ROUND ROCK` |
| `layoff_count` | INTEGER | Employees affected (WARN only) | `500` |
| `revenue_decline_pct` | DECIMAL | YoY decline % (revenue only) | `-35.2` |
| `distress_date` | DATE | When signal detected | `2025-06-01` |
| `impact_date` | DATE | When layoff occurs (WARN only) | `2025-08-01` |
| `impact_tier` | TEXT | Severity classification | `high`, `medium`, `low` |
| `taxpayer_number` | TEXT | Business ID (revenue only) | `32062101541` |
| `location_number` | TEXT | Permit number (revenue only) | `MB200050302` |

**Impact Tier Classification:**

**WARN Notices:**
- **high**: ≥500 employees
- **medium**: 100-499 employees
- **low**: <100 employees

**Revenue Decline:**
- **high**: YoY decline ≥40%
- **medium**: YoY decline 30-40%
- **low**: YoY decline 20-30%

**Query Example:**
```sql
-- High-impact distress signals in last 6 months
SELECT
    signal_source,
    company_name,
    city,
    COALESCE(layoff_count::TEXT, revenue_decline_pct::TEXT || '%') AS impact,
    distress_date
FROM app.distress_signals
WHERE impact_tier = 'high'
  AND distress_date >= CURRENT_DATE - INTERVAL '6 months'
ORDER BY distress_date DESC;
```

---

## Data Lineage

### Signal Type Lineage

Each signal type has a specific data lineage path:

#### 1. new_formation Signal
```
raw.sales_tax_permits
    ↓ [Filter: outlet_number = '1']
    ↓ [Filter: permit_issue_date in last 12 months]
    ↓ [Filter: NOT home-based address]
    → app.cre_prospects (signal_type = 'new_formation')
```

#### 2. pre_opening Signal
```
raw.sales_tax_permits
    ↓ [Filter: opening_date IS NOT NULL]
    ↓ [Filter: opening_date > CURRENT_DATE]
    ↓ [Filter: days_to_opening between -30 and 180]
    → app.cre_prospects (signal_type = 'pre_opening')
```

#### 3. multi_location_expander Signal
```
raw.sales_tax_permits
    ↓ [Group by taxpayer_number]
    ↓ [Count outlets, filter COUNT(*) >= 2]
    ↓ [Filter: new outlet in last 12mo]
    → app.cre_prospects (signal_type = 'multi_location_expander')
    → app.expansion_tracker
```

#### 4. revenue_growth Signal
```
raw.beverage_receipts
    ↓ [Window: last 27 months for LAG(12)]
    ↓ [Calculate YoY growth using LAG()]
    ↓ [Filter: YoY growth >= 15%]
    ↓ [Filter: report_month in last 3 months]
    → app.cre_prospects (signal_type = 'revenue_growth')
    → app.revenue_trends (growth_tier = 'high')
```

#### 5. revenue_decline Signal
```
raw.beverage_receipts
    ↓ [Window: last 27 months for LAG(12)]
    ↓ [Calculate YoY growth using LAG()]
    ↓ [Filter: YoY growth <= -20%]
    ↓ [Filter: report_month in last 6 months]
    → app.cre_prospects (signal_type = 'revenue_decline')
    → app.distress_signals (signal_source = 'revenue_decline')
```

#### 6. warn_distress Signal
```
raw.warn_notices
    ↓ [Filter: notice_date in last 12 months]
    ↓ [Filter: county in target list]
    → app.distress_signals (signal_source = 'WARN')
```

---

## Refresh Patterns

### Refresh Strategies

**Materialized View Refresh Methods:**

1. **REFRESH MATERIALIZED VIEW** (blocks reads)
   ```sql
   REFRESH MATERIALIZED VIEW app.cre_prospects;
   ```
   - Fast (~1-2 seconds)
   - Blocks all queries during refresh
   - Use for dev/testing

2. **REFRESH MATERIALIZED VIEW CONCURRENTLY** (non-blocking)
   ```sql
   REFRESH MATERIALIZED VIEW CONCURRENTLY app.cre_prospects;
   ```
   - Slower (~2-3 seconds)
   - Allows queries during refresh
   - **Requires unique index** (already created)
   - Use for production

### Recommended Refresh Schedule

| View | Frequency | Reason | Script |
|------|-----------|--------|--------|
| `app.cre_prospects` | Daily | New permits issued daily | `refresh_app_views.py` |
| `app.formation_trends` | Daily | Monthly aggregation, fast query | `refresh_app_views.py` |
| `app.revenue_trends` | Monthly | Revenue reports monthly | `refresh_app_views.py` |
| `app.expansion_tracker` | Weekly | Expansion patterns slow-moving | `refresh_app_views.py` |
| `app.distress_signals` | Weekly | WARN notices irregular | `refresh_app_views.py` |

### Refresh Command

```bash
# Refresh all 5 views concurrently
python scripts/refresh_app_views.py

# Or manually in SQL
REFRESH MATERIALIZED VIEW CONCURRENTLY app.cre_prospects;
REFRESH MATERIALIZED VIEW CONCURRENTLY app.formation_trends;
REFRESH MATERIALIZED VIEW CONCURRENTLY app.revenue_trends;
REFRESH MATERIALIZED VIEW CONCURRENTLY app.expansion_tracker;
REFRESH MATERIALIZED VIEW CONCURRENTLY app.distress_signals;
```

---

## Query Examples

### Example 1: Daily Call List

Get top 50 prospects sorted by score:

```sql
SELECT
    business_name,
    location_city,
    signal_type,
    base_score,
    prospect_tier,
    days_to_opening,
    property_type_target,
    total_receipts,
    yoy_growth,
    cli_score
FROM app.cre_prospects
WHERE location_county = '227'  -- Travis County
  AND base_score >= 60
ORDER BY base_score DESC, days_to_opening ASC
LIMIT 50;
```

### Example 2: Market Trend Analysis

Monthly restaurant formations in Austin metro:

```sql
SELECT
    formation_month,
    SUM(CASE WHEN county = '227' THEN formation_count ELSE 0 END) AS travis,
    SUM(CASE WHEN county = '246' THEN formation_count ELSE 0 END) AS williamson,
    SUM(CASE WHEN county = '105' THEN formation_count ELSE 0 END) AS hays,
    SUM(formation_count) AS total_metro
FROM app.formation_trends
WHERE naics_2digit = '72'  -- Food/Accommodation
  AND formation_month >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY formation_month
ORDER BY formation_month DESC;
```

### Example 3: Expansion Velocity

Multi-location operators opening fastest:

```sql
SELECT
    business_name,
    total_locations,
    locations_last_12mo,
    avg_time_between_openings AS avg_days,
    counties_operated,
    latest_location_date
FROM app.expansion_tracker
WHERE expansion_rate = 'aggressive'
  AND primary_county IN ('227', '246', '105')
ORDER BY locations_last_12mo DESC, avg_time_between_openings ASC
LIMIT 20;
```

### Example 4: Revenue Performance

Top revenue generators with growth:

```sql
SELECT
    location_name,
    location_city,
    avg_monthly_receipts,
    yoy_growth,
    growth_tier
FROM app.revenue_trends
WHERE report_quarter = DATE_TRUNC('quarter', CURRENT_DATE - INTERVAL '3 months')
  AND county = '227'
  AND yoy_growth IS NOT NULL
ORDER BY avg_monthly_receipts DESC
LIMIT 25;
```

### Example 5: Distress Opportunities

Space coming available from layoffs/closures:

```sql
SELECT
    company_name,
    city,
    signal_source,
    CASE
        WHEN signal_source = 'WARN' THEN layoff_count::TEXT || ' employees'
        ELSE revenue_decline_pct::TEXT || '% decline'
    END AS impact,
    impact_tier,
    distress_date,
    impact_date
FROM app.distress_signals
WHERE county IN ('227', '246', '105')
  AND distress_date >= CURRENT_DATE - INTERVAL '6 months'
ORDER BY
    CASE impact_tier WHEN 'high' THEN 1 WHEN 'medium' THEN 2 ELSE 3 END,
    distress_date DESC;
```

---

## Data Quality Monitoring

### Key Metrics to Monitor

**Raw Data Quality:**
```sql
-- Check for NULL critical fields
SELECT
    COUNT(*) AS total,
    COUNT(outlet_permit_issue_date) AS has_date,
    COUNT(outlet_county_code) AS has_county,
    COUNT(outlet_naics_code) AS has_naics
FROM raw.sales_tax_permits
WHERE outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '30 days';

-- Check beverage data continuity
SELECT
    taxpayer_number,
    COUNT(DISTINCT report_month) AS months_reported,
    MIN(report_month) AS first_month,
    MAX(report_month) AS last_month
FROM raw.beverage_receipts
WHERE location_county = '227'
GROUP BY taxpayer_number
HAVING COUNT(DISTINCT report_month) >= 12
ORDER BY months_reported DESC
LIMIT 10;
```

**Materialized View Freshness:**
```sql
-- Check last refresh times
SELECT
    schemaname || '.' || matviewname AS view_name,
    pg_size_pretty(pg_total_relation_size(schemaname || '.' || matviewname)) AS size
FROM pg_matviews
WHERE schemaname = 'app'
ORDER BY matviewname;
```

---

## County Code Reference

Texas county codes used throughout the system:

| County Name | County Code | FIPS Code | MSA |
|-------------|-------------|-----------|-----|
| TRAVIS | 227 | 48453 | Austin-Round Rock |
| WILLIAMSON | 246 | 48491 | Austin-Round Rock |
| HAYS | 105 | 48209 | Austin-Round Rock |
| BELL | 014 | 48027 | Killeen-Temple |
| BURNET | 027 | 48053 | Austin-Round Rock |

**Important**: Always use county **codes** (227), not names (TRAVIS) when querying raw/app schemas.

---

## NAICS Code Reference

Common NAICS codes in CRE prospect data:

### 2-Digit Industry Groups

| Code | Industry | Property Type |
|------|----------|---------------|
| 44-45 | Retail Trade | Retail |
| 52 | Finance/Insurance | Office |
| 54 | Professional Services | Office |
| 62 | Health Care | Medical |
| 72 | Accommodation/Food | Restaurant/Bar |

### 6-Digit Detailed Industries

| Code | Description | Example Tenants |
|------|-------------|-----------------|
| 445110 | Supermarkets | H-E-B, Whole Foods |
| 448140 | Clothing Stores | Nordstrom, Gap |
| 621111 | Physicians Offices | Medical clinics |
| 722110 | Full-Service Restaurants | Pluckers, Chili's |
| 722410 | Bars/Drinking Places | Craft breweries |
| 722511 | Fast Food | Chipotle, McDonald's |

---

## Maintenance & Operations

### Daily Operations Checklist

**1. Data Loading (8:00 AM)**
```bash
# Load new permits from last 7 days
python scripts/load_from_2024.py --days 7

# Load beverage receipts if new month
python scripts/load_from_2024.py --beverage-only
```

**2. View Refresh (8:15 AM)**
```bash
# Refresh all materialized views
python scripts/refresh_app_views.py
```

**3. Data Quality Check (8:20 AM)**
```bash
# Verify record counts
python scripts/check_existing_data.py

# Check revenue signal integrity
python scripts/check_revenue_signals.py
```

**4. Export Prospects (8:30 AM)**
```bash
# Export top prospects for sales team
python scripts/export_top_prospects.py --min-score 60 --limit 100
```

### Monthly Operations Checklist

**First of Month:**
- Load complete beverage receipts for previous month
- Backfill any missing data
- Archive old exports
- Review data quality metrics

**Script:**
```bash
# Load last month's complete data
python scripts/load_from_2024.py --start-date 2025-12-01 --end-date 2025-12-31

# Full refresh
python scripts/refresh_app_views.py
```

---

## Troubleshooting

### Common Issues

**Issue**: Revenue signals showing 0
**Cause**: Insufficient historical data for YoY calculation
**Fix**: Ensure 27 months of beverage data loaded

**Issue**: Views returning stale data
**Cause**: Forgot to refresh after loading
**Fix**: Run `python scripts/refresh_app_views.py`

**Issue**: Duplicate records error
**Cause**: Unique constraint violation
**Fix**: Check for true duplicates, adjust constraints

**Issue**: County filter returns 0 records
**Cause**: Using county name instead of code
**Fix**: Use `'227'` not `'TRAVIS'`

---

## Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2026-01-25 | Initial data catalog creation |
| | | - 5 materialized views documented |
| | | - 594 prospects in system |
| | | - Revenue signals activated |

---

## Contact & Support

**Data Governance**: See project README for contributors
**Schema Changes**: All changes must update this catalog
**Questions**: File GitHub issue with `[data-catalog]` tag
