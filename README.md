# FirstLook - Texas CRE Intelligence Platform

FirstLook helps commercial real estate brokers in Texas identify high-value leads by tracking business openings, expansions, and revenue trends from public Texas state data. The platform analyzes Sales Tax Permits, Mixed Beverage Receipts, and Franchise Tax Status to surface businesses opening new locations, expanding operations, or experiencing revenue growth—signals that indicate commercial real estate opportunities.

## 🚀 MVP Implementation

**NEW**: The MVP implementation is now available! See [MVP Setup Guide](docs/MVP_SETUP_GUIDE.md) for detailed setup instructions.

The MVP includes:
- **Daily Call List**: Get 10-20 prioritized leads to call each day
- **Lead Scoring**: 0-100 score based on timing, business type, expansion, and revenue signals
- **Call Logging**: Track outcomes and learn what's working
- **Learning Dashboard**: See conversion rates by lead type, NAICS, and timing

Quick start:
```bash
# 1. Set up database schema
python scripts/apply_mvp_schema.py

# 2. Run API server
uvicorn api.main:app --reload

# 3. Run frontend
cd frontend && npm install && npm run dev
```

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
  - Sales Tax Permits
  - Mixed Beverage Receipts
  - Franchise Tax Status
- **HubSpot** (CRM integration)
- **External APIs**: SODA 2 and SODA 3 endpoints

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

## Features (Full Platform)

- **Golden Window Detection**: Identify businesses 30-90 days before opening
- **Expansion Tracking**: Multi-unit operators opening new locations
- **Revenue Intelligence**: Track hospitality venue performance (Rocket Ships & Distressed)
  - **MoM (Month-over-Month) Growth**: Track monthly revenue trends
  - **QoQ (Quarter-over-Quarter) Growth**: Analyze quarterly performance patterns
- **CAD Cross-Reference**: Tenant vs. Owner-Occupied classification
- **HubSpot Integration**: One-click CRM sync
- **CSV Export**: Import leads into any CRM

## Weekly Workflow

### Monday Morning (10 minutes)

1. **Log in**: https://firstlook.vercel.app
2. **Review Dashboard**: Check weekly summary metrics
3. **Prioritize Top 5**: Review action queue on dashboard
4. **Export Leads**: 
   - Go to Leads page
   - Filter by desired criteria
   - Click "Export CSV" or "Sync to HubSpot"
5. **Take Action**: Contact high-priority prospects

## Lead Status Guide

- **🟢 Golden Window**: Opening in 30-90 days, site not secured → **Tenant rep opportunity**
- **🔵 New Entrant**: First location, recently opened → **Relationship building**
- **🚀 Expansion**: Multi-unit operator adding location → **High-value lead**
- **📈 Rocket Ship**: Strong revenue growth → **Expansion pitch**
- **⚠️ Distressed**: Declining revenue → **Tenant disposition or landlord backfill**

## HubSpot Custom Properties

Create these custom properties in HubSpot (Settings → Properties → Contact Properties):

- `firstlook_taxpayer_number` (Single-line text)
- `firstlook_naics_code` (Single-line text)
- `firstlook_property_type` (Dropdown: Retail, Office, Industrial, Medical)
- `firstlook_opening_date` (Date)
- `firstlook_lead_score` (Number)
- `firstlook_status` (Dropdown: Golden Window, New Entrant, Expansion, Rocket Ship, Distressed)
- `firstlook_mom_growth_rate` (Number) - Month-over-month revenue growth rate

## Manual ETL (If Needed)

If automated sync fails or you want fresh data immediately:

### Individual Data Type Loading

Load specific data types independently:

```bash
# Load Sales Tax Permits
python scripts/load_sales_tax_permits.py
python scripts/load_sales_tax_permits.py --start-date 2024-01-01 --end-date 2024-12-31

# Load Mixed Beverage Receipts (for revenue analytics)
python scripts/load_beverage_receipts.py
python scripts/load_beverage_receipts.py --start-date 2024-01-01 --end-date 2024-12-31

# Load Franchise Tax Status
python scripts/load_franchise_tax.py
python scripts/load_franchise_tax.py --start-date 2024-01-01 --end-date 2024-12-31
```

**Note**: All loading scripts support date range filtering and show progress during execution.

### Initial Data Load (2024 Baseline)

Load all data from 2024-01-01 to today (recommended for initial setup):
```bash
# Load all data types from 2024-01-01: Sales Tax Permits, Beverage Receipts, Franchise Tax Status
python scripts/load_from_2024.py
```

This will:
- Fetch all Sales Tax Permits from 2024-01-01 with `socrata_id` populated
- Fetch all Mixed Beverage Receipts from 2024-01-01 (with date range filtering support)
- Fetch all Franchise Tax Status records from 2024-01-01
- Load into `raw.*` tables with duplicate handling
- Show progress updates during loading

### Check Loading Progress

Monitor data loading progress:
```bash
# Check how many records have been loaded since 2024-01-01
python scripts/check_progress_2024.py
```

This script shows:
- Total records loaded per data type
- Date range coverage
- Latest load timestamps

### Database Setup

Before loading data, ensure schemas are set up:
```bash
# 1. Apply raw schema (creates raw.sales_tax_permits, raw.beverage_receipts, raw.franchise_tax_status)
python scripts/apply_raw_schema.py

# 2. Set socrata_id as primary key (after data is loaded with socrata_id populated)
python scripts/migrate_add_socrata_id.py
```

### Historical Backfill (Optional)

For historical data from 2015-present:
```bash
# Backfill all data types from 2015 to present (chunked by year)
python scripts/backfill_raw_data.py --data-type all --start-year 2015

# Or backfill specific data types
python scripts/backfill_raw_data.py --data-type beverage --start-year 2020
python scripts/backfill_raw_data.py --data-type sales_tax --start-year 2020
python scripts/backfill_raw_data.py --data-type franchise --start-year 2020
```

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

## Support

Questions or issues? Email: your-email@example.com
