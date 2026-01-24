# San Marcos to Waco Corridor → HubSpot Pipeline

## Overview

End-to-end pipeline for exporting commercial real estate leads from the San Marcos to Waco corridor to HubSpot CRM with veteran-owned business flagging.

## Geographic Coverage

**8 Counties** in the I-35 corridor:
- **Hays County** (San Marcos)
- Comal County (New Braunfels)
- Guadalupe County
- Caldwell County
- Travis County (Austin)
- Williamson County (Round Rock, Georgetown)
- Bell County (Temple, Killeen)
- **McLennan County** (Waco)

## Lead Signals

The pipeline identifies three types of high-value leads:

### 1. New Openings (107 leads)
- Sales tax permits with opening dates in next 90 days
- Businesses actively searching for space
- **Golden Window**: 30-90 days before opening (highest urgency)

### 2. Revenue Spikes (Expansion Signal)
- Month-over-month revenue growth >20% from beverage receipts
- Indicates business growth requiring additional space
- Tracked over last 6 months

### 3. Veteran-Owned Businesses (115 leads)
- Matched against TX Secretary of State veteran business registry
- Flagged with `[VETERAN]` prefix in deal names
- Prioritized in sync order (veterans first)
- Included in metadata in deal description

## Data Pipeline Architecture

```
Texas Open Data Portal (Socrata API)
    ↓
raw.sales_tax_permits (immutable source data)
raw.beverage_receipts (revenue tracking)
raw.veteran_businesses (TX SOS registry)
    ↓
app.corridor_hubspot_leads (materialized view)
    ├── DISTINCT ON (taxpayer_number, outlet_number)
    ├── Geographic filter (8 counties)
    ├── Signal detection (openings, spikes, veterans)
    └── Lead scoring (60-90 points)
    ↓
HubSpot CRM
    ├── Contacts (company records)
    ├── Deals (opportunities)
    └── Associations (contact → deal links)
```

## Files Created

### SQL View
- **[scripts/create_corridor_view.sql](scripts/create_corridor_view.sql)**: Materialized view definition
  - Deduplicates records with `DISTINCT ON`
  - Joins veteran data, revenue analytics
  - Calculates lead scores and signals
  - Filters to corridor counties

### Python Scripts
- **[scripts/sync_corridor_to_hubspot.py](scripts/sync_corridor_to_hubspot.py)**: Main sync script
  - Creates/updates HubSpot contacts
  - Creates deals with veteran flags
  - Associates contacts to deals
  - Rate-limited API calls (90 req/10s)

- **[scripts/apply_corridor_view.py](scripts/apply_corridor_view.py)**: View creation helper
- **[scripts/check_corridor_stats.py](scripts/check_corridor_stats.py)**: Lead statistics
- **[scripts/check_duplicates.py](scripts/check_duplicates.py)**: Duplicate detection

## Lead Statistics

**Total Unique Leads**: 221

### By Signal
| Signal | Veterans | Non-Veterans | Total |
|--------|----------|--------------|-------|
| Active Business | 114 | 0 | 114 |
| New Opening | 1 | 106 | 107 |

### By County
| County | Veterans | Non-Veterans | Total |
|--------|----------|--------------|-------|
| TRAVIS | 27 | 46 | 73 |
| WILLIAMSON | 18 | 22 | 40 |
| BELL | 18 | 10 | 28 |
| COMAL | 21 | 7 | 28 |
| GUADALUPE | 19 | 7 | 26 |
| HAYS | 8 | 7 | 15 |
| MCLENNAN | 4 | 4 | 8 |
| CALDWELL | 0 | 3 | 3 |

## HubSpot Integration

### Deal Properties (Standard Fields)
- **dealname**: `[VETERAN] Business Name - City, County` or `Business Name - City, County`
- **pipeline**: `default` (Leases)
- **dealstage**: `appointmentscheduled` (Intake/Needs Analysis)
- **description**: Multi-line with lead signal, veteran status, score, revenue growth
- **closedate**: Planned opening date (if available)
- **amount**: Annual revenue estimate (monthly × 12)

### Contact Properties
- **company**: Business name
- **address, city, state, zip**: Location data
- **firstlook_taxpayer_number**: TX taxpayer ID (for deduplication)
- **firstlook_county**: County name
- **firstlook_naics_code**: Industry classification
- **firstlook_outlet_number**: Location number
- **firstlook_source**: "San Marcos to Waco Corridor"

### Veteran Identification
Veterans are identified by:
1. **Deal Name Prefix**: `[VETERAN]` at start of deal name
2. **Deal Description**: `Veteran-Owned: YES` line
3. **Sort Priority**: Veterans synced first

## Usage

### Refresh the View
```bash
python scripts/apply_corridor_view.py
```

### View Statistics
```bash
python scripts/check_corridor_stats.py
```

### Check for Duplicates
```bash
python scripts/check_duplicates.py
```

### Sync to HubSpot

**Dry Run** (preview without syncing):
```bash
python scripts/sync_corridor_to_hubspot.py --dry-run
```

**Sync Limited Records**:
```bash
python scripts/sync_corridor_to_hubspot.py --limit 50
```

**Sync All Leads**:
```bash
python scripts/sync_corridor_to_hubspot.py
```

**Refresh View Before Sync**:
```bash
python scripts/sync_corridor_to_hubspot.py --refresh-view
```

## Lead Scoring

Leads are scored 60-90 points based on signals:

| Signal | Score |
|--------|-------|
| Opening in 0-30 days | 90 |
| Opening in 30-90 days (Golden Window) | 85 |
| Revenue spike ≥50% | 80 |
| Revenue spike 20-50% | 70 |
| Veteran-owned (baseline) | 65 |
| Default (qualified) | 60 |

## Deduplication Strategy

The original raw data contained **404 records** with **183 duplicates** due to:
- Multiple records with NULL `socrata_id`
- Same taxpayer_number + outlet_number combination

**Solution**: `DISTINCT ON (taxpayer_number, outlet_number)` in view
- Prefers records with `socrata_id` (NOT NULL)
- Then most recent by `loaded_at DESC`
- **Result**: 221 unique businesses

## SQL Query Example

The core query structure:

```sql
SELECT DISTINCT ON (stp.taxpayer_number, stp.outlet_number)
    stp.taxpayer_number,
    stp.taxpayer_name AS business_name,
    CASE WHEN vm.is_veteran = TRUE THEN 'YES' ELSE 'NO' END AS is_veteran,
    -- ... other fields
FROM raw.sales_tax_permits stp
INNER JOIN target_counties tc
    ON stp.outlet_county_code = tc.county_code
LEFT JOIN veteran_match vm
    ON stp.taxpayer_number = vm.taxpayer_number
LEFT JOIN latest_revenue_spike lrs
    ON stp.taxpayer_number = lrs.taxpayer_number
WHERE
    stp.responsibility_end_date IS NULL
    AND (
        -- New opening signal
        (stp.outlet_first_sales_date BETWEEN CURRENT_DATE AND CURRENT_DATE + INTERVAL '90 days')
        -- Revenue spike signal
        OR lrs.has_revenue_spike = TRUE
        -- Veteran signal
        OR vm.is_veteran = TRUE
    )
ORDER BY
    stp.taxpayer_number,
    stp.outlet_number,
    stp.socrata_id NULLS LAST,
    stp.loaded_at DESC
```

## Rate Limiting

HubSpot API limits: **100 requests per 10 seconds**

The sync script implements:
- Conservative limit: **90 requests per 10 seconds**
- Automatic throttling
- Retry on 429 (rate limit) responses
- Sequential processing (1 contact + 1 deal per lead = 2 API calls)

**Estimated sync time**: 221 leads × 2 calls = 442 API calls ≈ **50 seconds**

## Maintenance

### Daily Refresh
```bash
# Refresh view to capture new permits
python scripts/apply_corridor_view.py

# Sync new/updated leads
python scripts/sync_corridor_to_hubspot.py
```

### Monitoring
```bash
# Check lead counts
python scripts/check_corridor_stats.py

# Verify no duplicates
python scripts/check_duplicates.py
```

## Environment Variables

Required in `.env`:
```env
DATABASE_URL=postgresql://user:password@host:port/database
HUBSPOT_ACCESS_TOKEN=your_hubspot_api_token
```

## Success Metrics

✅ **221 unique leads** identified
✅ **115 veteran-owned businesses** flagged
✅ **107 new openings** (next 90 days)
✅ **183 duplicate records** removed
✅ **8 counties** in I-35 corridor
✅ **3 signal types** (openings, spikes, veterans)
✅ **HubSpot pipeline** configured for Leases
✅ **Rate-limited API** sync (90 req/10s)

## Next Steps

1. **Monitor first sync**: Check HubSpot for deal creation
2. **Verify veteran flags**: Ensure `[VETERAN]` prefix appears
3. **Setup daily cron**: Automate view refresh + sync
4. **Expand signals**: Add CAD data, franchise tax
5. **Custom properties**: Create HubSpot custom fields for veteran_owned, lead_signal, etc.

---

**Generated**: $(date)
**Pipeline Version**: 1.0
**Total Pipeline Runtime**: End-to-end sync in ~1 minute
