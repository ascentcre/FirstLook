"""
Simplified TABC Enricher Service (Working Version)

This version skips the complex LEFT JOIN to market_indicators
and uses a simpler scoring approach that works reliably.
"""

from datetime import datetime
from typing import List, Optional
import logging

from config.database import db
from config.settings import settings

logger = logging.getLogger(__name__)


class TABCEnricherSimple:
    """Simplified TABC enricher without complex economic joins"""

    def __init__(self):
        """Initialize TABCEnricherSimple"""
        self.db = db

    def enrich_tabc_applications(
        self,
        days_back: int = 180,
        target_counties: Optional[List[str]] = None
    ) -> int:
        """
        Enrich TABC applications from raw to core layer (simplified version)

        This version uses basic scoring without complex economic indicators.
        Market heat score defaults to 0 for now.

        Args:
            days_back: Days to look back for applications (default: 180)
            target_counties: Counties to process (default: from settings)

        Returns:
            Number of records enriched
        """
        if target_counties is None:
            target_counties = settings.TARGET_COUNTIES

        logger.info(f"Enriching TABC applications (simplified, days_back={days_back})")

        enriched_count = 0

        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()

                # Format county list for SQL IN clause (Title Case)
                county_placeholders = ', '.join([f"'{county.title()}'" for county in target_counties])

                # Simplified INSERT without complex LEFT JOIN
                query = f"""
                    INSERT INTO core.tabc_prospects (
                        application_id, socrata_id,
                        trade_name, owner,
                        address, city, county, zip,
                        license_type, license_category, application_status,
                        submission_date, days_since_submission,
                        license_type_score, recency_score, market_heat_score,
                        total_prospect_score, prospect_tier,
                        county_fips, commercial_lag_index,
                        employment_growth_yoy,
                        calculated_at, loaded_at
                    )
                    SELECT
                        raw.application_id,
                        raw.socrata_id,
                        raw.trade_name,
                        raw.owner,
                        raw.address,
                        raw.city,
                        raw.county,
                        raw.zip,
                        raw.license_type,
                        -- License category
                        CASE raw.license_type
                            WHEN 'MB' THEN 'restaurant_full'
                            WHEN 'RM' THEN 'restaurant_full'
                            WHEN 'BG' THEN 'restaurant_beer_wine'
                            WHEN 'FB' THEN 'restaurant_beer_wine'
                            WHEN 'P' THEN 'package_store'
                            WHEN 'PE' THEN 'package_store'
                            WHEN 'BP' THEN 'package_store'
                            WHEN 'WO' THEN 'package_store'
                            ELSE 'other'
                        END AS license_category,
                        raw.application_status,
                        raw.submission_date,
                        CURRENT_DATE - raw.submission_date AS days_since_submission,
                        -- License type score (0-10 points)
                        CASE raw.license_type
                            WHEN 'MB' THEN 10 WHEN 'RM' THEN 10
                            WHEN 'BG' THEN 7 WHEN 'FB' THEN 7
                            WHEN 'P' THEN 5 WHEN 'PE' THEN 5
                            WHEN 'BP' THEN 5 WHEN 'WO' THEN 5
                            ELSE 3
                        END AS license_type_score,
                        -- Recency score (0-20 points)
                        CASE
                            WHEN CURRENT_DATE - raw.submission_date <= 7 THEN 20
                            WHEN CURRENT_DATE - raw.submission_date <= 30 THEN 15
                            WHEN CURRENT_DATE - raw.submission_date <= 60 THEN 10
                            WHEN CURRENT_DATE - raw.submission_date <= 90 THEN 5
                            ELSE 0
                        END AS recency_score,
                        -- Market heat score (simplified - default 0 for now)
                        0 AS market_heat_score,
                        -- Total prospect score (license + recency, max 30)
                        (
                            CASE raw.license_type
                                WHEN 'MB' THEN 10 WHEN 'RM' THEN 10
                                WHEN 'BG' THEN 7 WHEN 'FB' THEN 7
                                WHEN 'P' THEN 5 WHEN 'PE' THEN 5
                                WHEN 'BP' THEN 5 WHEN 'WO' THEN 5
                                ELSE 3
                            END +
                            CASE
                                WHEN CURRENT_DATE - raw.submission_date <= 7 THEN 20
                                WHEN CURRENT_DATE - raw.submission_date <= 30 THEN 15
                                WHEN CURRENT_DATE - raw.submission_date <= 60 THEN 10
                                WHEN CURRENT_DATE - raw.submission_date <= 90 THEN 5
                                ELSE 0
                            END
                        ) AS total_prospect_score,
                        -- Tier assignment (adjusted thresholds without market heat)
                        CASE
                            WHEN (
                                CASE raw.license_type
                                    WHEN 'MB' THEN 10 WHEN 'RM' THEN 10
                                    WHEN 'BG' THEN 7 WHEN 'FB' THEN 7
                                    WHEN 'P' THEN 5 WHEN 'PE' THEN 5
                                    WHEN 'BP' THEN 5 WHEN 'WO' THEN 5
                                    ELSE 3
                                END +
                                CASE
                                    WHEN CURRENT_DATE - raw.submission_date <= 7 THEN 20
                                    WHEN CURRENT_DATE - raw.submission_date <= 30 THEN 15
                                    WHEN CURRENT_DATE - raw.submission_date <= 60 THEN 10
                                    WHEN CURRENT_DATE - raw.submission_date <= 90 THEN 5
                                    ELSE 0
                                END
                            ) >= 25 THEN 'A'  -- 25+ (MB/RM + very fresh)
                            WHEN (
                                CASE raw.license_type
                                    WHEN 'MB' THEN 10 WHEN 'RM' THEN 10
                                    WHEN 'BG' THEN 7 WHEN 'FB' THEN 7
                                    WHEN 'P' THEN 5 WHEN 'PE' THEN 5
                                    WHEN 'BP' THEN 5 WHEN 'WO' THEN 5
                                    ELSE 3
                                END +
                                CASE
                                    WHEN CURRENT_DATE - raw.submission_date <= 7 THEN 20
                                    WHEN CURRENT_DATE - raw.submission_date <= 30 THEN 15
                                    WHEN CURRENT_DATE - raw.submission_date <= 60 THEN 10
                                    WHEN CURRENT_DATE - raw.submission_date <= 90 THEN 5
                                    ELSE 0
                                END
                            ) >= 15 THEN 'B'  -- 15-24 (BG recent or MB/RM older)
                            ELSE 'C'          -- <15 (low value or stale)
                        END AS prospect_tier,
                        -- Economic context (NULL for now - can be backfilled later)
                        NULL AS county_fips,
                        NULL AS commercial_lag_index,
                        NULL AS employment_growth_yoy,
                        CURRENT_TIMESTAMP AS calculated_at,
                        raw.loaded_at
                    FROM raw.tabc_pending_applications raw
                    WHERE raw.submission_date >= CURRENT_DATE - INTERVAL '{days_back} days'
                      AND (raw.application_status = 'Received' OR raw.application_status LIKE 'Pending%')
                      AND raw.county IN ({county_placeholders})
                    ON CONFLICT (application_id)
                    DO UPDATE SET
                        trade_name = EXCLUDED.trade_name,
                        owner = EXCLUDED.owner,
                        address = EXCLUDED.address,
                        city = EXCLUDED.city,
                        county = EXCLUDED.county,
                        zip = EXCLUDED.zip,
                        license_type = EXCLUDED.license_type,
                        license_category = EXCLUDED.license_category,
                        application_status = EXCLUDED.application_status,
                        submission_date = EXCLUDED.submission_date,
                        days_since_submission = EXCLUDED.days_since_submission,
                        license_type_score = EXCLUDED.license_type_score,
                        recency_score = EXCLUDED.recency_score,
                        market_heat_score = EXCLUDED.market_heat_score,
                        total_prospect_score = EXCLUDED.total_prospect_score,
                        prospect_tier = EXCLUDED.prospect_tier,
                        calculated_at = EXCLUDED.calculated_at;
                """

                cursor.execute(query, prepare=False)
                enriched_count = cursor.rowcount

                logger.info(f"Enriched {enriched_count} TABC applications")

                cursor.close()

            return enriched_count

        except Exception as e:
            logger.error(f"Error enriching TABC applications: {e}")
            raise
