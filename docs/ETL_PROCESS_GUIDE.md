# FirstLook ETL Process Guide

**Purpose**: Step-by-step walkthrough of how data flows from external APIs into materialized views
**Audience**: Developers, data engineers, analysts
**Last Updated**: 2026-01-25

---

## Table of Contents

1. [Overview](#overview)
2. [Step-by-Step ETL Flow](#step-by-step-etl-flow)
3. [Code Walkthrough](#code-walkthrough)
4. [Data Transformation Rules](#data-transformation-rules)
5. [Error Handling](#error-handling)
6. [Performance Considerations](#performance-considerations)

---

## Overview

The FirstLook ETL pipeline follows a **three-layer architecture**:

```
EXTRACT              TRANSFORM           LOAD
---------            ----------          ------
API Call   →   Parse & Normalize   →   Raw Schema   →   Enrich   →   App Views
```

**Key Principles:**
1. **Idempotency**: Every step can be re-run safely
2. **Immutability**: Raw data never modified, only appended
3. **Auditability**: Every record tagged with `loaded_at` timestamp
4. **Incremental**: Load only what changed since last run

---

## Step-by-Step ETL Flow

### Phase 1: EXTRACT - Fetch from Texas Open Data Portal

**File**: `data/texas_odp.py`
**Function**: `fetch_sales_tax_permits()`

#### Step 1.1: Build API Request

```python
from data.texas_odp import TexasODPClient

client = TexasODPClient(app_token='YOUR_TOKEN')

# API endpoint
endpoint = 'https://data.texas.gov/resource/jrea-zgmq.json'

# Build query parameters
params = {
    '$limit': 1000,                    # Page size
    '$offset': 0,                      # Starting record
    '$where': "outlet_permit_issue_date >= '2024-01-01' AND outlet_county='227'",
    '$order': 'outlet_permit_issue_date DESC'
}
```

**What's Happening:**
- Uses Socrata SODA 2.0 API
- Maximum 1000 records per request (API limit)
- Filters by date and county server-side (faster than client-side)
- Orders by date to get newest first

#### Step 1.2: Paginate Through Results

```python
def fetch_sales_tax_permits(start_date, end_date, county_code):
    """Fetch all permits with pagination"""
    all_records = []
    offset = 0
    batch_size = 1000

    while True:
        params = {
            '$limit': batch_size,
            '$offset': offset,
            '$where': f"outlet_permit_issue_date >= '{start_date}' "
                     f"AND outlet_permit_issue_date <= '{end_date}' "
                     f"AND outlet_county='{county_code}'"
        }

        response = requests.get(endpoint, params=params, timeout=30)
        response.raise_for_status()

        batch = response.json()

        if not batch:  # No more records
            break

        all_records.extend(batch)
        offset += batch_size

        print(f"Fetched {len(all_records)} records so far...")

    return all_records
```

**What's Happening:**
- Loops until API returns empty array
- Increments offset by 1000 each iteration
- Collects all records into single list
- Progress logging every batch

#### Step 1.3: Handle API Response

**Example API Response:**
```json
{
  "taxpayer_number": "32062101541",
  "outlet_number": "00001",
  "outlet_permit_issue_date": "2024-06-15T00:00:00.000",
  "outlet_name": "PLUCKERS WING BAR",
  "outlet_address": "9070 RESEARCH BLVD",
  "outlet_city": "AUSTIN",
  "outlet_county": "227",
  "outlet_state": "TX",
  "outlet_zip": "78758",
  "outlet_naics_code": "722110",
  "outlet_status": "Active"
}
```

**Data Issues to Handle:**
- Dates as ISO strings (need parsing)
- County as code "227" not name "TRAVIS"
- Outlet number has leading zeros "00001" → "1"
- Missing/NULL fields

---

### Phase 2: TRANSFORM - Parse & Normalize

**File**: `services/raw_data_loader.py`
**Function**: `load_sales_tax_permits()`

#### Step 2.1: Date Parsing

```python
from datetime import datetime

def parse_date(date_str):
    """Parse Texas ODP date format to Python date"""
    if not date_str:
        return None

    # Handle multiple formats
    formats = [
        '%Y-%m-%dT%H:%M:%S.%f',  # ISO with milliseconds
        '%Y-%m-%dT%H:%M:%S',      # ISO without milliseconds
        '%Y-%m-%d'                # Simple date
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue

    raise ValueError(f"Cannot parse date: {date_str}")

# Example
permit_date = parse_date("2024-06-15T00:00:00.000")
# Result: date(2024, 6, 15)
```

#### Step 2.2: County Normalization

```python
def normalize_county(county_value):
    """Ensure county is stored as code, not name"""
    # Already a code
    if county_value and county_value.isdigit():
        return county_value.zfill(3)  # Pad to 3 digits: "27" → "027"

    # Map name to code
    COUNTY_MAP = {
        'TRAVIS': '227',
        'WILLIAMSON': '246',
        'HAYS': '105',
        'BELL': '014',
        'BURNET': '027'
    }

    return COUNTY_MAP.get(county_value, county_value)

# Examples
normalize_county("227")      # → "227"
normalize_county("27")       # → "027"
normalize_county("TRAVIS")   # → "227"
```

#### Step 2.3: Outlet Number Normalization

```python
def normalize_outlet_number(outlet_str):
    """Strip leading zeros from outlet number"""
    if not outlet_str:
        return None

    # "00001" → "1", "00042" → "42"
    return str(int(outlet_str))

# Examples
normalize_outlet_number("00001")  # → "1"
normalize_outlet_number("00042")  # → "42"
```

#### Step 2.4: Build Insert Record

```python
def transform_permit_record(raw_record):
    """Transform API record to database format"""
    return {
        'taxpayer_number': raw_record.get('taxpayer_number'),
        'outlet_number': normalize_outlet_number(raw_record.get('outlet_number')),
        'outlet_permit_issue_date': parse_date(raw_record.get('outlet_permit_issue_date')),
        'outlet_name': raw_record.get('outlet_name'),
        'outlet_address': raw_record.get('outlet_address'),
        'outlet_city': raw_record.get('outlet_city'),
        'outlet_county_code': normalize_county(raw_record.get('outlet_county')),
        'outlet_state': raw_record.get('outlet_state', 'TX'),
        'outlet_zip': raw_record.get('outlet_zip'),
        'outlet_naics_code': raw_record.get('outlet_naics_code', '000000'),
        'outlet_status': raw_record.get('outlet_status'),
        'responsibility_begin_date': parse_date(raw_record.get('responsibility_begin_date')),
        'loaded_at': datetime.now(),
        'source_file': 'texas_odp'
    }
```

---

### Phase 3: LOAD - Insert to Raw Schema

**File**: `services/raw_data_loader.py`
**Function**: `load_sales_tax_permits()`

#### Step 3.1: Database Connection

```python
from config.database import Database

db = Database()

with db.get_connection() as conn:
    with conn.cursor() as cur:
        # Your SQL here
        conn.commit()  # Auto-rollback on error
```

**Connection Pattern:**
- Uses context manager for automatic cleanup
- Auto-commit on success
- Auto-rollback on exception
- Connection pooling handled by Database class

#### Step 3.2: Idempotent Insert

```sql
INSERT INTO raw.sales_tax_permits (
    taxpayer_number,
    outlet_number,
    outlet_permit_issue_date,
    outlet_name,
    outlet_address,
    outlet_city,
    outlet_county_code,
    outlet_state,
    outlet_zip,
    outlet_naics_code,
    outlet_status,
    responsibility_begin_date,
    loaded_at,
    source_file
)
VALUES (
    %(taxpayer_number)s,
    %(outlet_number)s,
    %(outlet_permit_issue_date)s,
    %(outlet_name)s,
    %(outlet_address)s,
    %(outlet_city)s,
    %(outlet_county_code)s,
    %(outlet_state)s,
    %(outlet_zip)s,
    %(outlet_naics_code)s,
    %(outlet_status)s,
    %(responsibility_begin_date)s,
    %(loaded_at)s,
    %(source_file)s
)
ON CONFLICT (taxpayer_number, outlet_number) DO NOTHING;
```

**Key Points:**
- **ON CONFLICT DO NOTHING**: If record exists (same taxpayer + outlet), skip
- **Idempotent**: Can run same load 100 times, only inserts once
- **Safe**: Won't overwrite existing data
- **Audit**: Original `loaded_at` preserved

#### Step 3.3: Batch Insert for Performance

```python
def load_sales_tax_permits(records):
    """Load permits with batch insert"""
    db = Database()

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            # Transform all records
            transformed = [transform_permit_record(r) for r in records]

            # Batch insert using executemany
            insert_sql = """
                INSERT INTO raw.sales_tax_permits (...)
                VALUES (...)
                ON CONFLICT DO NOTHING
            """

            cur.executemany(insert_sql, transformed, prepare=False)

            inserted_count = cur.rowcount
            conn.commit()

            print(f"Inserted {inserted_count} new permits")
            print(f"Skipped {len(records) - inserted_count} duplicates")

    return inserted_count
```

**Performance:**
- `executemany()` sends all records in one round-trip
- ~10x faster than individual inserts
- Transactional: all-or-nothing commit

---

### Phase 4: ENRICH - Create Materialized Views

**File**: `models/app_views_schema.sql`
**Execution**: `scripts/apply_app_views.py`

#### Step 4.1: Drop Existing Views

```sql
DROP MATERIALIZED VIEW IF EXISTS app.cre_prospects CASCADE;
DROP MATERIALIZED VIEW IF EXISTS app.formation_trends CASCADE;
DROP MATERIALIZED VIEW IF EXISTS app.revenue_trends CASCADE;
DROP MATERIALIZED VIEW IF EXISTS app.expansion_tracker CASCADE;
DROP MATERIALIZED VIEW IF EXISTS app.distress_signals CASCADE;
```

**Why CASCADE?**
- Removes dependent objects automatically
- Recreates indexes fresh
- Prevents orphaned dependencies

#### Step 4.2: Create View with Business Logic

```sql
CREATE MATERIALIZED VIEW app.cre_prospects AS

-- Example Signal: New Formations
WITH new_formations AS (
    SELECT
        'new_formation' AS signal_type,
        'new_entrant' AS business_stage,
        p.outlet_name AS business_name,
        p.outlet_address AS location_address,
        p.outlet_city AS location_city,
        p.outlet_county_code AS location_county,
        p.outlet_zip AS location_zip,
        p.outlet_permit_issue_date AS submission_date,
        NULL::DATE AS opening_date,
        CURRENT_DATE - p.outlet_permit_issue_date AS days_since_submission,
        NULL::INTEGER AS days_to_opening,

        -- Property type mapping from NAICS
        CASE
            WHEN LEFT(p.outlet_naics_code, 2) = '44' THEN 'Retail'
            WHEN LEFT(p.outlet_naics_code, 2) = '45' THEN 'Retail'
            WHEN LEFT(p.outlet_naics_code, 3) = '722' THEN 'Restaurant/Bar'
            WHEN LEFT(p.outlet_naics_code, 3) = '621' THEN 'Medical Office'
            WHEN LEFT(p.outlet_naics_code, 2) = '52' THEN 'Office'
            WHEN LEFT(p.outlet_naics_code, 2) = '54' THEN 'Office'
            ELSE 'Commercial'
        END AS property_type_target,

        p.outlet_naics_code AS naics_code,

        -- Scoring logic
        85 AS base_score,  -- New formations score high
        'A' AS prospect_tier,

        p.taxpayer_number,
        p.outlet_number

    FROM raw.sales_tax_permits p
    WHERE p.outlet_number = '1'  -- First location only
      AND p.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '12 months'
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027')
      AND p.outlet_address NOT ILIKE '%PO BOX%'  -- Exclude home-based
)

-- Union all signals
SELECT * FROM new_formations
UNION ALL
SELECT * FROM pre_opening
UNION ALL
-- ... other signals ...

ORDER BY base_score DESC, days_to_opening ASC;
```

**What's Happening:**
1. Each CTE (Common Table Expression) defines one signal type
2. Applies business rules (filters, scoring)
3. Maps NAICS codes to property types
4. Unions all signals into single view
5. Orders by priority (score, urgency)

#### Step 4.3: Create Indexes for Performance

```sql
-- Unique index (required for CONCURRENT refresh)
CREATE UNIQUE INDEX idx_app_cre_prospects_pk
    ON app.cre_prospects(signal_type, business_name, location_county, submission_date, COALESCE(taxpayer_number, ''));

-- Query optimization indexes
CREATE INDEX idx_app_cre_prospects_score ON app.cre_prospects(base_score DESC);
CREATE INDEX idx_app_cre_prospects_county ON app.cre_prospects(location_county);
CREATE INDEX idx_app_cre_prospects_signal ON app.cre_prospects(signal_type);
CREATE INDEX idx_app_cre_prospects_tier ON app.cre_prospects(prospect_tier);
```

**Index Strategy:**
- **Unique index**: Enables CONCURRENT refresh
- **Score index**: Fast sorting for top prospects
- **County index**: Filter by geography
- **Signal index**: Filter by opportunity type

---

## Data Transformation Rules

### Date Transformations

| Source Field | Transformation | Target Field | Example |
|--------------|----------------|--------------|---------|
| `outlet_permit_issue_date` | Parse ISO → DATE | `submission_date` | "2024-06-15T00:00:00" → 2024-06-15 |
| `obligation_end_date_yyyymmdd` | "YYYY-MM-" → DATE 'YYYY-MM-01' | `report_month` | "2024-11-" → 2024-11-01 |
| `responsibility_begin_date` | Usually NULL, fallback to issue date | `opening_date` | NULL → use permit_date |

### County Transformations

| Input | Output | Logic |
|-------|--------|-------|
| "227" | "227" | Already code, keep |
| "27" | "027" | Pad to 3 digits |
| "TRAVIS" | "227" | Lookup from map |

### NAICS to Property Type

| NAICS | Property Type | Examples |
|-------|--------------|----------|
| 44*, 45* | Retail | Stores, supermarkets |
| 722* | Restaurant/Bar | Restaurants, bars |
| 621* | Medical Office | Clinics, dentists |
| 52*, 54* | Office | Banks, law firms |
| 31*, 32*, 33* | Industrial | Manufacturing |

### Revenue Calculations

**Year-over-Year Growth:**
```sql
YoY_Growth = ((Current_Month - Same_Month_Last_Year) / Same_Month_Last_Year) * 100

-- Example
-- Nov 2025: $50,000
-- Nov 2024: $40,000
-- YoY = (($50k - $40k) / $40k) * 100 = 25%
```

**Requires:**
- 12 consecutive months of baseline data
- Current month data
- LAG() window function with PARTITION BY business

---

## Error Handling

### API Errors

```python
def fetch_with_retry(url, params, max_retries=3):
    """Fetch with exponential backoff"""
    for attempt in range(max_retries):
        try:
            response = requests.get(url, params=params, timeout=30)
            response.raise_for_status()
            return response.json()

        except requests.exceptions.Timeout:
            wait_time = 2 ** attempt  # 1s, 2s, 4s
            print(f"Timeout, retrying in {wait_time}s...")
            time.sleep(wait_time)

        except requests.exceptions.HTTPError as e:
            if e.response.status_code == 429:  # Rate limit
                print("Rate limited, waiting 60s...")
                time.sleep(60)
            else:
                raise

    raise Exception(f"Failed after {max_retries} retries")
```

### Database Errors

```python
def safe_load(records):
    """Load with transaction rollback on error"""
    db = Database()

    try:
        with db.get_connection() as conn:
            with conn.cursor() as cur:
                cur.executemany(insert_sql, records, prepare=False)
                conn.commit()

    except psycopg.errors.UniqueViolation as e:
        print(f"Duplicate key: {e.diag.constraint_name}")
        # Already exists, continue

    except psycopg.errors.ForeignKeyViolation as e:
        print(f"Foreign key error: {e}")
        raise  # Fatal, should not happen

    except Exception as e:
        print(f"Unexpected error: {e}")
        # conn auto-rollback on exception
        raise
```

### Data Quality Checks

```python
def validate_permit_record(record):
    """Check required fields before loading"""
    required = ['taxpayer_number', 'outlet_number', 'outlet_permit_issue_date']

    for field in required:
        if not record.get(field):
            raise ValueError(f"Missing required field: {field}")

    # Date validation
    if record['outlet_permit_issue_date'] > datetime.now().date():
        raise ValueError("Permit date in future")

    # County validation
    valid_counties = ['227', '246', '105', '014', '027']
    if record['outlet_county_code'] not in valid_counties:
        print(f"Warning: County {record['outlet_county_code']} not in target list")

    return True
```

---

## Performance Considerations

### Loading Performance

**Batch Size Tuning:**
```python
# Too small: Network overhead
batch_size = 10  # ❌ Slow (100 round-trips for 1000 records)

# Too large: Memory overhead
batch_size = 100000  # ❌ OOM risk

# Optimal: Balance
batch_size = 1000  # ✅ Good (API limit, 1 batch per request)
```

**Parallel Loading:**
```python
from concurrent.futures import ThreadPoolExecutor

def load_all_counties():
    """Load multiple counties in parallel"""
    counties = ['227', '246', '105', '014', '027']

    with ThreadPoolExecutor(max_workers=5) as executor:
        futures = [
            executor.submit(load_county, county)
            for county in counties
        ]

        results = [f.result() for f in futures]

    return sum(results)
```

### View Refresh Performance

**Refresh Benchmarks:**
| View | Records | Refresh Time | Method |
|------|---------|--------------|--------|
| cre_prospects | 594 | 0.5s | CONCURRENTLY |
| formation_trends | 1,024 | 0.3s | CONCURRENTLY |
| revenue_trends | 2,050 | 0.4s | CONCURRENTLY |
| expansion_tracker | 418 | 0.4s | CONCURRENTLY |
| distress_signals | 71 | 0.1s | CONCURRENTLY |

**Total Refresh Time**: ~2.4 seconds for all 5 views

**Optimization Tips:**
- Use CONCURRENTLY for production (allows queries during refresh)
- Schedule during low-traffic hours if possible
- Monitor index rebuild time (included in CONCURRENTLY)

---

## Complete Example: End-to-End

Here's a complete example loading data from API to materialized view:

```python
#!/usr/bin/env python3
"""
Complete ETL example: Sales tax permits
"""
from datetime import datetime, timedelta
from data.texas_odp import fetch_sales_tax_permits
from services.raw_data_loader import RawDataLoader
from config.database import Database

def run_daily_etl():
    """Daily ETL job"""

    # 1. EXTRACT: Fetch last 7 days
    print("Step 1: Extracting from Texas ODP...")
    end_date = datetime.now().date()
    start_date = end_date - timedelta(days=7)

    records = []
    for county in ['227', '246', '105', '014', '027']:
        county_records = fetch_sales_tax_permits(
            start_date=start_date,
            end_date=end_date,
            county_code=county
        )
        records.extend(county_records)
        print(f"  Fetched {len(county_records)} records from county {county}")

    print(f"Total records fetched: {len(records)}")

    # 2. TRANSFORM & LOAD: Insert to raw schema
    print("\nStep 2: Loading to raw schema...")
    loader = RawDataLoader()
    inserted = loader.load_sales_tax_permits(records)
    print(f"  Inserted {inserted} new records")
    print(f"  Skipped {len(records) - inserted} duplicates")

    # 3. REFRESH: Update materialized views
    print("\nStep 3: Refreshing materialized views...")
    db = Database()

    views = [
        'app.cre_prospects',
        'app.formation_trends',
        'app.expansion_tracker'
    ]

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for view in views:
                start_time = datetime.now()
                cur.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {view}", prepare=False)
                elapsed = (datetime.now() - start_time).total_seconds()
                print(f"  Refreshed {view} ({elapsed:.1f}s)")

        conn.commit()

    print("\n✓ ETL Complete!")

if __name__ == "__main__":
    run_daily_etl()
```

**Output:**
```
Step 1: Extracting from Texas ODP...
  Fetched 45 records from county 227
  Fetched 23 records from county 246
  Fetched 12 records from county 105
  Fetched 8 records from county 014
  Fetched 5 records from county 027
Total records fetched: 93

Step 2: Loading to raw schema...
  Inserted 67 new records
  Skipped 26 duplicates

Step 3: Refreshing materialized views...
  Refreshed app.cre_prospects (0.5s)
  Refreshed app.formation_trends (0.3s)
  Refreshed app.expansion_tracker (0.4s)

✓ ETL Complete!
```

---

## Next Steps

Now that you understand the ETL process:

1. **Run the full load**: `python scripts/load_from_2024.py`
2. **Schedule daily jobs**: Set up cron/Task Scheduler
3. **Monitor data quality**: Check [DATA_CATALOG.md](DATA_CATALOG.md) for metrics
4. **Query the views**: See query examples in catalog
5. **Export prospects**: `python scripts/export_top_prospects.py`

---

**Related Documentation:**
- [DATA_CATALOG.md](DATA_CATALOG.md) - Complete metadata reference
- [ANALYTICS_USAGE.md](ANALYTICS_USAGE.md) - Querying from R/Looker
- [WORKFLOW_AND_PROCESSES.md](WORKFLOW_AND_PROCESSES.md) - Business process flows
