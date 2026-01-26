# FirstLook CRE Analytics Usage Guide

Complete guide for querying CRE analytics views from SQL, R (Positron), and Python.

## Table of Contents

1. [Quick Start](#quick-start)
2. [Data Pipeline Overview](#data-pipeline-overview)
3. [R Connection Setup (Positron)](#r-connection-setup-positron)
4. [SQL Query Examples](#sql-query-examples)
5. [Python Tactical Export](#python-tactical-export)
6. [R Analysis Examples](#r-analysis-examples)
7. [View Refresh Schedule](#view-refresh-schedule)
8. [Data Dictionary](#data-dictionary)

---

## Quick Start

```bash
# 1. Apply schema (one-time setup)
python scripts/apply_analytics_raw_schema.py
python scripts/apply_app_views.py

# 2. Load data
python scripts/load_analytics_data.py --start-date 2024-01-01 --end-date 2024-12-31 --data-type all

# 3. Refresh views
python scripts/refresh_app_views.py

# 4. Export for outreach
python scripts/export_top_prospects.py --min-score 60 --limit 100

# 5. Query from R (see R Connection Setup below)
```

---

## Data Pipeline Overview

### Three-Layer Architecture

```
Texas Open Data APIs
        ↓
┌─────────────────────────────────────────────────────┐
│ RAW LAYER (raw.*) - Immutable source data          │
├─────────────────────────────────────────────────────┤
│ - raw.sales_tax_permits                             │
│ - raw.beverage_receipts                             │
│ - raw.tabc_pending_applications (NEW)               │
│ - raw.warn_notices (NEW)                            │
└─────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────┐
│ CORE LAYER (core.*) - Enriched/transformed data    │
├─────────────────────────────────────────────────────┤
│ - core.leads                                        │
│ - core.market_indicators (CLI, employment)         │
│ - core.economic_signals (lead-level context)       │
└─────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────┐
│ APP LAYER (app.*) - User-facing materialized views │
├─────────────────────────────────────────────────────┤
│ - app.cre_prospects (all 6 signals, denormalized)  │
│ - app.formation_trends (monthly time series)       │
│ - app.revenue_trends (quarterly beverage)          │
│ - app.expansion_tracker (multi-location)           │
│ - app.distress_signals (WARN + decline)            │
└─────────────────────────────────────────────────────┘
        ↓
    CSV Export / R Analysis / Python Scripts
```

### 6-Signal Framework

| Signal Type | Source | Lead Time | Business Stage |
|------------|--------|-----------|----------------|
| **tabc_pending** | TABC Pending Apps | 60-180 days | Pre-opening |
| **pre_opening** | Sales Tax Permits | 30-120 days | Pre-opening |
| **new_formation** | Sales Tax Permits | 0-30 days | Newly formed |
| **multi_location_expander** | Sales Tax Permits | Ongoing | Expanding |
| **revenue_growth** | Beverage Receipts | Quarterly | Rocket ship |
| **warn_distress** | WARN Notices | 60-90 days | Distressed |
| **revenue_decline** | Beverage Receipts | Quarterly | Distressed |

---

## R Connection Setup (Positron)

### Install Required Packages

```r
install.packages("tidyverse")
install.packages("DBI")
install.packages("RPostgres")
install.packages("sf")        # For spatial analysis
install.packages("tigris")    # For ZIP code boundaries
install.packages("leaflet")   # For interactive maps
install.packages("gt")        # For formatted tables
install.packages("scales")    # For number formatting
```

### Connection Template

```r
library(DBI)
library(RPostgres)
library(tidyverse)

# Load DATABASE_URL from .env (recommended)
# Or use explicit connection parameters

# Option 1: Parse from DATABASE_URL environment variable
database_url <- Sys.getenv("DATABASE_URL")
# Format: postgresql://user:password@host:port/database

# Option 2: Explicit connection (for Supabase)
con <- dbConnect(
  RPostgres::Postgres(),
  host = "your-project.supabase.co",
  port = 5432,
  dbname = "postgres",
  user = "postgres",
  password = "your-password"
)

# Test connection
dbGetQuery(con, "SELECT COUNT(*) FROM app.cre_prospects")

# Remember to disconnect when done
# dbDisconnect(con)
```

---

## SQL Query Examples

### 1. Top Prospects by Score

```sql
-- Top 50 prospects across all signals
SELECT
    business_name,
    signal_type,
    lead_score,
    location_city,
    location_county,
    days_to_opening,
    property_type_target,
    cli_current,
    market_heat_score
FROM app.cre_prospects
ORDER BY lead_score DESC
LIMIT 50;
```

### 2. Golden Window Prospects (30-90 Days to Opening)

```sql
-- Pre-opening prospects in optimal timing window
SELECT
    business_name,
    owner_name,
    location_address,
    location_city,
    opening_date,
    days_to_opening,
    lead_score,
    cli_current
FROM app.cre_prospects
WHERE signal_type IN ('pre_opening', 'tabc_pending')
  AND days_to_opening BETWEEN 30 AND 90
ORDER BY lead_score DESC;
```

### 3. Multi-Location Expanders

```sql
-- Aggressive expansion operators
SELECT
    taxpayer_name,
    total_outlets,
    active_counties,
    outlets_added_180d,
    expansion_velocity,
    expansion_tier
FROM app.expansion_tracker
WHERE expansion_tier IN ('aggressive', 'moderate')
ORDER BY expansion_velocity DESC
LIMIT 25;
```

### 4. Revenue Rocket Ships (>20% YoY Growth)

```sql
-- High-growth beverage businesses
SELECT
    business_name,
    location_city,
    location_county,
    total_receipts,
    yoy_growth,
    lead_score
FROM app.cre_prospects
WHERE signal_type = 'revenue_growth'
  AND yoy_growth >= 20
ORDER BY yoy_growth DESC;
```

### 5. Formation Trends (Monthly Analysis)

```sql
-- Restaurant formation trends by county (last 12 months)
SELECT
    formation_month,
    county,
    property_type,
    formation_count,
    rolling_3m_avg,
    yoy_change_pct
FROM app.formation_trends
WHERE property_type = 'Restaurant/Bar'
  AND formation_month >= CURRENT_DATE - INTERVAL '12 months'
ORDER BY formation_month DESC, county;
```

### 6. Distress Signals (Sublease Opportunities)

```sql
-- Combined WARN notices + revenue decline
SELECT
    signal_source,
    company_name,
    county,
    city,
    layoff_count,
    revenue_decline_pct,
    distress_date,
    impact_tier
FROM app.distress_signals
WHERE impact_tier IN ('high', 'medium')
ORDER BY distress_date DESC;
```

### 7. High-Opportunity Markets (CLI >= 5.0)

```sql
-- Prospects in high-opportunity markets
SELECT
    location_county,
    COUNT(*) as prospect_count,
    AVG(lead_score) as avg_score,
    AVG(cli_current) as avg_cli,
    AVG(market_heat_score) as avg_market_heat
FROM app.cre_prospects
WHERE cli_current >= 5.0
GROUP BY location_county
ORDER BY avg_cli DESC;
```

---

## Python Tactical Export

### Basic Usage

```bash
# Export top 100 prospects (score >= 60)
python scripts/export_top_prospects.py --min-score 60 --limit 100

# Export golden window only
python scripts/export_top_prospects.py \
    --signal-type pre_opening,tabc_pending \
    --min-days-to-opening 30 \
    --max-days-to-opening 90 \
    --limit 50

# Export high-opportunity markets
python scripts/export_top_prospects.py \
    --min-score 70 \
    --counties TRAVIS,WILLIAMSON \
    --limit 75

# Export specific signal types
python scripts/export_top_prospects.py \
    --signal-type multi_location_expander,revenue_growth \
    --min-score 65 \
    --tiers A,B
```

### Output Format

CSV includes:
- Business identification (name, owner, address, city, county, zip)
- Signal type and business stage
- Scoring (lead_score, prospect_tier)
- Timing (days_since_submission, days_to_opening)
- Economic context (CLI, employment growth, market heat)
- **why_now** - Explanation of opportunity timing
- **market_opportunity** - Market condition summary

---

## R Analysis Examples

### Load Data

```r
library(tidyverse)
library(DBI)
library(RPostgres)

# Connect (see connection setup above)
con <- dbConnect(...)

# Load prospects
prospects <- dbGetQuery(con, "SELECT * FROM app.cre_prospects")

# Load formation trends
formations <- dbGetQuery(con, "SELECT * FROM app.formation_trends")

# Load revenue trends
revenue <- dbGetQuery(con, "SELECT * FROM app.revenue_trends")
```

### Prospect Volume by County and Tier

```r
prospects %>%
  count(location_county, prospect_tier) %>%
  ggplot(aes(x = location_county, y = n, fill = prospect_tier)) +
  geom_col(position = "dodge") +
  labs(
    title = "CRE Prospect Volume by County and Tier",
    x = "County",
    y = "Number of Prospects",
    fill = "Tier"
  ) +
  theme_minimal()
```

### Formation Trends Over Time

```r
formations %>%
  filter(property_type == "Restaurant/Bar") %>%
  ggplot(aes(x = formation_month, y = formation_count, color = county)) +
  geom_line(size = 1.2) +
  geom_point() +
  labs(
    title = "Restaurant Formation Trends by County",
    subtitle = "Monthly new business formations",
    x = "Month",
    y = "Formation Count",
    color = "County"
  ) +
  theme_minimal() +
  scale_x_date(date_labels = "%b %Y")
```

### Lead Score Distribution by Signal Type

```r
prospects %>%
  ggplot(aes(x = signal_type, y = lead_score, fill = signal_type)) +
  geom_boxplot() +
  coord_flip() +
  labs(
    title = "Lead Score Distribution by Signal Type",
    x = "Signal Type",
    y = "Lead Score"
  ) +
  theme_minimal() +
  theme(legend.position = "none")
```

### Revenue Growth Analysis

```r
revenue %>%
  filter(growth_tier %in% c("expansion", "declining")) %>%
  ggplot(aes(x = yoy_growth, fill = growth_tier)) +
  geom_histogram(bins = 30, alpha = 0.7, position = "identity") +
  labs(
    title = "YoY Revenue Growth Distribution",
    subtitle = "Expansion vs. Declining businesses",
    x = "YoY Growth %",
    y = "Count",
    fill = "Growth Tier"
  ) +
  theme_minimal()
```

### Geographic Clustering (Leaflet Map)

```r
library(leaflet)
library(sf)

# Filter high-score prospects with coordinates
# (Note: Would need geocoding service for lat/lon)
high_score_prospects <- prospects %>%
  filter(lead_score >= 70) %>%
  # Add geocoding step here
  # mutate(lat = ..., lon = ...)

# Create interactive map
leaflet(high_score_prospects) %>%
  addTiles() %>%
  addCircleMarkers(
    lng = ~lon,
    lat = ~lat,
    popup = ~paste0(
      "<strong>", business_name, "</strong><br/>",
      "Score: ", lead_score, "<br/>",
      "Signal: ", signal_type
    ),
    radius = ~lead_score / 10,
    color = ~colorFactor("RdYlGn", signal_type)(signal_type)
  )
```

---

## View Refresh Schedule

### Recommended Refresh Frequency

| View | Frequency | Why |
|------|-----------|-----|
| **app.cre_prospects** | Daily | New TABC/WARN data arrives daily |
| **app.formation_trends** | Weekly | Sales tax permits updated weekly |
| **app.revenue_trends** | Monthly | Beverage data updated quarterly |
| **app.expansion_tracker** | Weekly | Track expansion velocity |
| **app.distress_signals** | Daily | Timely distress identification |

### Manual Refresh

```bash
# Refresh all views
python scripts/refresh_app_views.py

# Refresh specific views
python scripts/refresh_app_views.py --views cre_prospects,distress_signals
```

### Daily Incremental Update

```bash
# Load new data + refresh views (7-day lookback)
python scripts/load_analytics_data.py --days-back 7 --data-type tabc-warn
python scripts/refresh_app_views.py
```

### Cron Schedule (Linux/Mac)

```bash
# Add to crontab (crontab -e)
# Daily at 6 AM: Incremental load + refresh
0 6 * * * cd /path/to/FirstLook && python scripts/load_analytics_data.py --days-back 7 --data-type tabc-warn && python scripts/refresh_app_views.py
```

---

## Data Dictionary

### app.cre_prospects

| Column | Type | Description |
|--------|------|-------------|
| prospect_id | INT | Unique prospect identifier |
| signal_type | TEXT | Signal classification: tabc_pending, pre_opening, new_formation, multi_location_expander, revenue_growth, warn_distress, revenue_decline |
| business_stage | TEXT | Lifecycle stage: pre_opening, newly_formed, expanding, rocket_ship, distressed |
| business_name | TEXT | Business name |
| owner_name | TEXT | Owner/operator name (TABC only) |
| location_address | TEXT | Street address |
| location_city | TEXT | City |
| location_county | TEXT | County (TRAVIS, WILLIAMSON, HAYS, BELL, BURNET) |
| location_zip | TEXT | ZIP code |
| submission_date | DATE | Date of permit/application submission |
| opening_date | DATE | Scheduled opening date (if known) |
| days_since_submission | INT | Days since submission |
| days_to_opening | INT | Days until opening (null if unknown) |
| property_type_target | TEXT | Property type needed: Restaurant/Bar, Retail, Medical Office, Commercial |
| naics_code | TEXT | NAICS industry code |
| lead_score | DECIMAL | Calculated lead score (0-100): base_score + market heat bonus |
| prospect_tier | TEXT | A, B, or C tier |
| taxpayer_number | TEXT | Texas taxpayer number (if available) |
| outlet_number | TEXT | Outlet/location number (if available) |
| total_receipts | DECIMAL | Latest monthly beverage receipts (if beverage business) |
| yoy_growth | DECIMAL | Year-over-year revenue growth % |
| total_outlets | INT | Total outlets for multi-location operators |
| recent_outlets | INT | Outlets added in last 180 days |
| cli_current | DECIMAL | Current Commercial Lag Index for location |
| cli_3month_avg | DECIMAL | 3-month moving average CLI |
| cli_trend | TEXT | Rising, Falling, or Stable |
| cli_percentile | INT | CLI percentile rank (0-100) |
| employment_growth_yoy | DECIMAL | Year-over-year employment growth % |
| market_heat_score | INT | Market opportunity score (0-100) |

### app.formation_trends

| Column | Type | Description |
|--------|------|-------------|
| formation_month | DATE | First day of formation month |
| county | TEXT | County code |
| naics_2digit | TEXT | 2-digit NAICS code |
| property_type | TEXT | Property type category |
| formation_count | INT | Number of formations in month |
| rolling_3m_avg | DECIMAL | 3-month rolling average |
| yoy_change_pct | DECIMAL | Year-over-year change % |

### app.revenue_trends

| Column | Type | Description |
|--------|------|-------------|
| taxpayer_number | TEXT | Texas taxpayer number |
| location_number | TEXT | Location number |
| taxpayer_name | TEXT | Business name |
| location_address | TEXT | Address |
| obligation_end_date | DATE | Reporting period end date |
| total_receipts | DECIMAL | Monthly beverage receipts |
| qoq_growth | DECIMAL | Quarter-over-quarter growth % |
| yoy_growth | DECIMAL | Year-over-year growth % |
| rolling_4q_avg | DECIMAL | 4-quarter rolling average |
| growth_tier | TEXT | expansion, stable, or declining |

### app.expansion_tracker

| Column | Type | Description |
|--------|------|-------------|
| taxpayer_number | TEXT | Texas taxpayer number |
| taxpayer_name | TEXT | Business name |
| total_outlets | INT | Total active outlets |
| active_counties | INT | Number of counties with outlets |
| cities_array | TEXT[] | Array of cities |
| newest_outlet_date | DATE | Most recent outlet opening |
| outlets_added_180d | INT | Outlets added in last 180 days |
| outlets_added_365d | INT | Outlets added in last 365 days |
| expansion_velocity | DECIMAL | Outlets per year |
| expansion_tier | TEXT | aggressive, moderate, slow, or stable |

### app.distress_signals

| Column | Type | Description |
|--------|------|-------------|
| signal_source | TEXT | WARN or revenue_decline |
| company_name | TEXT | Company name |
| county | TEXT | County |
| city | TEXT | City |
| layoff_count | INT | Number of layoffs (WARN only) |
| revenue_decline_pct | DECIMAL | Revenue decline % (beverage only) |
| distress_date | DATE | Date of WARN notice or reporting period |
| impact_date | DATE | Scheduled layoff date (WARN only) |
| impact_tier | TEXT | high, medium, or low |
| taxpayer_number | TEXT | Taxpayer number (beverage only) |
| location_number | TEXT | Location number (beverage only) |

---

## Support

For questions or issues:
1. Review [CLAUDE.md](../CLAUDE.md) for architecture overview
2. Check [approved implementation plan](../.claude/plans/rosy-marinating-gem.md)
3. Review [WORKFLOW_AND_PROCESSES.md](WORKFLOW_AND_PROCESSES.md) for data flow

---

**Last Updated**: 2026-01-24
**Pipeline Version**: v1.0 (6-signal framework)
