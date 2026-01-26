-- ============================================================================
-- FirstLook Economic Data Pipeline Schema
-- ============================================================================
-- Creates raw, core, and app layer tables/views for economic data integration
-- Follows FirstLook's three-layer architecture: raw (immutable) → core (enriched) → app (user-facing)
--
-- Data Sources:
-- - Census Bureau Building Permits Survey (residential + commercial permits)
-- - FRED Economic Indicators (GDP, unemployment, housing prices)
-- - BLS Employment Data (employment counts, unemployment rates)
--
-- Purpose: Calculate "Commercial Lag Index" (CLI) to identify market opportunities
-- where residential construction outpaces commercial development
-- ============================================================================

-- ============================================================================
-- RAW LAYER: Immutable Source Data
-- ============================================================================

-- ----------------------------------------------------------------------------
-- raw.census_building_permits
-- ----------------------------------------------------------------------------
-- Building permit data from Census Bureau API
-- Granularity: Monthly by county and permit type (residential vs commercial)
-- Source: Census Building Permits Survey (https://www.census.gov/construction/bps/)

CREATE TABLE IF NOT EXISTS raw.census_building_permits (
    -- Composite primary key (county + month + permit type)
    county_fips VARCHAR(5) NOT NULL,        -- FIPS code (e.g., "48453" for Travis County, TX)
    report_month DATE NOT NULL,              -- First day of reporting month
    permit_type VARCHAR(20) NOT NULL,        -- "residential" or "commercial"

    -- Permit counts
    permits_issued INTEGER,                  -- Number of permits issued
    units_authorized INTEGER,                -- Number of units (residential) or sq ft (commercial)

    -- Value metrics
    total_valuation DECIMAL(15,2),          -- Total construction value ($)

    -- ETL metadata
    source_api_id TEXT,                      -- Census API identifier (if available)
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,

    PRIMARY KEY (county_fips, report_month, permit_type)
);

CREATE INDEX IF NOT EXISTS idx_raw_census_permits_county ON raw.census_building_permits(county_fips);
CREATE INDEX IF NOT EXISTS idx_raw_census_permits_month ON raw.census_building_permits(report_month DESC);
CREATE INDEX IF NOT EXISTS idx_raw_census_permits_type ON raw.census_building_permits(permit_type);

COMMENT ON TABLE raw.census_building_permits IS 'Raw building permit data from Census Bureau. Immutable source data (append-only).';
COMMENT ON COLUMN raw.census_building_permits.county_fips IS 'Texas county FIPS code in format 48XXX (e.g., 48453 for Travis County)';
COMMENT ON COLUMN raw.census_building_permits.permit_type IS 'Type of permit: residential or commercial';
COMMENT ON COLUMN raw.census_building_permits.permits_issued IS 'Number of permits issued during the reporting month';

-- ----------------------------------------------------------------------------
-- raw.fred_economic_indicators
-- ----------------------------------------------------------------------------
-- Economic indicators from Federal Reserve Economic Data (FRED)
-- Granularity: By series and observation date
-- Source: FRED API (https://fred.stlouisfed.org/)

CREATE TABLE IF NOT EXISTS raw.fred_economic_indicators (
    -- Composite primary key (indicator + observation date)
    series_id VARCHAR(50) NOT NULL,          -- FRED series ID (e.g., "AUSTNTX")
    observation_date DATE NOT NULL,          -- Date of observation

    -- Indicator data
    value DECIMAL(15,4),                     -- Indicator value (units vary by series)

    -- Metadata
    series_name TEXT,                        -- Human-readable name
    series_units TEXT,                       -- Units of measurement
    series_frequency VARCHAR(20),            -- Frequency (Monthly, Quarterly, etc.)

    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,

    PRIMARY KEY (series_id, observation_date)
);

CREATE INDEX IF NOT EXISTS idx_raw_fred_series ON raw.fred_economic_indicators(series_id);
CREATE INDEX IF NOT EXISTS idx_raw_fred_date ON raw.fred_economic_indicators(observation_date DESC);

COMMENT ON TABLE raw.fred_economic_indicators IS 'Raw economic indicators from FRED. Tracks GDP, unemployment, housing starts, etc.';
COMMENT ON COLUMN raw.fred_economic_indicators.series_id IS 'FRED series identifier (e.g., AUSTNTX for Austin unemployment rate)';
COMMENT ON COLUMN raw.fred_economic_indicators.value IS 'Series value (units vary: %, dollars, index, etc.)';

-- ----------------------------------------------------------------------------
-- raw.bls_employment_data
-- ----------------------------------------------------------------------------
-- Employment and wage data from Bureau of Labor Statistics
-- Granularity: Monthly by area and industry
-- Source: BLS API (https://www.bls.gov/developers/)

CREATE TABLE IF NOT EXISTS raw.bls_employment_data (
    -- Composite primary key (series + period + year)
    series_id VARCHAR(50) NOT NULL,          -- BLS series ID (e.g., "LAUCN48453000000003")
    period VARCHAR(7) NOT NULL,              -- Period (e.g., "M01" for January, "M12" for December)
    period_year INTEGER NOT NULL,            -- Year of observation

    -- Employment metrics
    value DECIMAL(15,2),                     -- Series value (employment count, rate, or wages)

    -- Metadata
    series_title TEXT,                       -- Human-readable series title
    area_code VARCHAR(20),                   -- Geographic area code
    industry_code VARCHAR(20),               -- NAICS industry code

    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,

    PRIMARY KEY (series_id, period, period_year)
);

CREATE INDEX IF NOT EXISTS idx_raw_bls_series ON raw.bls_employment_data(series_id);
CREATE INDEX IF NOT EXISTS idx_raw_bls_year ON raw.bls_employment_data(period_year DESC);
CREATE INDEX IF NOT EXISTS idx_raw_bls_area ON raw.bls_employment_data(area_code);

COMMENT ON TABLE raw.bls_employment_data IS 'Raw employment data from BLS. Tracks job growth, wages, unemployment by industry.';
COMMENT ON COLUMN raw.bls_employment_data.series_id IS 'BLS series identifier (format varies by data type)';
COMMENT ON COLUMN raw.bls_employment_data.period IS 'Period code (M01-M12 for monthly, Q01-Q04 for quarterly)';

-- ============================================================================
-- CORE LAYER: Enriched/Calculated Data
-- ============================================================================

-- ----------------------------------------------------------------------------
-- core.market_indicators
-- ----------------------------------------------------------------------------
-- Consolidated economic indicators by county and month
-- Combines Census, FRED, and BLS data for unified view
-- Calculates Commercial Lag Index (CLI)

CREATE TABLE IF NOT EXISTS core.market_indicators (
    -- Primary key
    id SERIAL PRIMARY KEY,

    -- Geographic/temporal dimensions
    county_fips VARCHAR(5) NOT NULL,
    county_name VARCHAR(100),
    report_month DATE NOT NULL,

    -- Building Permits (from Census)
    residential_permits INTEGER,
    commercial_permits INTEGER,
    residential_units INTEGER,
    commercial_sqft INTEGER,
    residential_valuation DECIMAL(15,2),
    commercial_valuation DECIMAL(15,2),

    -- Employment Metrics (from BLS)
    total_employment INTEGER,
    employment_growth_mom DECIMAL(8,4),      -- Month-over-month % change
    employment_growth_yoy DECIMAL(8,4),      -- Year-over-year % change
    unemployment_rate DECIMAL(5,2),

    -- Economic Indicators (from FRED)
    gdp_index DECIMAL(15,4),                 -- Metropolitan GDP if available
    housing_price_index DECIMAL(15,4),       -- Housing price index

    -- Commercial Lag Index (CLI)
    commercial_lag_index DECIMAL(8,4),       -- Residential permits / Commercial permits ratio
    cli_3month_avg DECIMAL(8,4),             -- 3-month moving average
    cli_trend VARCHAR(20),                   -- "Rising", "Falling", "Stable"

    -- Metadata
    data_completeness_score DECIMAL(3,2),    -- 0-1 score indicating data availability
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (county_fips, report_month)
);

CREATE INDEX IF NOT EXISTS idx_core_market_county ON core.market_indicators(county_fips);
CREATE INDEX IF NOT EXISTS idx_core_market_month ON core.market_indicators(report_month DESC);
CREATE INDEX IF NOT EXISTS idx_core_market_cli ON core.market_indicators(commercial_lag_index DESC);
CREATE INDEX IF NOT EXISTS idx_core_market_composite ON core.market_indicators(county_fips, report_month DESC);

COMMENT ON TABLE core.market_indicators IS 'Consolidated economic indicators by county and month. Commercial Lag Index tracks residential/commercial construction imbalance.';
COMMENT ON COLUMN core.market_indicators.commercial_lag_index IS 'CLI = residential_permits / commercial_permits. High values (>5) indicate opportunity.';
COMMENT ON COLUMN core.market_indicators.cli_3month_avg IS '3-month moving average of CLI for trend smoothing';
COMMENT ON COLUMN core.market_indicators.cli_trend IS 'Trend direction: Rising (growing lag), Falling (shrinking lag), or Stable';

-- ----------------------------------------------------------------------------
-- core.economic_signals
-- ----------------------------------------------------------------------------
-- Lead-level economic context linking permits to market conditions
-- Joins sales tax permits with market indicators for scoring

CREATE TABLE IF NOT EXISTS core.economic_signals (
    -- Primary key
    id SERIAL PRIMARY KEY,

    -- Link to sales tax permit
    taxpayer_number VARCHAR(11) NOT NULL,
    outlet_number VARCHAR(5) NOT NULL,

    -- Market context at time of permit
    county_fips VARCHAR(5),
    permit_month DATE,                       -- Month when permit was issued

    -- Market indicators at permit time
    commercial_lag_index DECIMAL(8,4),
    cli_percentile INTEGER,                  -- Percentile rank (0-100) relative to historical data
    employment_growth_yoy DECIMAL(8,4),
    market_heat_score INTEGER,               -- 0-100 composite score

    -- Metadata
    calculated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE (taxpayer_number, outlet_number)
);

CREATE INDEX IF NOT EXISTS idx_core_econ_taxpayer ON core.economic_signals(taxpayer_number, outlet_number);
CREATE INDEX IF NOT EXISTS idx_core_econ_county ON core.economic_signals(county_fips);
CREATE INDEX IF NOT EXISTS idx_core_econ_cli ON core.economic_signals(commercial_lag_index DESC);
CREATE INDEX IF NOT EXISTS idx_core_econ_heat ON core.economic_signals(market_heat_score DESC);

COMMENT ON TABLE core.economic_signals IS 'Economic context for each lead. Links permits to market conditions for enhanced scoring.';
COMMENT ON COLUMN core.economic_signals.cli_percentile IS 'Percentile rank of CLI (0-100) relative to historical distribution';
COMMENT ON COLUMN core.economic_signals.market_heat_score IS 'Composite 0-100 score: CLI percentile (40%) + CLI absolute (30%) + employment growth (30%)';

-- ============================================================================
-- APP LAYER: User-Facing Views
-- ============================================================================

-- ----------------------------------------------------------------------------
-- app.market_dashboard
-- ----------------------------------------------------------------------------
-- Materialized view for market conditions dashboard
-- Refreshed weekly or on-demand

DROP MATERIALIZED VIEW IF EXISTS app.market_dashboard CASCADE;

CREATE MATERIALIZED VIEW app.market_dashboard AS
SELECT
    mi.county_fips,
    mi.county_name,
    mi.report_month,
    mi.residential_permits,
    mi.commercial_permits,
    mi.commercial_lag_index,
    mi.cli_3month_avg,
    mi.cli_trend,
    mi.employment_growth_yoy,
    mi.unemployment_rate,

    -- Calculate percentile rank for CLI within each county
    PERCENT_RANK() OVER (
        PARTITION BY mi.county_fips
        ORDER BY mi.commercial_lag_index
    ) * 100 AS cli_historical_percentile,

    -- Flag high-opportunity markets
    CASE
        WHEN mi.commercial_lag_index > 5.0 AND mi.employment_growth_yoy > 2.0 THEN true
        ELSE false
    END AS high_opportunity_flag,

    -- Market condition summary
    CASE
        WHEN mi.commercial_lag_index > 10.0 THEN 'Exceptional Opportunity'
        WHEN mi.commercial_lag_index BETWEEN 5.0 AND 10.0 THEN 'Strong Opportunity'
        WHEN mi.commercial_lag_index BETWEEN 3.0 AND 5.0 THEN 'Good Opportunity'
        ELSE 'Balanced Growth'
    END AS market_condition

FROM core.market_indicators mi
WHERE mi.report_month >= CURRENT_DATE - INTERVAL '24 months'
ORDER BY mi.county_name, mi.report_month DESC;

CREATE UNIQUE INDEX IF NOT EXISTS idx_app_market_dashboard_unique ON app.market_dashboard(county_fips, report_month);
CREATE INDEX IF NOT EXISTS idx_app_market_dashboard_county ON app.market_dashboard(county_fips);
CREATE INDEX IF NOT EXISTS idx_app_market_dashboard_month ON app.market_dashboard(report_month DESC);
CREATE INDEX IF NOT EXISTS idx_app_market_dashboard_opportunity ON app.market_dashboard(high_opportunity_flag) WHERE high_opportunity_flag = true;

COMMENT ON MATERIALIZED VIEW app.market_dashboard IS 'Market conditions dashboard showing CLI trends and high-opportunity markets. Use app.refresh_market_dashboard() to refresh.';

-- ----------------------------------------------------------------------------
-- Refresh function for market dashboard
-- ----------------------------------------------------------------------------
-- Convenience function to refresh the market dashboard materialized view

CREATE OR REPLACE FUNCTION app.refresh_market_dashboard()
RETURNS void AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY app.market_dashboard;
END;
$$ LANGUAGE plpgsql;

COMMENT ON FUNCTION app.refresh_market_dashboard() IS 'Refresh the market dashboard materialized view. Call after loading new economic data.';

-- ============================================================================
-- End of Economic Data Pipeline Schema
-- ============================================================================
