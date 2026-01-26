-- ============================================================================
-- CORE.TABC_PROSPECTS - Enriched TABC Pending Applications with Scoring
-- ============================================================================
-- Transforms raw.tabc_pending_applications with component-based scoring
-- Integrates with economic signals for market context
--
-- PURPOSE:
--   Provides 60-180 day lead time for businesses seeking alcohol licenses
--   Scores prospects using 3 components: license type + recency + market heat
--
-- DATA FLOW:
--   raw.tabc_pending_applications → core.tabc_prospects → app.cre_prospects
--
-- SCORING COMPONENTS (max 45 points):
--   1. License Type Score (0-10): MB/RM=10, BG/FB=7, P/PE/BP/WO=5
--   2. Recency Score (0-20): Based on days since submission
--   3. Market Heat Score (0-15): From CLI economic signals
--
-- TIER ASSIGNMENT:
--   A-tier: ≥35 points (high priority)
--   B-tier: ≥25 points (medium priority)
--   C-tier: <25 points (low priority)
-- ============================================================================

-- Create core schema if it doesn't exist
CREATE SCHEMA IF NOT EXISTS core;

-- Drop existing table if exists (for clean migration)
DROP TABLE IF EXISTS core.tabc_prospects CASCADE;

-- Create core.tabc_prospects table
CREATE TABLE core.tabc_prospects (
    -- ========================================================================
    -- PRIMARY IDENTIFIERS
    -- ========================================================================
    application_id TEXT PRIMARY KEY,
    socrata_id TEXT UNIQUE NOT NULL,

    -- ========================================================================
    -- BUSINESS INFORMATION
    -- ========================================================================
    trade_name TEXT,
    owner TEXT,

    -- ========================================================================
    -- LOCATION
    -- ========================================================================
    address TEXT,
    city TEXT,
    county TEXT,
    zip TEXT,

    -- ========================================================================
    -- LICENSE DETAILS
    -- ========================================================================
    license_type TEXT,
    license_category TEXT CHECK (license_category IN (
        'restaurant_full',
        'restaurant_beer_wine',
        'package_store',
        'other'
    )),
    application_status TEXT,
    submission_date DATE,

    -- ========================================================================
    -- SCORING COMPONENTS (0-45 total)
    -- ========================================================================
    license_type_score INTEGER CHECK (license_type_score BETWEEN 0 AND 10),
    recency_score INTEGER CHECK (recency_score BETWEEN 0 AND 20),
    market_heat_score INTEGER CHECK (market_heat_score BETWEEN 0 AND 15),
    total_prospect_score INTEGER CHECK (total_prospect_score BETWEEN 0 AND 100),

    -- ========================================================================
    -- CALCULATED FIELDS
    -- ========================================================================
    days_since_submission INTEGER,
    prospect_tier TEXT CHECK (prospect_tier IN ('A', 'B', 'C')),

    -- ========================================================================
    -- ECONOMIC CONTEXT (from core.market_indicators)
    -- ========================================================================
    county_fips TEXT,
    commercial_lag_index DECIMAL(10,2),
    cli_percentile INTEGER,
    employment_growth_yoy DECIMAL(10,2),

    -- ========================================================================
    -- ETL METADATA
    -- ========================================================================
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- ============================================================================
-- INDEXES for Query Performance
-- ============================================================================

-- County filtering (common in R analytics)
CREATE INDEX idx_core_tabc_county ON core.tabc_prospects(county);

-- Score-based sorting (top prospects queries)
CREATE INDEX idx_core_tabc_score ON core.tabc_prospects(total_prospect_score DESC);

-- Tier filtering (A/B/C priority levels)
CREATE INDEX idx_core_tabc_tier ON core.tabc_prospects(prospect_tier);

-- License category filtering (restaurant vs package store)
CREATE INDEX idx_core_tabc_license_cat ON core.tabc_prospects(license_category);

-- Date-based queries (recent applications)
CREATE INDEX idx_core_tabc_submission ON core.tabc_prospects(submission_date DESC);

-- Status filtering (active vs expired applications)
CREATE INDEX idx_core_tabc_status ON core.tabc_prospects(application_status);

-- Composite index for common query pattern (county + tier + score)
CREATE INDEX idx_core_tabc_county_tier_score
    ON core.tabc_prospects(county, prospect_tier, total_prospect_score DESC);

-- ============================================================================
-- TABLE COMMENTS for Documentation
-- ============================================================================

COMMENT ON TABLE core.tabc_prospects IS
'Enriched TABC pending applications with component-based scoring.
Transform layer between raw.tabc_pending_applications and app views.
Updated via services/tabc_enricher.py enrich_tabc_applications() method.';

COMMENT ON COLUMN core.tabc_prospects.application_id IS
'Primary key from TABC application system';

COMMENT ON COLUMN core.tabc_prospects.socrata_id IS
'Unique identifier from Texas Open Data Portal (references raw.tabc_pending_applications)';

COMMENT ON COLUMN core.tabc_prospects.license_category IS
'Derived category: restaurant_full (MB/RM), restaurant_beer_wine (BG/FB), package_store (P/PE/BP/WO), other';

COMMENT ON COLUMN core.tabc_prospects.license_type_score IS
'License type scoring (0-10 points): MB/RM=10, BG/FB=7, P/PE/BP/WO=5, other=3';

COMMENT ON COLUMN core.tabc_prospects.recency_score IS
'Recency scoring (0-20 points): ≤7d=20, ≤30d=15, ≤60d=10, ≤90d=5, >90d=0';

COMMENT ON COLUMN core.tabc_prospects.market_heat_score IS
'Market opportunity from CLI-based economic signals (0-15 points).
Composite: CLI percentile (40%) + CLI absolute (30%) + employment growth (30%)';

COMMENT ON COLUMN core.tabc_prospects.total_prospect_score IS
'Total score (0-45 points max). Sum of license_type_score + recency_score + market_heat_score.
Max 45 (not 100) to prevent over-weighting pre-opening signals vs confirmed sales tax permits.';

COMMENT ON COLUMN core.tabc_prospects.prospect_tier IS
'Priority tier: A (≥35 points), B (≥25 points), C (<25 points)';

COMMENT ON COLUMN core.tabc_prospects.days_since_submission IS
'Days between submission_date and calculation date';

COMMENT ON COLUMN core.tabc_prospects.commercial_lag_index IS
'Commercial Lag Index from core.market_indicators (residential permits / commercial permits).
Higher values indicate residential growth outpacing commercial (future demand signal).';

COMMENT ON COLUMN core.tabc_prospects.cli_percentile IS
'Percentile ranking of current CLI within county history (0-100).
Higher percentile = stronger opportunity relative to county baseline.';

COMMENT ON COLUMN core.tabc_prospects.employment_growth_yoy IS
'Year-over-year employment growth percentage from BLS data.
Positive values indicate economic expansion.';

-- ============================================================================
-- SAMPLE QUERIES for Verification
-- ============================================================================

-- Query 1: Top 20 prospects by score
-- SELECT * FROM core.tabc_prospects
-- ORDER BY total_prospect_score DESC LIMIT 20;

-- Query 2: Distribution by tier and license category
-- SELECT prospect_tier, license_category, COUNT(*), AVG(total_prospect_score)
-- FROM core.tabc_prospects
-- GROUP BY prospect_tier, license_category
-- ORDER BY prospect_tier, COUNT(*) DESC;

-- Query 3: Economic context linkage rate
-- SELECT
--     COUNT(*) as total,
--     COUNT(commercial_lag_index) as with_cli,
--     ROUND(100.0 * COUNT(commercial_lag_index) / COUNT(*), 2) as cli_coverage_pct
-- FROM core.tabc_prospects;

-- Query 4: Recent high-value prospects in Travis County
-- SELECT trade_name, city, license_category, days_since_submission,
--        total_prospect_score, prospect_tier
-- FROM core.tabc_prospects
-- WHERE county = 'TRAVIS'
--   AND prospect_tier IN ('A', 'B')
--   AND submission_date >= CURRENT_DATE - INTERVAL '90 days'
-- ORDER BY total_prospect_score DESC;
