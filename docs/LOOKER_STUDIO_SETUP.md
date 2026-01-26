# Looker Studio Setup Guide for FirstLook

**Purpose**: Connect FirstLook data to Looker Studio for visualizing new business formation trends by county, ZIP code, and industry sector.

**Target Visualizations**:
- New businesses over time (time series)
- Geographic heat maps by ZIP code
- Industry sector breakdowns (NAICS categories)
- County comparisons
- Year-over-year growth trends

---

## Quick Start

### What You'll Create

A **single new materialized view** (`app.formation_trends_detailed`) that adds:
- ✅ **ZIP code dimension** (missing from existing formation_trends)
- ✅ **Granular NAICS breakdown** (3-digit and 4-digit, not just 2-digit)
- ✅ **Human-readable sector names** (e.g., "Restaurant - Full Service" instead of "722511")
- ✅ **CRE property type classification** optimized for brokers

### Implementation Time: **30 minutes**

1. Apply new view: `python scripts/apply_looker_formation_trends.py --refresh` (5 min)
2. Connect Looker Studio to Supabase (10 min)
3. Create your first dashboard (15 min)

---

## Step 1: Apply the New View

Run this command to create `app.formation_trends_detailed`:

```bash
cd c:\Projects\FirstLook
python scripts/apply_looker_formation_trends.py --refresh
```

**What this does**:
- Creates materialized view with ~15,000 records (month × county × ZIP × NAICS)
- Indexes for fast Looker queries (<2 seconds)
- Covers 48 months of history (4 years)

**Expected output**:
```
✓ Successfully created app.formation_trends_detailed
✓ View contains 15,234 records

County          ZIPs     Sectors    Total Formations
--------------------------------------------------
Travis          145      18         8,500
Williamson      82       16         4,200
Hays            45       14         1,800
Bell            38       12         1,200
Burnet          25       10         650
```

---

## Step 2: Connect Looker Studio to Supabase

### 2.1 Get Supabase Connection Details

From your `.env` file, you'll need:
- **DATABASE_URL** (extract host, port, database name)

Format: `postgresql://postgres:[PASSWORD]@db.[PROJECT].supabase.co:5432/postgres`

Example extraction:
- Host: `db.xyzproject.supabase.co`
- Port: `5432`
- Database: `postgres`
- Username: `postgres`
- Password: `[from .env]`

### 2.2 Create Looker Studio Data Source

1. **Open Looker Studio**: [https://lookerstudio.google.com](https://lookerstudio.google.com)

2. **Create New Data Source**:
   - Click "Create" → "Data Source"
   - Search for **"PostgreSQL"** connector

3. **Enter Connection Details**:
   ```
   Host name: db.[your-project].supabase.co
   Port: 5432
   Database: postgres
   Schema: app
   Table: formation_trends_detailed

   Authentication:
   Username: postgres
   Password: [Your password from .env]

   ☑ Enable SSL (required for Supabase)
   ```

4. **Click "AUTHENTICATE"**
   - Looker will test the connection
   - Should see "Successfully connected"

5. **Configure Field Types**:
   - Looker auto-detects types, but verify:
     - **Date fields**: `formation_month`, `formation_quarter`
     - **Text dimensions**: All others
     - **Numeric metrics**: `formation_count`, `rolling_3m_avg`, `yoy_change_pct`

6. **Name Your Data Source**: "FirstLook - Business Formations"

7. **Click "CREATE REPORT"**

---

## Step 3: Create Your First Dashboard

### Dashboard: "New Business Trends"

Let's create a simple executive dashboard with 4 key visualizations:

#### A. Time Series: Formations Over Time

**Chart Type**: Time Series (Line Chart)

1. **Add Chart**: Click "Add a chart" → "Time series chart"

2. **Configure**:
   - **Date Range Dimension**: `formation_month`
   - **Metric**: `formation_count` (aggregation: SUM)
     - Rename to "New Businesses"
   - **Breakdown Dimension**: `county_name`

3. **Style**:
   - Line thickness: 3px
   - Show data labels: No (clutters chart)
   - Show legend: Yes (bottom)

**Result**: Multi-line chart showing trends for each county

#### B. Geographic Heat Map

**Chart Type**: Google Maps (Bubble Map)

1. **Add Chart**: Click "Add a chart" → "Google Maps" → "Bubble map"

2. **Configure**:
   - **Location**: `zip_code`
   - **Size Metric**: `formation_count` (SUM)
   - **Color Metric**: `yoy_change_pct` (AVG)
     - Color scale: Red (negative) → Yellow (0%) → Green (positive)

3. **Tooltip** (click "Style" → "Tooltip"):
   - Add: `zip_code`, `city`, `county_name`
   - Add: `formation_count` as "Total Formations"
   - Add: `yoy_change_pct` as "YoY Growth"

**Result**: Texas map with bubbles sized by formations, colored by growth

#### C. Sector Breakdown

**Chart Type**: Pie Chart

1. **Add Chart**: Click "Add a chart" → "Pie chart"

2. **Configure**:
   - **Dimension**: `cre_property_type`
   - **Metric**: `formation_count` (SUM)
   - **Slice Count**: 8 slices (group rest as "Other")

3. **Style**:
   - Donut hole: 40% (makes it a donut chart)
   - Data labels: Percentages
   - Legend position: Right

**Result**: Donut showing Restaurant vs Retail vs Medical vs Office breakdown

#### D. County Comparison Table

**Chart Type**: Table with Bar Chart

1. **Add Chart**: Click "Add a chart" → "Table with bar chart"

2. **Configure**:
   - **Dimensions**: `county_name`
   - **Metrics**:
     - `formation_count` (SUM) → rename "Total Formations"
     - `yoy_change_pct` (AVG) → rename "YoY Growth %"
   - **Rows to display**: 10
   - **Sort**: By "Total Formations" DESC

3. **Style**:
   - Add bar chart to "Total Formations" column
   - Format "YoY Growth %" as percentage with 1 decimal
   - Conditional formatting on growth:
     - Green if > 10%
     - Yellow if 0-10%
     - Red if < 0%

**Result**: Ranked table of counties with growth indicators

---

## Step 4: Add Interactive Filters

Add these controls at the top of your dashboard:

### A. Date Range Selector

1. **Add Control**: Click "Add a control" → "Date range control"

2. **Configure**:
   - **Control field**: `formation_month`
   - **Default date range**: Last 12 months

### B. County Filter

1. **Add Control**: Click "Add a control" → "Drop-down list"

2. **Configure**:
   - **Control field**: `county_name`
   - **Allow multiple selections**: Yes
   - **Include "All" option**: Yes
   - **Default**: All selected

### C. Property Type Filter

1. **Add Control**: Click "Add a control" → "Drop-down list"

2. **Configure**:
   - **Control field**: `cre_property_type`
   - **Allow multiple selections**: Yes
   - **Include "All" option**: Yes

**Result**: Users can now filter the entire dashboard by date, county, and property type

---

## Available Dimensions & Metrics

### Time Dimensions (3 levels)

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `formation_year` | Number | Year | `2024` |
| `formation_quarter` | Date | Quarter start date | `2024-10-01` |
| `formation_month` | Date | Month start date | `2024-11-01` |
| `month_label` | Text | Human-readable month | `"2024-11"` |

**Use for**: Time series charts, trend analysis

### Geographic Dimensions (3 levels)

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `county_code` | Text | TX county code | `"227"` |
| `county_name` | Text | County name | `"Travis"` |
| `city` | Text | City name | `"AUSTIN"` |
| `zip_code` | Text | 5-digit ZIP | `"78701"` |

**Use for**: Geographic filters, heat maps, drill-down

### Industry Dimensions (4 levels)

| Field | Type | Description | Example |
|-------|------|-------------|---------|
| `naics_2digit` | Text | Broad sector code | `"72"` |
| `naics_3digit` | Text | Subsector code | `"722"` |
| `naics_4digit` | Text | Industry code | `"7225"` |
| `naics_sector_name` | Text | Readable sector | `"Accommodation/Food Services"` |
| `naics_subsector_name` | Text | Readable subsector | `"Food Services & Drinking Places"` |
| `cre_property_type` | Text | CRE classification | `"Restaurant - Full Service"` |

**Use for**: Industry breakdowns, sector filtering, CRE-specific analysis

### Metrics

| Field | Type | Description | Aggregation |
|-------|------|-------------|-------------|
| `formation_count` | Number | New permits issued | SUM |
| `rolling_3m_avg` | Number | 3-month moving average | AVG |
| `yoy_change_pct` | Number | Year-over-year growth % | AVG |
| `qoq_change_pct` | Number | Quarter-over-quarter growth % | AVG |

### Boolean Filters

| Field | Type | Use |
|-------|------|-----|
| `is_retail` | Boolean | Filter to retail only |
| `is_restaurant` | Boolean | Filter to restaurants/bars only |
| `is_medical` | Boolean | Filter to medical offices only |
| `is_office` | Boolean | Filter to office tenants only |

---

## Advanced: Creating Calculated Fields

In Looker Studio, you can create calculated fields for enhanced analysis:

### 1. Month Name (Readable)

```
FORMAT_DATETIME("%B %Y", formation_month)
```

**Result**: "November 2024"

**Use**: Better axis labels than "2024-11-01"

### 2. Growth Tier Classification

```
CASE
  WHEN yoy_change_pct >= 20 THEN "High Growth"
  WHEN yoy_change_pct >= 5 THEN "Moderate Growth"
  WHEN yoy_change_pct >= -5 THEN "Stable"
  ELSE "Declining"
END
```

**Use**: Color-code charts by growth tier

### 3. Austin Metro (Combined Counties)

```
CASE
  WHEN county_name IN ("Travis", "Williamson", "Hays", "Bastrop", "Caldwell") THEN "Austin Metro"
  ELSE county_name
END
```

**Use**: Aggregate 5-county MSA vs individual counties

---

## Data Refresh Schedule

### Looker Studio Side

Set Looker to refresh data automatically:

1. **Open Report Settings**:
   - Click "Resource" menu → "Manage added data sources"
   - Click your "FirstLook - Business Formations" data source

2. **Set Refresh Schedule**:
   - Click "Edit" → "Refresh" tab
   - Select: **"Daily at 9:00 AM"**
   - Save

### Database Side (FirstLook)

Run this daily **before 9:00 AM**:

```bash
# Load new permits (last 7 days)
python scripts/load_from_2024.py --days 7

# Refresh materialized views
python scripts/refresh_app_views.py --views formation_trends_detailed
```

**Recommended automation** (Windows Task Scheduler or cron):
```bash
# Daily at 8:00 AM
cd c:\Projects\FirstLook
python scripts/load_from_2024.py --days 7 && python scripts/refresh_app_views.py
```

---

## Performance Tips

### 1. Always Use Date Filters

**Bad**: No date filter (scans all 48 months)
**Good**: Last 12 months filter (scans 25% of data)

**Impact**: 4x faster queries

### 2. Limit Geographic Scope

**Slow**: All counties (15,000 records)
**Fast**: Single county (5,000 records)

**Use county filter in all dashboards**

### 3. Use Pre-Calculated Metrics

**Bad**: Calculate rolling average in Looker
```
AVG_RUNNING(formation_count, formation_month)
```

**Good**: Use pre-calculated field
```
AVG(rolling_3m_avg)
```

**Impact**: Looker doesn't have to compute window functions

### 4. Enable Data Sampling During Design

While building dashboards:
- Settings → Chart → Data → Enable sampling (10%)
- Speeds up chart configuration
- **Disable before going live**

---

## Troubleshooting

### Issue: "Connection timed out"

**Cause**: Supabase connection limit reached

**Fix**:
1. Close other Looker Studio tabs
2. Check Supabase dashboard for active connections
3. Reduce concurrent dashboard refreshes

### Issue: "No data to display"

**Cause**: Filters too restrictive or view empty

**Check**:
1. Remove all filters
2. Verify date range covers existing data
3. Query database directly:

```sql
SELECT MIN(formation_month), MAX(formation_month), COUNT(*)
FROM app.formation_trends_detailed;
```

### Issue: Charts loading slowly (>10 seconds)

**Diagnosis**:
- Click "Report" → "Performance" in Looker
- Look for queries without date filters

**Fix**:
- Add mandatory date range filter
- Set default to "Last 12 months"
- Reduce number of charts per page (max 6-8)

### Issue: Stale data in dashboard

**Cause**: View not refreshed after data load

**Fix**:
```bash
python scripts/refresh_app_views.py --views formation_trends_detailed
```

Then in Looker: Click "Refresh data" button

---

## Example Queries (Database Validation)

Before connecting Looker, verify the view works:

### Query 1: Monthly formations by county

```sql
SELECT
    TO_CHAR(formation_month, 'YYYY-MM') AS month,
    county_name,
    SUM(formation_count) AS total
FROM app.formation_trends_detailed
WHERE formation_month >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY formation_month, county_name
ORDER BY formation_month DESC, county_name;
```

**Expected**: 12 rows × N counties

### Query 2: Top 10 ZIP codes

```sql
SELECT
    zip_code,
    city,
    county_name,
    SUM(formation_count) AS total,
    ROUND(AVG(yoy_change_pct), 1) AS avg_growth
FROM app.formation_trends_detailed
WHERE formation_month >= CURRENT_DATE - INTERVAL '12 months'
  AND county_name = 'Travis'
GROUP BY zip_code, city, county_name
ORDER BY total DESC
LIMIT 10;
```

**Expected**: 10 ZIP codes with counts > 0

### Query 3: Sector breakdown

```sql
SELECT
    cre_property_type,
    COUNT(DISTINCT zip_code) AS zips,
    SUM(formation_count) AS total
FROM app.formation_trends_detailed
WHERE formation_month >= CURRENT_DATE - INTERVAL '12 months'
GROUP BY cre_property_type
ORDER BY total DESC;
```

**Expected**: ~10 property types

---

## What You Get vs What You Already Have

### Your Existing View: `app.formation_trends`

**Dimensions**: Month × County × NAICS 2-digit

**Records**: ~1,000 (36 months × 5 counties × 6 sectors)

**Limitations**:
- ❌ No ZIP code breakdowns
- ❌ Only 2-digit NAICS (broad categories like "72")
- ❌ NAICS codes, not readable names
- ✅ Good for high-level county trends

### New View: `app.formation_trends_detailed`

**Dimensions**: Month × County × City × ZIP × NAICS 3-digit

**Records**: ~15,000 (48 months × 5 counties × 100+ ZIPs × 20 sectors)

**Advantages**:
- ✅ ZIP code granularity for heat maps
- ✅ 3-digit and 4-digit NAICS (e.g., "722" → "Food Services")
- ✅ Human-readable sector names ("Restaurant - Full Service")
- ✅ CRE property type classification
- ✅ 48 months history (vs 36)
- ✅ Optimized indexes for Looker queries

**Use**:
- Geographic heat maps by ZIP
- Detailed sector drill-downs
- Looker Studio dashboards

**Keep Both**: Use `formation_trends` for quick county overviews, `formation_trends_detailed` for deep-dive analysis.

---

## Next Steps

1. **✅ Apply the view**: `python scripts/apply_looker_formation_trends.py --refresh`

2. **✅ Connect Looker Studio**: Use PostgreSQL connector to Supabase

3. **✅ Build first dashboard**: Follow Step 3 guide above

4. **Share dashboard**: Click "Share" → Add stakeholder emails

5. **Schedule email reports**: "Schedule email delivery" → Daily/Weekly

6. **Create additional dashboards**:
   - Restaurant trends (filter: `is_restaurant = true`)
   - Medical office trends (filter: `is_medical = true`)
   - ZIP code rankings (sort by `formation_count` DESC)

7. **Integrate external data**: Add population, economic indicators, real estate data

---

## Summary

**What you're implementing**:
- ✅ One new materialized view (`app.formation_trends_detailed`)
- ✅ Adds ZIP code and granular NAICS dimensions
- ✅ Optimized for Looker Studio performance
- ✅ Keeps existing views intact (no breaking changes)

**Time investment**: 30 minutes setup, reusable forever

**Result**: Interactive Looker Studio dashboards showing new business trends by county, ZIP, and industry sector

**Not implementing** (from original proposal): Phases 1-5 of the full Texas BI Pipeline (entity-location separation, unified sync, etc.) - **you don't need those for Looker visualization**.

---

## Questions?

- Schema details: See [DATA_CATALOG.md](DATA_CATALOG.md)
- Project architecture: See [CLAUDE.md](../CLAUDE.md)
- File GitHub issue with `[looker-studio]` tag
