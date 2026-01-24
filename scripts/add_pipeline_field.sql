-- Add hubspot_pipeline field to sales_tax_permits table
-- Run this migration to enable pipeline routing

ALTER TABLE sales_tax_permits 
ADD COLUMN IF NOT EXISTS hubspot_pipeline VARCHAR(50);

CREATE INDEX IF NOT EXISTS idx_sales_tax_pipeline 
ON sales_tax_permits(hubspot_pipeline) 
WHERE hubspot_pipeline IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_sales_tax_review_queue 
ON sales_tax_permits(lead_score DESC, extracted_at DESC) 
WHERE hubspot_pipeline = 'Needs Review';

COMMENT ON COLUMN sales_tax_permits.hubspot_pipeline IS 
'HubSpot pipeline assignment: Leases, Sales & Acquisitions, Needs Review, or Skip';
