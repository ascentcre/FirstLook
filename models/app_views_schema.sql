-- ============================================================================
-- FirstLook CRE Analytics Application Views
-- ============================================================================
-- Creates 5 app.* materialized views for CRE prospect analysis in R/Positron
-- Optimized for tactical outreach (CSV export) and strategic visualization
--
-- Views:
-- - app.cre_prospects: Denormalized all-signals master view with economic context
-- - app.formation_trends: Monthly time series aggregations by county/NAICS
-- - app.revenue_trends: Quarterly beverage revenue analytics
-- - app.expansion_tracker: Multi-location operator patterns
-- - app.distress_signals: Combined WARN notices + revenue decline signals
--
-- Refresh Strategy:
-- - Daily incremental: New TABC/WARN data (last 7 days)
-- - Weekly full refresh: After loading sales tax/beverage data
-- - Use REFRESH MATERIALIZED VIEW CONCURRENTLY (requires unique indexes)
-- ============================================================================

-- ============================================================================
-- 1. app.cre_prospects - Master CRE Prospects View (Denormalized)
-- ============================================================================
-- Combines all 6 signals into single denormalized table for R analysis
-- No joins needed in R - all data in one place
-- Integrates economic context (CLI, employment growth, market heat score)

DROP MATERIALIZED VIEW IF EXISTS app.cre_prospects CASCADE;

CREATE MATERIALIZED VIEW app.cre_prospects AS

WITH

-- Signal 1: TABC Pending Applications (60-180 day lead time)
-- NOW PULLS FROM core.tabc_prospects with component-based scoring
tabc_pending AS (
    SELECT
        'tabc_pending' AS signal_type,
        'pre_opening' AS business_stage,
        tabc.trade_name AS business_name,
        tabc.owner AS owner_name,
        tabc.address AS location_address,
        tabc.city AS location_city,
        tabc.county AS location_county,
        tabc.zip AS location_zip,
        tabc.submission_date,
        NULL::DATE AS opening_date,
        tabc.days_since_submission,
        NULL::INTEGER AS days_to_opening,
        tabc.license_category AS property_type_target,  -- restaurant_full, restaurant_beer_wine, package_store
        NULL::TEXT AS naics_code,
        tabc.total_prospect_score AS base_score,  -- Component-based score (0-45)
        tabc.prospect_tier,  -- A/B/C tier from core layer
        NULL::TEXT AS taxpayer_number,
        NULL::TEXT AS outlet_number,
        NULL::DECIMAL AS total_receipts,
        NULL::DECIMAL AS yoy_growth,
        NULL::INTEGER AS total_outlets,
        NULL::INTEGER AS recent_outlets
    FROM core.tabc_prospects tabc
    WHERE (tabc.application_status = 'Received' OR tabc.application_status LIKE 'Pending%')
      AND tabc.submission_date >= CURRENT_DATE - INTERVAL '180 days'
      AND tabc.total_prospect_score >= 15  -- Minimum threshold for inclusion
),

-- Signal 2: Pre-Opening (Future First Sales Date from sales tax permits)
pre_opening AS (
    SELECT
        'pre_opening' AS signal_type,
        'pre_opening' AS business_stage,
        p.taxpayer_name AS business_name,
        NULL::TEXT AS owner_name,
        p.outlet_address AS location_address,
        p.outlet_city AS location_city,
        p.outlet_county_code AS location_county,
        p.outlet_zip_code AS location_zip,
        p.outlet_permit_issue_date AS submission_date,
        p.outlet_first_sales_date AS opening_date,
        CURRENT_DATE - p.outlet_permit_issue_date AS days_since_submission,
        p.outlet_first_sales_date - CURRENT_DATE AS days_to_opening,
        CASE
            WHEN LEFT(p.outlet_naics_code, 3) = '722' THEN 'Restaurant/Bar'
            WHEN LEFT(p.outlet_naics_code, 3) = '445' THEN 'Retail - Grocery'
            WHEN LEFT(p.outlet_naics_code, 3) = '448' THEN 'Retail - Apparel'
            WHEN LEFT(p.outlet_naics_code, 3) = '621' THEN 'Medical Office'
            ELSE 'Commercial'
        END AS property_type_target,
        p.outlet_naics_code AS naics_code,
        CASE
            WHEN p.outlet_first_sales_date - CURRENT_DATE BETWEEN 30 AND 90 THEN 75
            WHEN p.outlet_first_sales_date - CURRENT_DATE BETWEEN 0 AND 30 THEN 60
            ELSE 50
        END AS base_score,
        CASE
            WHEN p.outlet_first_sales_date - CURRENT_DATE BETWEEN 30 AND 90 THEN 'A'
            ELSE 'B'
        END AS prospect_tier,
        p.taxpayer_number,
        p.outlet_number,
        NULL::DECIMAL AS total_receipts,
        NULL::DECIMAL AS yoy_growth,
        NULL::INTEGER AS total_outlets,
        NULL::INTEGER AS recent_outlets
    FROM raw.sales_tax_permits p
    WHERE p.outlet_first_sales_date > CURRENT_DATE
      AND p.outlet_first_sales_date <= CURRENT_DATE + INTERVAL '120 days'
      AND p.responsibility_end_date IS NULL
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
),

-- Signal 3: New Formations (0-30 days from outlet_permit_issue_date)
new_formations AS (
    SELECT
        'new_formation' AS signal_type,
        'newly_formed' AS business_stage,
        p.taxpayer_name AS business_name,
        NULL::TEXT AS owner_name,
        p.outlet_address AS location_address,
        p.outlet_city AS location_city,
        p.outlet_county_code AS location_county,
        p.outlet_zip_code AS location_zip,
        p.outlet_permit_issue_date AS submission_date,
        p.outlet_first_sales_date AS opening_date,
        CURRENT_DATE - p.outlet_permit_issue_date AS days_since_submission,
        CASE
            WHEN p.outlet_first_sales_date > CURRENT_DATE THEN p.outlet_first_sales_date - CURRENT_DATE
            ELSE NULL
        END AS days_to_opening,
        CASE
            WHEN LEFT(p.outlet_naics_code, 3) = '722' THEN 'Restaurant/Bar'
            WHEN LEFT(p.outlet_naics_code, 3) = '445' THEN 'Retail - Grocery'
            WHEN LEFT(p.outlet_naics_code, 3) = '448' THEN 'Retail - Apparel'
            WHEN LEFT(p.outlet_naics_code, 3) = '621' THEN 'Medical Office'
            ELSE 'Commercial'
        END AS property_type_target,
        p.outlet_naics_code AS naics_code,
        65 AS base_score,
        'B' AS prospect_tier,
        p.taxpayer_number,
        p.outlet_number,
        NULL::DECIMAL AS total_receipts,
        NULL::DECIMAL AS yoy_growth,
        1 AS total_outlets,
        1 AS recent_outlets
    FROM raw.sales_tax_permits p
    WHERE p.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '30 days'
      AND p.outlet_number = '1'  -- First outlet (new entrant) - stored as '1' not '00001'
      AND p.responsibility_end_date IS NULL
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
),

-- Signal 4: Multi-Location Expanders (outlets added in last 180 days)
multi_location_expanders AS (
    SELECT
        'multi_location_expander' AS signal_type,
        'expanding' AS business_stage,
        p.taxpayer_name AS business_name,
        NULL::TEXT AS owner_name,
        p.outlet_address AS location_address,
        p.outlet_city AS location_city,
        p.outlet_county_code AS location_county,
        p.outlet_zip_code AS location_zip,
        p.outlet_permit_issue_date AS submission_date,
        p.outlet_first_sales_date AS opening_date,
        CURRENT_DATE - p.outlet_permit_issue_date AS days_since_submission,
        CASE
            WHEN p.outlet_first_sales_date > CURRENT_DATE THEN p.outlet_first_sales_date - CURRENT_DATE
            ELSE NULL
        END AS days_to_opening,
        CASE
            WHEN LEFT(p.outlet_naics_code, 3) = '722' THEN 'Restaurant/Bar'
            WHEN LEFT(p.outlet_naics_code, 3) = '445' THEN 'Retail - Grocery'
            WHEN LEFT(p.outlet_naics_code, 3) = '448' THEN 'Retail - Apparel'
            WHEN LEFT(p.outlet_naics_code, 3) = '621' THEN 'Medical Office'
            ELSE 'Commercial'
        END AS property_type_target,
        p.outlet_naics_code AS naics_code,
        70 AS base_score,
        'A' AS prospect_tier,
        p.taxpayer_number,
        p.outlet_number,
        NULL::DECIMAL AS total_receipts,
        NULL::DECIMAL AS yoy_growth,
        COUNT(*) OVER (PARTITION BY p.taxpayer_number) AS total_outlets,
        COUNT(*) OVER (
            PARTITION BY p.taxpayer_number
            ORDER BY p.responsibility_begin_date DESC
            ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING
        ) AS recent_outlets
    FROM raw.sales_tax_permits p
    WHERE p.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '180 days'
      AND p.responsibility_end_date IS NULL
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
      AND EXISTS (
          SELECT 1 FROM raw.sales_tax_permits p2
          WHERE p2.taxpayer_number = p.taxpayer_number
            AND p2.outlet_number <> p.outlet_number
            AND p2.responsibility_end_date IS NULL
      )
),

-- Signal 5: Revenue Growth (>15% YoY from mixed beverage receipts)
revenue_growth AS (
    SELECT
        'revenue_growth' AS signal_type,
        'rocket_ship' AS business_stage,
        br.location_name AS business_name,
        NULL::TEXT AS owner_name,
        br.location_address,
        br.location_city,
        br.location_county,
        br.location_zip,
        NULL::DATE AS submission_date,
        NULL::DATE AS opening_date,
        NULL::INTEGER AS days_since_submission,
        NULL::INTEGER AS days_to_opening,
        'Restaurant/Bar' AS property_type_target,
        NULL::TEXT AS naics_code,
        CASE
            WHEN yoy_growth >= 30 THEN 85
            WHEN yoy_growth >= 20 THEN 75
            ELSE 65
        END AS base_score,
        CASE
            WHEN yoy_growth >= 30 THEN 'A'
            ELSE 'B'
        END AS prospect_tier,
        br.taxpayer_number,
        br.tabc_permit_number AS outlet_number,
        br.total_receipts,
        yoy_growth,
        NULL::INTEGER AS total_outlets,
        NULL::INTEGER AS recent_outlets
    FROM (
        SELECT
            taxpayer_number,
            tabc_permit_number,
            location_name,
            location_address,
            location_city,
            location_county,
            location_zip,
            report_month,
            total_receipts,
            LAG(total_receipts, 12) OVER (
                PARTITION BY taxpayer_number, tabc_permit_number
                ORDER BY report_month
            ) AS total_receipts_yoy,
            CASE
                WHEN LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                ) > 0
                THEN ((total_receipts - LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                )) / LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                )) * 100
                ELSE NULL
            END AS yoy_growth
        FROM raw.beverage_receipts
        WHERE report_month >= CURRENT_DATE - INTERVAL '27 months'  -- Need 27mo (12mo baseline + 15mo data) for YoY calculations
          AND location_county IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
    ) br
    WHERE br.yoy_growth >= 15
      AND br.report_month >= CURRENT_DATE - INTERVAL '3 months'
),

-- Signal 6: Revenue Decline (<-20% YoY) + WARN Distress Signals
distress_signals AS (
    -- WARN Notices
    SELECT
        'warn_distress' AS signal_type,
        'distressed' AS business_stage,
        w.job_site_name AS business_name,
        NULL::TEXT AS owner_name,
        NULL::TEXT AS location_address,
        w.city_name AS location_city,
        w.county_name AS location_county,
        NULL::TEXT AS location_zip,
        w.notice_date AS submission_date,
        w.layoff_date AS opening_date,
        CURRENT_DATE - w.notice_date AS days_since_submission,
        NULL::INTEGER AS days_to_opening,
        'Commercial' AS property_type_target,
        NULL::TEXT AS naics_code,
        CASE
            WHEN w.total_layoff_number >= 500 THEN 75
            WHEN w.total_layoff_number >= 100 THEN 60
            ELSE 50
        END AS base_score,
        CASE
            WHEN w.total_layoff_number >= 500 THEN 'A'
            ELSE 'B'
        END AS prospect_tier,
        NULL::TEXT AS taxpayer_number,
        NULL::TEXT AS outlet_number,
        NULL::DECIMAL AS total_receipts,
        NULL::DECIMAL AS yoy_growth,
        NULL::INTEGER AS total_outlets,
        NULL::INTEGER AS recent_outlets
    FROM raw.warn_notices w
    WHERE w.notice_date >= CURRENT_DATE - INTERVAL '90 days'
      AND w.county_name IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET

    UNION ALL

    -- Revenue Decline
    SELECT
        'revenue_decline' AS signal_type,
        'distressed' AS business_stage,
        br.location_name AS business_name,
        NULL::TEXT AS owner_name,
        br.location_address,
        br.location_city,
        br.location_county,
        br.location_zip,
        NULL::DATE AS submission_date,
        NULL::DATE AS opening_date,
        NULL::INTEGER AS days_since_submission,
        NULL::INTEGER AS days_to_opening,
        'Restaurant/Bar' AS property_type_target,
        NULL::TEXT AS naics_code,
        CASE
            WHEN yoy_growth <= -40 THEN 70
            WHEN yoy_growth <= -30 THEN 60
            ELSE 50
        END AS base_score,
        CASE
            WHEN yoy_growth <= -40 THEN 'B'
            ELSE 'C'
        END AS prospect_tier,
        br.taxpayer_number,
        br.tabc_permit_number AS outlet_number,
        br.total_receipts,
        yoy_growth,
        NULL::INTEGER AS total_outlets,
        NULL::INTEGER AS recent_outlets
    FROM (
        SELECT
            taxpayer_number,
            tabc_permit_number,
            location_name,
            location_address,
            location_city,
            location_county,
            location_zip,
            report_month,
            total_receipts,
            CASE
                WHEN LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                ) > 0
                THEN ((total_receipts - LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                )) / LAG(total_receipts, 12) OVER (
                    PARTITION BY taxpayer_number, tabc_permit_number
                    ORDER BY report_month
                )) * 100
                ELSE NULL
            END AS yoy_growth
        FROM raw.beverage_receipts
        WHERE report_month >= CURRENT_DATE - INTERVAL '27 months'  -- Need 27mo (12mo baseline + 15mo data) for YoY calculations
          AND location_county IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
    ) br
    WHERE br.yoy_growth <= -20
      AND br.report_month >= CURRENT_DATE - INTERVAL '3 months'
),

-- Union all signals (all 6 signals now enabled)
all_signals AS (
    SELECT * FROM tabc_pending
    UNION ALL
    SELECT * FROM pre_opening
    UNION ALL
    SELECT * FROM new_formations
    UNION ALL
    SELECT * FROM multi_location_expanders
    UNION ALL
    SELECT * FROM revenue_growth
    UNION ALL
    SELECT * FROM distress_signals
),

-- Add economic context from core.market_indicators and core.economic_signals
signals_with_context AS (
    SELECT
        s.*,
        -- Join to economic signals (if taxpayer_number exists)
        es.commercial_lag_index,
        es.cli_percentile,
        es.employment_growth_yoy,
        es.market_heat_score,
        -- If no economic signal match, try to get county-level CLI from market_indicators
        COALESCE(
            es.commercial_lag_index,
            mi.commercial_lag_index
        ) AS cli_fallback,
        COALESCE(
            es.employment_growth_yoy,
            mi.employment_growth_yoy
        ) AS employment_fallback,
        mi.cli_3month_avg,
        mi.cli_trend
    FROM all_signals s
    LEFT JOIN core.economic_signals es
        ON s.taxpayer_number = es.taxpayer_number
        AND s.outlet_number = es.outlet_number
    LEFT JOIN core.market_indicators mi
        ON (
            CASE s.location_county
                WHEN '227' THEN '48453'  -- TRAVIS
                WHEN '246' THEN '48491'  -- WILLIAMSON
                WHEN '105' THEN '48209'  -- HAYS
                WHEN '014' THEN '48027'  -- BELL
                WHEN '027' THEN '48053'  -- BURNET
            END
        ) = mi.county_fips
        AND mi.report_month = (
            SELECT MAX(mi2.report_month)
            FROM core.market_indicators mi2
            WHERE mi2.county_fips = mi.county_fips
        )
)

-- Final selection with calculated lead score
SELECT
    ROW_NUMBER() OVER (ORDER BY base_score DESC, days_since_submission ASC) AS prospect_id,
    signal_type,
    business_stage,
    business_name,
    owner_name,
    location_address,
    location_city,
    location_county,
    location_zip,
    submission_date,
    opening_date,
    days_since_submission,
    days_to_opening,
    property_type_target,
    naics_code,
    prospect_tier,
    taxpayer_number,
    outlet_number,
    total_receipts,
    yoy_growth,
    total_outlets,
    recent_outlets,
    -- Economic context
    COALESCE(commercial_lag_index, cli_fallback) AS cli_current,
    cli_3month_avg,
    cli_trend,
    cli_percentile,
    COALESCE(employment_growth_yoy, employment_fallback) AS employment_growth_yoy,
    market_heat_score,
    -- Calculated lead score (base_score + market heat bonus)
    base_score + COALESCE(LEAST(market_heat_score * 0.2, 20), 0) AS lead_score,
    CURRENT_TIMESTAMP AS calculated_at
FROM signals_with_context
ORDER BY lead_score DESC, days_since_submission ASC;

-- Create unique index for CONCURRENTLY refresh
CREATE UNIQUE INDEX idx_app_cre_prospects_pk ON app.cre_prospects(prospect_id);

-- Additional indexes for filtering and querying
CREATE INDEX idx_app_cre_prospects_signal ON app.cre_prospects(signal_type);
CREATE INDEX idx_app_cre_prospects_county ON app.cre_prospects(location_county);
CREATE INDEX idx_app_cre_prospects_score ON app.cre_prospects(lead_score DESC);
CREATE INDEX idx_app_cre_prospects_tier ON app.cre_prospects(prospect_tier);
CREATE INDEX idx_app_cre_prospects_stage ON app.cre_prospects(business_stage);
CREATE INDEX idx_app_cre_prospects_taxpayer ON app.cre_prospects(taxpayer_number, outlet_number) WHERE taxpayer_number IS NOT NULL;

COMMENT ON MATERIALIZED VIEW app.cre_prospects IS 'Master CRE prospects view combining all 6 signals with economic context. Denormalized for R analysis and CSV export.';
COMMENT ON COLUMN app.cre_prospects.signal_type IS 'Signal classification: tabc_pending, pre_opening, new_formation, multi_location_expander, revenue_growth, warn_distress, revenue_decline';
COMMENT ON COLUMN app.cre_prospects.business_stage IS 'Business lifecycle stage: pre_opening, newly_formed, expanding, rocket_ship, distressed';
COMMENT ON COLUMN app.cre_prospects.lead_score IS 'Calculated lead score (0-100): base_score + market heat bonus';
COMMENT ON COLUMN app.cre_prospects.cli_current IS 'Current Commercial Lag Index for prospect location';
COMMENT ON COLUMN app.cre_prospects.market_heat_score IS 'Market opportunity score (0-100) from economic_signals';

-- ============================================================================
-- 2. app.formation_trends - Monthly Time Series by County/NAICS
-- ============================================================================
-- Monthly aggregations for trend analysis and seasonality detection

DROP MATERIALIZED VIEW IF EXISTS app.formation_trends CASCADE;

CREATE MATERIALIZED VIEW app.formation_trends AS

WITH monthly_counts AS (
    SELECT
        DATE_TRUNC('month', p.outlet_permit_issue_date) AS formation_month,
        p.outlet_county_code AS county,
        LEFT(p.outlet_naics_code, 2) AS naics_2digit,
        COUNT(*) AS formation_count,
        -- For property type classification, track if any 3-digit codes match key categories
        BOOL_OR(LEFT(p.outlet_naics_code, 3) = '722') AS has_restaurant,
        BOOL_OR(LEFT(p.outlet_naics_code, 3) = '445') AS has_grocery,
        BOOL_OR(LEFT(p.outlet_naics_code, 3) = '448') AS has_apparel,
        BOOL_OR(LEFT(p.outlet_naics_code, 3) = '621') AS has_medical
    FROM raw.sales_tax_permits p
    WHERE p.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '36 months'
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
    GROUP BY
        DATE_TRUNC('month', p.outlet_permit_issue_date),
        p.outlet_county_code,
        LEFT(p.outlet_naics_code, 2)
)

SELECT
    formation_month,
    county,
    naics_2digit,
    CASE
        WHEN has_restaurant THEN 'Restaurant/Bar'
        WHEN has_grocery THEN 'Retail - Grocery'
        WHEN has_apparel THEN 'Retail - Apparel'
        WHEN has_medical THEN 'Medical Office'
        WHEN naics_2digit = '44' OR naics_2digit = '45' THEN 'Retail - Other'
        WHEN naics_2digit = '54' THEN 'Professional Services'
        ELSE 'Other'
    END AS property_type,
    formation_count,
    -- 3-month rolling average
    AVG(formation_count) OVER (
        PARTITION BY county, naics_2digit
        ORDER BY formation_month
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS rolling_3m_avg,
    -- Year-over-year change
    (formation_count - LAG(formation_count, 12) OVER (
        PARTITION BY county, naics_2digit
        ORDER BY formation_month
    ))::DECIMAL / NULLIF(LAG(formation_count, 12) OVER (
        PARTITION BY county, naics_2digit
        ORDER BY formation_month
    ), 0) * 100 AS yoy_change_pct
FROM monthly_counts
ORDER BY
    formation_month DESC,
    county,
    naics_2digit;

CREATE UNIQUE INDEX idx_app_formation_trends_pk ON app.formation_trends(formation_month, county, naics_2digit);
CREATE INDEX idx_app_formation_trends_month ON app.formation_trends(formation_month DESC);
CREATE INDEX idx_app_formation_trends_county ON app.formation_trends(county);
CREATE INDEX idx_app_formation_trends_naics ON app.formation_trends(naics_2digit);

COMMENT ON MATERIALIZED VIEW app.formation_trends IS 'Monthly formation trends by county and NAICS for time series analysis. Use for trend detection and seasonality.';

-- ============================================================================
-- 3. app.revenue_trends - Quarterly Mixed Beverage Analytics
-- ============================================================================
-- Quarterly revenue metrics with growth tiers for beverage businesses

DROP MATERIALIZED VIEW IF EXISTS app.revenue_trends CASCADE;

CREATE MATERIALIZED VIEW app.revenue_trends AS

WITH beverage_quarterly AS (
    SELECT
        taxpayer_number,
        tabc_permit_number,
        location_name,
        location_address,
        location_city,
        location_county,
        location_zip,
        report_month,
        total_receipts,
        -- Quarter-over-quarter growth (month-over-month since data is monthly)
        (total_receipts - LAG(total_receipts, 1) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ))::DECIMAL / NULLIF(LAG(total_receipts, 1) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ), 0) * 100 AS qoq_growth,
        -- Year-over-year growth
        (total_receipts - LAG(total_receipts, 12) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ))::DECIMAL / NULLIF(LAG(total_receipts, 12) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ), 0) * 100 AS yoy_growth,
        -- Rolling 4-month average
        AVG(total_receipts) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
            ROWS BETWEEN 3 PRECEDING AND CURRENT ROW
        ) AS rolling_4q_avg
    FROM raw.beverage_receipts
    WHERE report_month >= CURRENT_DATE - INTERVAL '24 months'
      AND location_county IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
)

SELECT
    taxpayer_number,
    tabc_permit_number,
    location_name,
    location_address,
    location_city,
    location_county,
    location_zip,
    report_month,
    total_receipts,
    qoq_growth,
    yoy_growth,
    rolling_4q_avg,
    -- Growth tier classification
    CASE
        WHEN yoy_growth >= 15 THEN 'expansion'
        WHEN yoy_growth <= -20 THEN 'declining'
        ELSE 'stable'
    END AS growth_tier
FROM beverage_quarterly
WHERE report_month >= CURRENT_DATE - INTERVAL '12 months'
ORDER BY
    report_month DESC,
    total_receipts DESC;

CREATE UNIQUE INDEX idx_app_revenue_trends_pk ON app.revenue_trends(taxpayer_number, tabc_permit_number, report_month);
CREATE INDEX idx_app_revenue_trends_date ON app.revenue_trends(report_month DESC);
CREATE INDEX idx_app_revenue_trends_growth ON app.revenue_trends(yoy_growth DESC);
CREATE INDEX idx_app_revenue_trends_tier ON app.revenue_trends(growth_tier);
CREATE INDEX idx_app_revenue_trends_county ON app.revenue_trends(location_county);

COMMENT ON MATERIALIZED VIEW app.revenue_trends IS 'Quarterly beverage revenue trends with growth calculations. Use for revenue analytics and growth tier filtering.';

-- ============================================================================
-- 4. app.expansion_tracker - Multi-Location Operator Tracking
-- ============================================================================
-- Taxpayer-level aggregations showing expansion patterns

DROP MATERIALIZED VIEW IF EXISTS app.expansion_tracker CASCADE;

CREATE MATERIALIZED VIEW app.expansion_tracker AS

WITH taxpayer_outlets AS (
    SELECT
        taxpayer_number,
        taxpayer_name,
        COUNT(DISTINCT outlet_number) AS total_outlets,
        COUNT(DISTINCT outlet_county_code) AS active_counties,
        ARRAY_AGG(DISTINCT outlet_city ORDER BY outlet_city) AS cities_array,
        MAX(outlet_permit_issue_date) AS newest_outlet_date,
        COUNT(*) FILTER (WHERE outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '180 days') AS outlets_added_180d,
        COUNT(*) FILTER (WHERE outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '365 days') AS outlets_added_365d
    FROM raw.sales_tax_permits
    WHERE responsibility_end_date IS NULL
      AND outlet_county_code IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
    GROUP BY taxpayer_number, taxpayer_name
    HAVING COUNT(DISTINCT outlet_number) > 1  -- Multi-location only
)

SELECT
    taxpayer_number,
    taxpayer_name,
    total_outlets,
    active_counties,
    cities_array,
    newest_outlet_date,
    outlets_added_180d,
    outlets_added_365d,
    -- Expansion velocity (outlets per year)
    CASE
        WHEN outlets_added_365d > 0
        THEN outlets_added_365d::DECIMAL
        ELSE 0
    END AS expansion_velocity,
    -- Expansion tier
    CASE
        WHEN outlets_added_180d >= 3 THEN 'aggressive'
        WHEN outlets_added_180d >= 2 THEN 'moderate'
        WHEN outlets_added_365d >= 1 THEN 'slow'
        ELSE 'stable'
    END AS expansion_tier
FROM taxpayer_outlets
ORDER BY
    expansion_velocity DESC,
    total_outlets DESC;

CREATE UNIQUE INDEX idx_app_expansion_tracker_pk ON app.expansion_tracker(taxpayer_number);
CREATE INDEX idx_app_expansion_tracker_velocity ON app.expansion_tracker(expansion_velocity DESC);
CREATE INDEX idx_app_expansion_tracker_tier ON app.expansion_tracker(expansion_tier);
CREATE INDEX idx_app_expansion_tracker_outlets ON app.expansion_tracker(total_outlets DESC);

COMMENT ON MATERIALIZED VIEW app.expansion_tracker IS 'Multi-location operator expansion tracking. Use for identifying aggressive expanders.';

-- ============================================================================
-- 5. app.distress_signals - Combined WARN + Revenue Decline
-- ============================================================================
-- Consolidated distress signals for sublease/opportunity identification

DROP MATERIALIZED VIEW IF EXISTS app.distress_signals CASCADE;

CREATE MATERIALIZED VIEW app.distress_signals AS

-- WARN Notices
SELECT
    'WARN' AS signal_source,
    w.job_site_name AS company_name,
    w.county_name AS county,
    w.city_name AS city,
    w.total_layoff_number AS layoff_count,
    NULL::DECIMAL AS revenue_decline_pct,
    w.notice_date AS distress_date,
    w.layoff_date AS impact_date,
    CASE
        WHEN w.total_layoff_number >= 500 THEN 'high'
        WHEN w.total_layoff_number >= 100 THEN 'medium'
        ELSE 'low'
    END AS impact_tier,
    NULL::TEXT AS taxpayer_number,
    NULL::TEXT AS location_number
FROM raw.warn_notices w
WHERE w.notice_date >= CURRENT_DATE - INTERVAL '12 months'
  AND w.county_name IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET

UNION ALL

-- Revenue Decline from Beverage Receipts
SELECT
    'revenue_decline' AS signal_source,
    br.location_name AS company_name,
    br.location_county AS county,
    br.location_city AS city,
    NULL::INTEGER AS layoff_count,
    yoy_growth AS revenue_decline_pct,
    br.report_month AS distress_date,
    NULL::DATE AS impact_date,
    CASE
        WHEN yoy_growth <= -40 THEN 'high'
        WHEN yoy_growth <= -30 THEN 'medium'
        ELSE 'low'
    END AS impact_tier,
    br.taxpayer_number,
    br.tabc_permit_number AS location_number
FROM (
    SELECT
        taxpayer_number,
        tabc_permit_number,
        location_name,
        location_county,
        location_city,
        report_month,
        (total_receipts - LAG(total_receipts, 12) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ))::DECIMAL / NULLIF(LAG(total_receipts, 12) OVER (
            PARTITION BY taxpayer_number, tabc_permit_number
            ORDER BY report_month
        ), 0) * 100 AS yoy_growth
    FROM raw.beverage_receipts
    WHERE report_month >= CURRENT_DATE - INTERVAL '27 months'  -- Need 27mo (12mo baseline + 15mo data) for YoY calculations
      AND location_county IN ('227', '246', '105', '014', '027')  -- County codes: TRAVIS, WILLIAMSON, HAYS, BELL, BURNET
) br
WHERE br.yoy_growth <= -20
  AND br.report_month >= CURRENT_DATE - INTERVAL '6 months'

ORDER BY distress_date DESC;

-- Unique index includes taxpayer_number and location_number to handle multi-location operators
-- WARN notices have NULL for both, revenue_decline has values
CREATE UNIQUE INDEX idx_app_distress_signals_pk
    ON app.distress_signals(signal_source, company_name, county, distress_date, COALESCE(taxpayer_number, ''), COALESCE(location_number, ''));
CREATE INDEX idx_app_distress_signals_source ON app.distress_signals(signal_source);
CREATE INDEX idx_app_distress_signals_county ON app.distress_signals(county);
CREATE INDEX idx_app_distress_signals_tier ON app.distress_signals(impact_tier);
CREATE INDEX idx_app_distress_signals_date ON app.distress_signals(distress_date DESC);

COMMENT ON MATERIALIZED VIEW app.distress_signals IS 'Combined WARN notices and revenue decline signals for distress/sublease opportunity identification.';

-- ============================================================================
-- End of CRE Analytics Application Views
-- ============================================================================
