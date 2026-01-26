# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

FirstLook is a Texas CRE (Commercial Real Estate) Intelligence Platform that helps brokers identify high-value leads by tracking business openings, expansions, and revenue trends from Texas state data. The system analyzes Sales Tax Permits, Mixed Beverage Receipts, and Franchise Tax Status to surface businesses that need commercial space.

**Tech Stack**: Python 3.10+ (FastAPI, SQLAlchemy), PostgreSQL (Supabase), Next.js 14 (TypeScript/React)

## Common Commands

### Development Setup
```bash
# Backend setup
python -m venv venv
venv\Scripts\activate  # Windows
source venv/bin/activate  # Linux/Mac
pip install -r requirements.txt

# Frontend setup
cd frontend
npm install

# Database schema setup (MVP)
python scripts/apply_mvp_schema.py
```

### Running the Application
```bash
# Start API server (default: http://localhost:8000)
uvicorn api.main:app --reload

# Start frontend (default: http://localhost:3000)
cd frontend
npm run dev

# Frontend production build
cd frontend
npm run build
npm start
```

### Data Loading
```bash
# Load all data from 2024-01-01 (recommended for initial setup)
python scripts/load_from_2024.py

# Load specific data types with date ranges
python scripts/load_sales_tax_permits.py --start-date 2024-01-01 --end-date 2024-12-31
python scripts/load_beverage_receipts.py --start-date 2024-01-01 --end-date 2024-12-31
python scripts/load_franchise_tax.py --start-date 2024-01-01 --end-date 2024-12-31

# Check loading progress
python scripts/check_progress_2024.py

# Historical backfill (2015-present, chunked by year)
python scripts/backfill_raw_data.py --data-type all --start-year 2015
python scripts/backfill_raw_data.py --data-type beverage --start-year 2020
```

### Economic Data & Commercial Lag Index
```bash
# Initial setup: Apply economic data schema
python scripts/apply_economic_schema.py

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

# View market conditions (SQL queries)
# High-opportunity markets (CLI >= 5.0)
SELECT * FROM app.market_dashboard
WHERE high_opportunity_flag = true
ORDER BY cli_3month_avg DESC;

# Market indicators by county
SELECT * FROM core.market_indicators
WHERE county_name = 'TRAVIS'
ORDER BY report_month DESC LIMIT 12;

# Leads with economic context
SELECT * FROM core.economic_signals
ORDER BY market_heat_score DESC LIMIT 20;
```

### Database Migrations
```bash
# Apply raw schema (creates raw.* tables)
python scripts/apply_raw_schema.py

# Migrate to add socrata_id as primary key
python scripts/migrate_add_socrata_id.py

# Apply MVP schema (creates app.* tables and views)
python scripts/apply_mvp_schema.py
```

### TABC Pending Applications (Pre-Opening Leads)
```bash
# Initial setup: Apply core TABC schema
python scripts/apply_tabc_schema.py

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

# View TABC prospects in unified view
SELECT * FROM app.cre_prospects
WHERE signal_type = 'tabc_pending'
ORDER BY lead_score DESC LIMIT 20;

# Check scoring distribution by tier
SELECT prospect_tier, COUNT(*) as count,
       ROUND(AVG(total_prospect_score), 2) as avg_score,
       ROUND(AVG(license_type_score), 2) as avg_license,
       ROUND(AVG(recency_score), 2) as avg_recency,
       ROUND(AVG(market_heat_score), 2) as avg_market
FROM core.tabc_prospects
GROUP BY prospect_tier ORDER BY prospect_tier;

# Analyze TABC trends by county and license type
SELECT county, license_category, COUNT(*),
       AVG(total_prospect_score) as avg_score
FROM core.tabc_prospects
WHERE submission_date >= CURRENT_DATE - INTERVAL '6 months'
GROUP BY county, license_category
ORDER BY county, COUNT(*) DESC;

# High-value prospects in Travis County
SELECT trade_name, city, license_category,
       days_since_submission, total_prospect_score, prospect_tier
FROM core.tabc_prospects
WHERE county = 'TRAVIS'
  AND prospect_tier IN ('A', 'B')
  AND submission_date >= CURRENT_DATE - INTERVAL '90 days'
ORDER BY total_prospect_score DESC;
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

## Architecture Overview

### Three-Layer Database Schema

FirstLook uses a **layered ETL pipeline** with three distinct schemas:

```
Texas Open Data Portal (Socrata API) + Economic Data APIs (Census, FRED, BLS)
    ↓
raw.* schema (Load Layer - immutable, idempotent)
    ├── raw.sales_tax_permits
    ├── raw.beverage_receipts
    ├── raw.franchise_tax_status
    ├── raw.census_building_permits
    ├── raw.fred_economic_indicators
    └── raw.bls_employment_data
    ↓
core.* schema (Transformation/Enrichment Layer)
    ├── sales_tax_permits (scored, statuses, enhancements)
    ├── mixed_beverage_receipts (revenue analytics)
    ├── market_indicators (Commercial Lag Index by county/month)
    └── economic_signals (links permits to market conditions)
    ↓
app.* schema (Application Layer - materialized views)
    ├── daily_call_list (read-only for frontend)
    ├── market_dashboard (CLI trends, high-opportunity markets)
    └── call_log (user interactions for learning loop)
```

**Key Pattern**: Raw data is never overwritten (audit trail), enrichment happens in core schema, frontend reads from optimized materialized views.

### Service Layer Architecture

The `services/` directory contains core business logic:

| Service | Purpose | Key Methods |
|---------|---------|------------|
| **RawDataLoader** | ETL into raw.* schema | `load_sales_tax_permits()`, `load_beverage_receipts()` |
| **EconomicDataLoader** | ETL for economic data | `load_building_permits()`, `load_fred_indicators()`, `load_bls_employment()` |
| **LeadDetector** | Transforms raw → core, detects patterns | `process_sales_tax_permits()`, `detect_expansions()`, `calculate_revenue_analytics()` |
| **EconomicCalculator** | Calculates CLI and market indicators | `calculate_market_indicators()`, `link_economic_signals_to_leads()` |
| **LeadScorer** | Calculates lead quality (0-100) | `calculate_score()`, `determine_status()` |
| **PipelineRouter** | Routes to HubSpot pipelines | `determine_pipeline()`, `route_leads()` |
| **HubSpotExporter** | Syncs to HubSpot CRM | `sync_leads_to_hubspot()`, `create_or_update_deal()` |

### Lead Scoring System (0-100 points)

Leads are scored based on multiple signals:

- **Time Urgency (0-25 pts)**: Closer to opening date = higher score
  - Formula: `25 - min(days_until_opening / 3.6, 25)`
  - Golden Window is 30-90 days before opening
- **Property Type (5-20 pts)**: Retail (20) > Office/Medical (15) > Industrial (10)
- **Revenue Potential (0-15 pts)**: Based on beverage receipts if available
  - Formula: `min(monthly_revenue / $10,000, 1) * 15`
- **Market Heat (0-15 pts)**: Economic opportunity from Commercial Lag Index
  - Composite score based on CLI percentile, CLI absolute value, and employment growth
  - High CLI indicates residential construction outpacing commercial (future demand)
- **Tenant Status (0-15 pts)**: Confirmed tenant (15), Unknown (5), Owner (0)
- **Expansion Signal (0-10 pts)**: Multi-unit operators get bonus points
- **Home-Based (0-5 pts)**: Service businesses in residential areas

### Lead Status Categories

Status determines HubSpot routing and prioritization:

1. **Golden Window**: 30-90 days until opening, address TBD → Reach out before they commit
2. **New Entrant**: First outlet (outlet_number = "00001") → Guide through site selection
3. **Expansion**: Multi-unit operators → Speed and scale discussion
4. **Rocket Ship**: 15%+ MoM growth for 3 consecutive months → Premium space options
5. **Distressed**: 20%+ MoM decline or 40%+ YoY decline → Negotiate rent, flexible terms
6. **Owner-Occupied**: Non-tenant property → Sales/acquisition discussion
7. **Under Review**: Default for unclassified leads → Manual judgment required

### Pipeline Routing Logic

Leads are automatically routed to HubSpot pipelines:

**LEASES Pipeline** (space-seeking signal):
- Confirmed tenants (`is_tenant = true`)
- Golden Window leads
- New Entrants, Expansions, Rocket Ships

**SALES & ACQUISITIONS Pipeline** (ownership signal):
- Owner-occupied businesses (`is_tenant = false`)
- Distressed businesses
- High-value owner-occupied properties (score ≥ 60)

**NEEDS REVIEW Pipeline** (ambiguous):
- Unknown tenant status
- Low occupancy confidence (< 0.5)
- Under Review designation

**SKIP** (filtered out):
- Home-based businesses
- Low quality leads (score < 30)

## Key Files and Their Roles

### API Layer
- `api/main.py` - FastAPI endpoints for leads, call logging, stats
  - `GET /api/leads` → Returns daily_call_list
  - `POST /api/call-log` → Records call outcomes (learning loop)
  - `GET /api/stats` → Conversion analytics by status/NAICS/timing

### Configuration
- `config/database.py` - PostgreSQL connection management with Supabase SSL
- `config/settings.py` - Environment configuration (API keys, counties, thresholds)
- `config/naics_taxonomy.py` - NAICS code → property type mapping

### Data Integration
- `data/texas_odp.py` - Socrata API client (SODA 3 with SODA 2 fallback)
  - `fetch_sales_tax_permits()` - New business permits
  - `fetch_mixed_beverage_receipts()` - Monthly revenue data
  - `fetch_franchise_tax_permits()` - Business formations
- `services/raw_data_loader.py` - ETL into raw schema with idempotent loading

### Business Logic
- `services/lead_detector.py` - Core enrichment (expansions, revenue analytics)
- `services/lead_scorer.py` - Scoring algorithm (0-100 points)
- `services/pipeline_router.py` - Routes leads to HubSpot pipelines
- `services/hubspot_exporter.py` - HubSpot CRM sync with rate limiting

### Frontend (Next.js)
- `frontend/app/page.tsx` - Daily call list UI (main page)
- `frontend/app/stats/page.tsx` - Conversion analytics dashboard
- `frontend/components/CallLogModal.tsx` - Call logging form
- Uses Next.js 14 App Router, TypeScript, React hooks

### Scripts
- `scripts/apply_mvp_schema.py` - Database schema migration runner
- `scripts/load_from_2024.py` - Initial data load from 2024-01-01
- `scripts/backfill_raw_data.py` - Historical backfill (2015-present)
- `scripts/import_leads.py` - Main entry point for importing leads

## Important Development Patterns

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
- **CAD property records**: Owner-occupancy detection

Each signal independently contributes to status/score, allowing calibration and expansion.

### 6. Learning Loop (MVP Feature)
Call logs feed back into the system:
- User logs call outcomes via `CallLogModal`
- Data stored in `app.call_log` table
- Stats endpoint calculates conversion rates by status/timing/industry
- Future: Adjust scoring weights based on actual conversion data

## Environment Variables Required

Create `.env` file in project root:
```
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

## Data Sources & API Endpoints

### Texas Open Data Portal (Socrata)
- **Sales Tax Permits**: `https://data.texas.gov/resource/jrea-zgmq.json`
- **Mixed Beverage Receipts**: `https://data.texas.gov/resource/naix-2893.json`
- **Franchise Tax Status**: `https://data.texas.gov/resource/9cir-efmm.json`

**API Limits**: 1000 records per request, rate limits apply (app token recommended)

### Economic Data APIs

**Census Building Permits API**
- **Endpoint**: `https://api.census.gov/data`
- **Dataset**: Building Permits Survey (BPS)
- **Rate Limits**: 500 requests/day
- **Note**: County-level permit data has limited availability. Consider supplementing with local data sources or state-level estimates.

**FRED (Federal Reserve Economic Data)**
- **Endpoint**: `https://api.stlouisfed.org/fred`
- **Series Tracked**: Austin MSA GDP, unemployment rates, Texas housing permits, median home prices
- **Rate Limits**: 120 requests/minute
- **Documentation**: https://fred.stlouisfed.org/docs/api/fred/

**BLS (Bureau of Labor Statistics)**
- **Endpoint**: `https://api.bls.gov/publicAPI/v2`
- **Series Tracked**: County employment levels, unemployment rates by MSA
- **Rate Limits**: 500 requests/day (STRICT - use yearly fetches, not monthly)
- **Documentation**: https://www.bls.gov/developers/

### HubSpot CRM
- **API Version**: v3
- **Batch Limits**: 100 contacts/deals per batch
- **Rate Limits**: 100 requests/10 seconds (system uses 90 for safety)

## MVP Daily Call List Feature

The MVP focuses on a simple, effective workflow:

1. **Load page**: Frontend fetches top 20-50 leads from `app.daily_call_list` view
2. **View leads**: Sorted by `lead_score` descending
3. **Research**: Google/LinkedIn buttons for quick background
4. **Log call**: Modal captures outcome + intelligence (decision maker, space needs, etc.)
5. **Learn**: System tracks conversion rates by status/timing/NAICS
6. **Improve**: Weights adjusted based on what actually converts

**Key Tables**:
- `app.daily_call_list` - Materialized view of top leads
- `app.call_log` - Call outcomes and intelligence
- `app.stats` - Conversion analytics

## Testing Strategy

When making changes:

1. **Database changes**: Test with small datasets first
2. **API changes**: Verify with `uvicorn api.main:app --reload` and test endpoints
3. **Frontend changes**: Check TypeScript compilation with `npx tsc --noEmit`
4. **Data loading**: Use date range filters to test incremental loads
5. **Scoring changes**: Compare before/after scores on sample data

## Common Pitfalls to Avoid

1. **Don't bypass the layered schema**: Always load to `raw.*` first, then enrich in `core.*`
2. **Don't skip idempotent checks**: Use `socrata_id` for deduplication
3. **Don't hardcode counties/thresholds**: Use `config/settings.py`
4. **Don't ignore rate limits**: HubSpot API has strict limits (90 req/10s)
5. **Don't fetch without date filters**: Texas ODP datasets are massive (millions of records)
6. **Don't modify raw data**: Raw tables are immutable audit trail

## Documentation References

For deeper dives into specific topics:
- `docs/WORKFLOW_AND_PROCESSES.md` - Complete data flow documentation
- `docs/PIPELINE_ROUTING.md` - Detailed routing rules
- `docs/MVP_SETUP_GUIDE.md` - MVP setup instructions
- `docs/HUBSPOT_SYNC_USAGE.md` - HubSpot sync commands and options
- `README.md` - Project overview and quick start
