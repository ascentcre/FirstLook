# HubSpot Lead Sources - Business Logic Explanation

## Current Status

Based on database analysis:
- **Main Table** (`sales_tax_permits`): 11 leads ready for HubSpot
- **Corridor View** (`app.corridor_hubspot_leads`): 221 leads (deduplicated)
- **Your HubSpot**: 600+ deals already present

## Two Separate Lead Pipelines

### Pipeline #1: Main FirstLook Sync (Existing System)

**Script**: `cli/hubspot_sync.py` → `services/hubspot_sync.py`

**Data Source**: `sales_tax_permits` table (core schema)

**Selection Criteria**:
1. `lead_score >= 60` (default, configurable with `--min-score`)
2. `hubspot_pipeline IS NOT NULL`
3. `hubspot_pipeline NOT IN ('Skip', 'Needs Review')`
4. County in `TARGET_COUNTIES` (20 counties from settings)

**Target Counties** (from `config/settings.py`):
- BASTROP, BELL, BLANCO, BRAZOS, BURNET
- CALDWELL, COMAL, CORYELL, ELLIS, FALLS
- GUADALUPE, HAYS, JOHNSON, LEE, LIMESTONE
- LLANO, MCLENNAN, MILAM, TRAVIS, WILLIAMSON

**Pipeline Assignment** (via `services/pipeline_router.py`):
```
LEASES:
  - Confirmed tenants (is_tenant = true)
  - Golden Window (30-90 days to opening, address TBD)
  - New Entrants (first location)
  - Expansions (multi-unit operators)
  - Rocket Ships (15%+ MoM growth, 3 consecutive months)

SALES & ACQUISITIONS:
  - Owner-occupied (is_tenant = false)
  - Distressed (20%+ MoM decline or 40%+ YoY decline)
  - High-value owner properties (score >= 60)

NEEDS REVIEW:
  - Unknown tenant status
  - Low occupancy confidence (< 0.5)
  - Under Review designation

SKIP:
  - Home-based businesses
  - Low quality (score < 30)
```

**Usage**:
```bash
# Sync all pipelines
python cli/hubspot_sync.py all --limit 50 --min-score 60

# Sync leases only
python cli/hubspot_sync.py leases --limit 100

# Specific counties
python cli/hubspot_sync.py all --counties TRAVIS,WILLIAMSON
```

### Pipeline #2: Corridor Veteran Sync (New System)

**Script**: `scripts/sync_corridor_to_hubspot.py`

**Data Source**: `app.corridor_hubspot_leads` (materialized view)

**Selection Criteria**:
1. **8 counties only**: Hays, Comal, Guadalupe, Caldwell, Travis, Williamson, Bell, McLennan
2. **Must have at least ONE signal**:
   - New opening (within 90 days)
   - Revenue spike (>20% MoM growth)
   - Veteran-owned (matched to TX SOS registry)
3. Active permits only
4. Deduplicated with `DISTINCT ON (taxpayer_number, outlet_number)`

**Unique Features**:
- Veteran-owned businesses flagged as `[VETERAN]` in deal name
- Veteran status in deal description
- Veterans prioritized in sync order
- Focused on I-35 corridor (San Marcos to Waco)

**Lead Breakdown**:
- Total: 221 unique businesses
- Veterans: 115 (52%)
- Non-veterans: 106 (48%)
- New openings: 107
- Revenue spikes: Included in "Active Business"

**Usage**:
```bash
# Dry run (preview)
python scripts/sync_corridor_to_hubspot.py --dry-run

# Sync all 221 leads
python scripts/sync_corridor_to_hubspot.py

# Refresh view first
python scripts/sync_corridor_to_hubspot.py --refresh-view
```

## Why You Have 600+ Deals in HubSpot

The 600+ deals likely came from **previous runs** of the main FirstLook sync (`cli/hubspot_sync.py`), which:

1. **Pulls from larger dataset**: All 20 TARGET_COUNTIES, not just 8 corridor counties
2. **No deduplication**: May have synced the same business multiple times if data had duplicates
3. **Broader criteria**: Any lead with score >= 60 and assigned pipeline
4. **Historical runs**: Could have been run multiple times with different parameters

### To Verify What Was Synced

Check your HubSpot deals for these patterns:

**From Main Sync** (services/hubspot_sync.py):
- Deal names: `Business Name - [Status]` format
- Custom properties: `firstlook_id`, `firstlook_lead_status_leases`, `firstlook_is_tenant`
- Source: "Texas Open Data Portal" (in contact)

**From Corridor Sync** (scripts/sync_corridor_to_hubspot.py):
- Deal names: `[VETERAN] Business Name - City, County` or `Business Name - City, County`
- Deal description: Contains "Veteran-Owned: YES/NO"
- Source: "San Marcos to Waco Corridor" (in contact)

## Recommended Next Steps

1. **Audit HubSpot deals**:
   - Filter by `firstlook_source` contact property
   - Check creation dates
   - Identify duplicates

2. **Choose your sync strategy**:
   - Use **main sync** for broad coverage (20 counties)
   - Use **corridor sync** for focused veteran outreach (8 counties)
   - Or use both for different purposes

3. **Clean up duplicates** (if needed):
   - Export HubSpot deals
   - Identify duplicates by `firstlook_taxpayer_number`
   - Merge or delete duplicates in HubSpot

4. **Set up scheduled syncs**:
   ```bash
   # Daily cron job for corridor leads
   0 8 * * * cd /path/to/FirstLook && python scripts/sync_corridor_to_hubspot.py

   # Weekly sync for main table
   0 9 * * 1 cd /path/to/FirstLook && python cli/hubspot_sync.py all --min-score 60
   ```

## Key Differences

| Feature | Main Sync | Corridor Sync |
|---------|-----------|---------------|
| Counties | 20 (all TARGET_COUNTIES) | 8 (I-35 corridor) |
| Data Source | `sales_tax_permits` table | Materialized view |
| Deduplication | No (at database level) | Yes (DISTINCT ON) |
| Veteran Flag | No | Yes |
| Lead Signals | Status-based (Golden Window, New Entrant, etc.) | 3 explicit signals (opening, spike, veteran) |
| Scoring | 0-100 (complex algorithm) | 60-90 (simplified) |
| Pipeline Assignment | Automated (PipelineRouter) | All go to Leases |

## Current Database State

**Main Table** (`sales_tax_permits`):
- 11 leads currently eligible for HubSpot
- Status: 9 New Entrants, 2 Expansions
- All assigned to Leases pipeline
- Counties: Various (using county codes like 227, 105, etc.)

**Corridor View** (`app.corridor_hubspot_leads`):
- 221 unique leads
- 115 veteran-owned (YES)
- 106 non-veteran (NO)
- Top counties: Travis (73), Williamson (40), Bell (28), Comal (28)

The small number (11) in the main table suggests:
1. Most leads were already synced (have `hubspot_synced_at` timestamp)
2. Or pipeline assignment hasn't been run recently
3. Or data hasn't been loaded recently

To see all leads regardless of sync status:
```sql
SELECT COUNT(*) FROM sales_tax_permits WHERE lead_score >= 60;
```
