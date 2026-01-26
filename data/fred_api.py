"""
FRED (Federal Reserve Economic Data) API Client

Fetches economic indicators from the Federal Reserve Bank of St. Louis.
API Documentation: https://fred.stlouisfed.org/docs/api/

Rate Limit: 120 requests per minute with API key
Dataset: 800,000+ economic time series
"""

import requests
from datetime import datetime, timedelta
from typing import List, Dict, Optional
import time
import logging

from config.settings import settings
from services.rate_limiter import RateLimiter

logger = logging.getLogger(__name__)


class FREDClient:
    """
    Client for fetching economic indicators from FRED API

    Key series for Texas CRE analysis:
    - Austin Metro GDP: NGMP12420
    - Austin Unemployment: AUSTNTX (discontinued, use LAUMT483738000000003)
    - Texas Housing Permits: TXBPPRIV
    - Texas Housing Starts: TXHSTA
    - 10-Year Treasury: DGS10
    """

    # Key FRED series for Commercial Lag Index analysis
    SERIES_CONFIG = {
        # Austin Metro Area
        "austin_gdp": "NGMP12420",                    # Austin-Round Rock GDP (Millions of $)
        "austin_unemployment": "LAUMT483738000000003", # Austin MSA Unemployment Rate
        "austin_labor_force": "LAUMT483738000000006",  # Austin MSA Labor Force

        # Texas State
        "tx_housing_permits": "TXBPPRIV",              # Texas Private Housing Permits
        "tx_housing_starts": "TXHSTA",                 # Texas Housing Starts
        "tx_unemployment": "TXUR",                     # Texas Unemployment Rate

        # National (for context)
        "us_gdp": "GDP",                               # US GDP
        "10y_treasury": "DGS10",                       # 10-Year Treasury Rate
        "mortgage_rate": "MORTGAGE30US",               # 30-Year Fixed Mortgage Rate
    }

    def __init__(self):
        self.api_key = settings.FRED_API_KEY
        self.base_url = "https://api.stlouisfed.org/fred"
        # Rate limiter: 120 req/min, use 100 for safety
        self.rate_limiter = RateLimiter(max_requests=100, time_window=60.0)

        if not self.api_key:
            logger.warning("FRED_API_KEY not set. API requests will be limited.")

    def _build_params(self, **kwargs) -> dict:
        """Build request parameters with API key"""
        params = {
            "api_key": self.api_key,
            "file_type": "json"
        }
        params.update(kwargs)
        return params

    def _make_request(self, endpoint: str, params: dict) -> Dict:
        """
        Make rate-limited API request to FRED

        Args:
            endpoint: API endpoint path (e.g., "series/observations")
            params: Query parameters

        Returns:
            JSON response as dictionary

        Raises:
            requests.RequestException: If request fails
        """
        # Wait if needed to respect rate limit
        self.rate_limiter.wait_if_needed()

        url = f"{self.base_url}/{endpoint}"
        response = requests.get(url, params=params, timeout=30)
        response.raise_for_status()

        return response.json()

    def fetch_series_observations(
        self,
        series_id: str,
        start_date: str,
        end_date: str,
        frequency: Optional[str] = None
    ) -> List[Dict]:
        """
        Fetch observations for a FRED series

        Args:
            series_id: FRED series ID (e.g., "AUSTNTX")
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            frequency: Optional frequency (m=monthly, q=quarterly, a=annual)

        Returns:
            List of observation dictionaries with keys:
            - date: Observation date
            - value: Observation value
            - series_id: Series identifier

        Example:
            [
                {"date": "2024-01-01", "value": "3.5", "series_id": "AUSTNTX"},
                {"date": "2024-02-01", "value": "3.4", "series_id": "AUSTNTX"},
                ...
            ]
        """
        try:
            params = self._build_params(
                series_id=series_id,
                observation_start=start_date,
                observation_end=end_date
            )

            if frequency:
                params["frequency"] = frequency

            logger.info(f"Fetching FRED series {series_id} from {start_date} to {end_date}")

            data = self._make_request("series/observations", params)

            observations = data.get("observations", [])

            # Enrich with series_id for easier tracking
            for obs in observations:
                obs["series_id"] = series_id

            logger.info(f"Fetched {len(observations)} observations for {series_id}")

            return observations

        except requests.RequestException as e:
            logger.error(f"Error fetching FRED series {series_id}: {e}")
            return []

    def fetch_multiple_series(
        self,
        series_ids: List[str],
        start_date: str,
        end_date: str,
        frequency: Optional[str] = None
    ) -> Dict[str, List[Dict]]:
        """
        Fetch multiple series in batch (respecting rate limits)

        Args:
            series_ids: List of FRED series IDs
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format
            frequency: Optional frequency (m=monthly, q=quarterly, a=annual)

        Returns:
            Dict mapping series_id to list of observations

        Example:
            {
                "AUSTNTX": [{"date": "2024-01-01", "value": "3.5"}, ...],
                "NGMP12420": [{"date": "2024-01-01", "value": "150000"}, ...]
            }
        """
        results = {}

        for series_id in series_ids:
            observations = self.fetch_series_observations(
                series_id=series_id,
                start_date=start_date,
                end_date=end_date,
                frequency=frequency
            )
            results[series_id] = observations

            # Small delay between series to avoid bursting
            time.sleep(0.1)

        return results

    def fetch_series_metadata(self, series_id: str) -> Dict:
        """
        Fetch metadata for a FRED series

        Args:
            series_id: FRED series ID

        Returns:
            Dict with series metadata:
            - id: Series ID
            - title: Series title
            - units: Units of measurement
            - frequency: Data frequency
            - seasonal_adjustment: Seasonal adjustment status
            - last_updated: Last update timestamp

        Example:
            {
                "id": "AUSTNTX",
                "title": "Unemployment Rate in Austin, TX",
                "units": "Percent",
                "frequency": "Monthly",
                "seasonal_adjustment": "Not Seasonally Adjusted",
                "last_updated": "2024-01-15"
            }
        """
        try:
            params = self._build_params(series_id=series_id)

            logger.info(f"Fetching metadata for FRED series {series_id}")

            data = self._make_request("series", params)

            series_info = data.get("seriess", [{}])[0]

            return series_info

        except requests.RequestException as e:
            logger.error(f"Error fetching metadata for {series_id}: {e}")
            return {}

    def fetch_austin_economic_indicators(
        self,
        start_date: str,
        end_date: str
    ) -> Dict[str, List[Dict]]:
        """
        Fetch key economic indicators for Austin metro area

        Convenience method that fetches all relevant Austin series.

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            Dict mapping indicator name to observations
        """
        austin_series = {
            "gdp": self.SERIES_CONFIG["austin_gdp"],
            "unemployment": self.SERIES_CONFIG["austin_unemployment"],
            "labor_force": self.SERIES_CONFIG["austin_labor_force"],
        }

        logger.info(f"Fetching Austin economic indicators from {start_date} to {end_date}")

        results = {}
        for indicator_name, series_id in austin_series.items():
            observations = self.fetch_series_observations(
                series_id=series_id,
                start_date=start_date,
                end_date=end_date
            )
            results[indicator_name] = observations

        return results

    def fetch_texas_housing_indicators(
        self,
        start_date: str,
        end_date: str
    ) -> Dict[str, List[Dict]]:
        """
        Fetch Texas housing-related indicators

        Args:
            start_date: Start date in YYYY-MM-DD format
            end_date: End date in YYYY-MM-DD format

        Returns:
            Dict mapping indicator name to observations
        """
        housing_series = {
            "permits": self.SERIES_CONFIG["tx_housing_permits"],
            "starts": self.SERIES_CONFIG["tx_housing_starts"],
        }

        logger.info(f"Fetching Texas housing indicators from {start_date} to {end_date}")

        results = {}
        for indicator_name, series_id in housing_series.items():
            observations = self.fetch_series_observations(
                series_id=series_id,
                start_date=start_date,
                end_date=end_date
            )
            results[indicator_name] = observations

        return results

    def search_series(self, search_text: str, limit: int = 10) -> List[Dict]:
        """
        Search for FRED series by keyword

        Useful for discovering series IDs related to specific topics.

        Args:
            search_text: Search keywords (e.g., "Austin unemployment")
            limit: Maximum number of results to return

        Returns:
            List of series metadata dictionaries

        Example:
            client.search_series("Travis County employment")
        """
        try:
            params = self._build_params(
                search_text=search_text,
                limit=limit
            )

            logger.info(f"Searching FRED for: {search_text}")

            data = self._make_request("series/search", params)

            series_list = data.get("seriess", [])

            logger.info(f"Found {len(series_list)} series matching '{search_text}'")

            return series_list

        except requests.RequestException as e:
            logger.error(f"Error searching FRED: {e}")
            return []

    def get_latest_observation(self, series_id: str) -> Optional[Dict]:
        """
        Get the most recent observation for a series

        Args:
            series_id: FRED series ID

        Returns:
            Dict with latest observation or None if unavailable

        Example:
            {"date": "2024-01-01", "value": "3.5", "series_id": "AUSTNTX"}
        """
        try:
            params = self._build_params(
                series_id=series_id,
                limit=1,
                sort_order="desc"
            )

            data = self._make_request("series/observations", params)

            observations = data.get("observations", [])

            if observations:
                latest = observations[0]
                latest["series_id"] = series_id
                return latest

            return None

        except requests.RequestException as e:
            logger.error(f"Error fetching latest observation for {series_id}: {e}")
            return None
