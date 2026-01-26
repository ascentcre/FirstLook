-- ============================================================================
-- ANALYTICS RAW DATA LAYER EXTENSIONS
-- ============================================================================
-- Additional raw tables for CRE prospect identification
-- TABC Pending Applications and WARN Notices
-- ============================================================================

-- ============================================================================
-- RAW TABC PENDING APPLICATIONS
-- ============================================================================
-- Pending license applications from Texas Alcoholic Beverage Commission
-- Represents businesses actively planning to open (60-180 day lead time)

CREATE TABLE IF NOT EXISTS raw.tabc_pending_applications (
    -- Primary identifier from Socrata
    socrata_id TEXT PRIMARY KEY,

    -- Application identifiers
    application_id TEXT,
    master_file_id TEXT,

    -- License details
    license_type TEXT,
    application_status TEXT,

    -- Business information
    trade_name TEXT,
    owner TEXT,

    -- Location
    address TEXT,
    city TEXT,
    county TEXT,
    zip TEXT,

    -- Dates
    submission_date DATE,

    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Alternative unique constraint on application_id
    UNIQUE(application_id)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_raw_tabc_county ON raw.tabc_pending_applications(county);
CREATE INDEX IF NOT EXISTS idx_raw_tabc_submission_date ON raw.tabc_pending_applications(submission_date);
CREATE INDEX IF NOT EXISTS idx_raw_tabc_status ON raw.tabc_pending_applications(application_status);
CREATE INDEX IF NOT EXISTS idx_raw_tabc_license_type ON raw.tabc_pending_applications(license_type);

COMMENT ON TABLE raw.tabc_pending_applications IS 'Raw TABC pending license applications from Texas ODP. Pre-opening signal for restaurants/bars.';
COMMENT ON COLUMN raw.tabc_pending_applications.submission_date IS 'Date application was submitted to TABC';
COMMENT ON COLUMN raw.tabc_pending_applications.application_status IS 'Current status (Received, Pending – In Review, etc.)';

-- ============================================================================
-- RAW WARN NOTICES
-- ============================================================================
-- Worker Adjustment and Retraining Notification (WARN) Act layoff notices
-- Represents distress signals and potential sublease opportunities

CREATE TABLE IF NOT EXISTS raw.warn_notices (
    -- Composite primary key (no socrata_id available for all records)
    notice_date DATE NOT NULL,
    job_site_name TEXT NOT NULL,
    county_name TEXT NOT NULL,

    -- Location details
    city_name TEXT,
    wda_name TEXT, -- Workforce Development Area

    -- Layoff details
    total_layoff_number INTEGER,
    layoff_date DATE,

    -- ETL metadata
    loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    -- Primary key
    PRIMARY KEY (notice_date, job_site_name, county_name)
);

-- Indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_raw_warn_county ON raw.warn_notices(county_name);
CREATE INDEX IF NOT EXISTS idx_raw_warn_notice_date ON raw.warn_notices(notice_date);
CREATE INDEX IF NOT EXISTS idx_raw_warn_layoff_size ON raw.warn_notices(total_layoff_number);
CREATE INDEX IF NOT EXISTS idx_raw_warn_layoff_date ON raw.warn_notices(layoff_date);

COMMENT ON TABLE raw.warn_notices IS 'Raw WARN Act layoff notices from Texas ODP. Distress signals for CRE opportunities.';
COMMENT ON COLUMN raw.warn_notices.notice_date IS 'Date employer filed WARN notice (60 days before layoff)';
COMMENT ON COLUMN raw.warn_notices.layoff_date IS 'Scheduled date of mass layoff';
COMMENT ON COLUMN raw.warn_notices.total_layoff_number IS 'Number of workers affected';
