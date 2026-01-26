"""
Economic Calculator Service

Calculates Commercial Lag Index (CLI) and enriches core.market_indicators.
Links economic signals to sales tax permits in core.economic_signals.

Commercial Lag Index Formula:
    CLI = Residential Permits / Commercial Permits

    Interpretation:
    - CLI < 3.0: Balanced growth
    - CLI 3.0-5.0: Moderate lag (good opportunity)
    - CLI 5.0-10.0: High lag (strong opportunity)
    - CLI > 10.0: Extreme lag (exceptional opportunity)

Market Heat Score (0-100):
    - CLI Percentile (40%): Where current CLI ranks historically
    - CLI Absolute Value (30%): Normalized CLI value (CLI/10 * 30)
    - Employment Growth YoY (30%): Job growth indicates demand
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, List
import logging

from config.database import db
from config.settings import settings

logger = logging.getLogger(__name__)


class EconomicCalculator:
    """Service for calculating Commercial Lag Index and economic signals"""

    def calculate_market_indicators(
        self,
        county_fips: str,
        start_month: str,
        end_month: str
    ) -> int:
        """
        Calculate market indicators for a county and date range

        Combines data from:
        - raw.census_building_permits (residential vs commercial permits)
        - raw.fred_economic_indicators (GDP, housing prices)
        - raw.bls_employment_data (employment growth, unemployment rate)

        Calculates:
        - Commercial Lag Index (CLI) = residential_permits / commercial_permits
        - CLI 3-month moving average
        - CLI trend (Rising, Falling, Stable)
        - Employment growth rates (MoM, YoY)

        Args:
            county_fips: County FIPS code (e.g., "48453")
            start_month: Start month in YYYY-MM-DD format
            end_month: End month in YYYY-MM-DD format

        Returns:
            Number of months processed
        """
        months_processed = 0

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # Query to aggregate data by month
                    query = """
                        INSERT INTO core.market_indicators (
                            county_fips, county_name, report_month,
                            residential_permits, commercial_permits,
                            residential_units, commercial_sqft,
                            residential_valuation, commercial_valuation,
                            commercial_lag_index, calculated_at
                        )
                        SELECT
                            res.county_fips,
                            NULL as county_name,  -- Will update separately
                            res.report_month,
                            res.permits_issued as residential_permits,
                            COALESCE(comm.permits_issued, 0) as commercial_permits,
                            res.units_authorized as residential_units,
                            comm.units_authorized as commercial_sqft,
                            res.total_valuation as residential_valuation,
                            comm.total_valuation as commercial_valuation,
                            CASE
                                WHEN COALESCE(comm.permits_issued, 0) = 0 THEN NULL
                                ELSE res.permits_issued::DECIMAL / NULLIF(comm.permits_issued, 0)
                            END as commercial_lag_index,
                            CURRENT_TIMESTAMP as calculated_at
                        FROM
                            (SELECT * FROM raw.census_building_permits
                             WHERE county_fips = %s
                             AND permit_type = 'residential'
                             AND report_month >= %s
                             AND report_month <= %s) res
                        LEFT JOIN
                            (SELECT * FROM raw.census_building_permits
                             WHERE county_fips = %s
                             AND permit_type = 'commercial'
                             AND report_month >= %s
                             AND report_month <= %s) comm
                        ON res.county_fips = comm.county_fips
                        AND res.report_month = comm.report_month
                        ON CONFLICT (county_fips, report_month)
                        DO UPDATE SET
                            residential_permits = EXCLUDED.residential_permits,
                            commercial_permits = EXCLUDED.commercial_permits,
                            residential_units = EXCLUDED.residential_units,
                            commercial_sqft = EXCLUDED.commercial_sqft,
                            residential_valuation = EXCLUDED.residential_valuation,
                            commercial_valuation = EXCLUDED.commercial_valuation,
                            commercial_lag_index = EXCLUDED.commercial_lag_index,
                            calculated_at = CURRENT_TIMESTAMP
                    """

                    cursor.execute(
                        query,
                        (county_fips, start_month, end_month,
                         county_fips, start_month, end_month),
                        prepare=False
                    )
                    months_processed = cursor.rowcount

                    # Calculate CLI 3-month moving average
                    self._calculate_cli_moving_average(cursor, county_fips)

                    # Calculate CLI trend
                    self._calculate_cli_trend(cursor, county_fips)

                    # Add employment data if available
                    self._enrich_with_employment_data(cursor, county_fips, start_month, end_month)

                    conn.commit()

                    logger.info(
                        f"Calculated market indicators for {county_fips}: "
                        f"{months_processed} months"
                    )

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error calculating market indicators: {e}")
            raise

        return months_processed

    def _calculate_cli_moving_average(self, cursor, county_fips: str):
        """Calculate 3-month moving average for CLI"""
        query = """
            UPDATE core.market_indicators mi
            SET cli_3month_avg = subq.avg_cli
            FROM (
                SELECT
                    report_month,
                    AVG(commercial_lag_index) OVER (
                        ORDER BY report_month
                        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
                    ) as avg_cli
                FROM core.market_indicators
                WHERE county_fips = %s
                AND commercial_lag_index IS NOT NULL
            ) subq
            WHERE mi.county_fips = %s
            AND mi.report_month = subq.report_month
        """
        cursor.execute(query, (county_fips, county_fips), prepare=False)

    def _calculate_cli_trend(self, cursor, county_fips: str):
        """Determine CLI trend (Rising, Falling, Stable)"""
        query = """
            UPDATE core.market_indicators mi
            SET cli_trend = CASE
                WHEN commercial_lag_index > cli_3month_avg * 1.1 THEN 'Rising'
                WHEN commercial_lag_index < cli_3month_avg * 0.9 THEN 'Falling'
                ELSE 'Stable'
            END
            WHERE county_fips = %s
            AND commercial_lag_index IS NOT NULL
            AND cli_3month_avg IS NOT NULL
        """
        cursor.execute(query, (county_fips,), prepare=False)

    def _enrich_with_employment_data(
        self,
        cursor,
        county_fips: str,
        start_month: str,
        end_month: str
    ):
        """Add employment data from BLS to market indicators"""
        # This is a placeholder - would need BLS series ID mapping
        # In practice, you'd join with raw.bls_employment_data
        pass

    def link_economic_signals_to_leads(self, days_back: int = 90) -> int:
        """
        Link economic signals to recent sales tax permits

        For each permit:
        1. Identify county and permit month
        2. Look up market indicators for that county/month
        3. Calculate CLI percentile rank
        4. Calculate market heat score (0-100)
        5. Insert into core.economic_signals

        Args:
            days_back: Process permits from last N days

        Returns:
            Number of permits enriched with economic signals
        """
        enriched_count = 0

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # First, calculate CLI percentiles for all counties
                    self._calculate_cli_percentiles(cursor)

                    # Link permits to market indicators
                    query = """
                        INSERT INTO core.economic_signals (
                            taxpayer_number, outlet_number, county_fips,
                            permit_month, commercial_lag_index, cli_percentile,
                            employment_growth_yoy, market_heat_score, calculated_at
                        )
                        SELECT DISTINCT
                            stp.taxpayer_number,
                            stp.outlet_number,
                            stp.outlet_county_code as county_fips,
                            DATE_TRUNC('month', stp.outlet_permit_issue_date)::DATE as permit_month,
                            mi.commercial_lag_index,
                            mi.cli_percentile,
                            mi.employment_growth_yoy,
                            -- Calculate market heat score
                            LEAST(100, GREATEST(0,
                                (COALESCE(mi.cli_percentile, 0) * 0.4) +
                                (LEAST(COALESCE(mi.commercial_lag_index, 0) / 10, 1) * 30) +
                                (LEAST(COALESCE(mi.employment_growth_yoy, 0) / 5, 1) * 30)
                            ))::INTEGER as market_heat_score,
                            CURRENT_TIMESTAMP as calculated_at
                        FROM raw.sales_tax_permits stp
                        LEFT JOIN core.market_indicators_with_percentiles mi
                            ON stp.outlet_county_code = mi.county_fips
                            AND DATE_TRUNC('month', stp.outlet_permit_issue_date) = mi.report_month
                        WHERE stp.outlet_permit_issue_date >= CURRENT_DATE - INTERVAL '%s days'
                        AND stp.outlet_county_code IS NOT NULL
                        ON CONFLICT (taxpayer_number, outlet_number)
                        DO UPDATE SET
                            commercial_lag_index = EXCLUDED.commercial_lag_index,
                            cli_percentile = EXCLUDED.cli_percentile,
                            employment_growth_yoy = EXCLUDED.employment_growth_yoy,
                            market_heat_score = EXCLUDED.market_heat_score,
                            calculated_at = CURRENT_TIMESTAMP
                    """

                    cursor.execute(query, (days_back,), prepare=False)
                    enriched_count = cursor.rowcount

                    conn.commit()

                    logger.info(
                        f"Linked economic signals to {enriched_count} leads "
                        f"from last {days_back} days"
                    )

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error linking economic signals to leads: {e}")
            raise

        return enriched_count

    def _calculate_cli_percentiles(self, cursor):
        """
        Calculate CLI percentile ranks within each county

        Creates a temporary view with percentiles for easy joining
        """
        # Create or replace view with percentiles
        query = """
            CREATE OR REPLACE VIEW core.market_indicators_with_percentiles AS
            SELECT
                *,
                (PERCENT_RANK() OVER (
                    PARTITION BY county_fips
                    ORDER BY commercial_lag_index
                ) * 100)::INTEGER as cli_percentile
            FROM core.market_indicators
            WHERE commercial_lag_index IS NOT NULL
        """
        cursor.execute(query, prepare=False)

    def calculate_commercial_lag_index(
        self,
        residential_permits: int,
        commercial_permits: int
    ) -> Optional[float]:
        """
        Calculate Commercial Lag Index ratio

        CLI = residential_permits / commercial_permits

        High CLI (> 5.0) indicates residential construction outpacing commercial,
        suggesting future commercial space demand.

        Args:
            residential_permits: Number of residential permits
            commercial_permits: Number of commercial permits

        Returns:
            CLI ratio (None if commercial_permits is 0)
        """
        if commercial_permits == 0:
            return None
        return residential_permits / commercial_permits

    def calculate_market_heat_score(
        self,
        cli: float,
        cli_percentile: int,
        employment_growth_yoy: float
    ) -> int:
        """
        Calculate composite market heat score (0-100)

        Weights:
        - CLI percentile: 40 points (0-100 → 0-40)
        - CLI absolute value: 30 points (normalized: CLI 10+ = full 30 points)
        - Employment growth: 30 points (5% YoY = full 30 points)

        Args:
            cli: Commercial Lag Index
            cli_percentile: Percentile rank (0-100)
            employment_growth_yoy: Year-over-year employment growth %

        Returns:
            Market heat score (0-100)
        """
        # CLI percentile: 40 points
        cli_pct_score = (cli_percentile / 100) * 40

        # CLI absolute: 30 points (normalize: CLI 10+ = full 30 points)
        cli_abs_score = min((cli / 10) * 30, 30)

        # Employment growth: 30 points (5% YoY = full 30 points)
        emp_score = min((employment_growth_yoy / 5) * 30, 30)

        total_score = int(cli_pct_score + cli_abs_score + emp_score)

        return max(0, min(100, total_score))

    def get_high_opportunity_markets(self, min_cli: float = 5.0) -> List[Dict]:
        """
        Get counties with high Commercial Lag Index (opportunity markets)

        Args:
            min_cli: Minimum CLI threshold (default: 5.0)

        Returns:
            List of market dictionaries with CLI data

        Example:
            [
                {
                    "county_fips": "48453",
                    "county_name": "Travis",
                    "latest_month": "2024-12-01",
                    "cli": 7.5,
                    "cli_3month_avg": 6.8,
                    "trend": "Rising"
                },
                ...
            ]
        """
        markets = []

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    query = """
                        SELECT
                            county_fips,
                            county_name,
                            report_month,
                            commercial_lag_index,
                            cli_3month_avg,
                            cli_trend,
                            residential_permits,
                            commercial_permits
                        FROM core.market_indicators
                        WHERE commercial_lag_index >= %s
                        AND report_month = (
                            SELECT MAX(report_month)
                            FROM core.market_indicators mi2
                            WHERE mi2.county_fips = core.market_indicators.county_fips
                        )
                        ORDER BY commercial_lag_index DESC
                    """

                    cursor.execute(query, (min_cli,), prepare=False)

                    for row in cursor.fetchall():
                        markets.append({
                            "county_fips": row[0],
                            "county_name": row[1],
                            "latest_month": str(row[2]),
                            "cli": float(row[3]) if row[3] else None,
                            "cli_3month_avg": float(row[4]) if row[4] else None,
                            "trend": row[5],
                            "residential_permits": row[6],
                            "commercial_permits": row[7]
                        })

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error getting high opportunity markets: {e}")

        return markets

    def refresh_market_dashboard(self):
        """Refresh the market dashboard materialized view"""
        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    cursor.execute(
                        "SELECT app.refresh_market_dashboard()",
                        prepare=False
                    )
                    conn.commit()
                    logger.info("Market dashboard refreshed successfully")
                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error refreshing market dashboard: {e}")
            raise
