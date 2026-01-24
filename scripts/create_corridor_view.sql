-- ============================================================================
-- San Marcos to Waco Corridor Lead View
-- ============================================================================
-- Creates a materialized view for HubSpot export of leads in the corridor
-- Includes: New openings, revenue spikes (>20%), veteran-owned flag

DROP MATERIALIZED VIEW IF EXISTS app.corridor_hubspot_leads CASCADE;

CREATE MATERIALIZED VIEW app.corridor_hubspot_leads AS
WITH target_counties AS (
    -- Counties in the San Marcos to Waco corridor with their 3-digit codes
    SELECT unnest(ARRAY['105', '046', '094', '028',
                        '227', '246', '014', '161']) AS county_code,
           unnest(ARRAY['HAYS', 'COMAL', 'GUADALUPE', 'CALDWELL',
                        'TRAVIS', 'WILLIAMSON', 'BELL', 'MCLENNAN']) AS county_name
),

veteran_match AS (
    -- Match sales tax permits to veteran-owned businesses
    SELECT DISTINCT
        vb.taxid AS taxpayer_number,
        TRUE AS is_veteran
    FROM raw.veteran_businesses vb
    WHERE vb.status_description = 'In existence'
        AND vb.inactive_date IS NULL
),

revenue_analytics AS (
    -- Calculate revenue trends for expansion signal
    SELECT
        taxpayer_number,
        total_receipts,
        report_month,
        LAG(total_receipts, 1) OVER (
            PARTITION BY taxpayer_number
            ORDER BY report_month
        ) AS prev_month_receipts,
        -- Calculate month-over-month growth percentage
        CASE
            WHEN LAG(total_receipts, 1) OVER (
                PARTITION BY taxpayer_number
                ORDER BY report_month
            ) > 0
            THEN (
                (total_receipts - LAG(total_receipts, 1) OVER (
                    PARTITION BY taxpayer_number
                    ORDER BY report_month
                )) / LAG(total_receipts, 1) OVER (
                    PARTITION BY taxpayer_number
                    ORDER BY report_month
                )
            ) * 100
            ELSE NULL
        END AS mom_growth_pct,
        -- Flag revenue spike (>20% growth)
        CASE
            WHEN LAG(total_receipts, 1) OVER (
                PARTITION BY taxpayer_number
                ORDER BY report_month
            ) > 0
            AND (
                (total_receipts - LAG(total_receipts, 1) OVER (
                    PARTITION BY taxpayer_number
                    ORDER BY report_month
                )) / LAG(total_receipts, 1) OVER (
                    PARTITION BY taxpayer_number
                    ORDER BY report_month
                )
            ) * 100 > 20
            THEN TRUE
            ELSE FALSE
        END AS has_revenue_spike
    FROM raw.beverage_receipts
    WHERE report_month >= CURRENT_DATE - INTERVAL '6 months'
),

latest_revenue_spike AS (
    -- Get most recent revenue spike status per business
    SELECT DISTINCT ON (taxpayer_number)
        taxpayer_number,
        has_revenue_spike,
        mom_growth_pct,
        total_receipts AS latest_receipts,
        report_month AS latest_report_month
    FROM revenue_analytics
    WHERE has_revenue_spike = TRUE
    ORDER BY taxpayer_number, report_month DESC
)

-- Main query: Leads ready for HubSpot (DISTINCT ON to avoid duplicates)
SELECT DISTINCT ON (stp.taxpayer_number, stp.outlet_number)
    -- Business Identifiers
    stp.socrata_id,
    stp.taxpayer_number,
    stp.outlet_number,
    stp.taxpayer_name AS business_name,
    stp.outlet_naics_code AS naics_code,

    -- Location
    stp.outlet_address AS address,
    stp.outlet_city AS city,
    tc.county_name AS county,
    stp.outlet_state AS state,
    stp.outlet_zip_code AS zip_code,
    stp.outlet_inside_outside_city_limits_indicator AS inside_city_limits,

    -- Timing & Status
    stp.outlet_permit_issue_date AS permit_issued_date,
    stp.outlet_first_sales_date AS planned_opening_date,
    CASE
        WHEN stp.outlet_first_sales_date IS NOT NULL
        THEN (stp.outlet_first_sales_date - CURRENT_DATE)
        ELSE NULL
    END AS days_until_opening,
    stp.responsibility_end_date AS permit_end_date,

    -- Lead Signals
    CASE
        WHEN stp.outlet_first_sales_date IS NOT NULL
             AND stp.outlet_first_sales_date BETWEEN
                 CURRENT_DATE AND CURRENT_DATE + INTERVAL '90 days'
        THEN 'New Opening'
        WHEN lrs.has_revenue_spike = TRUE
        THEN 'Expansion (Revenue Spike)'
        ELSE 'Active Business'
    END AS lead_signal,

    -- Revenue Data (if available)
    lrs.latest_receipts AS monthly_revenue,
    ROUND(lrs.mom_growth_pct::numeric, 1) AS revenue_growth_pct,
    lrs.latest_report_month AS revenue_as_of_date,

    -- Veteran Status (YES/NO for all leads)
    CASE
        WHEN vm.is_veteran = TRUE THEN 'YES'
        ELSE 'NO'
    END AS is_veteran,

    -- Lead Scoring & Routing
    CASE
        -- Score boost for new openings in golden window
        WHEN stp.outlet_first_sales_date BETWEEN
             CURRENT_DATE + INTERVAL '30 days' AND CURRENT_DATE + INTERVAL '90 days'
        THEN 85
        -- Score for near-term openings
        WHEN stp.outlet_first_sales_date BETWEEN
             CURRENT_DATE AND CURRENT_DATE + INTERVAL '30 days'
        THEN 90
        -- Score for revenue spike expansions
        WHEN lrs.has_revenue_spike = TRUE AND lrs.mom_growth_pct >= 50
        THEN 80
        WHEN lrs.has_revenue_spike = TRUE AND lrs.mom_growth_pct >= 20
        THEN 70
        -- Veteran boost
        WHEN vm.is_veteran = TRUE
        THEN 65
        -- Default score
        ELSE 60
    END AS lead_score,

    -- HubSpot Pipeline Routing
    CASE
        WHEN stp.outlet_first_sales_date IS NOT NULL
             AND stp.outlet_first_sales_date BETWEEN
                 CURRENT_DATE AND CURRENT_DATE + INTERVAL '90 days'
        THEN 'Leases'
        WHEN lrs.has_revenue_spike = TRUE
        THEN 'Leases'
        ELSE 'Leases'
    END AS hubspot_pipeline,

    -- Deal Stage
    CASE
        WHEN stp.outlet_first_sales_date BETWEEN
             CURRENT_DATE + INTERVAL '30 days' AND CURRENT_DATE + INTERVAL '90 days'
        THEN 'Golden Window - Reach Out'
        WHEN stp.outlet_first_sales_date BETWEEN
             CURRENT_DATE AND CURRENT_DATE + INTERVAL '30 days'
        THEN 'Urgent - Opening Soon'
        WHEN lrs.has_revenue_spike = TRUE
        THEN 'Expansion Opportunity'
        WHEN vm.is_veteran = TRUE
        THEN 'Veteran-Owned Business'
        ELSE 'Qualified Lead'
    END AS deal_stage,

    -- Additional Intelligence
    stp.outlet_number = '00001' AS is_first_location,
    CASE
        WHEN vm.is_veteran = TRUE THEN 'Veteran-Owned'
        ELSE NULL
    END AS special_designation,

    -- Metadata
    stp.loaded_at AS record_created_date,
    CURRENT_TIMESTAMP AS view_refreshed_at

FROM raw.sales_tax_permits stp

-- Filter to target counties (San Marcos to Waco corridor)
INNER JOIN target_counties tc
    ON stp.outlet_county_code = tc.county_code

-- Left join veteran status
LEFT JOIN veteran_match vm
    ON stp.taxpayer_number = vm.taxpayer_number

-- Left join revenue spike data
LEFT JOIN latest_revenue_spike lrs
    ON stp.taxpayer_number = lrs.taxpayer_number

WHERE
    -- Active permits only
    stp.responsibility_end_date IS NULL

    -- Must have at least one qualifying signal:
    AND (
        -- Signal 1: New opening within next 90 days
        (stp.outlet_first_sales_date IS NOT NULL
         AND stp.outlet_first_sales_date BETWEEN
             CURRENT_DATE AND CURRENT_DATE + INTERVAL '90 days')

        -- Signal 2: Revenue spike >20% in last 6 months
        OR lrs.has_revenue_spike = TRUE

        -- Signal 3: Veteran-owned (included even without other signals)
        OR vm.is_veteran = TRUE
    )

    -- Filter out likely non-CRE businesses
    AND (stp.outlet_naics_code IS NULL
         OR (stp.outlet_naics_code NOT LIKE '81%'  -- Personal Services
             AND stp.outlet_naics_code NOT LIKE '92%'  -- Public Administration
             AND stp.outlet_naics_code NOT IN ('111', '112')))  -- Agriculture

    -- Only recent permits (last 2 years) or active with revenue data
    AND (
        stp.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '2 years'
        OR lrs.taxpayer_number IS NOT NULL
        OR vm.is_veteran = TRUE  -- Include all veteran-owned regardless of age
    )

-- Order by to ensure DISTINCT ON picks the best record per business
ORDER BY
    stp.taxpayer_number,
    stp.outlet_number,
    -- Prefer records with socrata_id (not NULL)
    stp.socrata_id NULLS LAST,
    -- Then by most recent
    stp.loaded_at DESC;

-- Create indexes for performance
CREATE INDEX idx_corridor_leads_score ON app.corridor_hubspot_leads(lead_score DESC);
CREATE INDEX idx_corridor_leads_veteran ON app.corridor_hubspot_leads(is_veteran);
CREATE INDEX idx_corridor_leads_county ON app.corridor_hubspot_leads(county);
CREATE INDEX idx_corridor_leads_signal ON app.corridor_hubspot_leads(lead_signal);

-- Add comment
COMMENT ON MATERIALIZED VIEW app.corridor_hubspot_leads IS
'San Marcos to Waco corridor leads for HubSpot export. Includes new openings, revenue spikes, and veteran-owned businesses. Refresh daily.';
