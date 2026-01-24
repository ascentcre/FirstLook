-- ============================================================================
-- DATABASE SCHEMA
-- ============================================================================
-- This file contains the operational schema for FirstLook.
-- 
-- NOTE: The raw data layer (raw.* tables) is defined separately in
-- models/raw_schema.sql. The raw.* schema stores immutable source data
-- from Texas ODP for analytics purposes, while the operational tables
-- below store processed/enriched data for the application.
--
-- To set up the raw schema, run: models/raw_schema.sql
-- ============================================================================

-- ============================================================================
-- CORE LEAD DATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS sales_tax_permits (
    id SERIAL PRIMARY KEY,
    taxpayer_number VARCHAR(11) NOT NULL,
    outlet_number VARCHAR(5) NOT NULL,
    taxpayer_name TEXT NOT NULL,
    outlet_address TEXT,
    outlet_city VARCHAR(100),
    outlet_zip VARCHAR(10),
    outlet_county VARCHAR(50),
    inside_city_limits BOOLEAN,
    outlet_first_sales_date TIMESTAMP,
    permit_issue_date TIMESTAMP,
    naics_code VARCHAR(6),
    naics_description TEXT,
    taxpayer_mail_address TEXT,

    -- Computed/Enriched Fields
    property_type VARCHAR(50), -- Retail, Office, Industrial, Medical
    status VARCHAR(50), -- Golden Window, New Entrant, etc.
    is_new_entrant BOOLEAN DEFAULT FALSE,
    is_expansion BOOLEAN DEFAULT FALSE,
    is_golden_window BOOLEAN DEFAULT FALSE,
    is_home_based BOOLEAN DEFAULT FALSE,

    -- CAD Cross-Reference
    cad_owner_name TEXT,
    is_tenant BOOLEAN,
    occupancy_confidence DECIMAL(3,2), -- 0.00-1.00

    -- Scoring
    lead_score INTEGER DEFAULT 0, -- 0-100

    -- Geolocation
    latitude DECIMAL(10,7),
    longitude DECIMAL(10,7),

    -- Metadata
    extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(taxpayer_number, outlet_number)
);

CREATE INDEX IF NOT EXISTS idx_sales_tax_county ON sales_tax_permits(outlet_county);
CREATE INDEX IF NOT EXISTS idx_sales_tax_naics ON sales_tax_permits(naics_code);
CREATE INDEX IF NOT EXISTS idx_sales_tax_sales_date ON sales_tax_permits(outlet_first_sales_date);
CREATE INDEX IF NOT EXISTS idx_sales_tax_golden ON sales_tax_permits(is_golden_window) WHERE is_golden_window = TRUE;
CREATE INDEX IF NOT EXISTS idx_sales_tax_property_type ON sales_tax_permits(property_type);
CREATE INDEX IF NOT EXISTS idx_sales_tax_status ON sales_tax_permits(status);
CREATE INDEX IF NOT EXISTS idx_sales_tax_score ON sales_tax_permits(lead_score);

-- ============================================================================
-- BEVERAGE REVENUE DATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS mixed_beverage_receipts (
    id SERIAL PRIMARY KEY,
    taxpayer_number VARCHAR(11) NOT NULL,
    location_name TEXT,
    location_address TEXT,
    location_city VARCHAR(100),
    location_zip VARCHAR(10),
    obligation_end_date DATE NOT NULL, -- Month of reporting
    total_receipts DECIMAL(12,2),
    liquor_receipts DECIMAL(12,2),
    wine_receipts DECIMAL(12,2),
    beer_receipts DECIMAL(12,2),
    tabc_permit_number VARCHAR(20),

    -- Analytics
    is_rocket_ship BOOLEAN DEFAULT FALSE,
    is_distressed BOOLEAN DEFAULT FALSE,
    mom_growth_rate DECIMAL(5,2), -- -99.99 to 99.99
    rolling_12mo_avg DECIMAL(12,2),
    concept_type VARCHAR(50), -- Bar, Restaurant, Brewery

    extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(taxpayer_number, location_address, obligation_end_date)
);

CREATE INDEX IF NOT EXISTS idx_beverage_taxpayer ON mixed_beverage_receipts(taxpayer_number);
CREATE INDEX IF NOT EXISTS idx_beverage_date ON mixed_beverage_receipts(obligation_end_date);
CREATE INDEX IF NOT EXISTS idx_beverage_revenue ON mixed_beverage_receipts(total_receipts);
CREATE INDEX IF NOT EXISTS idx_beverage_rocket ON mixed_beverage_receipts(is_rocket_ship) WHERE is_rocket_ship = TRUE;
CREATE INDEX IF NOT EXISTS idx_beverage_distressed ON mixed_beverage_receipts(is_distressed) WHERE is_distressed = TRUE;

-- ============================================================================
-- FRANCHISE TAX DATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS franchise_tax_permits (
    id SERIAL PRIMARY KEY,
    taxpayer_number VARCHAR(11) UNIQUE NOT NULL,
    taxpayer_name TEXT NOT NULL,
    mailing_address TEXT,
    mailing_city VARCHAR(100),
    mailing_zip VARCHAR(10),
    mailing_county VARCHAR(50),
    responsibility_begin_date DATE,
    right_to_transact_status VARCHAR(50), -- Active, Forfeited, Ended
    entity_type VARCHAR(50), -- LLC, Corporation, etc.
    naics_code VARCHAR(6),
    naics_description TEXT,

    is_new_formation BOOLEAN DEFAULT FALSE,
    is_home_based BOOLEAN DEFAULT FALSE,
    estimated_employees INTEGER,

    extracted_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_franchise_begin_date ON franchise_tax_permits(responsibility_begin_date);
CREATE INDEX IF NOT EXISTS idx_franchise_status ON franchise_tax_permits(right_to_transact_status);
CREATE INDEX IF NOT EXISTS idx_franchise_naics ON franchise_tax_permits(naics_code);
CREATE INDEX IF NOT EXISTS idx_franchise_county ON franchise_tax_permits(mailing_county);

-- ============================================================================
-- CAD PROPERTY RECORDS
-- ============================================================================

CREATE TABLE IF NOT EXISTS cad_property_records (
    id SERIAL PRIMARY KEY,
    property_address TEXT NOT NULL,
    owner_name TEXT NOT NULL,
    property_type VARCHAR(50), -- Commercial, Residential, Industrial
    market_value DECIMAL(12,2),
    building_sqft INTEGER,
    year_built INTEGER,
    cad_district VARCHAR(50) NOT NULL, -- Travis, Williamson, etc.

    latitude DECIMAL(10,7),
    longitude DECIMAL(10,7),

    imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    UNIQUE(property_address, cad_district)
);

CREATE INDEX IF NOT EXISTS idx_cad_district ON cad_property_records(cad_district);
CREATE INDEX IF NOT EXISTS idx_cad_address_text ON cad_property_records USING GIN(to_tsvector('english', property_address));
CREATE INDEX IF NOT EXISTS idx_cad_owner_text ON cad_property_records USING GIN(to_tsvector('english', owner_name));

-- ============================================================================
-- REFERENCE DATA
-- ============================================================================

CREATE TABLE IF NOT EXISTS naics_taxonomy (
    naics_code VARCHAR(6) PRIMARY KEY,
    title TEXT NOT NULL,
    property_type VARCHAR(50) NOT NULL, -- Retail, Office, Industrial, Medical
    typical_sqft_min INTEGER,
    typical_sqft_max INTEGER,
    avg_sales_psf DECIMAL(8,2),
    avg_occupancy_cost_pct DECIMAL(4,2) -- 8.5 = 8.5%
);

-- ============================================================================
-- EXPORT/SYNC TRACKING
-- ============================================================================

CREATE TABLE IF NOT EXISTS export_logs (
    id SERIAL PRIMARY KEY,
    export_type VARCHAR(50) NOT NULL, -- csv, hubspot
    record_count INTEGER,
    filters JSONB,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_export_type ON export_logs(export_type);
CREATE INDEX IF NOT EXISTS idx_export_date ON export_logs(created_at);
