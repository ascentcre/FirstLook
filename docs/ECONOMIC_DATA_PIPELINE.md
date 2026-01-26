# Economic Data Pipeline Documentation

## Table of Contents
- [Overview](#overview)
- [Commercial Lag Index Formula](#commercial-lag-index-formula)
- [Architecture](#architecture)
- [API Clients](#api-clients)
- [Data Loading](#data-loading)
- [Market Heat Score](#market-heat-score)
- [Troubleshooting](#troubleshooting)
- [SQL Queries](#sql-queries)
- [Update Schedule](#update-schedule)

---

## Overview

The **Economic Data Pipeline** enriches FirstLook's lead scoring with macroeconomic signals from Census Building Permits, FRED economic indicators, and BLS employment data. The pipeline calculates a proprietary **Commercial Lag Index (CLI)** that identifies markets where residential construction is outpacing commercial development—signaling future commercial real estate demand.

### Key Benefits
- **Market Timing**: Identify markets entering high-demand phases
- **Lead Prioritization**: +15 points to leads in high-opportunity markets
- **Geographic Intelligence**: County-level granularity for targeting
- **Economic Context**: Understand broader market dynamics beyond individual leads

---

## Commercial Lag Index Formula

```
CLI = Residential Permits / Commercial Permits
```

### Interpretation

| CLI Range | Market Condition | Opportunity Level |
|-----------|------------------|-------------------|
| **< 3.0** | Balanced growth | Normal |
| **3.0-5.0** | Moderate lag | Good opportunity |
| **5.0-10.0** | High lag | Strong opportunity |
| **> 10.0** | Extreme lag | Exceptional opportunity |

### What It Means

A **high CLI** indicates that residential construction (apartments, single-family homes) is significantly outpacing commercial construction (retail, office, industrial). This creates future demand for:
- **Retail**: New residents need grocery stores, restaurants, services
- **Office**: Growing population drives job growth and office demand
- **Industrial**: Population growth requires warehousing, distribution
- **Medical**: Healthcare facilities lag residential growth by 12-24 months

### Example

**Travis County, TX - January 2024**
- Residential permits: 450
- Commercial permits: 60
- **CLI = 7.5** (High opportunity)

**Interpretation**: Residential construction is booming, but commercial space hasn't caught up. Businesses entering this market have less competition and strong future demand signals.

---

## Architecture

The economic data pipeline follows FirstLook's three-layer architecture:

```
External APIs (Census, FRED, BLS)
    ↓
raw.* schema (Immutable source data)
    ├── raw.census_building_permits
    ├── raw.fred_economic_indicators
    └── raw.bls_employment_data
    ↓
core.* schema (Calculated metrics)
    ├── core.market_indicators (CLI by county/month)
    └── core.economic_signals (links permits to market conditions)
    ↓
app.* schema (User-facing views)
    └── app.market_dashboard (high-opportunity markets)
```

### Data Flow

1. **Extract**: API clients fetch data from Census, FRED, BLS
2. **Load**: Raw data loaded into `raw.*` tables (idempotent)
3. **Transform**: Calculate CLI, moving averages, trends
4. **Enrich**: Link economic signals to sales tax permits
5. **Aggregate**: Refresh materialized views for dashboards
6. **Score**: Lead scorer adds +0-15 points for market heat

---

## API Clients

### Census Building Permits API

**Endpoint**: `https://api.census.gov/data`

**Rate Limits**: 500 requests/day

**Data Fetched**:
- Building permits issued by county
- Residential vs. commercial breakdown
- Units authorized, valuation

**Known Limitations**:
- County-level data has limited availability
- Most reliable data is at state level
- Current implementation uses state-level estimates with population shares

**Client**: `data/census_api.py`

**Key Methods**:
```python
census_client = CensusBuildingPermitsClient()
permits = census_client.fetch_building_permits(
    county_fips_list=["48453"],
    start_date="2024-01-01",
    end_date="2024-12-31"
)
```

---

### FRED (Federal Reserve Economic Data)

**Endpoint**: `https://api.stlouisfed.org/fred`

**Rate Limits**: 120 requests/minute

**Series Tracked**:
- **NGMP12420**: Austin MSA GDP
- **LAUMT483738000000003**: Austin unemployment rate
- **TXBPPRIV**: Texas private housing permits
- **TXMHP**: Texas median home price
- **TXHSTA**: Texas housing starts
- **TXHVST**: Texas housing vacancies

**Client**: `data/fred_api.py`

**Key Methods**:
```python
fred_client = FREDClient()

# Fetch single series
observations = fred_client.fetch_series_observations(
    series_id="NGMP12420",
    start_date="2024-01-01",
    end_date="2024-12-31"
)

# Fetch multiple series (batch with rate limiting)
data = fred_client.fetch_austin_economic_indicators(
    start_date="2024-01-01",
    end_date="2024-12-31"
)
```

---

### BLS (Bureau of Labor Statistics)

**Endpoint**: `https://api.bls.gov/publicAPI/v2`

**Rate Limits**: 500 requests/day (STRICT)

**Series Format**:
- **LAUCN{FIPS}0000000003**: County unemployment rate
- **LAUCN{FIPS}0000000005**: County labor force
- **LAUCN{FIPS}0000000006**: County employed

**Example**: `LAUCN48453000000003` = Travis County unemployment rate

**Client**: `data/bls_api.py`

**Key Methods**:
```python
bls_client = BLSClient()

# Fetch county employment (yearly to respect rate limits)
employment = bls_client.fetch_county_employment(
    county_fips="48453",
    start_year=2023,
    end_year=2024
)

# Fetch Austin MSA employment
austin_employment = bls_client.fetch_austin_metro_employment(
    start_year=2023,
    end_year=2024
)
```

**CRITICAL**: BLS has strict daily limits. Always fetch yearly (not monthly) to minimize requests.

---

## Data Loading

### Initial Load (12-24 months)

```bash
# Load all economic data for last 12 months
python scripts/load_economic_data.py --months-back 12

# Load with specific date range
python scripts/load_economic_data.py \
  --start-date 2024-01-01 \
  --end-date 2024-12-31

# Skip specific sources if needed
python scripts/load_economic_data.py --months-back 12 --skip-census
```

**Workflow**:
1. Fetch Census building permits by county
2. Fetch FRED economic indicators (batch)
3. Fetch BLS employment data (yearly)
4. Calculate market indicators (CLI, moving averages, trends)
5. Link economic signals to sales tax permits
6. Refresh market dashboard materialized view

**Output**:
```
======================================================================
FirstLook: Economic Data Loading
======================================================================

Date range: 2024-01-01 to 2024-12-31
Target counties: TRAVIS, WILLIAMSON, HAYS

1. Loading Census Building Permits
  [INFO] No Census data loaded (API client is placeholder)

2. Loading FRED Economic Indicators
  Fetching Austin metro indicators...
  - austin_gdp: 12 observations
  - austin_unemployment: 12 observations
  [SUCCESS] Loaded 24 FRED observations

3. Loading BLS Employment Data
  Fetching employment data for 2024-2024...
  - Austin MSA employment: 24 observations
  [SUCCESS] Loaded 24 BLS employment records

4. Calculating Commercial Lag Index
  Calculating CLI for 3 counties...
  - TRAVIS County (FIPS: 48453): Processed 12 months
  [SUCCESS] Calculated CLI for 36 county-months

5. Linking Economic Signals to Leads
  [SUCCESS] Enriched 145 leads with economic signals

6. Refreshing Market Dashboard
  [SUCCESS] Market dashboard refreshed
```

---

### Historical Backfill (2015-present)

```bash
# Backfill all data from 2020
python scripts/backfill_economic_data.py --start-year 2020

# Backfill specific data type
python scripts/backfill_economic_data.py \
  --start-year 2020 \
  --end-year 2024 \
  --data-type fred
```

**Process**:
- Loads data year-by-year (respects rate limits)
- Progress tracking and resumability
- 1-3 second pauses between years
- Calculates CLI after each year

**Use Cases**:
- Initial database population
- Historical trend analysis
- Calibrating CLI thresholds

---

### Recalculate CLI from Existing Data

```bash
# Recalculate CLI for last 24 months
python scripts/calculate_commercial_lag_index.py --months-back 24

# Recalculate for specific county
python scripts/calculate_commercial_lag_index.py \
  --county TRAVIS \
  --months-back 12

# Recalculate and link to leads
python scripts/calculate_commercial_lag_index.py \
  --months-back 24 \
  --link-leads \
  --refresh-dashboard
```

**When to Use**:
- After raw data loads (Census permit data updated)
- After schema changes
- When adjusting CLI calculation logic
- To refresh economic signals without re-fetching API data

---

## Market Heat Score

The **Market Heat Score** (0-100) is a composite metric that combines multiple economic signals:

### Formula

```python
market_heat_score = (
    (cli_percentile / 100) * 40 +      # CLI Percentile: 40 points
    min((cli / 10) * 30, 30) +          # CLI Absolute: 30 points
    min((employment_growth_yoy / 5) * 30, 30)  # Employment Growth: 30 points
)
```

### Components

**1. CLI Percentile (40 points)**
- Where current CLI ranks historically within the county
- 100th percentile = highest CLI in county history = 40 points
- 50th percentile = median CLI = 20 points

**2. CLI Absolute Value (30 points)**
- Normalized CLI value
- CLI of 10+ = full 30 points
- CLI of 5 = 15 points
- CLI of 0 = 0 points

**3. Employment Growth YoY (30 points)**
- Year-over-year employment growth percentage
- 5%+ growth = full 30 points
- 2.5% growth = 15 points
- 0% growth = 0 points

### Example Calculation

**Travis County - January 2024**
- CLI: 7.5
- CLI Percentile: 85th percentile
- Employment Growth YoY: 3.2%

```
CLI Percentile Score = (85 / 100) * 40 = 34 points
CLI Absolute Score = min((7.5 / 10) * 30, 30) = 22.5 points
Employment Score = min((3.2 / 5) * 30, 30) = 19.2 points

Market Heat Score = 34 + 22.5 + 19.2 = 75.7 ≈ 76
```

### Lead Scoring Integration

Market heat score adds **0-15 points** to lead score:

```python
market_heat_contribution = (market_heat_score / 100) * 15
```

**Example**:
- Market heat score: 76
- Lead scoring bonus: (76 / 100) * 15 = 11.4 ≈ 11 points

**Impact**:
- Leads in hot markets (score 80+) get +12-15 points
- Leads in good markets (score 60-80) get +9-12 points
- Leads in moderate markets (score 40-60) get +6-9 points
- Leads in cold markets (score < 40) get +0-6 points

---

## Troubleshooting

### Problem: Census API Returns No Data

**Symptom**:
```
[INFO] No Census data loaded (API client is placeholder)
```

**Cause**: Census Building Permits API has limited county-level data availability.

**Solutions**:
1. Use state-level estimates with population shares (current implementation)
2. Supplement with local county building department data (CSV import)
3. Use alternative data sources (e.g., Dodge Data & Analytics)

**Workaround**:
```python
# Load from local CSV
import pandas as pd
permits_df = pd.read_csv("local_building_permits.csv")
loader = EconomicDataLoader()
loader.load_building_permits(permits_df.to_dict('records'))
```

---

### Problem: BLS API Rate Limit Exceeded

**Symptom**:
```
Error: Request limit exceeded (500 requests/day)
```

**Cause**: BLS has strict 500 requests/day limit. Fetching monthly data for multiple counties exceeds this.

**Solutions**:
1. Fetch yearly instead of monthly (12x fewer requests)
2. Limit to 3-5 target counties (not all 20)
3. Stagger backfills across multiple days
4. Register for BLS API key (increases limit to 500 requests/day)

**Best Practice**:
```python
# GOOD: Fetch yearly
bls_client.fetch_county_employment(
    county_fips="48453",
    start_year=2024,
    end_year=2024  # Only 1 year
)

# BAD: Fetch monthly (12x requests)
for month in range(1, 13):
    bls_client.fetch_county_employment(...)  # Don't do this!
```

---

### Problem: CLI Calculation Returns 0 Months

**Symptom**:
```
[SUCCESS] Calculated CLI for 0 county-months
```

**Cause**: No building permit data in `raw.census_building_permits` table.

**Diagnosis**:
```sql
SELECT COUNT(*) FROM raw.census_building_permits;
-- If 0, no permit data has been loaded
```

**Solutions**:
1. Load Census data: `python scripts/load_economic_data.py --months-back 12`
2. Import local permit data via CSV
3. Check if Census API client is working: `data/census_api.py`

---

### Problem: Economic Signals Not Linking to Leads

**Symptom**: Lead scores don't increase in high-opportunity markets

**Diagnosis**:
```sql
-- Check if economic signals exist
SELECT COUNT(*) FROM core.economic_signals;

-- Check if market_heat_score is populated
SELECT COUNT(*) FROM core.economic_signals
WHERE market_heat_score IS NOT NULL;
```

**Solutions**:
1. Run: `python scripts/calculate_commercial_lag_index.py --link-leads`
2. Check date alignment (permit month must match market indicator month)
3. Verify county FIPS codes match between tables

---

### Problem: FRED Series Returns 400 Error

**Symptom**:
```
Error: 400 Client Error: Bad Request for series TXHSTA
```

**Cause**: FRED series may be discontinued, renamed, or require different parameters.

**Solutions**:
1. Check FRED website for series availability: https://fred.stlouisfed.org/
2. Update `data/fred_api.py` SERIES_CONFIG with correct series IDs
3. Remove discontinued series from configuration
4. Use alternative series (e.g., TXBPPRIV instead of TXHSTA)

**Verification**:
```python
# Test series individually
fred_client = FREDClient()
try:
    data = fred_client.fetch_series_observations("TXBPPRIV", "2024-01-01", "2024-12-31")
    print(f"Success: {len(data)} observations")
except Exception as e:
    print(f"Error: {e}")
```

---

## SQL Queries

### View High-Opportunity Markets

```sql
-- Markets with CLI >= 5.0 (high opportunity)
SELECT
    county_name,
    report_month,
    commercial_lag_index,
    cli_3month_avg,
    cli_trend,
    residential_permits,
    commercial_permits
FROM app.market_dashboard
WHERE high_opportunity_flag = true
ORDER BY cli_3month_avg DESC
LIMIT 20;
```

### View Market Indicators by County

```sql
-- Travis County CLI trend (last 12 months)
SELECT
    report_month,
    commercial_lag_index,
    cli_3month_avg,
    cli_trend,
    residential_permits,
    commercial_permits
FROM core.market_indicators
WHERE county_name = 'TRAVIS'
  AND report_month >= CURRENT_DATE - INTERVAL '12 months'
ORDER BY report_month DESC;
```

### View Leads with Economic Context

```sql
-- Top leads by market heat score
SELECT
    es.taxpayer_number,
    stp.taxpayer_name,
    stp.outlet_city,
    es.commercial_lag_index,
    es.cli_percentile,
    es.market_heat_score,
    stp.lead_score
FROM core.economic_signals es
JOIN raw.sales_tax_permits stp
    ON es.taxpayer_number = stp.taxpayer_number
    AND es.outlet_number = stp.outlet_number
ORDER BY es.market_heat_score DESC
LIMIT 20;
```

### Check Economic Data Completeness

```sql
-- Economic data summary
SELECT
    'Census Permits' as source,
    COUNT(*) as records,
    MIN(report_month) as earliest,
    MAX(report_month) as latest,
    COUNT(DISTINCT county_fips) as counties
FROM raw.census_building_permits

UNION ALL

SELECT
    'FRED Indicators',
    COUNT(*),
    MIN(observation_date),
    MAX(observation_date),
    COUNT(DISTINCT series_id)
FROM raw.fred_economic_indicators

UNION ALL

SELECT
    'BLS Employment',
    COUNT(*),
    MIN(period_year::text),
    MAX(period_year::text),
    COUNT(DISTINCT series_id)
FROM raw.bls_employment_data;
```

### Analyze Lead Score Lift from Economic Signals

```sql
-- Compare lead scores with and without economic signals
WITH lead_scores AS (
    SELECT
        stp.taxpayer_number,
        stp.outlet_number,
        stp.lead_score as total_score,
        es.market_heat_score,
        (es.market_heat_score / 100.0 * 15)::int as economic_contribution
    FROM sales_tax_permits stp
    LEFT JOIN core.economic_signals es
        ON stp.taxpayer_number = es.taxpayer_number
        AND stp.outlet_number = es.outlet_number
    WHERE stp.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '90 days'
)
SELECT
    COUNT(*) as total_leads,
    COUNT(market_heat_score) as leads_with_economic_data,
    AVG(market_heat_score)::int as avg_market_heat,
    AVG(economic_contribution)::int as avg_economic_points,
    MIN(economic_contribution) as min_economic_points,
    MAX(economic_contribution) as max_economic_points
FROM lead_scores;
```

---

## Update Schedule

### Recommended Update Frequency

| Data Source | Update Frequency | Reason |
|-------------|------------------|--------|
| **Census Permits** | Monthly (1st of month) | Permits finalized ~2 weeks after month end |
| **FRED Indicators** | Weekly (Monday) | Most series update weekly/monthly |
| **BLS Employment** | Monthly (1st Friday) | Employment report released first Friday |
| **CLI Calculation** | After each data load | Recalculate when raw data changes |
| **Economic Signals** | After CLI calculation | Link signals after CLI updates |
| **Market Dashboard** | After signals update | Refresh materialized view |

### Automated Update Script

```bash
#!/bin/bash
# scripts/update_economic_data.sh
# Run monthly on 1st of month at 6 AM

# Load latest economic data
python scripts/load_economic_data.py --months-back 3

# Recalculate CLI
python scripts/calculate_commercial_lag_index.py \
  --months-back 3 \
  --link-leads \
  --refresh-dashboard

# Log completion
echo "Economic data updated: $(date)" >> logs/economic_updates.log
```

### Cron Job Setup

```cron
# Run monthly on 1st at 6 AM
0 6 1 * * cd /path/to/FirstLook && ./scripts/update_economic_data.sh
```

---

## Best Practices

### 1. Respect API Rate Limits

**DO**:
- Batch FRED requests (use `fetch_multiple_series()`)
- Fetch BLS data yearly, not monthly
- Use `RateLimiter` in all API clients
- Pause between large operations (1-3 seconds)

**DON'T**:
- Fetch BLS data monthly (12x requests)
- Run backfills without pauses between years
- Retry failed requests immediately (exponential backoff)

### 2. Handle Missing Data Gracefully

**DO**:
- Use `ON CONFLICT DO NOTHING` for idempotency
- Default to `NULL` for missing economic signals
- Continue processing if economic lookup fails
- Log warnings for missing data

**DON'T**:
- Fail entire batch if one permit has no economic signal
- Assume economic data exists for all counties
- Block lead processing on economic data availability

### 3. Monitor Data Quality

**DO**:
- Check CLI values are reasonable (0-20 typical, 20+ rare)
- Verify percentile calculations (0-100 range)
- Monitor economic signal coverage (% of leads with signals)
- Review market heat score distribution

**DON'T**:
- Ignore extreme CLI values (> 50) without investigation
- Accept 0% economic signal coverage
- Deploy without validating calculations

---

## Future Enhancements

### Planned Features

1. **Looker Studio Dashboards**
   - Market overview (population growth, employment trends)
   - CLI trend charts by county
   - Lead attribution by market conditions

2. **Machine Learning Calibration**
   - Adjust market heat weights based on conversion data
   - Predict optimal market entry timing
   - Identify leading indicators for commercial demand

3. **Additional Data Sources**
   - Retail sales data (Census)
   - Consumer spending (BEA)
   - Business formation rates (Yelp, Google Places)
   - Commercial real estate prices (CoStar, LoopNet)

4. **Real-Time Alerts**
   - Notify when county enters high-opportunity zone (CLI > 5.0)
   - Alert on rapid CLI increases (3-month trend)
   - Flag distressed markets (CLI declining + unemployment rising)

---

## Support & Resources

### Documentation
- **CLAUDE.md**: Quick reference commands
- **WORKFLOW_AND_PROCESSES.md**: Overall data flow
- **README.md**: Project overview

### API Documentation
- **Census Building Permits**: https://www.census.gov/construction/bps/
- **FRED API**: https://fred.stlouisfed.org/docs/api/fred/
- **BLS API**: https://www.bls.gov/developers/

### Contact
For questions or issues with the economic data pipeline, consult the development team or create an issue in the project repository.

---

**Last Updated**: January 2025
