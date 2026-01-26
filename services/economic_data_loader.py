"""
Economic Data Loader Service

Loads raw economic data from Census, FRED, BLS into raw.* tables.
Uses ON CONFLICT DO NOTHING for idempotent loading.

Follows FirstLook's established patterns from raw_data_loader.py
"""

from datetime import datetime
from typing import List, Dict, Optional
import logging

from config.database import db

logger = logging.getLogger(__name__)


class EconomicDataLoader:
    """Service for loading raw economic data into raw.* tables"""

    def load_building_permits(
        self,
        permits: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load building permits into raw.census_building_permits

        Args:
            permits: List of permit dictionaries from Census API
            source_file: Optional source file identifier for tracking

        Returns:
            Number of records inserted (excluding duplicates)

        Expected permit format:
            {
                "county_fips": "48453",
                "report_month": "2024-01-01",
                "permit_type": "residential",
                "permits_issued": 150,
                "units_authorized": 200,
                "total_valuation": 30000000.00
            }
        """
        if not permits:
            return 0

        inserted_count = 0
        batch_size = 50

        insert_query = """
            INSERT INTO raw.census_building_permits (
                county_fips, report_month, permit_type, permits_issued,
                units_authorized, total_valuation, source_api_id,
                loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (county_fips, report_month, permit_type)
            DO NOTHING
        """

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # Process in batches
                    for i in range(0, len(permits), batch_size):
                        batch = permits[i:i + batch_size]

                        for permit in batch:
                            params = (
                                permit.get("county_fips"),
                                permit.get("report_month"),
                                permit.get("permit_type", "").lower(),
                                permit.get("permits_issued"),
                                permit.get("units_authorized"),
                                permit.get("total_valuation"),
                                permit.get("source_api_id"),
                                datetime.now(),
                                source_file
                            )
                            cursor.execute(insert_query, params, prepare=False)

                        inserted_count += cursor.rowcount

                        if (i // batch_size + 1) % 10 == 0:
                            logger.info(
                                f"Processed {i + len(batch)} / {len(permits)} permits..."
                            )

                    conn.commit()
                    logger.info(
                        f"Loaded {inserted_count} building permits "
                        f"({len(permits) - inserted_count} duplicates skipped)"
                    )

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error loading building permits: {e}")
            raise

        return inserted_count

    def load_fred_indicators(
        self,
        observations: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load FRED indicators into raw.fred_economic_indicators

        Args:
            observations: List of observation dictionaries from FRED API
            source_file: Optional source file identifier

        Returns:
            Number of records inserted (excluding duplicates)

        Expected observation format:
            {
                "series_id": "AUSTNTX",
                "date": "2024-01-01",
                "value": "3.5",
                "series_name": "Austin Unemployment Rate",
                "series_units": "Percent",
                "series_frequency": "Monthly"
            }
        """
        if not observations:
            return 0

        inserted_count = 0
        batch_size = 50

        insert_query = """
            INSERT INTO raw.fred_economic_indicators (
                series_id, observation_date, value, series_name,
                series_units, series_frequency, loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (series_id, observation_date)
            DO NOTHING
        """

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # Process in batches
                    for i in range(0, len(observations), batch_size):
                        batch = observations[i:i + batch_size]

                        for obs in batch:
                            # Parse value (may be "." for missing data)
                            value_str = obs.get("value", "")
                            try:
                                value = float(value_str) if value_str and value_str != "." else None
                            except (ValueError, TypeError):
                                value = None

                            params = (
                                obs.get("series_id"),
                                obs.get("date") or obs.get("observation_date"),
                                value,
                                obs.get("series_name"),
                                obs.get("series_units"),
                                obs.get("series_frequency"),
                                datetime.now(),
                                source_file
                            )
                            cursor.execute(insert_query, params, prepare=False)

                        inserted_count += cursor.rowcount

                        if (i // batch_size + 1) % 10 == 0:
                            logger.info(
                                f"Processed {i + len(batch)} / {len(observations)} observations..."
                            )

                    conn.commit()
                    logger.info(
                        f"Loaded {inserted_count} FRED observations "
                        f"({len(observations) - inserted_count} duplicates skipped)"
                    )

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error loading FRED indicators: {e}")
            raise

        return inserted_count

    def load_bls_employment(
        self,
        employment_data: List[Dict],
        source_file: Optional[str] = None
    ) -> int:
        """
        Load BLS employment data into raw.bls_employment_data

        Args:
            employment_data: List of employment dictionaries from BLS API
            source_file: Optional source file identifier

        Returns:
            Number of records inserted (excluding duplicates)

        Expected employment data format:
            {
                "series_id": "LAUCN48453000000003",
                "year": "2024",
                "period": "M01",
                "period_name": "January",
                "value": "3.5",
                "series_title": "Unemployment Rate in Travis County, TX",
                "area_code": "CN4845300000000",
                "industry_code": null
            }
        """
        if not employment_data:
            return 0

        inserted_count = 0
        batch_size = 50

        insert_query = """
            INSERT INTO raw.bls_employment_data (
                series_id, period, period_year, value, series_title,
                area_code, industry_code, loaded_at, source_file
            ) VALUES (
                %s, %s, %s, %s, %s, %s, %s, %s, %s
            )
            ON CONFLICT (series_id, period, period_year)
            DO NOTHING
        """

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # Process in batches
                    for i in range(0, len(employment_data), batch_size):
                        batch = employment_data[i:i + batch_size]

                        for emp in batch:
                            # Parse value
                            value_str = emp.get("value", "")
                            try:
                                value = float(value_str) if value_str else None
                            except (ValueError, TypeError):
                                value = None

                            # Parse year
                            try:
                                year = int(emp.get("year", 0))
                            except (ValueError, TypeError):
                                year = 0

                            params = (
                                emp.get("series_id"),
                                emp.get("period"),
                                year,
                                value,
                                emp.get("series_title"),
                                emp.get("area_code"),
                                emp.get("industry_code"),
                                datetime.now(),
                                source_file
                            )
                            cursor.execute(insert_query, params, prepare=False)

                        inserted_count += cursor.rowcount

                        if (i // batch_size + 1) % 10 == 0:
                            logger.info(
                                f"Processed {i + len(batch)} / {len(employment_data)} records..."
                            )

                    conn.commit()
                    logger.info(
                        f"Loaded {inserted_count} BLS employment records "
                        f"({len(employment_data) - inserted_count} duplicates skipped)"
                    )

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error loading BLS employment data: {e}")
            raise

        return inserted_count

    def get_loaded_data_summary(self) -> Dict:
        """
        Get summary statistics of loaded economic data

        Returns:
            Dict with counts and date ranges for each data source

        Example:
            {
                "census_permits": {"count": 5000, "earliest": "2020-01-01", "latest": "2024-12-01"},
                "fred_indicators": {"count": 12000, "earliest": "2015-01-01", "latest": "2024-12-31"},
                "bls_employment": {"count": 8000, "earliest": "2018-01-01", "latest": "2024-12-31"}
            }
        """
        summary = {}

        try:
            with db.get_connection() as conn:
                cursor = conn.cursor()
                try:
                    # Census permits
                    cursor.execute("""
                        SELECT
                            COUNT(*) as count,
                            MIN(report_month) as earliest,
                            MAX(report_month) as latest
                        FROM raw.census_building_permits
                    """, prepare=False)
                    row = cursor.fetchone()
                    if row:
                        summary["census_permits"] = {
                            "count": row[0],
                            "earliest": str(row[1]) if row[1] else None,
                            "latest": str(row[2]) if row[2] else None
                        }

                    # FRED indicators
                    cursor.execute("""
                        SELECT
                            COUNT(*) as count,
                            MIN(observation_date) as earliest,
                            MAX(observation_date) as latest,
                            COUNT(DISTINCT series_id) as series_count
                        FROM raw.fred_economic_indicators
                    """, prepare=False)
                    row = cursor.fetchone()
                    if row:
                        summary["fred_indicators"] = {
                            "count": row[0],
                            "earliest": str(row[1]) if row[1] else None,
                            "latest": str(row[2]) if row[2] else None,
                            "series_count": row[3]
                        }

                    # BLS employment
                    cursor.execute("""
                        SELECT
                            COUNT(*) as count,
                            MIN(period_year) as earliest_year,
                            MAX(period_year) as latest_year,
                            COUNT(DISTINCT series_id) as series_count
                        FROM raw.bls_employment_data
                    """, prepare=False)
                    row = cursor.fetchone()
                    if row:
                        summary["bls_employment"] = {
                            "count": row[0],
                            "earliest_year": row[1],
                            "latest_year": row[2],
                            "series_count": row[3]
                        }

                finally:
                    cursor.close()

        except Exception as e:
            logger.error(f"Error getting data summary: {e}")

        return summary
