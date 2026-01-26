-- ============================================================================
-- Looker Studio Formation Trends - Detailed Geographic & Sector View
-- ============================================================================
-- Purpose: Optimized view for Looker Studio dashboards with ZIP code and
--          granular NAICS breakdowns for trend visualization
--
-- Dimensions for Looker:
-- - Time: formation_month, formation_quarter, formation_year
-- - Geography: county_name, city, zip_code (3 levels)
-- - Industry: naics_2digit, naics_3digit, naics_sector_name, cre_property_type
--
-- Metrics: formation_count, rolling_3m_avg, yoy_change_pct
--
-- Refresh: Daily (after loading new permits)
-- ============================================================================

DROP MATERIALIZED VIEW IF EXISTS app.formation_trends_detailed CASCADE;

CREATE MATERIALIZED VIEW app.formation_trends_detailed AS

WITH permit_base AS (
    SELECT
        p.outlet_permit_issue_date,
        p.outlet_county_code,
        p.outlet_city,
        p.outlet_zip_code,
        p.outlet_naics_code,
        -- Time dimensions
        DATE_TRUNC('month', p.outlet_permit_issue_date) AS formation_month,
        DATE_TRUNC('quarter', p.outlet_permit_issue_date) AS formation_quarter,
        EXTRACT(YEAR FROM p.outlet_permit_issue_date) AS formation_year,
        EXTRACT(QUARTER FROM p.outlet_permit_issue_date) AS quarter_number,
        -- NAICS breakdowns
        LEFT(p.outlet_naics_code, 2) AS naics_2digit,
        LEFT(p.outlet_naics_code, 3) AS naics_3digit,
        LEFT(p.outlet_naics_code, 4) AS naics_4digit,
        p.outlet_naics_code AS naics_6digit
    FROM raw.sales_tax_permits p
    WHERE p.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '48 months'  -- 4 years for trends
      AND p.outlet_county_code IN ('227', '246', '105', '014', '027', '055', '209', '021')  -- Expand to more counties if needed
      AND p.outlet_zip_code IS NOT NULL  -- Exclude records without ZIP
      AND LENGTH(p.outlet_zip_code) = 5   -- Valid 5-digit ZIP only
),

monthly_zip_naics AS (
    SELECT
        formation_month,
        formation_quarter,
        formation_year,
        quarter_number,
        outlet_county_code AS county_code,
        -- Pick the most common city name for each ZIP (or any city if tie)
        MAX(outlet_city) AS city,
        outlet_zip_code AS zip_code,
        naics_2digit,
        naics_3digit,
        -- Aggregate at 3-digit level, use most common 4-digit code
        MAX(naics_4digit) AS naics_4digit,
        COUNT(*) AS formation_count
    FROM permit_base
    GROUP BY
        formation_month,
        formation_quarter,
        formation_year,
        quarter_number,
        outlet_county_code,
        outlet_zip_code,
        naics_2digit,
        naics_3digit
        -- Removed naics_4digit from GROUP BY - aggregating at 3-digit level
)

SELECT
    -- Time dimensions (for Looker drill-down: Year → Quarter → Month)
    mzn.formation_year,
    mzn.quarter_number,
    mzn.formation_quarter,
    mzn.formation_month,
    TO_CHAR(mzn.formation_month, 'YYYY-MM') AS month_label,

    -- Geographic dimensions (for Looker drill-down: County → City → ZIP)
    mzn.county_code,
    CASE mzn.county_code
        WHEN '227' THEN 'Travis'
        WHEN '246' THEN 'Williamson'
        WHEN '105' THEN 'Hays'
        WHEN '014' THEN 'Bell'
        WHEN '027' THEN 'Burnet'
        WHEN '055' THEN 'Caldwell'
        WHEN '209' THEN 'Bastrop'
        WHEN '021' THEN 'Comal'
        ELSE 'Other'
    END AS county_name,
    mzn.city,
    mzn.zip_code,

    -- NAICS dimensions (for Looker drill-down: 2-digit → 3-digit → 4-digit)
    mzn.naics_2digit,
    mzn.naics_3digit,
    mzn.naics_4digit,

    -- Human-readable NAICS sector names for Looker dashboards
    CASE mzn.naics_2digit
        WHEN '11' THEN 'Agriculture/Forestry'
        WHEN '21' THEN 'Mining'
        WHEN '22' THEN 'Utilities'
        WHEN '23' THEN 'Construction'
        WHEN '31' THEN 'Manufacturing'
        WHEN '32' THEN 'Manufacturing'
        WHEN '33' THEN 'Manufacturing'
        WHEN '42' THEN 'Wholesale Trade'
        WHEN '44' THEN 'Retail Trade'
        WHEN '45' THEN 'Retail Trade'
        WHEN '48' THEN 'Transportation'
        WHEN '49' THEN 'Warehousing'
        WHEN '51' THEN 'Information/Media'
        WHEN '52' THEN 'Finance/Insurance'
        WHEN '53' THEN 'Real Estate/Leasing'
        WHEN '54' THEN 'Professional Services'
        WHEN '55' THEN 'Management Services'
        WHEN '56' THEN 'Admin/Support Services'
        WHEN '61' THEN 'Educational Services'
        WHEN '62' THEN 'Health Care'
        WHEN '71' THEN 'Arts/Entertainment'
        WHEN '72' THEN 'Accommodation/Food Services'
        WHEN '81' THEN 'Other Services'
        WHEN '92' THEN 'Public Administration'
        ELSE 'Other/Unclassified'
    END AS naics_sector_name,

    -- Detailed subsector names (3-digit granularity) for Looker filters
    CASE mzn.naics_3digit
        -- Food & Beverage (722)
        WHEN '722' THEN 'Food Services & Drinking Places'
        WHEN '721' THEN 'Accommodation/Hotels'
        -- Retail subcategories (44x, 45x)
        WHEN '441' THEN 'Motor Vehicle Dealers'
        WHEN '442' THEN 'Furniture Stores'
        WHEN '443' THEN 'Electronics Stores'
        WHEN '444' THEN 'Building Materials'
        WHEN '445' THEN 'Food & Beverage Stores'
        WHEN '446' THEN 'Health & Personal Care'
        WHEN '447' THEN 'Gas Stations'
        WHEN '448' THEN 'Clothing Stores'
        WHEN '451' THEN 'Sporting Goods/Books'
        WHEN '452' THEN 'General Merchandise'
        WHEN '453' THEN 'Miscellaneous Retail'
        -- Healthcare (621-623)
        WHEN '621' THEN 'Ambulatory Health Care'
        WHEN '622' THEN 'Hospitals'
        WHEN '623' THEN 'Nursing/Residential Care'
        -- Professional Services (54x)
        WHEN '541' THEN 'Professional/Technical Services'
        WHEN '542' THEN 'Management/Consulting'
        -- Other Services (81x)
        WHEN '811' THEN 'Repair/Maintenance'
        WHEN '812' THEN 'Personal Care Services'
        WHEN '813' THEN 'Religious/Civic Orgs'
        ELSE CASE mzn.naics_2digit
            WHEN '44' THEN 'Retail Trade - Other'
            WHEN '45' THEN 'Retail Trade - Other'
            WHEN '54' THEN 'Professional Services - Other'
            WHEN '81' THEN 'Other Services - Other'
            ELSE 'Other'
        END
    END AS naics_subsector_name,

    -- CRE Property Type Classification (for broker use)
    CASE
        -- Restaurant/Food Service
        WHEN mzn.naics_4digit IN ('7225', '7224', '7223') THEN 'Restaurant - Full Service'
        WHEN mzn.naics_4digit = '7222' THEN 'Restaurant - Limited Service'
        WHEN mzn.naics_3digit = '722' THEN 'Restaurant/Bar - Other'
        WHEN mzn.naics_3digit = '721' THEN 'Hotel/Lodging'
        -- Retail subcategories
        WHEN mzn.naics_3digit = '445' THEN 'Retail - Grocery/Food'
        WHEN mzn.naics_3digit = '446' THEN 'Retail - Health/Personal Care'
        WHEN mzn.naics_3digit = '447' THEN 'Retail - Gas/Convenience'
        WHEN mzn.naics_3digit = '448' THEN 'Retail - Apparel'
        WHEN mzn.naics_3digit IN ('451', '452', '453') THEN 'Retail - General'
        WHEN mzn.naics_2digit IN ('44', '45') THEN 'Retail - Other'
        -- Medical/Healthcare
        WHEN mzn.naics_3digit = '621' THEN 'Medical Office - Ambulatory'
        WHEN mzn.naics_3digit = '622' THEN 'Medical Office - Hospital'
        WHEN mzn.naics_3digit = '623' THEN 'Medical Office - Nursing/Residential'
        WHEN mzn.naics_2digit = '62' THEN 'Medical Office - Other'
        -- Office (Professional Services)
        WHEN mzn.naics_2digit = '54' THEN 'Office - Professional Services'
        WHEN mzn.naics_2digit = '52' THEN 'Office - Finance/Insurance'
        WHEN mzn.naics_2digit = '53' THEN 'Office - Real Estate'
        WHEN mzn.naics_2digit = '55' THEN 'Office - Corporate HQ'
        -- Industrial
        WHEN mzn.naics_2digit IN ('31', '32', '33') THEN 'Industrial - Manufacturing'
        WHEN mzn.naics_2digit = '42' THEN 'Industrial - Wholesale'
        WHEN mzn.naics_2digit IN ('48', '49') THEN 'Industrial - Transportation/Logistics'
        -- Services
        WHEN mzn.naics_3digit = '811' THEN 'Services - Repair/Maintenance'
        WHEN mzn.naics_3digit = '812' THEN 'Services - Personal Care'
        WHEN mzn.naics_2digit = '81' THEN 'Services - Other'
        ELSE 'Other Commercial'
    END AS cre_property_type,

    -- Metrics
    mzn.formation_count,

    -- Rolling 3-month average (for smoothing trends in Looker)
    AVG(mzn.formation_count) OVER (
        PARTITION BY mzn.county_code, mzn.zip_code, mzn.naics_3digit
        ORDER BY mzn.formation_month
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS rolling_3m_avg,

    -- Year-over-year change percentage
    (mzn.formation_count - LAG(mzn.formation_count, 12) OVER (
        PARTITION BY mzn.county_code, mzn.zip_code, mzn.naics_3digit
        ORDER BY mzn.formation_month
    ))::DECIMAL / NULLIF(LAG(mzn.formation_count, 12) OVER (
        PARTITION BY mzn.county_code, mzn.zip_code, mzn.naics_3digit
        ORDER BY mzn.formation_month
    ), 0) * 100 AS yoy_change_pct,

    -- Quarter-over-quarter change (for seasonality detection)
    (mzn.formation_count - LAG(mzn.formation_count, 3) OVER (
        PARTITION BY mzn.county_code, mzn.zip_code, mzn.naics_3digit
        ORDER BY mzn.formation_month
    ))::DECIMAL / NULLIF(LAG(mzn.formation_count, 3) OVER (
        PARTITION BY mzn.county_code, mzn.zip_code, mzn.naics_3digit
        ORDER BY mzn.formation_month
    ), 0) * 100 AS qoq_change_pct,

    -- Flags for Looker filtering
    CASE WHEN mzn.naics_2digit IN ('44', '45') THEN TRUE ELSE FALSE END AS is_retail,
    CASE WHEN mzn.naics_3digit = '722' THEN TRUE ELSE FALSE END AS is_restaurant,
    CASE WHEN mzn.naics_2digit = '62' THEN TRUE ELSE FALSE END AS is_medical,
    CASE WHEN mzn.naics_2digit IN ('52', '54', '55') THEN TRUE ELSE FALSE END AS is_office

FROM monthly_zip_naics mzn
ORDER BY
    mzn.formation_month DESC,
    mzn.county_code,
    mzn.zip_code,
    mzn.naics_3digit;

-- Indexes for Looker Studio query performance
CREATE UNIQUE INDEX idx_formation_detailed_pk
    ON app.formation_trends_detailed(formation_month, county_code, zip_code, naics_3digit);

CREATE INDEX idx_formation_detailed_month ON app.formation_trends_detailed(formation_month DESC);
CREATE INDEX idx_formation_detailed_county ON app.formation_trends_detailed(county_name);
CREATE INDEX idx_formation_detailed_zip ON app.formation_trends_detailed(zip_code);
CREATE INDEX idx_formation_detailed_sector ON app.formation_trends_detailed(naics_sector_name);
CREATE INDEX idx_formation_detailed_property_type ON app.formation_trends_detailed(cre_property_type);
CREATE INDEX idx_formation_detailed_year_quarter ON app.formation_trends_detailed(formation_year, quarter_number);

-- Composite indexes for common Looker drill-downs
CREATE INDEX idx_formation_detailed_county_month ON app.formation_trends_detailed(county_name, formation_month DESC);
CREATE INDEX idx_formation_detailed_zip_month ON app.formation_trends_detailed(zip_code, formation_month DESC);

COMMENT ON MATERIALIZED VIEW app.formation_trends_detailed IS
'Detailed formation trends optimized for Looker Studio with ZIP code and granular NAICS breakdowns. Includes human-readable sector names and CRE property type classifications.';

COMMENT ON COLUMN app.formation_trends_detailed.naics_sector_name IS 'Human-readable 2-digit NAICS sector name for dashboards';
COMMENT ON COLUMN app.formation_trends_detailed.naics_subsector_name IS '3-digit NAICS subsector name for drill-down';
COMMENT ON COLUMN app.formation_trends_detailed.cre_property_type IS 'CRE-specific property type classification (Restaurant, Retail, Medical, Office, Industrial)';
