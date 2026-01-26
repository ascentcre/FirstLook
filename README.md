# FirstLook - Texas CRE Intelligence Platform

FirstLook is a commercial real estate intelligence platform that helps brokers in Texas identify high-value leads by tracking business openings, expansions, revenue trends, and pre-opening signals from Texas state data. The platform combines multiple data sources—Sales Tax Permits, Mixed Beverage Receipts, Franchise Tax Status, TABC Pending Applications, and Economic Indicators—to surface businesses that need commercial space before they secure sites.

**Core Value Proposition**: Reach prospects 30-90 days before they commit to a lease by identifying business formations, liquor license applications, expansion signals, revenue growth, and economic opportunity zones.

## 🚀 Quick Start

```bash
# 1. Clone and setup environment
git clone <repository-url>
cd FirstLook
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

# 2. Configure environment (see .env.example)
cp .env.example .env
# Edit .env with your database and API credentials

# 3. Set up database schemas
python scripts/apply_raw_schema.py
python scripts/apply_mvp_schema.py
python scripts/apply_tabc_schema.py
python scripts/apply_economic_schema.py

# 4. Load initial data (2024 baseline)
python scripts/load_from_2024.py
python scripts/load_tabc_applications.py --days-back 90
python scripts/load_economic_data.py --months-back 12

# 5. Start the application
uvicorn api.main:app --reload  # Backend: http://localhost:8000
cd frontend && npm install && npm run dev  # Frontend: http://localhost:3000
```

See [MVP Setup Guide](docs/MVP_SETUP_GUIDE.md) for detailed setup instructions.

## Key Features

### 1. Pre-Opening Lead Detection (TABC Integration)
- **TABC Pending Applications**: Identify businesses applying for liquor licenses before they open
- **License Type Intelligence**: Prioritize full-service restaurants (MB/RM) over beer/wine (BG/FB)
- **Recency Scoring**: Hot leads from last 7-30 days get highest priority
- **Market Context**: Cross-reference with Commercial Lag Index for high-opportunity markets
- **Pipeline**: 72 active prospects across Travis & Williamson counties (as of Jan 2026)

### 2. Commercial Lag Index (Economic Intelligence)
- **Market Heat Scoring**: Identify counties where residential construction outpaces commercial (future CRE demand)
- **Multi-Source Analysis**: Census building permits, FRED GDP data, BLS employment trends
- **County-Level Indicators**: Track CLI by county and month to spot emerging markets
- **High-Opportunity Zones**: CLI ≥ 5.0 indicates strong residential growth without commercial supply response
- **Lead Enrichment**: Automatically links permits to market conditions for context-aware scoring

### 3. Golden Window Detection
- **30-90 Day Window**: Identify businesses opening soon but no address secured yet
- **Time Urgency Scoring**: Closer to opening = higher score (up to 25 points)
- **Site Selection Support**: Reach prospects before they commit to a lease
- **New Entrants**: First-time operators need guidance (flag outlet_number = "00001")

### 4. Expansion Tracking
- **Multi-Unit Operators**: Detect businesses opening 2nd, 3rd, 4th+ locations
- **Growth Patterns**: Identify chains expanding into Texas markets
- **Speed to Market**: Experienced operators move faster, need quick responses
- **Bonus Scoring**: Expansion signal adds 0-10 points to lead score

### 5. Revenue Intelligence (Hospitality Focus)
- **Rocket Ships**: 15%+ month-over-month growth for 3 consecutive months
- **Distressed Properties**: 20%+ MoM decline or 40%+ YoY decline
- **Monthly Tracking**: Monitor 500+ venues with beverage receipts
- **Revenue Analytics**: Track liquor, wine, and beer sales separately
- **Trend Detection**: Quarterly and annual growth patterns

### 6. Owner-Occupancy Classification
- **CAD Cross-Reference**: Identify tenant vs. owner-occupied properties
- **Pipeline Routing**: Tenants → Leases, Owners → Sales & Acquisitions
- **Investment Opportunities**: Flag distressed owner-occupied properties
- **Data Source**: County appraisal district records

### 7. Lead Scoring & Routing
- **0-100 Point System**: Multi-factor scoring (timing, property type, revenue, market heat, tenant status)
- **Automatic Routing**: Leases pipeline, Sales & Acquisitions pipeline, Needs Review queue
- **Tier Assignment**: A-tier (≥70), B-tier (≥50), C-tier (<50) for prioritization
- **HubSpot Integration**: One-click CRM sync with custom properties

### 8. Learning Loop (MVP Feature)
- **Call Logging**: Track outcomes (connected, voicemail, wrong number, etc.)
- **Conversion Analytics**: See which lead types/statuses/NAICS codes convert best
- **Feedback Loop**: Adjust scoring weights based on actual results
- **Dashboard**: Real-time stats on conversion rates by segment

## Tech Stack

### Backend
- **Language**: Python 3.10+
- **API Framework**: FastAPI with Uvicorn
- **Database**: PostgreSQL (via Supabase)
  - **ORM/Query Builder**: SQLAlchemy 2.0
  - **Database Driver**: psycopg 3
- **Data Processing**: 
  - pandas for data manipulation
  - numpy for numerical operations
- **API Clients**: 
  - requests for HTTP requests to Texas ODP (Socrata API)
  - HubSpot API client (for CRM integration)
- **Data Validation**: Pydantic 2.9

### Frontend
- **Framework**: Next.js 14 (React 18)
- **Language**: TypeScript
- **UI**: React components with server-side rendering

### Data Sources
- **Texas Open Data Portal** (Socrata API)
  - Sales Tax Permits (`jrea-zgmq`) - New business registrations
  - Mixed Beverage Receipts (`naix-2893`) - Monthly revenue data
  - Franchise Tax Status (`9cir-efmm`) - Business formations
  - TABC Pending Applications (`c83s-e7fx`) - Pre-opening liquor license applications
- **Economic Data APIs**
  - **Census Building Permits API**: County-level construction permits
  - **FRED (Federal Reserve)**: Austin MSA GDP, unemployment, housing prices, TX permits
  - **BLS (Bureau of Labor Statistics)**: County employment levels, MSA unemployment rates
- **HubSpot CRM**: Deal sync, contact enrichment, pipeline automation
- **County Appraisal Districts**: Owner-occupancy classification (CAD data)

### Infrastructure & Tools
- **Database Hosting**: Supabase (PostgreSQL)
- **Environment Management**: python-dotenv
- **Text Processing**: fuzzywuzzy (for fuzzy string matching)
- **CLI Tools**: typer, rich (for enhanced command-line interfaces)
- **Visualization**: Looker Studio (Google Data Studio) compatible

### Development Tools
- **Package Management**: pip (Python), npm (Node.js)
- **Type Checking**: TypeScript, Pydantic type validation
- **Code Quality**: Python linting, TypeScript linting

## Architecture Overview

### Three-Layer Database Schema

FirstLook uses a **layered ETL pipeline** with distinct schemas for data quality and auditability:

```
Texas ODP + Economic APIs (Census, FRED, BLS, TABC)
    ↓
raw.* schema (Load Layer - immutable, idempotent)
    ├── raw.sales_tax_permits
    ├── raw.beverage_receipts
    ├── raw.franchise_tax_status
    ├── raw.tabc_pending_applications (NEW)
    ├── raw.census_building_permits (NEW)
    ├── raw.fred_economic_indicators (NEW)
    └── raw.bls_employment_data (NEW)
    ↓
core.* schema (Transformation/Enrichment Layer)
    ├── sales_tax_permits (scored, statuses, enhancements)
    ├── mixed_beverage_receipts (revenue analytics)
    ├── tabc_prospects (scored pending applications) (NEW)
    ├── market_indicators (Commercial Lag Index by county/month) (NEW)
    └── economic_signals (links permits to market conditions) (NEW)
    ↓
app.* schema (Application Layer - materialized views)
    ├── daily_call_list (read-only for frontend)
    ├── cre_prospects (unified view: TABC + sales tax + signals)
    ├── market_dashboard (CLI trends, high-opportunity markets) (NEW)
    └── call_log (user interactions for learning loop)
```

**Key Principles**:
- Raw data is **never overwritten** (audit trail with socrata_id as primary key)
- Enrichment happens in **core schema** (scoring, classification, analytics)
- Frontend reads from **optimized materialized views** in app schema
- All ETL is **idempotent** (safe to re-run without duplicates)

### Service Layer Architecture

The `services/` directory contains core business logic:

| Service | Purpose | Key Methods |
|---------|---------|------------|
| **RawDataLoader** | ETL into raw.* schema | `load_sales_tax_permits()`, `load_beverage_receipts()` |
| **EconomicDataLoader** | ETL for economic data | `load_building_permits()`, `load_fred_indicators()`, `load_bls_employment()` |
| **TABCEnricher** | Process TABC applications | `enrich_tabc_prospects()`, `calculate_tabc_scores()` |
| **LeadDetector** | Transforms raw → core | `process_sales_tax_permits()`, `detect_expansions()`, `calculate_revenue_analytics()` |
| **EconomicCalculator** | Calculate CLI | `calculate_market_indicators()`, `link_economic_signals_to_leads()` |
| **LeadScorer** | Calculate lead quality (0-100) | `calculate_score()`, `determine_status()` |
| **PipelineRouter** | Route to HubSpot pipelines | `determine_pipeline()`, `route_leads()` |
| **HubSpotExporter** | Sync to HubSpot CRM | `sync_leads_to_hubspot()`, `create_or_update_deal()` |

### Lead Scoring System (0-100 points)

**Sales Tax Permit Leads**:
- **Time Urgency** (0-25 pts): `25 - min(days_until_opening / 3.6, 25)` - Golden Window is 30-90 days
- **Property Type** (5-20 pts): Retail (20) > Office/Medical (15) > Industrial (10)
- **Revenue Potential** (0-15 pts): `min(monthly_revenue / $10,000, 1) * 15` from beverage receipts
- **Market Heat** (0-15 pts): Economic opportunity from Commercial Lag Index (CLI percentile + absolute value + employment)
- **Tenant Status** (0-15 pts): Confirmed tenant (15), Unknown (5), Owner (0)
- **Expansion Signal** (0-10 pts): Multi-unit operators get bonus points
- **Home-Based Penalty** (0-5 pts): Service businesses in residential areas

**TABC Prospect Leads** (0-30 points, expandable to 45):
- **License Type Score** (0-10 pts): MB/RM (full liquor) = 10, BG/FB (beer/wine) = 7, P/PE (package) = 5
- **Recency Score** (0-20 pts): ≤7 days = 20, ≤30 days = 15, ≤60 days = 10, ≤90 days = 5
- **Market Heat Score** (0-15 pts): CLI-based scoring (currently disabled, planned for Phase 2)

### Pipeline Routing Logic

**LEASES Pipeline** (space-seeking signal):
- Confirmed tenants (`is_tenant = true`)
- Golden Window leads (30-90 days to opening)
- New Entrants, Expansions, Rocket Ships

**SALES & ACQUISITIONS Pipeline** (ownership signal):
- Owner-occupied businesses (`is_tenant = false`)
- Distressed businesses (tenant or owner)
- High-value owner properties (score ≥ 60)

**NEEDS REVIEW Pipeline** (ambiguous):
- Unknown tenant status
- Low occupancy confidence (< 0.5)
- Under Review designation

**FILTERED OUT** (skipped):
- Home-based businesses
- Low quality leads (score < 30)

## Daily Workflow

### Morning Routine (15 minutes)

1. **Refresh Data** (automated or manual):
   ```bash
   python scripts/load_tabc_applications.py --days-back 7 --refresh-views
   python scripts/load_economic_data.py --months-back 1  # Monthly refresh
   ```

2. **Review Dashboard**: http://localhost:3000
   - Check `app.daily_call_list` for top 20-50 prioritized leads
   - Review TABC prospects: A-tier (≥25 pts) and B-tier (≥15 pts)
   - Check market dashboard for high-opportunity counties (CLI ≥ 5.0)

3. **Export & Route**:
   ```bash
   # Sync to HubSpot (Leases + Sales pipelines)
   python cli/hubspot_sync.py all --limit 50 --min-score 60

   # Or export specific pipeline
   python cli/hubspot_sync.py leases --counties TRAVIS,WILLIAMSON
   ```

4. **Call & Log**: Use frontend to log call outcomes (learning loop)

5. **Review Stats**: Check conversion analytics by status/NAICS/timing

## Lead Status Categories

| Status | Definition | CRE Opportunity | Pipeline |
|--------|-----------|-----------------|----------|
| **🟢 Golden Window** | 30-90 days to opening, no address yet | Tenant rep before they commit | Leases |
| **🔵 New Entrant** | First outlet (outlet_number = "00001") | Guide site selection process | Leases |
| **🚀 Expansion** | Multi-unit operator opening new location | Speed and scale discussion | Leases |
| **📈 Rocket Ship** | 15%+ MoM growth for 3 consecutive months | Premium space for growth | Leases |
| **⚠️ Distressed** | 20%+ MoM decline or 40%+ YoY decline | Negotiate rent, flexible terms | Sales (if owner) |
| **🏢 Owner-Occupied** | Business owns property (`is_tenant = false`) | Sales/acquisition discussion | Sales & Acquisitions |
| **🔍 Under Review** | Unclassified, needs manual judgment | Manual evaluation required | Needs Review |
| **🥃 TABC Pending** | Pre-opening liquor license application | Reach before site secured | Leases |

## Common Commands

### Running the Application

```bash
# Start API server (default: http://localhost:8000)
uvicorn api.main:app --reload

# Start frontend (default: http://localhost:3000)
cd frontend
npm install
npm run dev

# Frontend production build
cd frontend
npm run build
npm start
```

### Database Schema Setup

```bash
# Apply raw schema (creates raw.* tables)
python scripts/apply_raw_schema.py

# Migrate to add socrata_id as primary key
python scripts/migrate_add_socrata_id.py

# Apply MVP schema (creates app.* tables and views)
python scripts/apply_mvp_schema.py

# Apply TABC schema (creates core.tabc_prospects)
python scripts/apply_tabc_schema.py

# Apply economic schema (creates market_indicators, economic_signals)
python scripts/apply_economic_schema.py
```

### Data Loading

#### Initial Data Load (Recommended for Setup)

```bash
# Load all core data from 2024-01-01 (Sales Tax, Beverage, Franchise Tax)
python scripts/load_from_2024.py

# Check loading progress
python scripts/check_progress_2024.py
```

#### Individual Data Type Loading

```bash
# Load Sales Tax Permits
python scripts/load_sales_tax_permits.py --start-date 2024-01-01 --end-date 2024-12-31

# Load Mixed Beverage Receipts (for revenue analytics)
python scripts/load_beverage_receipts.py --start-date 2024-01-01 --end-date 2024-12-31

# Load Franchise Tax Status
python scripts/load_franchise_tax.py --start-date 2024-01-01 --end-date 2024-12-31
```

#### TABC Pending Applications (Pre-Opening Leads)

```bash
# Load recent TABC applications (last 90 days)
python scripts/load_tabc_applications.py --days-back 90 --refresh-views

# Daily incremental load (recommended for scheduling)
python scripts/load_tabc_applications.py --days-back 7 --refresh-views

# Historical backfill (180 days for complete pipeline)
python scripts/load_tabc_applications.py --days-back 180

# Load specific counties only
python scripts/load_tabc_applications.py --counties TRAVIS,WILLIAMSON

# Test raw loading only (skip enrichment)
python scripts/load_tabc_applications.py --days-back 30 --skip-enrichment
```

#### Economic Data & Commercial Lag Index

```bash
# Load economic data for recent months (recommended: 12-24 months)
python scripts/load_economic_data.py --months-back 12

# Load with specific date range
python scripts/load_economic_data.py --start-date 2024-01-01 --end-date 2024-12-31

# Skip specific data sources if needed
python scripts/load_economic_data.py --months-back 12 --skip-census
python scripts/load_economic_data.py --months-back 12 --skip-fred --skip-bls

# Historical backfill (2015-present, yearly chunks)
python scripts/backfill_economic_data.py --start-year 2020
python scripts/backfill_economic_data.py --start-year 2015 --end-year 2024

# Recalculate Commercial Lag Index from existing raw data
python scripts/calculate_commercial_lag_index.py --months-back 24
python scripts/calculate_commercial_lag_index.py --county TRAVIS --months-back 12
python scripts/calculate_commercial_lag_index.py --link-leads --refresh-dashboard
```

#### Historical Backfill (Optional)

```bash
# Backfill all data types from 2015 to present (chunked by year)
python scripts/backfill_raw_data.py --data-type all --start-year 2015

# Or backfill specific data types
python scripts/backfill_raw_data.py --data-type beverage --start-year 2020
python scripts/backfill_raw_data.py --data-type sales_tax --start-year 2020
python scripts/backfill_raw_data.py --data-type franchise --start-year 2020
```

### Lead Processing & Routing

```bash
# Import leads from Texas Open Data Portal
python scripts/import_leads.py --days 7  # Last 7 days

# Route leads to HubSpot pipelines
python cli/review.py route
python cli/review.py route 100  # Limit to 100 leads

# Review ambiguous leads manually
python cli/review.py review 20

# Check pipeline statistics
python cli/review.py stats
```

### HubSpot Integration

```bash
# Sync all pipelines (Leases + Sales & Acquisitions)
python cli/hubspot_sync.py all --limit 50 --min-score 60

# Sync specific pipeline
python cli/hubspot_sync.py leases --limit 100 --min-score 60
python cli/hubspot_sync.py sales --limit 50 --min-score 65

# Filter by counties
python cli/hubspot_sync.py all --counties TRAVIS,WILLIAMSON
```

**HubSpot Custom Properties** (create in Settings → Properties → Contact):
- `firstlook_taxpayer_number` (Single-line text)
- `firstlook_naics_code` (Single-line text)
- `firstlook_property_type` (Dropdown: Retail, Office, Industrial, Medical)
- `firstlook_opening_date` (Date)
- `firstlook_lead_score` (Number)
- `firstlook_status` (Dropdown: Golden Window, New Entrant, Expansion, Rocket Ship, Distressed)
- `firstlook_mom_growth_rate` (Number)

### Database Queries

#### View TABC Prospects

```sql
-- View TABC prospects in unified view
SELECT * FROM app.cre_prospects
WHERE signal_type = 'tabc_pending'
ORDER BY lead_score DESC LIMIT 20;

-- Check scoring distribution by tier
SELECT prospect_tier, COUNT(*) as count,
       ROUND(AVG(total_prospect_score), 2) as avg_score,
       ROUND(AVG(license_type_score), 2) as avg_license,
       ROUND(AVG(recency_score), 2) as avg_recency,
       ROUND(AVG(market_heat_score), 2) as avg_market
FROM core.tabc_prospects
GROUP BY prospect_tier ORDER BY prospect_tier;

-- High-value prospects in Travis County
SELECT trade_name, city, license_category,
       days_since_submission, total_prospect_score, prospect_tier
FROM core.tabc_prospects
WHERE county = 'TRAVIS'
  AND prospect_tier IN ('A', 'B')
  AND submission_date >= CURRENT_DATE - INTERVAL '90 days'
ORDER BY total_prospect_score DESC;
```

#### Market Conditions & Commercial Lag Index

```sql
-- High-opportunity markets (CLI >= 5.0)
SELECT * FROM app.market_dashboard
WHERE high_opportunity_flag = true
ORDER BY cli_3month_avg DESC;

-- Market indicators by county
SELECT * FROM core.market_indicators
WHERE county_name = 'TRAVIS'
ORDER BY report_month DESC LIMIT 12;

-- Leads with economic context
SELECT * FROM core.economic_signals
ORDER BY market_heat_score DESC LIMIT 20;
```

### Testing & Linting

```bash
# Frontend linting
cd frontend
npm run lint

# Frontend type checking
cd frontend
npx tsc --noEmit
```

### Database Maintenance

```bash
# Analyze duplicate records (read-only)
python scripts/analyze_duplicates.py

# Preview deduplication (dry-run, no changes)
python scripts/dedupe_database.py --dry-run

# Execute deduplication (WARNING: deletes duplicates)
python scripts/dedupe_database.py --execute

# After deduplication, refresh materialized views
# Run this SQL: SELECT core.refresh_leads();
```

See [docs/DEDUPLICATION_GUIDE.md](docs/DEDUPLICATION_GUIDE.md) for detailed information.

## Environment Configuration

Create `.env` file in project root (see `.env.example`):

```bash
# Database (Supabase)
DATABASE_URL=postgresql://user:password@host:port/database

# Texas Open Data Portal
TEXAS_ODP_APP_TOKEN=your_app_token_here  # Optional but recommended

# Economic Data APIs
CENSUS_API_KEY=your_census_api_key_here
FRED_API_KEY=your_fred_api_key_here
BLS_API_KEY=your_bls_api_key_here  # Optional but increases rate limits

# HubSpot (for CRM sync)
HUBSPOT_API_KEY=your_hubspot_api_key_here

# Target Counties (comma-separated)
TARGET_COUNTIES=TRAVIS,WILLIAMSON,HAYS

# Lead Scoring Thresholds
MIN_LEAD_SCORE=30  # Minimum score for processing
HUBSPOT_SYNC_MIN_SCORE=60  # Minimum score for HubSpot sync

# Economic Data Configuration
ECONOMIC_DATA_LOOKBACK_MONTHS=24  # Default: 24 months
CLI_HIGH_THRESHOLD=5.0  # CLI >= 5.0 indicates high opportunity
```

## Data Sources & API Details

### Texas Open Data Portal (Socrata)
- **Sales Tax Permits**: `https://data.texas.gov/resource/jrea-zgmq.json`
- **Mixed Beverage Receipts**: `https://data.texas.gov/resource/naix-2893.json`
- **Franchise Tax Status**: `https://data.texas.gov/resource/9cir-efmm.json`
- **TABC Pending Applications**: `https://data.texas.gov/resource/c83s-e7fx.json`
- **API Limits**: 1000 records per request, rate limits apply (app token recommended)

### Economic Data APIs

**Census Building Permits API**
- **Endpoint**: `https://api.census.gov/data`
- **Dataset**: Building Permits Survey (BPS)
- **Rate Limits**: 500 requests/day
- **Note**: County-level data has limited availability

**FRED (Federal Reserve Economic Data)**
- **Endpoint**: `https://api.stlouisfed.org/fred`
- **Series**: Austin MSA GDP, unemployment, TX housing permits, median home prices
- **Rate Limits**: 120 requests/minute
- **Documentation**: https://fred.stlouisfed.org/docs/api/fred/

**BLS (Bureau of Labor Statistics)**
- **Endpoint**: `https://api.bls.gov/publicAPI/v2`
- **Series**: County employment levels, unemployment rates by MSA
- **Rate Limits**: 500 requests/day (STRICT - use yearly fetches)
- **Documentation**: https://www.bls.gov/developers/

**HubSpot CRM**
- **API Version**: v3
- **Batch Limits**: 100 contacts/deals per batch
- **Rate Limits**: 100 requests/10 seconds (system uses 90 for safety)

## Revenue Analytics

### Month-over-Month (MoM) & Quarter-over-Quarter (QoQ) Tracking

The `raw.beverage_receipts` table contains monthly revenue data that can be analyzed for trends:

- **MoM Growth**: Compare revenue from one month to the previous month
- **QoQ Growth**: Compare quarterly revenue totals (Q1, Q2, Q3, Q4)
- **Data Availability**: Monthly data points stored with `report_month` (DATE) and `total_receipts` (DECIMAL)

**Data Structure:**
- `taxpayer_number` - Business identifier (join key with other tables)
- `report_month` - Monthly data point (DATE format)
- `total_receipts` - Monthly revenue amount
- `liquor_receipts`, `wine_receipts`, `beer_receipts` - Revenue breakdowns
- Location fields (city, county, state, address)

**For Looker Studio Visualization:**
The raw data in `raw.beverage_receipts` can be queried directly. Create SQL views or use calculated fields in Looker Studio to compute:
- MoM growth: `((current_month - previous_month) / previous_month) * 100`
- QoQ growth: Aggregate by quarter, then compare quarters

**Example Query:**
```sql
-- Monthly revenue with MoM comparison
SELECT 
    taxpayer_number,
    report_month,
    total_receipts,
    LAG(total_receipts) OVER (
        PARTITION BY taxpayer_number 
        ORDER BY report_month
    ) AS prev_month_revenue,
    ((total_receipts - LAG(total_receipts) OVER (
        PARTITION BY taxpayer_number 
        ORDER BY report_month
    )) / LAG(total_receipts) OVER (
        PARTITION BY taxpayer_number 
        ORDER BY report_month
    )) * 100 AS mom_growth_rate
FROM raw.beverage_receipts
ORDER BY taxpayer_number, report_month;
```

## Key Development Patterns

### 1. Database Connection Pattern
Always use the context manager for database connections:
```python
from config.database import Database

db = Database()
with db.get_connection() as conn:
    with conn.cursor() as cur:
        cur.execute("SELECT ...")
        results = cur.fetchall()
    conn.commit()  # Auto-commit on success, rollback on error
```

### 2. Idempotent Data Loading
Raw data loading uses `ON CONFLICT DO NOTHING` with `socrata_id` as primary key:
```sql
INSERT INTO raw.sales_tax_permits (socrata_id, ...)
VALUES (...)
ON CONFLICT (socrata_id) DO NOTHING;
```
This ensures data can be safely re-loaded without duplicates.

### 3. Paginated API Fetching
Texas ODP API uses pagination (1000 records per batch):
```python
def fetch_sales_tax_permits(start_date, end_date):
    offset = 0
    while True:
        params = {"$limit": 1000, "$offset": offset, ...}
        response = requests.get(endpoint, params=params)
        data = response.json()
        if not data:
            break
        yield data
        offset += 1000
```

### 4. Lead Enrichment Pipeline
Processing happens in stages:
1. Load raw data → `raw.sales_tax_permits`
2. Enrich with scoring → `LeadScorer.calculate_score()`
3. Detect patterns → `LeadDetector.detect_expansions()`
4. Match to CAD data → `CADMatcher.match_permits_to_cad()`
5. Route to pipelines → `PipelineRouter.route_leads()`
6. Sync to HubSpot → `HubSpotExporter.sync_leads_to_hubspot()`

### 5. Multi-Signal Lead Detection
Leads are enriched from multiple data sources:
- **Sales tax permits**: New businesses, NAICS filtering
- **Beverage receipts**: Revenue trends, growth/distress signals
- **Franchise tax**: Office tenant pipeline
- **TABC applications**: Pre-opening liquor license signals
- **Economic indicators**: Market heat from Commercial Lag Index
- **CAD property records**: Owner-occupancy detection

Each signal independently contributes to status/score.

### 6. Learning Loop (MVP Feature)
Call logs feed back into the system:
- User logs call outcomes via `CallLogModal`
- Data stored in `app.call_log` table
- Stats endpoint calculates conversion rates by status/timing/industry
- Future: Adjust scoring weights based on actual conversion data

## Common Pitfalls to Avoid

1. **Don't bypass the layered schema**: Always load to `raw.*` first, then enrich in `core.*`
2. **Don't skip idempotent checks**: Use `socrata_id` for deduplication
3. **Don't hardcode counties/thresholds**: Use `config/settings.py`
4. **Don't ignore rate limits**: HubSpot API has strict limits (90 req/10s), BLS is 500/day
5. **Don't fetch without date filters**: Texas ODP datasets are massive (millions of records)
6. **Don't modify raw data**: Raw tables are immutable audit trail

## Documentation

For deeper dives into specific topics:
- [CLAUDE.md](CLAUDE.md) - Developer guide and AI assistant instructions
- [docs/WORKFLOW_AND_PROCESSES.md](docs/WORKFLOW_AND_PROCESSES.md) - Complete data flow documentation
- [docs/PIPELINE_ROUTING.md](docs/PIPELINE_ROUTING.md) - Detailed routing rules
- [docs/MVP_SETUP_GUIDE.md](docs/MVP_SETUP_GUIDE.md) - MVP setup instructions
- [docs/HUBSPOT_SYNC_USAGE.md](docs/HUBSPOT_SYNC_USAGE.md) - HubSpot sync commands and options
- [docs/DEDUPLICATION_GUIDE.md](docs/DEDUPLICATION_GUIDE.md) - Database deduplication procedures
- [TABC_IMPLEMENTATION_SUMMARY.md](TABC_IMPLEMENTATION_SUMMARY.md) - TABC feature implementation details

## Project Status

**Current Version**: 2.0 (January 2026)

**Recent Features**:
- ✅ TABC Pending Applications integration (72 prospects, Travis & Williamson counties)
- ✅ Economic Data & Commercial Lag Index (Census, FRED, BLS APIs)
- ✅ Market dashboard for high-opportunity zones (CLI ≥ 5.0)
- ✅ Three-layer database architecture (raw, core, app schemas)
- ✅ Pipeline routing automation (Leases, Sales & Acquisitions, Needs Review)
- ✅ Lead scoring system (0-100 points, multi-signal)
- ✅ HubSpot CRM integration with batch sync
- ✅ MVP daily call list with learning loop

**Roadmap**:
- Phase 2: TABC Economic Signals Integration (market heat scoring for TABC leads)
- Phase 3: Geocoding for radius-based site selection
- Phase 4: Advanced analytics (predictive modeling, conversion optimization)
- Phase 5: Multi-market expansion (Houston, Dallas, San Antonio)

## Support & Contribution

**Issues**: Report bugs or request features at [GitHub Issues](https://github.com/yourusername/FirstLook/issues)

**Contact**: For questions or collaboration, email your-email@example.com

**License**: [Add your license information here]
