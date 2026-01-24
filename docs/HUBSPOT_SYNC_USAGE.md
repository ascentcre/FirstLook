# HubSpot Sync Usage Guide

## Overview

The HubSpot sync service syncs leads from the FirstLook database to HubSpot CRM using batch API endpoints with proper rate limiting and duplicate handling.

## Setup

### 1. Apply Database Migration

Add the `hubspot_synced_at` field to track sync status:

```bash
python scripts/apply_hubspot_sync_migration.py
```

### 2. Configure Environment

Ensure `HUBSPOT_ACCESS_TOKEN` is set in your `.env` file:

```
HUBSPOT_ACCESS_TOKEN=your_hubspot_private_app_token
```

### 3. Route Leads to Pipelines

Before syncing, ensure leads are routed to pipelines:

```bash
# Auto-route unassigned leads
python cli/review.py route

# Or manually review
python cli/review.py review
```

## Usage

### CLI Commands

#### Sync All Pipelines

```bash
# Sync all leads (Leases + Sales & Acquisitions)
python cli/hubspot_sync.py all

# With options
python cli/hubspot_sync.py all --limit 50 --min-score 70
```

#### Sync Leases Pipeline Only

```bash
python cli/hubspot_sync.py leases

# With options
python cli/hubspot_sync.py leases --limit 100 --min-score 60
```

#### Sync Sales & Acquisitions Pipeline Only

```bash
python cli/hubspot_sync.py sales

# With options
python cli/hubspot_sync.py sales --limit 50 --min-score 65
```

#### Filter by Counties

```bash
python cli/hubspot_sync.py all --counties TRAVIS,WILLIAMSON,HAYS
```

### Python API

```python
from services.hubspot_sync import HubSpotSync
from services.pipeline_router import Pipeline

# Initialize sync service
syncer = HubSpotSync()

# Sync all pipelines
stats = syncer.sync_leads_to_hubspot()

# Sync specific pipeline
stats = syncer.sync_leads_to_hubspot(
    pipeline=Pipeline.LEASES,
    min_score=60,
    limit=100
)

# Sync with county filter
stats = syncer.sync_leads_to_hubspot(
    counties=["TRAVIS", "WILLIAMSON"],
    min_score=70
)
```

## Features

### Batch Processing

- Processes up to 100 contacts/deals per batch (HubSpot limit)
- Automatically batches large syncs
- Efficient API usage

### Rate Limiting

- Respects HubSpot rate limits (100 requests/10 seconds)
- Automatic throttling and retry on 429 errors
- Conservative limit (90 requests/10 seconds) for safety

### Duplicate Handling

- **Contacts**: Searches for existing contacts by `firstlook_taxpayer_number` before creating
  - Updates existing contacts if found
  - Creates new contacts only if not found
  - Prevents duplicate contacts
- **Deals**: Creates new deals each sync (expected behavior - one deal per sync)

### Date Formatting

- Converts ISO 8601 dates to Unix timestamps (milliseconds)
- Properly formats all date fields for HubSpot API

### Pipeline Support

- **Leases Pipeline**: `default` pipeline, `intake___needs_analysis` stage
- **Sales & Acquisitions Pipeline**: Custom pipeline ID, `s1__lead___prospecting` stage

### Contact-Deal Associations

- Automatically creates associations between contacts and deals
- Links businesses to their deal opportunities

## Sync Statistics

The sync returns a dictionary with statistics:

```python
{
    "contacts": 45,      # Number of contacts synced
    "deals": 45,         # Number of deals created
    "associations": 45,  # Number of contact-deal associations
    "errors": 0          # Number of errors encountered
}
```

## What Gets Synced

### Contact Properties

- Company name, address, city, state, ZIP
- First/last name (extracted from company name when possible)
- Custom properties:
  - `firstlook_taxpayer_number` (unique identifier)
  - `firstlook_property_type`
  - `firstlook_naics_code`
  - `firstlook_lead_score`
  - `firstlook_county`
  - `firstlook_source`
  - And more...

### Deal Properties (Leases)

- Deal name: "Lease Opportunity: [Business] - [City]"
- Pipeline: Leases
- Stage: Intake / Needs Analysis
- Custom properties:
  - `firstlook_lead_status`
  - `firstlook_is_tenant`
  - `firstlook_is_golden_window`
  - `firstlook_space_urgency`
  - `firstlook_first_sales_date`
  - And more...

### Deal Properties (Sales & Acquisitions)

- Deal name: "Acquisition Opportunity: [Business] - [City]"
- Pipeline: Sales & Acquisitions
- Stage: Lead / Prospecting
- Custom properties:
  - `firstlook_lead_status`
  - `firstlook_is_distressed`
  - `firstlook_is_owner_occupied`
  - `firstlook_acquisition_type`
  - And more...

## Sync Tracking

The `hubspot_synced_at` field tracks when each lead was last synced:

- Only unsynced leads or leads updated since last sync are processed
- Prevents duplicate syncs
- Allows incremental updates

## Error Handling

- Automatic retry on rate limit errors (429)
- Detailed error messages for API failures
- Continues processing remaining leads if batch fails
- Returns error count in statistics

## Best Practices

1. **Route First**: Always route leads to pipelines before syncing
2. **Start Small**: Test with `--limit 10` first
3. **Monitor Rate Limits**: For large syncs, the service handles throttling automatically
4. **Check Statistics**: Review sync stats to ensure all leads processed
5. **Incremental Syncs**: Run sync regularly to catch new/updated leads

## Troubleshooting

### "HUBSPOT_ACCESS_TOKEN is required"

- Check your `.env` file has the token set
- Verify the token is valid in HubSpot

### "Rate limited" messages

- Normal for large syncs - service automatically waits and retries
- If persistent, reduce batch size or add delays

### "Unknown pipeline" errors

- Ensure leads are routed using `python cli/review.py route`
- Check `hubspot_pipeline` field in database

### Contacts not associating with deals

- Verify both contacts and deals were created successfully
- Check statistics for counts

## Testing

Test with a small batch first:

```bash
# Test with 5 leads
python cli/hubspot_sync.py all --limit 5 --min-score 60
```

Check HubSpot to verify:
- Contacts created/updated
- Deals created in correct pipelines
- Associations linked properly
