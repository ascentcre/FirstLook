-- Add hubspot_synced_at field to track when leads were synced to HubSpot
-- Run this migration to enable HubSpot sync tracking

ALTER TABLE sales_tax_permits 
ADD COLUMN IF NOT EXISTS hubspot_synced_at TIMESTAMP;

CREATE INDEX IF NOT EXISTS idx_sales_tax_hubspot_sync 
ON sales_tax_permits(hubspot_synced_at) 
WHERE hubspot_synced_at IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_sales_tax_unsynced 
ON sales_tax_permits(lead_score DESC, extracted_at DESC) 
WHERE hubspot_synced_at IS NULL 
AND hubspot_pipeline IS NOT NULL 
AND hubspot_pipeline != 'Skip' 
AND hubspot_pipeline != 'Needs Review';

COMMENT ON COLUMN sales_tax_permits.hubspot_synced_at IS 
'Timestamp when lead was last synced to HubSpot CRM';
