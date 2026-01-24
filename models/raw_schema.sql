-- ============================================================================
-- RAW DATA LAYER SCHEMA
-- ============================================================================
-- Immutable source data from Texas ODP (2015-present)
-- ETL writes here; analytics reads from here
-- No computed/derived fields; preserve source data exactly as received
-- ============================================================================

CREATE SCHEMA IF NOT EXISTS raw;

-- ============================================================================
-- RAW SALES TAX PERMITS
-- ============================================================================
-- All permits from Texas ODP (no NAICS filtering in raw layer)

CREATE TABLE IF NOT EXISTS raw.sales_tax_permits (
    -- Primary identifier from Socrata
    socrata_id TEXT, -- NULL allowed initially for migration
    -- Primary identifiers
    taxpayer_number VARCHAR(11) NOT NULL,
    outlet_number VARCHAR(5) NOT NULL,
    responsibility_begin_date DATE,
    responsibility_end_date DATE, -- NULL = active
    
    -- Permit details
    outlet_permit_issue_date DATE,
    outlet_first_sales_date DATE,
    outlet_inside_outside_city_limits_indicator VARCHAR(1),
    
    -- Business information
    taxpayer_name TEXT,
    taxpayer_address TEXT,
    taxpayer_city VARCHAR(100),
    taxpayer_state VARCHAR(2),
    taxpayer_zip_code VARCHAR(10),
    taxpayer_zip VARCHAR(10), -- Alternative field name
    
    -- Outlet location
    outlet_address TEXT,
    outlet_city VARCHAR(100),
    outlet_zip_code VARCHAR(10),
    outlet_county_code VARCHAR(3),
    outlet_state VARCHAR(2),
    
    -- NAICS classification
    outlet_naics_code VARCHAR(6),
    
    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,
    
    -- Primary key on socrata_id (unique identifier from source system)
    -- Note: Initially nullable for migration, will be populated on next ETL run
    PRIMARY KEY (socrata_id)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_taxpayer ON raw.sales_tax_permits(taxpayer_number);
CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_end_date ON raw.sales_tax_permits(responsibility_end_date);
CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_issue_date ON raw.sales_tax_permits(outlet_permit_issue_date);
CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_begin_date ON raw.sales_tax_permits(responsibility_begin_date);
-- Index for deduplication queries (taxpayer_number, outlet_number combinations)
CREATE INDEX IF NOT EXISTS idx_raw_sales_tax_taxpayer_outlet ON raw.sales_tax_permits(taxpayer_number, outlet_number);

COMMENT ON TABLE raw.sales_tax_permits IS 'Raw sales tax permits from Texas ODP. Immutable source data (append-only).';
COMMENT ON COLUMN raw.sales_tax_permits.responsibility_end_date IS 'NULL indicates active permit';
COMMENT ON COLUMN raw.sales_tax_permits.loaded_at IS 'Timestamp when record was loaded by ETL';
COMMENT ON COLUMN raw.sales_tax_permits.source_file IS 'Optional source file identifier for tracking';

-- ============================================================================
-- RAW BEVERAGE RECEIPTS
-- ============================================================================
-- All beverage receipt records from Texas ODP

CREATE TABLE IF NOT EXISTS raw.beverage_receipts (
    -- Primary identifiers
    taxpayer_number VARCHAR(11) NOT NULL,
    obligation_end_date_yyyymmdd VARCHAR(8), -- YYYYMMDD format
    report_month DATE, -- Derived/converted from obligation_end_date_yyyymmdd
    
    -- Location information
    location_name TEXT,
    location_address TEXT,
    location_city VARCHAR(100),
    location_zip VARCHAR(10),
    location_county VARCHAR(3),
    location_state VARCHAR(2),
    
    -- Receipt amounts
    total_receipts DECIMAL(12,2),
    liquor_receipts DECIMAL(12,2),
    wine_receipts DECIMAL(12,2),
    beer_receipts DECIMAL(12,2),
    
    -- Permit information
    tabc_permit_number VARCHAR(20),
    
    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,
    
    -- Unique key
    CONSTRAINT raw_beverage_receipts_unique UNIQUE (taxpayer_number, report_month)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_raw_beverage_taxpayer ON raw.beverage_receipts(taxpayer_number);
CREATE INDEX IF NOT EXISTS idx_raw_beverage_report_month ON raw.beverage_receipts(report_month);
CREATE INDEX IF NOT EXISTS idx_raw_beverage_yyyymmdd ON raw.beverage_receipts(obligation_end_date_yyyymmdd);

COMMENT ON TABLE raw.beverage_receipts IS 'Raw beverage receipts from Texas ODP. Immutable source data (append-only).';
COMMENT ON COLUMN raw.beverage_receipts.obligation_end_date_yyyymmdd IS 'Original YYYYMMDD format from API';
COMMENT ON COLUMN raw.beverage_receipts.report_month IS 'Converted DATE format for easier querying';
COMMENT ON COLUMN raw.beverage_receipts.loaded_at IS 'Timestamp when record was loaded by ETL';
COMMENT ON COLUMN raw.beverage_receipts.source_file IS 'Optional source file identifier for tracking';

-- ============================================================================
-- RAW FRANCHISE TAX STATUS
-- ============================================================================
-- Franchise tax snapshots from Texas ODP

CREATE TABLE IF NOT EXISTS raw.franchise_tax_status (
    -- Primary identifiers
    taxpayer_number VARCHAR(11) NOT NULL,
    snapshot_date DATE, -- Date of the snapshot/status check
    responsibility_beginning_date DATE,
    
    -- Business information
    taxpayer_name TEXT,
    taxpayer_address TEXT,
    taxpayer_city VARCHAR(100),
    taxpayer_state VARCHAR(2),
    taxpayer_zip VARCHAR(10),
    taxpayer_zip_code VARCHAR(10), -- Alternative field name
    taxpayer_county_code VARCHAR(3),
    taxpayer_organizational_type VARCHAR(50), -- LLC, Corporation, etc.
    
    -- Status information
    right_to_transact_business_code VARCHAR(10), -- 'A' = Active
    right_to_transact_status VARCHAR(50), -- Normalized status
    
    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT,
    
    -- Unique key
    CONSTRAINT raw_franchise_tax_status_unique UNIQUE (taxpayer_number, snapshot_date)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_raw_franchise_taxpayer ON raw.franchise_tax_status(taxpayer_number);
CREATE INDEX IF NOT EXISTS idx_raw_franchise_snapshot_date ON raw.franchise_tax_status(snapshot_date);
CREATE INDEX IF NOT EXISTS idx_raw_franchise_begin_date ON raw.franchise_tax_status(responsibility_beginning_date);
CREATE INDEX IF NOT EXISTS idx_raw_franchise_status ON raw.franchise_tax_status(right_to_transact_business_code);

COMMENT ON TABLE raw.franchise_tax_status IS 'Raw franchise tax status snapshots from Texas ODP. Immutable source data (append-only).';
COMMENT ON COLUMN raw.franchise_tax_status.snapshot_date IS 'Date when status was recorded';
COMMENT ON COLUMN raw.franchise_tax_status.loaded_at IS 'Timestamp when record was loaded by ETL';
COMMENT ON COLUMN raw.franchise_tax_status.source_file IS 'Optional source file identifier for tracking';

-- ============================================================================
-- RAW VETERAN BUSINESS RECORDS
-- ============================================================================
-- All veteran-owned businesses from TX Secretary of State
-- No filtering in raw layer - store complete dataset

CREATE TABLE IF NOT EXISTS raw.veteran_businesses (
    -- Primary identifier from Socrata
    socrata_id TEXT,

    -- Business identifiers (filing_number is unique from TX SOS)
    filing_number TEXT PRIMARY KEY,
    taxid TEXT,
    name TEXT NOT NULL,

    -- Status information
    status_description TEXT,
    corp_type TEXT,
    creation_date DATE,
    inactive_date DATE,

    -- Entity location
    entity_address1 TEXT,
    entity_address2 TEXT,
    entity_city VARCHAR(100),
    entity_state VARCHAR(2),
    entity_zip_code VARCHAR(10),
    entity_zip_extension VARCHAR(10),  -- Increased from 4 to 10 to handle longer extensions
    entity_country VARCHAR(50),

    -- Registered agent
    agent_business_name TEXT,
    agent_first_name VARCHAR(100),
    agent_middle_name VARCHAR(100),
    agent_last_name VARCHAR(100),
    agent_suffix VARCHAR(10),
    agent_address1 TEXT,
    agent_address2 TEXT,
    agent_city VARCHAR(100),
    agent_state VARCHAR(2),
    agent_zip_code VARCHAR(10),
    agent_zip_extension VARCHAR(10),  -- Increased from 4 to 10 to handle longer extensions
    agent_country VARCHAR(50),

    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    source_file TEXT
);

-- Indexes for common queries
CREATE INDEX IF NOT EXISTS idx_raw_veteran_taxid ON raw.veteran_businesses(taxid);
CREATE INDEX IF NOT EXISTS idx_raw_veteran_filing ON raw.veteran_businesses(filing_number);
CREATE INDEX IF NOT EXISTS idx_raw_veteran_name ON raw.veteran_businesses(name);
CREATE INDEX IF NOT EXISTS idx_raw_veteran_city ON raw.veteran_businesses(entity_city);
CREATE INDEX IF NOT EXISTS idx_raw_veteran_status ON raw.veteran_businesses(status_description);
CREATE INDEX IF NOT EXISTS idx_raw_veteran_creation ON raw.veteran_businesses(creation_date);

COMMENT ON TABLE raw.veteran_businesses IS 'Raw veteran-owned business records from TX Secretary of State. Immutable source data (append-only).';
COMMENT ON COLUMN raw.veteran_businesses.inactive_date IS 'NULL indicates active business';
COMMENT ON COLUMN raw.veteran_businesses.taxid IS 'Texas taxpayer ID (11 digits) - may match taxpayer_number in sales_tax_permits';
