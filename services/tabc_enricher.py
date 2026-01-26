"""
TABC Enricher Service

Transforms raw.tabc_pending_applications into core.tabc_prospects
with component-based scoring and economic context.

Scoring Components (max 45 points):
    1. License Type Score (0-10): MB/RM=10, BG/FB=7, P/PE/BP/WO=5
    2. Recency Score (0-20): Based on days since submission
    3. Market Heat Score (0-15): From CLI economic signals

Tier Assignment:
    A-tier: ≥35 points (high priority)
    B-tier: ≥25 points (medium priority)
    C-tier: <25 points (low priority)
"""

from datetime import datetime, date
from typing import Dict, List, Optional
import logging

from config.database import db
from config.settings import settings

logger = logging.getLogger(__name__)


# ============================================================================
# LICENSE TYPE SCORING (0-10 points)
# ============================================================================

LICENSE_TYPE_SCORES = {
    # Full restaurant/bar licenses (highest CRE value)
    'MB': 10,   # Mixed Beverage (full bar + food)
    'RM': 10,   # Restaurant Mixed (full bar in restaurant)

    # Beer/wine restaurant licenses (mid-tier)
    'BG': 7,    # Beer/Wine - Restaurant
    'FB': 7,    # Food & Beverage Certificate

    # Package store licenses (retail, lower tier)
    'P': 5,     # Package Store (liquor retail)
    'PE': 5,    # Package Store Employee
    'BP': 5,    # Retail Dealer Beer
    'WO': 5,    # Wine Only Package Store
}

LICENSE_CATEGORIES = {
    'MB': 'restaurant_full',
    'RM': 'restaurant_full',
    'BG': 'restaurant_beer_wine',
    'FB': 'restaurant_beer_wine',
    'P': 'package_store',
    'PE': 'package_store',
    'BP': 'package_store',
    'WO': 'package_store',
}

# County name to FIPS code mapping
COUNTY_NAME_TO_FIPS = {
    'TRAVIS': '48453',
    'WILLIAMSON': '48491',
    'HAYS': '48209',
    'BELL': '48027',
    'BURNET': '48053',
}


# ============================================================================
# TABC ENRICHER SERVICE
# ============================================================================

class TABCEnricher:
    """Service for enriching TABC pending applications with scoring"""

    def __init__(self):
        """Initialize TABCEnricher"""
        self.db = db

    def calculate_license_type_score(self, license_type: str) -> int:
        """
        Calculate license type score (0-10 points)

        Args:
            license_type: TABC license type code (MB, RM, BG, P, etc.)

        Returns:
            Score from 0-10 points
        """
        return LICENSE_TYPE_SCORES.get(license_type, 3)  # Default 3 for unknown types

    def get_license_category(self, license_type: str) -> str:
        """
        Get license category classification

        Args:
            license_type: TABC license type code

        Returns:
            Category: 'restaurant_full', 'restaurant_beer_wine', 'package_store', or 'other'
        """
        return LICENSE_CATEGORIES.get(license_type, 'other')

    def calculate_recency_score(self, days_since_submission: int) -> int:
        """
        Calculate recency score (0-20 points)

        Fresher applications score higher (business actively planning)

        Args:
            days_since_submission: Days between submission_date and today

        Returns:
            Score from 0-20 points
        """
        if days_since_submission <= 7:
            return 20  # Very fresh (submitted this week)
        elif days_since_submission <= 30:
            return 15  # Recent (submitted this month)
        elif days_since_submission <= 60:
            return 10  # Moderate (submitted in last 2 months)
        elif days_since_submission <= 90:
            return 5   # Older (submitted in last quarter)
        else:
            return 0   # Stale (older than 90 days)

    def calculate_market_heat_score(
        self,
        cli_current: Optional[float],
        cli_percentile: Optional[int],
        employment_growth_yoy: Optional[float]
    ) -> int:
        """
        Calculate market heat score from economic indicators (0-15 points)

        Composite score from three components:
        - CLI Percentile (40%): Historical ranking of current CLI
        - CLI Absolute Value (30%): Normalized CLI value
        - Employment Growth (30%): YoY job growth

        Args:
            cli_current: Current Commercial Lag Index
            cli_percentile: Percentile ranking (0-100)
            employment_growth_yoy: Year-over-year employment growth %

        Returns:
            Score from 0-15 points
        """
        score = 0

        # CLI Percentile component (0-6 points = 40% of 15)
        if cli_percentile is not None:
            score += int((cli_percentile / 100.0) * 6)

        # CLI Absolute Value component (0-4.5 points = 30% of 15)
        if cli_current is not None:
            # Normalize: CLI of 10+ gets full points
            normalized_cli = min(cli_current / 10.0, 1.0)
            score += int(normalized_cli * 4.5)

        # Employment Growth component (0-4.5 points = 30% of 15)
        if employment_growth_yoy is not None:
            # Normalize: 5%+ growth gets full points
            # Cap at 0 for negative growth
            normalized_growth = min(max(employment_growth_yoy / 5.0, 0), 1.0)
            score += int(normalized_growth * 4.5)

        return min(score, 15)  # Cap at 15 points

    def enrich_tabc_applications(
        self,
        days_back: int = 180,
        target_counties: Optional[List[str]] = None
    ) -> int:
        """
        Enrich TABC applications from raw to core layer

        This is the main ETL method that:
        1. Joins raw.tabc_pending_applications with core.market_indicators
        2. Calculates all scoring components in SQL
        3. Inserts into core.tabc_prospects with ON CONFLICT DO UPDATE

        Args:
            days_back: Days to look back for applications (default: 180)
            target_counties: Counties to process (default: from settings)

        Returns:
            Number of records enriched
        """
        if target_counties is None:
            target_counties = settings.TARGET_COUNTIES

        logger.info(f"Enriching TABC applications (days_back={days_back}, counties={target_counties})")

        enriched_count = 0

        try:
            with self.db.get_connection() as conn:
                cursor = conn.cursor()

                # Build county FIPS case statement
                county_case = " ".join([
                    f"WHEN '{county}' THEN '{COUNTY_NAME_TO_FIPS.get(county, '')}'"
                    for county in target_counties
                ])

                # Format county list for SQL IN clause
                county_placeholders = ', '.join([f"'{county}'" for county in target_counties])

                # Main enrichment query
                # This calculates all scoring components in SQL for performance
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
                        -- License category derivation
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
                        -- Market heat score (0-15 points)
                        -- Simplified: CLI absolute + employment growth (cli_percentile not available)
                        LEAST(
                            COALESCE(
                                CAST(LEAST(mi.commercial_lag_index / 10.0, 1.0) * 7.5 AS INTEGER), 0) +
                            COALESCE(
                                CAST(LEAST(GREATEST(mi.employment_growth_yoy / 5.0, 0), 1.0) * 7.5 AS INTEGER), 0),
                            15
                        ) AS market_heat_score,
                        -- Total prospect score (sum of components)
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
                            END +
                            LEAST(
                                COALESCE(
                                    CAST(LEAST(mi.commercial_lag_index / 10.0, 1.0) * 7.5 AS INTEGER), 0) +
                                COALESCE(
                                    CAST(LEAST(GREATEST(mi.employment_growth_yoy / 5.0, 0), 1.0) * 7.5 AS INTEGER), 0),
                                15
                            )
                        ) AS total_prospect_score,
                        -- Tier assignment (A/B/C)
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
                                END +
                                LEAST(
                                    COALESCE(
                                        CAST(LEAST(mi.commercial_lag_index / 10.0, 1.0) * 7.5 AS INTEGER), 0) +
                                    COALESCE(
                                        CAST(LEAST(GREATEST(mi.employment_growth_yoy / 5.0, 0), 1.0) * 7.5 AS INTEGER), 0),
                                    15
                                )
                            ) >= 35 THEN 'A'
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
                                END +
                                LEAST(
                                    COALESCE(
                                        CAST(LEAST(mi.commercial_lag_index / 10.0, 1.0) * 7.5 AS INTEGER), 0) +
                                    COALESCE(
                                        CAST(LEAST(GREATEST(mi.employment_growth_yoy / 5.0, 0), 1.0) * 7.5 AS INTEGER), 0),
                                    15
                                )
                            ) >= 25 THEN 'B'
                            ELSE 'C'
                        END AS prospect_tier,
                        -- Economic context
                        CASE raw.county
                            {county_case}
                        END AS county_fips,
                        mi.commercial_lag_index,
                        mi.employment_growth_yoy,
                        CURRENT_TIMESTAMP AS calculated_at,
                        raw.loaded_at
                    FROM raw.tabc_pending_applications raw
                    LEFT JOIN core.market_indicators mi
                        ON (
                            CASE raw.county
                                {county_case}
                            END
                        ) = mi.county_fips
                        AND mi.report_month = (
                            SELECT MAX(mi2.report_month)
                            FROM core.market_indicators mi2
                            WHERE mi2.county_fips = mi.county_fips
                        )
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
                        county_fips = EXCLUDED.county_fips,
                        commercial_lag_index = EXCLUDED.commercial_lag_index,
                        employment_growth_yoy = EXCLUDED.employment_growth_yoy,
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
