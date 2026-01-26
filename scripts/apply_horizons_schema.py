#!/usr/bin/env python3
"""
Apply Horizons Schema Migration

Sets up database schema for Horizons 1/2/3 lead segmentation framework.
Adds Horizons fields to sales_tax_permits, creates TDLR licenses table,
and creates review queue tracking table.

Usage:
    python scripts/apply_horizons_schema.py
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from config.database import Database


def apply_horizons_schema():
    """Apply all Horizons schema changes"""

    db = Database()

    print("=" * 60)
    print("HORIZONS SCHEMA MIGRATION")
    print("=" * 60)

    # Read schema SQL file
    schema_file = project_root / "scripts" / "setup_horizons_schema.sql"

    if not schema_file.exists():
        print(f"ERROR: Schema file not found at {schema_file}")
        print("Creating inline schema...")
        sql_content = get_inline_schema()
    else:
        with open(schema_file, 'r', encoding='utf-8') as f:
            sql_content = f.read()

    # Split into individual statements
    statements = [stmt.strip() for stmt in sql_content.split(';') if stmt.strip()]

    print(f"\nExecuting {len(statements)} schema statements...\n")

    with db.get_connection() as conn:
        with conn.cursor() as cur:
            for idx, statement in enumerate(statements, 1):
                try:
                    # Get first line for logging
                    first_line = statement.split('\n')[0].strip()
                    if first_line.startswith('--'):
                        first_line = statement.split('\n')[1].strip() if len(statement.split('\n')) > 1 else statement[:50]

                    print(f"[{idx}/{len(statements)}] {first_line[:60]}...")

                    cur.execute(statement)
                    conn.commit()

                    print(f"  OK Success")

                except Exception as e:
                    # Check if error is benign (e.g., column already exists)
                    error_msg = str(e).lower()
                    if any(phrase in error_msg for phrase in [
                        'already exists',
                        'duplicate column',
                        'duplicate key',
                        'relation already exists'
                    ]):
                        print(f"  SKIP Already exists (skipping)")
                        conn.rollback()
                    else:
                        print(f"  ERROR: {e}")
                        conn.rollback()
                        raise

    print("\n" + "=" * 60)
    print("OK Horizons schema migration complete!")
    print("=" * 60)
    print("\nNext steps:")
    print("  1. Load veteran businesses: python scripts/load_veteran_businesses.py")
    print("  2. Load TDLR licenses: python scripts/load_tdlr_licenses.py")
    print("  3. Enrich permits: python cli/horizons.py enrich")
    print("  4. Calculate scores: python cli/horizons.py score")


def get_inline_schema():
    """Return inline SQL schema if file not found"""
    return """
-- ============================================================
-- HORIZONS SCHEMA MIGRATION
-- ============================================================

-- ============================================================
-- 1. EXTEND SALES_TAX_PERMITS TABLE
-- ============================================================

-- Horizons core fields
ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_tier VARCHAR(2);

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_score INTEGER DEFAULT 0;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_calculated_at TIMESTAMP;

-- Signal fields
ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS outlet_count INTEGER DEFAULT 1;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS is_space_intensive BOOLEAN DEFAULT FALSE;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS formation_age_months INTEGER;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS has_tabc_license BOOLEAN DEFAULT FALSE;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS has_tdlr_license BOOLEAN DEFAULT FALSE;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS principal_is_agent BOOLEAN;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS entity_agent_address_diff BOOLEAN;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS in_growth_corridor BOOLEAN DEFAULT FALSE;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS is_veteran_owned BOOLEAN DEFAULT FALSE;

-- Review workflow fields
ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_approved_by TEXT;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_approved_at TIMESTAMP;

ALTER TABLE sales_tax_permits
ADD COLUMN IF NOT EXISTS horizons_review_notes TEXT;

-- ============================================================
-- 2. CREATE INDEXES
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_stp_horizons_tier
    ON sales_tax_permits(horizons_tier);

CREATE INDEX IF NOT EXISTS idx_stp_horizons_score
    ON sales_tax_permits(horizons_score DESC);

CREATE INDEX IF NOT EXISTS idx_stp_veteran_owned
    ON sales_tax_permits(is_veteran_owned)
    WHERE is_veteran_owned = TRUE;

CREATE INDEX IF NOT EXISTS idx_stp_space_intensive
    ON sales_tax_permits(is_space_intensive)
    WHERE is_space_intensive = TRUE;

-- ============================================================
-- 3. CREATE RAW.TDLR_LICENSES TABLE
-- ============================================================

CREATE TABLE IF NOT EXISTS raw.tdlr_licenses (
    socrata_id TEXT PRIMARY KEY,
    license_number TEXT UNIQUE NOT NULL,
    license_type TEXT,
    license_expiration_date DATE,
    business_name TEXT,
    business_address TEXT,
    business_city TEXT,
    business_zip TEXT,
    business_county TEXT,
    taxpayer_number VARCHAR(11),
    license_status TEXT,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_tdlr_taxpayer
    ON raw.tdlr_licenses(taxpayer_number);

CREATE INDEX IF NOT EXISTS idx_tdlr_license_type
    ON raw.tdlr_licenses(license_type);

CREATE INDEX IF NOT EXISTS idx_tdlr_status
    ON raw.tdlr_licenses(license_status);

-- ============================================================
-- 4. CREATE APP.HORIZONS_REVIEW_QUEUE TABLE
-- ============================================================

CREATE TABLE IF NOT EXISTS app.horizons_review_queue (
    id SERIAL PRIMARY KEY,
    lead_id INTEGER REFERENCES sales_tax_permits(id),
    horizons_tier VARCHAR(2),
    horizons_score INTEGER,
    review_status VARCHAR(20) DEFAULT 'pending',
    exported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    reviewed_by TEXT,
    reviewed_at TIMESTAMP,
    reviewer_notes TEXT,
    UNIQUE(lead_id, exported_at)
);

CREATE INDEX IF NOT EXISTS idx_horizons_review_status
    ON app.horizons_review_queue(review_status);

CREATE INDEX IF NOT EXISTS idx_horizons_review_tier
    ON app.horizons_review_queue(horizons_tier);

-- ============================================================
-- 5. ADD COMMENTS
-- ============================================================

COMMENT ON COLUMN sales_tax_permits.horizons_tier IS
    'Horizons segmentation tier: H1 (60+ pts), H2 (40-59 pts), H3 (<40 pts)';

COMMENT ON COLUMN sales_tax_permits.horizons_score IS
    'Horizons readiness score (0-100) based on multiple CRE signals';

COMMENT ON COLUMN sales_tax_permits.is_veteran_owned IS
    'Matched from TX Secretary of State veteran business registry';

COMMENT ON TABLE raw.tdlr_licenses IS
    'Texas Department of Licensing & Regulation establishment licenses (salons, dealers, etc.)';

COMMENT ON TABLE app.horizons_review_queue IS
    'Tracking table for Horizons CSV review workflow';
    """


if __name__ == "__main__":
    try:
        apply_horizons_schema()
    except KeyboardInterrupt:
        print("\n\nMigration interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"\n\nMigration failed: {e}")
        sys.exit(1)
