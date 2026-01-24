-- ============================================================
-- FIRSTLOOK MVP SCHEMA
-- ============================================================
-- Implements the MVP schema from the implementation brief
-- Run this script to set up the complete database structure
-- ============================================================

-- ============================================================
-- SCHEMA CREATION
-- ============================================================

CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS app;

-- ============================================================
-- RAW TABLES (if not already exists from raw_schema.sql)
-- ============================================================

-- Note: raw.sales_tax_permits and raw.beverage_receipts should already exist
-- We'll ensure they match the expected structure, but won't recreate if they exist

-- ============================================================
-- CORE TABLES
-- ============================================================

-- NAICS tier lookup table
CREATE TABLE IF NOT EXISTS core.naics_tiers (
    naics_code TEXT PRIMARY KEY,
    naics_description TEXT,
    tier INTEGER CHECK (tier BETWEEN 1 AND 5),
    score INTEGER CHECK (score BETWEEN 0 AND 100),
    notes TEXT
);

-- Insert NAICS tiers (only if table is empty)
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM core.naics_tiers LIMIT 1) THEN
        INSERT INTO core.naics_tiers (naics_code, naics_description, tier, score, notes) VALUES
        -- Tier 1: Almost always need leasable space
        ('722511', 'Full-service restaurants', 1, 100, 'High space need, kitchen infrastructure'),
        ('722513', 'Limited-service restaurants', 1, 100, 'High space need'),
        ('722515', 'Snack and coffee bars', 1, 100, 'Retail frontage critical'),
        ('445110', 'Supermarkets/grocery', 1, 100, 'Large format retail'),
        ('445120', 'Convenience stores', 1, 100, 'High-traffic locations'),
        ('446110', 'Pharmacies', 1, 100, 'Anchor tenant potential'),
        ('448140', 'Family clothing stores', 1, 100, 'Mall/strip center tenant'),
        ('713940', 'Fitness centers', 1, 100, 'Large format, specific buildout'),
        ('812111', 'Barber shops', 1, 100, 'Neighborhood retail'),
        ('812112', 'Beauty salons', 1, 100, 'Neighborhood retail'),
        ('453910', 'Pet stores', 1, 100, 'Retail with specific needs'),
        ('445230', 'Fruit/vegetable markets', 1, 100, 'Specialty retail'),
        ('445291', 'Baked goods stores', 1, 100, 'Kitchen infrastructure'),
        ('722410', 'Drinking places (bars)', 1, 100, 'Specific permitting needs'),
        -- Tier 2: Usually need space
        ('621111', 'Physician offices', 2, 75, 'Medical office buildout'),
        ('621210', 'Dental offices', 2, 75, 'Specialized buildout'),
        ('621310', 'Chiropractic offices', 2, 75, 'Medical office'),
        ('621320', 'Optometrist offices', 2, 75, 'Retail/medical hybrid'),
        ('621340', 'Physical therapy', 2, 75, 'Large format medical'),
        ('621391', 'Outpatient care centers', 2, 75, 'Medical office'),
        ('453220', 'Gift shops', 2, 75, 'Small retail'),
        ('451110', 'Sporting goods', 2, 75, 'Mid-size retail'),
        ('443142', 'Electronics stores', 2, 75, 'Retail'),
        ('442110', 'Furniture stores', 2, 75, 'Large format retail'),
        ('444110', 'Home centers', 2, 75, 'Big box'),
        ('453998', 'Misc retailers', 2, 75, 'Varies'),
        -- Tier 3: May need space
        ('541110', 'Law offices', 3, 50, 'Class A/B office'),
        ('541211', 'CPA offices', 3, 50, 'Office'),
        ('541219', 'Other accounting', 3, 50, 'Office'),
        ('541810', 'Advertising agencies', 3, 50, 'Creative office'),
        ('541990', 'Other professional services', 3, 50, 'Office'),
        ('531210', 'Real estate offices', 3, 50, 'Office'),
        ('522110', 'Banks', 3, 50, 'Retail banking'),
        ('524210', 'Insurance agencies', 3, 50, 'Office/retail'),
        -- Tier 4: Rarely need traditional space
        ('484110', 'Trucking', 4, 25, 'Industrial/yard'),
        ('811111', 'Auto repair', 4, 25, 'Auto-specific'),
        ('811121', 'Auto body shops', 4, 25, 'Industrial'),
        -- Tier 5: Almost never need broker
        ('454110', 'E-commerce', 5, 10, 'No physical location'),
        ('541511', 'Custom software', 5, 10, 'Often remote'),
        ('541512', 'Computer systems design', 5, 10, 'Often remote')
        ON CONFLICT (naics_code) DO NOTHING;
    END IF;
END $$;

-- ============================================================
-- CORE.LEADS MATERIALIZED VIEW
-- ============================================================

-- Drop existing materialized view if it exists
DROP MATERIALIZED VIEW IF EXISTS core.leads CASCADE;

CREATE MATERIALIZED VIEW core.leads AS
WITH all_permits AS (
    SELECT 
        p.socrata_id,
        p.taxpayer_number,
        p.taxpayer_name,
        p.outlet_number,
        p.outlet_address AS location_address,
        p.outlet_city AS location_city,
        p.outlet_county_code AS location_county_code,
        p.outlet_zip_code AS location_zip,
        p.outlet_naics_code AS naics_code,
        p.responsibility_begin_date,
        p.responsibility_end_date,
        p.outlet_first_sales_date AS first_sales_date,
        CURRENT_DATE - COALESCE(p.responsibility_begin_date, CURRENT_DATE) AS days_since_permit
    FROM raw.sales_tax_permits p
    WHERE COALESCE(p.responsibility_begin_date, CURRENT_DATE) >= CURRENT_DATE - INTERVAL '120 days'
      AND p.responsibility_end_date IS NULL  -- Only active permits
),

-- Deduplicate: keep one permit per (taxpayer_number, outlet_number) - prefer most recent
permit_base AS (
    SELECT DISTINCT ON (taxpayer_number, outlet_number)
        socrata_id,
        taxpayer_number,
        taxpayer_name,
        outlet_number,
        location_address,
        location_city,
        location_county_code,
        location_zip,
        naics_code,
        responsibility_begin_date,
        responsibility_end_date,
        first_sales_date,
        days_since_permit
    FROM all_permits
    ORDER BY taxpayer_number, outlet_number, responsibility_begin_date DESC NULLS LAST
),

-- Count existing locations per taxpayer (excluding current permit)
location_counts AS (
    SELECT 
        taxpayer_number,
        COUNT(DISTINCT outlet_number) - 1 AS existing_location_count
    FROM raw.sales_tax_permits
    WHERE responsibility_end_date IS NULL
    GROUP BY taxpayer_number
),

-- Latest beverage data per taxpayer
beverage_latest AS (
    SELECT DISTINCT ON (taxpayer_number)
        taxpayer_number,
        report_month AS last_beverage_month,
        total_receipts AS last_month_receipts
    FROM raw.beverage_receipts
    ORDER BY taxpayer_number, report_month DESC
),

-- YoY revenue change
beverage_yoy AS (
    SELECT 
        curr.taxpayer_number,
        (curr.total_receipts - prev.total_receipts) / NULLIF(prev.total_receipts, 0) AS revenue_yoy_change
    FROM raw.beverage_receipts curr
    JOIN raw.beverage_receipts prev 
        ON curr.taxpayer_number = prev.taxpayer_number
        AND prev.report_month = curr.report_month - INTERVAL '1 year'
    WHERE curr.report_month = (
        SELECT MAX(report_month) FROM raw.beverage_receipts
    )
)

SELECT 
    p.taxpayer_number,
    p.taxpayer_name,
    p.outlet_number,
    NULL::TEXT AS location_name,  -- Not in raw schema currently
    p.location_address,
    p.location_city,
    p.location_county_code,
    p.location_zip,
    p.naics_code,
    n.naics_description,
    p.responsibility_begin_date,
    p.responsibility_end_date,
    p.first_sales_date,
    p.days_since_permit,
    COALESCE(lc.existing_location_count, 0) AS existing_location_count,
    bl.last_beverage_month,
    bl.last_month_receipts,
    by.revenue_yoy_change,
    (bl.taxpayer_number IS NOT NULL) AS has_beverage_data,
    COALESCE(n.score, 40) AS naics_score,
    COALESCE(n.tier, 3) AS naics_tier
FROM permit_base p
LEFT JOIN location_counts lc ON p.taxpayer_number = lc.taxpayer_number
LEFT JOIN beverage_latest bl ON p.taxpayer_number = bl.taxpayer_number
LEFT JOIN beverage_yoy by ON p.taxpayer_number = by.taxpayer_number
LEFT JOIN core.naics_tiers n ON p.naics_code = n.naics_code;

CREATE UNIQUE INDEX idx_leads_taxpayer_outlet ON core.leads(taxpayer_number, outlet_number);
CREATE INDEX idx_leads_city ON core.leads(location_city);
CREATE INDEX idx_leads_naics ON core.leads(naics_code);
CREATE INDEX idx_leads_days ON core.leads(days_since_permit);

-- ============================================================
-- APP TABLES
-- ============================================================

CREATE TABLE IF NOT EXISTS app.call_log (
    id SERIAL PRIMARY KEY,
    taxpayer_number TEXT NOT NULL,
    called_at TIMESTAMP DEFAULT NOW(),
    outcome TEXT CHECK (outcome IN (
        'no_answer',
        'voicemail',
        'wrong_number',
        'not_interested',
        'already_has_space',
        'too_early',
        'interested',
        'meeting_scheduled',
        'deal_closed'
    )),
    notes TEXT,
    decision_maker_name TEXT,
    decision_maker_title TEXT,
    phone_found TEXT,
    email_found TEXT,
    space_need_sf INTEGER,
    target_submarket TEXT,
    timeline TEXT,
    objection TEXT,
    would_call_again BOOLEAN,
    lead_quality_actual INTEGER CHECK (lead_quality_actual BETWEEN 1 AND 5)
);

CREATE INDEX IF NOT EXISTS idx_call_log_taxpayer ON app.call_log(taxpayer_number);
CREATE INDEX IF NOT EXISTS idx_call_log_outcome ON app.call_log(outcome);
CREATE INDEX IF NOT EXISTS idx_call_log_date ON app.call_log(called_at);

-- ============================================================
-- APP.DAILY_CALL_LIST VIEW
-- ============================================================

CREATE OR REPLACE VIEW app.daily_call_list AS
WITH scored_leads AS (
    SELECT 
        l.*,
        -- Calculate timing score (35% weight)
        CASE
            WHEN l.days_since_permit BETWEEN 14 AND 60 THEN 100
            WHEN l.days_since_permit BETWEEN 7 AND 14 THEN 80
            WHEN l.days_since_permit BETWEEN 61 AND 90 THEN 60
            WHEN l.days_since_permit BETWEEN 0 AND 7 THEN 40
            WHEN l.days_since_permit > 90 THEN 20
            ELSE 0
        END AS timing_score,
        
        -- Business type score (30% weight) - use naics_score from leads
        l.naics_score AS business_type_score,
        
        -- Expansion score (20% weight)
        CASE
            WHEN l.existing_location_count >= 3 THEN 100
            WHEN l.existing_location_count = 2 THEN 85
            WHEN l.existing_location_count = 1 THEN 70
            ELSE 50
        END AS expansion_score,
        
        -- Revenue score (15% weight)
        COALESCE(
            CASE
                WHEN l.revenue_yoy_change >= 0.20 THEN 100
                WHEN l.revenue_yoy_change >= 0.05 THEN 85
                WHEN l.revenue_yoy_change >= -0.05 THEN 70
                WHEN l.revenue_yoy_change >= -0.20 THEN 60
                WHEN l.revenue_yoy_change < -0.20 THEN 40
            END,
            50  -- Default if no revenue data
        ) AS revenue_score
        
    FROM core.leads l
    WHERE l.responsibility_end_date IS NULL  -- Still active permit
      AND UPPER(l.location_city) IN ('AUSTIN', 'DALLAS', 'HOUSTON', 'SAN ANTONIO', 'FORT WORTH')
),

final_scored AS (
    SELECT 
        s.*,
        ROUND(
            s.timing_score * 0.35 +
            s.business_type_score * 0.30 +
            s.expansion_score * 0.20 +
            s.revenue_score * 0.15
        ) AS lead_score,
        
        -- Lead status classification
        CASE
            WHEN s.days_since_permit BETWEEN 14 AND 90 
                 AND (s.location_address IS NULL OR s.location_address = '')
                 AND s.existing_location_count = 0
            THEN 'golden_window'
            
            WHEN s.existing_location_count >= 1 
                 AND s.days_since_permit <= 90
            THEN 'expansion'
            
            WHEN s.has_beverage_data = TRUE
                 AND s.revenue_yoy_change >= 0.15 
                 AND s.existing_location_count >= 1
            THEN 'rocket_ship'
            
            WHEN s.has_beverage_data = TRUE
                 AND s.revenue_yoy_change <= -0.15
            THEN 'distressed'
            
            WHEN s.existing_location_count = 0 
                 AND s.days_since_permit <= 60
            THEN 'new_entrant'
            
            WHEN s.days_since_permit > 120
            THEN 'stale'
            
            ELSE 'standard'
        END AS lead_status
        
    FROM scored_leads s
),

-- Filter out recently contacted
not_recently_contacted AS (
    SELECT f.*
    FROM final_scored f
    LEFT JOIN app.call_log cl 
        ON f.taxpayer_number = cl.taxpayer_number
        AND cl.called_at >= CURRENT_DATE - INTERVAL '14 days'
    WHERE cl.id IS NULL  -- No recent contact
)

SELECT 
    taxpayer_number,
    taxpayer_name,
    location_city,
    location_address,
    naics_code,
    naics_description,
    responsibility_begin_date,
    days_since_permit,
    existing_location_count,
    lead_score,
    lead_status,
    -- Quick action URLs
    CONCAT('https://www.google.com/search?q=', 
           REPLACE(taxpayer_name, ' ', '+'), '+', location_city, '+TX') AS google_url,
    CONCAT('https://www.linkedin.com/search/results/all/?keywords=',
           REPLACE(taxpayer_name, ' ', '%20')) AS linkedin_url
FROM not_recently_contacted
WHERE lead_score >= 50  -- Minimum quality threshold
ORDER BY lead_score DESC
LIMIT 20;

-- ============================================================
-- REFRESH FUNCTION
-- ============================================================

CREATE OR REPLACE FUNCTION core.refresh_leads()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY core.leads;
END;
$$ LANGUAGE plpgsql;

-- ============================================================
-- COMMENTS
-- ============================================================

COMMENT ON SCHEMA raw IS 'Immutable source data from Texas ODP';
COMMENT ON SCHEMA core IS 'Business entities and computed fields';
COMMENT ON SCHEMA app IS 'Application state and user interactions';

COMMENT ON TABLE core.naics_tiers IS 'NAICS code scoring tiers for lead prioritization';
COMMENT ON MATERIALIZED VIEW core.leads IS 'Enriched lead data with computed scores and classifications';
COMMENT ON VIEW app.daily_call_list IS 'Daily list of 10-20 prioritized leads for calling';
COMMENT ON TABLE app.call_log IS 'Tracks all calls made and outcomes for learning loop';
