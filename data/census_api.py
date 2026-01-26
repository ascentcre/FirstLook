"""
Census Building Permits API Client

Fetches building permit data from the U.S. Census Bureau API.
API Documentation: https://www.census.gov/data/developers/data-sets/building-permits.html

Rate Limit: 500 requests per IP per day (no API key required, but recommended)
Dataset: Building Permits Survey (BPS) Time Series
"""

import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Iterator
import logging

from config.settings import settings

logger = logging.getLogger(__name__)


class CensusBuildingPermitsClient:
    """
    Client for fetching building permit data from Census Bureau API

    The Census Building Permits Survey tracks:
    - Residential permits (single-family, multi-family)
    - Commercial/industrial permits
    - Permit counts and valuations by county
    """

    def __init__(self):
        self.api_key = settings.CENSUS_API_KEY
        self.base_url = "https://api.census.gov/data"
        # Note: Census BPS API structure is different - we'll use the timeseries endpoint
        self.bps_endpoint = f"{self.base_url}/timeseries/bps"

    def _build_headers(self) -> dict:
        """Build request headers"""
        return {
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    def _build_params(self, **kwargs) -> dict:
        """Build request parameters with API key"""
        params = {}
        if self.api_key:
            params["key"] = self.api_key
        params.update(kwargs)
        return params

    def fetch_building_permits(
        self,
        county_fips: List[str],
        start_date: str,
        end_date: str,
        permit_type: str = "all"
    ) -> List[Dict]:
        """
        Fetch building permits by county and date range

        Note: Census BPS API has limited county-level data availability.
        Some counties may not report or may be aggregated at state level.

        Args:
            county_fips: List of FIPS codes (e.g., ["48453"] for Travis County)
            start_date: Start date in YYYY-MM format
            end_date: End date in YYYY-MM format
            permit_type: Type of permits ("residential", "commercial", "all")

        Returns:
            List of permit record dictionaries

        Note: The Census BPS API structure varies by dataset. For county-level data,
        we need to query specific series. This is a simplified implementation that
        assumes monthly county-level data is available. In practice, you may need to:
        1. Query state-level data and estimate county shares
        2. Use complementary data sources (local building departments)
        3. Aggregate MSA-level data to counties
        """
        all_permits = []

        # Parse date range
        start_dt = datetime.strptime(start_date, "%Y-%m")
        end_dt = datetime.strptime(end_date, "%Y-%m")

        # Census API typically requires specific variable codes
        # This is a placeholder - actual implementation would need correct variable codes
        logger.warning(
            "Census BPS API county-level data has limited availability. "
            "Consider supplementing with local data sources."
        )

        for fips in county_fips:
            try:
                # Extract state and county codes from FIPS
                state_fips = fips[:2]  # First 2 digits (e.g., "48" for Texas)
                county_code = fips[2:]  # Last 3 digits (e.g., "453" for Travis)

                # Placeholder: In real implementation, construct proper Census API query
                # Example query structure (actual variables depend on dataset):
                # GET: /data/timeseries/bps/c?get=NAME,PERMIT&for=county:{county_code}&in=state:{state_fips}&time={time_code}

                params = self._build_params(
                    get="NAME,PERMIT,PERMIT_RESD,PERMIT_COMM,VALUE",
                    **{"for": f"county:{county_code}", "in": f"state:{state_fips}"}
                )

                # For now, return mock data structure showing expected format
                # Real implementation would make actual API call
                logger.info(f"Fetching permits for FIPS {fips} from {start_date} to {end_date}")

                # In actual implementation:
                # response = requests.get(self.bps_endpoint, params=params, headers=self._build_headers(), timeout=30)
                # response.raise_for_status()
                # data = response.json()
                # all_permits.extend(self._parse_census_response(data, fips))

            except requests.RequestException as e:
                logger.error(f"Error fetching Census data for FIPS {fips}: {e}")
                continue

        return all_permits

    def fetch_permits_by_month(
        self,
        county_fips: str,
        year_month: str
    ) -> Dict:
        """
        Fetch permits for a specific county and month

        Args:
            county_fips: FIPS code (e.g., "48453")
            year_month: YYYY-MM format

        Returns:
            Dict with residential and commercial permit data
        """
        # Parse month
        year, month = year_month.split("-")

        # Construct Census time code (format varies by dataset)
        # Common format: YYYYMM or separate year/month parameters

        try:
            state_fips = county_fips[:2]
            county_code = county_fips[2:]

            params = self._build_params(
                get="NAME,PERMIT,PERMIT_RESD,PERMIT_COMM,VALUE",
                **{"for": f"county:{county_code}", "in": f"state:{state_fips}"},
                time=f"{year}{month}"
            )

            # Placeholder for actual API call
            # response = requests.get(self.bps_endpoint, params=params, headers=self._build_headers(), timeout=30)
            # response.raise_for_status()
            # data = response.json()
            # return self._parse_single_month(data, county_fips, year_month)

            logger.info(f"Fetching permits for {county_fips} in {year_month}")

            # Return empty dict for now
            return {}

        except requests.RequestException as e:
            logger.error(f"Error fetching Census data for {county_fips} in {year_month}: {e}")
            return {}

    def _parse_census_response(self, data: List, fips: str) -> List[Dict]:
        """
        Parse Census API JSON response into standard format

        Census API typically returns:
        [
            ["NAME", "PERMIT", "state", "county"],  # Header row
            ["Travis County, Texas", "1234", "48", "453"],  # Data rows
            ...
        ]

        Args:
            data: Raw Census API response
            fips: County FIPS code

        Returns:
            List of normalized permit records
        """
        if not data or len(data) < 2:
            return []

        # First row is headers
        headers = data[0]
        records = []

        for row in data[1:]:
            try:
                record = dict(zip(headers, row))

                # Normalize to standard format
                normalized = {
                    "county_fips": fips,
                    "county_name": record.get("NAME", ""),
                    "report_month": None,  # Would extract from time field
                    "residential_permits": int(record.get("PERMIT_RESD", 0) or 0),
                    "commercial_permits": int(record.get("PERMIT_COMM", 0) or 0),
                    "total_permits": int(record.get("PERMIT", 0) or 0),
                    "total_value": float(record.get("VALUE", 0) or 0),
                    "source": "census_bps"
                }

                records.append(normalized)

            except (ValueError, TypeError) as e:
                logger.warning(f"Error parsing Census record: {e}")
                continue

        return records

    def fetch_state_level_permits(
        self,
        state_fips: str,
        start_date: str,
        end_date: str
    ) -> List[Dict]:
        """
        Fetch state-level building permits (more reliable than county-level)

        State-level data has better coverage and reliability. Can be used to:
        1. Estimate county-level activity based on population shares
        2. Track overall state trends
        3. Fill gaps in county-level data

        Args:
            state_fips: State FIPS code (e.g., "48" for Texas)
            start_date: Start date in YYYY-MM format
            end_date: End date in YYYY-MM format

        Returns:
            List of state-level permit records
        """
        try:
            params = self._build_params(
                get="NAME,PERMIT,PERMIT_RESD,PERMIT_COMM,VALUE",
                **{"for": f"state:{state_fips}"}
            )

            logger.info(f"Fetching state-level permits for FIPS {state_fips} from {start_date} to {end_date}")

            # Placeholder for actual API call
            # response = requests.get(self.bps_endpoint, params=params, headers=self._build_headers(), timeout=30)
            # response.raise_for_status()
            # data = response.json()
            # return self._parse_census_response(data, state_fips)

            return []

        except requests.RequestException as e:
            logger.error(f"Error fetching state-level Census data: {e}")
            return []

    def estimate_county_permits(
        self,
        state_permits: int,
        county_population: int,
        state_population: int
    ) -> int:
        """
        Estimate county permits based on state total and population share

        Formula: county_permits = state_permits * (county_pop / state_pop)

        This is a fallback method when direct county-level data is unavailable.

        Args:
            state_permits: Total permits issued in state
            county_population: County population
            state_population: State population

        Returns:
            Estimated county permits
        """
        if state_population == 0:
            return 0

        population_share = county_population / state_population
        estimated_permits = int(state_permits * population_share)

        return estimated_permits
