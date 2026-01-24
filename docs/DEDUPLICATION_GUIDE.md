# Database Deduplication Guide

## Overview

The FirstLook database contains duplicate records that accumulated over time due to repeated ETL runs without proper idempotent handling. This guide explains how to identify and remove these duplicates safely.

## The Problem

Analysis revealed significant duplication:

- **raw.sales_tax_permits**: 200,000 duplicates (78% of records)
- **raw.beverage_receipts**: 479,576 duplicates (96% of records)
- **raw.franchise_tax_status**: Clean (no duplicates)
- **raw.veteran_businesses**: Clean (no duplicates)

## Deduplication Strategy

The deduplication scripts use the following approach for each table:

### raw.sales_tax_permits
- **Unique Key**: `(taxpayer_number, outlet_number, responsibility_begin_date)`
- **Keep**: Most recent record by `loaded_at DESC`, then `socrata_id DESC`
- **Rationale**: Each taxpayer/outlet/begin_date combination should have exactly one record

### raw.beverage_receipts
- **Unique Key**: `(taxpayer_number, report_month)`
- **Keep**: Most recent record by `loaded_at DESC`
- **Rationale**: Each taxpayer should have one receipt record per month

### raw.franchise_tax_status
- **Unique Key**: `(taxpayer_number, snapshot_date)`
- **Keep**: Most recent record by `loaded_at DESC`
- **Rationale**: Each taxpayer should have one status per snapshot date

### raw.veteran_businesses
- **Unique Key**: `filing_number` (primary key)
- **Keep**: Most recent record by `loaded_at DESC`
- **Rationale**: Filing number is unique identifier from TX Secretary of State

## Usage

### Step 1: Analyze Current Duplicates

Before making any changes, analyze the current state of duplicates:

```bash
python scripts/analyze_duplicates.py
```

This script:
- Counts total records in each table
- Identifies duplicate groups
- Shows examples of the most duplicated records
- Provides a summary table

**Example Output**:
```
[*] Analyzing raw.sales_tax_permits...
  Total records: 255,832
  NULL socrata_id: 52,400
  Duplicate socrata_ids: 10
  Duplicate (taxpayer_number, outlet_number): 10

  Top business key duplicates:
    12708840850/120: 7 records
    12713151772/546: 7 records
```

### Step 2: Dry Run Deduplication

Test the deduplication without making changes:

```bash
python scripts/dedupe_database.py --dry-run
```

This script:
- Shows how many records would be deleted
- Displays before/after counts for each table
- Calculates percentage of records removed
- **DOES NOT modify the database** (rolls back all changes)

**Example Output**:
```
[*] Deduplicating raw.sales_tax_permits...
  Before: 255,832 records
  After:  55,832 records
  Deleted: 200,000 duplicates
```

### Step 3: Execute Deduplication

When ready to proceed, execute the deduplication:

```bash
python scripts/dedupe_database.py --execute
```

**WARNING**: This will permanently delete duplicate records. You will be prompted to confirm:

```
WARNING: This will DELETE duplicate records from your database!
Are you sure you want to proceed? Type 'yes' to continue:
```

After successful deduplication, refresh materialized views:

```sql
SELECT core.refresh_leads();
```

## Safety Features

1. **Dry Run Mode**: Default mode that shows changes without committing
2. **Explicit Confirmation**: Requires typing 'yes' for execution
3. **Transaction Rollback**: If any error occurs, all changes are rolled back
4. **Audit Trail**: Keeps most recent records (by `loaded_at`) preserving newest data
5. **No Data Loss**: Only removes exact duplicates, never unique records

## What Gets Deleted

For each duplicate group, the script:
1. Identifies all records with the same unique key
2. Sorts by `loaded_at DESC` (most recent first)
3. Keeps the **first record** (most recent)
4. Deletes all other records (older duplicates)

## Technical Details

### Deduplication SQL Pattern

The script uses window functions to identify duplicates:

```sql
WITH ranked_records AS (
    SELECT
        socrata_id,
        ROW_NUMBER() OVER (
            PARTITION BY taxpayer_number, outlet_number, responsibility_begin_date
            ORDER BY loaded_at DESC NULLS LAST, socrata_id DESC NULLS LAST
        ) AS rn
    FROM raw.sales_tax_permits
),
records_to_delete AS (
    SELECT socrata_id
    FROM ranked_records
    WHERE rn > 1  -- Keep rank 1, delete 2+
)
DELETE FROM raw.sales_tax_permits
WHERE socrata_id IN (SELECT socrata_id FROM records_to_delete)
```

### Handling NULL Values

- `NULL` values in sort fields are pushed to the end (`NULLS LAST`)
- Records with `NULL loaded_at` are treated as oldest
- This ensures we always keep records with known timestamps

## Post-Deduplication Steps

After running deduplication:

1. **Refresh Materialized Views**:
   ```sql
   SELECT core.refresh_leads();
   ```

2. **Verify Data Integrity**:
   ```bash
   python scripts/analyze_duplicates.py
   ```
   Should show 0 duplicates for all tables.

3. **Test Application**:
   - Check that the daily call list loads correctly
   - Verify lead counts are reasonable
   - Spot-check a few specific taxpayer records

4. **Monitor Loading Process**:
   - Future ETL runs should use `ON CONFLICT DO NOTHING`
   - `socrata_id` should prevent new duplicates in sales_tax_permits
   - Unique constraints should prevent duplicates in other tables

## Preventing Future Duplicates

The deduplication scripts are a one-time fix. To prevent duplicates going forward:

1. **Use Idempotent Loading**: All ETL scripts should use:
   ```sql
   INSERT INTO ...
   ON CONFLICT (unique_key) DO NOTHING
   ```

2. **Primary Keys**: Ensure all raw tables have proper primary keys:
   - `raw.sales_tax_permits`: `socrata_id`
   - `raw.beverage_receipts`: Unique constraint on `(taxpayer_number, report_month)`
   - `raw.franchise_tax_status`: Unique constraint on `(taxpayer_number, snapshot_date)`
   - `raw.veteran_businesses`: `filing_number`

3. **Monitor Loading**: Check for duplicates periodically:
   ```bash
   python scripts/analyze_duplicates.py
   ```

## Troubleshooting

### Script Fails with Connection Error
- Verify `DATABASE_URL` is set in `.env`
- Check database is accessible
- Ensure Supabase connection allows SSL

### Deleted More Records Than Expected
- Review the dry-run output carefully
- Check that unique keys match your understanding
- Verify `loaded_at` timestamps are populated

### Application Behaves Differently
- Refresh materialized views: `SELECT core.refresh_leads();`
- Check for NULL values in key fields
- Verify core.leads view query is correct

## Scripts Reference

### analyze_duplicates.py

**Purpose**: Analyze and report duplicate records

**Usage**:
```bash
python scripts/analyze_duplicates.py
```

**Output**:
- Total record counts per table
- Number of duplicate groups
- Examples of most duplicated records
- Summary table with status

**Safe**: Read-only, makes no changes

### dedupe_database.py

**Purpose**: Remove duplicate records

**Usage**:
```bash
# Safe dry-run (default)
python scripts/dedupe_database.py --dry-run

# Execute deduplication (WARNING: deletes records)
python scripts/dedupe_database.py --execute
```

**Options**:
- `--dry-run`: Show changes without committing (default)
- `--execute`: Actually delete duplicates (requires confirmation)

**Output**:
- Before/after record counts
- Number of records deleted
- Percentage removed per table
- Summary table

## Additional Notes

### Performance

- Deduplication uses window functions (efficient in PostgreSQL)
- Operations are done in a single transaction (atomic)
- Expected runtime: 1-5 minutes depending on table size

### Database Impact

- Read locks during analysis (minimal impact)
- Write locks during deduplication (blocks concurrent writes)
- Recommend running during low-traffic periods

### Backup Recommendation

Before running `--execute`, consider taking a database snapshot:

1. Use Supabase dashboard to create a backup
2. Or use `pg_dump` for local backup:
   ```bash
   pg_dump $DATABASE_URL > backup_before_dedupe.sql
   ```

## Support

For issues or questions:
1. Review this guide thoroughly
2. Check the dry-run output carefully
3. Test on a development database first
4. Verify backups are available before executing
